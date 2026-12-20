"""Strudy sunucusu: API v1, HTTP Range destekli medya ve uygulamanın web derlemesi.

    python reader/serve.py                      # yerel mod, http://127.0.0.1:8765/
    STRUDY_MODE=published python reader/serve.py  # yayın modu (Docker imajı bunu kullanır)

Yapılandırma ortam değişkenlerinden veya proje kökündeki .env dosyasından okunur (bkz. .env.example).
Uç noktalar ve yayın talimatları: reader/DEPLOY.md
"""
from __future__ import annotations

import argparse
import hmac
import json
import mimetypes
import os
import re
import socket
import sys
import webbrowser
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api
import strudy_mcp as mcp
import config

PROJECT = config.PROJECT
COOKIE = 'strudy_session'
MAX_BODY = 2048
LOOPBACK = {'127.0.0.1', '::1', '::ffff:127.0.0.1'}
STATIC_TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
                '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png',
                '.ico': 'image/x-icon', '.json': 'application/json; charset=utf-8', '.ttf': 'font/ttf',
                '.woff2': 'font/woff2', '.woff': 'font/woff', '.map': 'application/json', '.txt': 'text/plain; charset=utf-8',
                '.webmanifest': 'application/manifest+json'}


def legacy_route(page: str, query: str) -> str | None:
    """Eski /reader/player/ sayfasının uygulamadaki adresi. Adres parametreleri aynı anlamda korunur."""
    params = parse_qs(query, keep_blank_values=True)
    flat = {k: v[0] for k, v in params.items()}
    route = {'': '/read', 'index.html': '/read', 'library.html': '/', 'phone.html': '/', 'listen.html': '/listen',
             'replay.html': '/review', 'studio.html': '/studio'}.get(page)
    if route is None:
        return None
    if page == 'studio.html' and flat.pop('lesson', None) == '1':
        route = '/lesson'
        flat.pop('edition', None)
    from urllib.parse import urlencode
    return route + ('?' + urlencode(flat) if flat else '')


class Handler(BaseHTTPRequestHandler):
    server_version = 'Strudy/2'
    sys_version = ''
    settings: config.Settings  # main() veya testler sınıfa atar

    # ------------------------------------------------------------ yardımcılar
    @property
    def s(self) -> config.Settings:
        return self.settings

    def _cors(self):
        origin = self.headers.get('Origin')
        if self.s.origin_allowed(origin):
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Access-Control-Allow-Credentials', 'true')
            self.send_header('Access-Control-Expose-Headers', 'Content-Range, Accept-Ranges, Content-Length')
            self.send_header('Vary', 'Origin')

    def _common(self, cache='no-cache'):
        self._cors()
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Frame-Options', 'SAMEORIGIN')
        self.send_header('Cache-Control', cache)

    def _json(self, status: int, data, extra: dict[str, str] | None = None):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Strudy-Review', 'all-scenes-v1')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self._common('no-store')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _error(self, status: int, message: str):
        self._json(status, {'error': message})

    def _authorized(self, media: bool = False) -> bool:
        token = self.s.access_token
        if not token:
            return True
        if media:
            key = parse_qs(urlsplit(self.path).query).get('k', [''])[0]
            if key and hmac.compare_digest(key.encode(), self.s.media_key().encode()):
                return True
        header = self.headers.get('Authorization', '')
        if header.startswith('Bearer ') and hmac.compare_digest(header[7:].strip().encode(), token.encode()):
            return True
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get('Cookie', ''))
        except Exception:
            return False
        value = cookie.get(COOKIE)
        return bool(value) and hmac.compare_digest(value.value.encode(), self.s.session_value().encode())

    def _read_body(self):
        if self.headers.get_content_type() != 'application/json':
            raise TypeError('content-type')
        size = int(self.headers.get('Content-Length') or 0)
        if not 0 < size <= MAX_BODY:
            raise OverflowError()
        data = json.loads(self.rfile.read(size))
        if not isinstance(data, dict):
            raise ValueError('body')
        return data

    def _same_origin_or_allowed(self) -> bool:
        origin = self.headers.get('Origin')
        if not origin:
            return True  # Tarayıcı dışı istemciler (iOS, Android) Origin göndermez.
        host = self.headers.get('Host', '')
        return origin in (f'http://{host}', f'https://{host}') or self.s.origin_allowed(origin)

    # ------------------------------------------------------------ dosyalar
    def _send_file(self, path: Path, content_type: str, cache='no-cache'):
        size = path.stat().st_size
        start, end = 0, size - 1
        rng = self.headers.get('Range')
        partial = False
        if rng:
            m = re.fullmatch(r'bytes=(\d*)-(\d*)', rng.strip())
            if not m or m.groups() == ('', ''):
                return self._range_error(size)
            a, b = m.groups()
            if a == '':
                start = max(0, size - int(b))
            else:
                start, end = int(a), min(int(b) if b else size - 1, size - 1)
            if start > end or start >= size:
                return self._range_error(size)
            partial = True
        self.send_response(HTTPStatus.PARTIAL_CONTENT if partial else HTTPStatus.OK)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(end - start + 1))
        self.send_header('Accept-Ranges', 'bytes')
        if partial:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self._common(cache)
        self.end_headers()
        if self.command == 'HEAD':
            return
        try:
            with path.open('rb') as f:
                f.seek(start)
                remaining = end - start + 1
                while remaining > 0:
                    buf = f.read(min(256 * 1024, remaining))
                    if not buf:
                        break
                    self.wfile.write(buf)
                    remaining -= len(buf)
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass

    def _range_error(self, size: int):
        self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
        self.send_header('Content-Range', f'bytes */{size}')
        self.send_header('Content-Length', '0')
        self._common()
        self.end_headers()

    def _static(self, root: Path, relative: str, fallback: str | None = None) -> bool:
        parts = [p for p in relative.split('/') if p]
        if any(p in ('.', '..') or '\\' in p or ':' in p for p in parts):
            return False
        path = (root / Path(*parts)).resolve() if parts else root
        if path.is_dir():
            path = path / 'index.html'
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            if not fallback:
                return False
            path = root / fallback
            if not path.is_file():
                return False
        kind = STATIC_TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
        # Expo dosya adları içerik özetini taşır. index.html her zaman yeniden doğrulanır.
        immutable = '/_expo/static/' in path.as_posix() or '/assets/' in path.as_posix()
        self._send_file(path, kind, 'public, max-age=31536000, immutable' if immutable and path.suffix != '.html' else 'no-cache')
        return True

    # ------------------------------------------------------------ yönlendirme
    def do_OPTIONS(self):
        if not self.s.origin_allowed(self.headers.get('Origin')):
            self.send_response(HTTPStatus.FORBIDDEN)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header('Access-Control-Allow-Methods', 'GET, HEAD, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type, X-Strudy, X-Filename, Range')
        self.send_header('Access-Control-Max-Age', '600')
        self.send_header('Content-Length', '0')
        self._common()
        self.end_headers()

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        try:
            if path == '/api/v1/health':
                return self._json(200, {'ok': True, 'version': api.API_VERSION, 'mode': self.s.mode,
                                        'generation': self.s.generation, 'auth': bool(self.s.access_token),
                                        'authorized': self._authorized(),
                                        'upload': self.s.generation and self.client_address[0] in LOOPBACK,
                                        'remote': True, 'mcp': '/mcp'})
            if path == '/mcp':
                return self._error(405, 'MCP için POST kullan (Streamable HTTP, JSON yanıt).')
            if path.startswith('/api/') or path.startswith('/output/'):
                if not self._authorized(media=path.startswith('/output/')):
                    return self._error(401, 'Erişim belirteci gerekli.')
                if path.startswith('/output/'):
                    file = api.media_path(self.s, path[len('/output/'):])
                    if not file:
                        return self._error(404, 'Dosya bulunamadı.')
                    return self._send_file(file, api.MEDIA_TYPES[file.suffix.lower()])
                if path == '/api/v1/sources':
                    if denied := self._local_denial(write=False):
                        return self._error(*denied)
                    return self._json(200, api.sources(self.s))
                if path == '/api/v1/remote':
                    # Uzun bekleme: açık uygulama MCP'den gelen komutları buradan alır.
                    query = parse_qs(urlsplit(self.path).query)
                    after = int((query.get('after') or ['0'])[0] or 0)
                    wait = min(25.0, max(0.0, float((query.get('wait') or ['25'])[0] or 25)))
                    return self._json(200, self.remote.wait(after, wait))
                return self._get_api(path)
            if path.startswith('/reader/player/'):
                # Eski HTML oynatıcının adresleri uygulamadaki karşılıklarına yönlendirilir (belgelerdeki bağlantılar).
                target = legacy_route(path[len('/reader/player/'):], urlsplit(self.path).query)
                if not target:
                    return self._error(404, 'Sayfa bulunamadı.')
                self.send_response(HTTPStatus.MOVED_PERMANENTLY)
                self.send_header('Location', target)
                self.send_header('Content-Length', '0')
                self._common()
                self.end_headers()
                return
            if self.s.app_dir and self.s.app_dir.is_dir():
                if self._static(self.s.app_dir, path, fallback='index.html'):
                    return
            return self._error(404, 'Sayfa bulunamadı.')
        except api.NotFound:
            return self._error(404, 'Kayıt bulunamadı.')
        except (ValueError, KeyError, TypeError):
            return self._error(422, 'Kayıt okunamadı. Sayfayı yenileyip tekrar dene.')

    def _get_api(self, path: str):
        m = re.fullmatch(r'/api/v1/(library|review|records/([^/]+)|reading/([^/]+))', path)
        if not m:
            return self._error(404, 'Uç nokta bulunamadı.')
        if m[1] == 'library':
            return self._json(200, api.library(self.s))
        if m[1] == 'review':
            return self._json(200, api.review(self.s))
        query = dict(p.split('=', 1) for p in urlsplit(self.path).query.split('&') if '=' in p)
        if m[2]:
            return self._json(200, api.record(self.s, m[2], query.get('edition', 'listen')))
        return self._json(200, api.reading(self.s, m[3], query.get('summary', 'auto'), query.get('original') == '1'))

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == '/api/v1/session':
            return self._session()
        if path == '/api/v1/sources':
            return self._upload()
        if path == '/api/v1/sources/retry':
            return self._retry()
        if path == '/api/v1/sources/arxiv':
            return self._arxiv()
        if path == '/mcp':
            return self._mcp()
        if path in ('/api/v1/remote/state', '/api/v1/remote/event'):
            return self._remote(path.rsplit('/', 1)[1])
        m = re.fullmatch(r'/api(?:/v1)?/studio/(\w+)', path)
        if not m:
            return self._error(404, 'Uç nokta bulunamadı.')
        # Tarayıcıdan gelen istek basit bir form gönderimi olamaz: özel başlık ve JSON gerekir (CSRF koruması).
        if self.headers.get('X-Strudy') != 'studio' or not self._same_origin_or_allowed():
            return self._error(403, 'İstek reddedildi.')
        if not self._authorized():
            return self._error(401, 'Erişim belirteci gerekli.')
        if m[1] in api.GENERATING and self.s.generation and self.client_address[0] not in LOOPBACK:
            return self._error(403, 'Üretim yalnızca bu bilgisayardan başlatılabilir.')
        try:
            data = api.studio(self.s, m[1], self._read_body())
            return self._json(200, data)
        except OverflowError:
            return self._error(413, 'İstek çok büyük.')
        except api.Forbidden as exc:
            return self._error(403, str(exc))
        except api.NotFound:
            return self._error(404, 'Bu kayıt için stüdyo verisi yayınlanmadı.')
        except BlockingIOError:
            return self._error(409, 'Başka bir üretim sürüyor. Biraz sonra tekrar dene.')
        except (KeyError, ValueError, TypeError, FileNotFoundError):
            return self._error(422, 'Kayıt veya model çıktısı okunamadı. Sayfayı yenileyip tekrar dene.')
        except Exception as exc:
            print('Studio:', type(exc).__name__, file=sys.stderr, flush=True)
            return self._error(503, 'Üretim başarısız. Ollama, yerel modeller ve FFmpeg kurulumunu kontrol et.')

    def _upload(self):
        """PDF yükleme: yalnızca yerel modda ve bu bilgisayardan. Dosya sources/ klasörüne yazılır, izleyici işler."""
        if denied := self._local_denial():
            return self._error(*denied)
        if self.headers.get_content_type() != 'application/pdf':
            return self._error(415, 'Yalnızca PDF dosyası yüklenebilir.')
        try:
            size = int(self.headers.get('Content-Length') or 0)
            name = unquote(self.headers.get('X-Filename') or '')
            replace = 'replace=1' in (urlsplit(self.path).query or '')
            result = api.store_upload(self.s, name, self.rfile, size, replace)
        except OverflowError:
            self.close_connection = True
            return self._error(413, f'Dosya en fazla {api.MAX_UPLOAD // 2**20} MB olabilir.')
        except api.Conflict:
            return self._error(409, 'Aynı adla farklı bir PDF var. Değiştirmek için onayla.')
        except ValueError as exc:
            self.close_connection = True
            message = {'not-pdf': 'Dosya bir PDF değil.', 'name': 'Dosya adı geçersiz.'}.get(str(exc), 'Dosya eksik geldi. Tekrar dene.')
            return self._error(422, message)
        except OSError:
            return self._error(507, 'PDF kaydedilemedi. Diskteki boş yeri kontrol et.')
        return self._json(200, {**result, 'watching': api.watching(self.s)})

    def _local_denial(self, write: bool = True) -> tuple[int, str] | None:
        """Yerel moda ve bu bilgisayara özel uçlar (PDF ekleme ve durumu) için ortak denetim."""
        # Yazan istekler özel başlık ister (CSRF). Okuma isteğinin yanıtını başka bir site zaten okuyamaz (CORS).
        if (write and self.headers.get('X-Strudy') != 'upload') or not self._same_origin_or_allowed():
            return 403, 'İstek reddedildi.'
        if not self._authorized():
            return 401, 'Erişim belirteci gerekli.'
        if not self.s.generation:
            return 403, 'Bu sunucu yayın modunda. PDF yerel bilgisayardaki Strudy\'ye eklenir.'
        if self.client_address[0] not in LOOPBACK:
            return 403, 'PDF yalnızca bu bilgisayardan eklenebilir.'
        return None

    def _mcp(self):
        """MCP Streamable HTTP. Belirteç tanımlıysa Bearer ister, değilse yalnızca bu bilgisayardan kabul eder.
        Tarayıcıdan gelen istekte Origin izinli olmalı (DNS rebinding koruması)."""
        if not self._same_origin_or_allowed():
            return self._error(403, 'İstek reddedildi.')
        if self.s.access_token and not self._authorized():
            return self._json(401, {'error': 'Erişim belirteci gerekli.'}, {'WWW-Authenticate': 'Bearer realm="strudy"'})
        if not self.s.access_token and self.client_address[0] not in LOOPBACK:
            return self._error(403, 'MCP başka cihazlardan yalnızca STRUDY_ACCESS_TOKEN tanımlıyken açılır.')
        size = int(self.headers.get('Content-Length') or 0)
        if self.headers.get_content_type() != 'application/json' or not 0 < size <= 256 * 1024:
            return self._json(400, {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'Parse error'}})
        try:
            body = json.loads(self.rfile.read(size))
        except ValueError:
            return self._json(400, {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'Parse error'}})
        local = self.s.generation and self.client_address[0] in LOOPBACK
        batch = body if isinstance(body, list) else [body]
        replies = [r for r in (mcp.handle(self.s, self.remote, m, local) for m in batch[:20]) if r is not None]
        if not replies:
            self.send_response(HTTPStatus.ACCEPTED)
            self.send_header('Content-Length', '0')
            self._common()
            self.end_headers()
            return
        return self._json(200, replies if isinstance(body, list) else replies[0])

    def _remote(self, kind: str):
        """Açık uygulama durumunu (sayfa, kayıt, oynatma) veya A2UI yüzeyindeki düğme olayını bildirir."""
        if self.headers.get('X-Strudy') != 'remote' or not self._same_origin_or_allowed():
            return self._error(403, 'İstek reddedildi.')
        if not self._authorized():
            return self._error(401, 'Erişim belirteci gerekli.')
        try:
            body = self._read_body()
        except (OverflowError, TypeError, ValueError):
            return self._error(422, 'İstek okunamadı.')
        clean = {str(k)[:40]: v for k, v in body.items() if isinstance(v, (str, int, float, bool, type(None), dict))}
        (self.remote.report if kind == 'state' else self.remote.event)(clean)
        return self._json(200, {'ok': True})

    def _arxiv(self):
        if denied := self._local_denial():
            return self._error(*denied)
        try:
            body = self._read_body()
        except (OverflowError, TypeError, ValueError):
            return self._error(422, 'İstek okunamadı.')
        try:
            result = api.fetch_arxiv(self.s, str(body.get('id', '')), bool(body.get('replace')))
        except api.NotFound:
            return self._error(404, 'arXiv\'te bu numarayla bir makale bulunamadı.')
        except api.Conflict:
            return self._error(409, 'Aynı adla farklı bir PDF var. Değiştirmek için onayla.')
        except api.Upstream:
            return self._error(502, 'arXiv\'e ulaşılamadı. İnternet bağlantısını kontrol edip tekrar dene.')
        except ValueError as exc:
            return self._error(422, {'arxiv-id': 'Geçerli bir arXiv numarası gir (ör. 1706.03762).',
                                     'not-pdf': 'arXiv PDF yerine başka bir yanıt verdi.'}.get(str(exc), 'PDF eksik indi. Tekrar dene.'))
        except OverflowError:
            return self._error(413, f'Dosya en fazla {api.MAX_UPLOAD // 2**20} MB olabilir.')
        except OSError:
            return self._error(507, 'PDF kaydedilemedi. Diskteki boş yeri kontrol et.')
        return self._json(200, {**result, 'watching': api.watching(self.s)})

    def _retry(self):
        if denied := self._local_denial():
            return self._error(*denied)
        try:
            return self._json(200, api.retry_source(self.s, str(self._read_body().get('name', ''))))
        except api.NotFound:
            return self._error(404, 'PDF bulunamadı.')
        except (OverflowError, TypeError, ValueError):
            return self._error(422, 'İstek okunamadı.')

    def _session(self):
        if not self._same_origin_or_allowed():
            return self._error(403, 'İstek reddedildi.')
        if not self.s.access_token:
            return self._json(200, {'ok': True})
        try:
            token = str(self._read_body().get('token', ''))
        except Exception:
            return self._error(400, 'Belirteç okunamadı.')
        if not hmac.compare_digest(token.encode(), self.s.access_token.encode()):
            return self._error(401, 'Belirteç geçersiz.')
        flags = '; Secure' if self.s.cookie_secure else ''
        cookie = f'{COOKIE}={self.s.session_value()}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000{flags}'
        # Medya anahtarı: uygulama başka bir adresten açıldıysa ses, video ve görüntü adreslerine eklenir.
        return self._json(200, {'ok': True, 'media': self.s.media_key()}, {'Set-Cookie': cookie})

    def address_string(self):
        if self.s.trust_proxy and self.headers.get('X-Forwarded-For'):
            return self.headers['X-Forwarded-For'].split(',')[0].strip()
        return super().address_string()

    def log_message(self, fmt, *args):
        if os.environ.get('STRUDY_ACCESS_LOG') == '1':
            sys.stderr.write('%s - %s\n' % (self.address_string(), fmt % args))


class Server(ThreadingHTTPServer):
    # Windows'ta SO_REUSEADDR ikinci bir sunucunun aynı portu sessizce açmasına izin verir.
    # Orada port özel kullanılır: port doluysa açık bir hata verilir.
    allow_reuse_address = os.name != 'nt'

    def server_bind(self):
        if os.name == 'nt':
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(settings: config.Settings) -> ThreadingHTTPServer:
    handler = type('StrudyHandler', (Handler,), {'settings': settings, 'remote': mcp.Remote()})
    try:
        srv = Server((settings.host, settings.port), handler)
    except OSError as exc:
        raise SystemExit(f'Port {settings.port} kullanımda ({exc.strerror}). Açık sunucuyu kapat veya --port ile başka bir port seç.')
    srv.daemon_threads = True
    return srv


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--port', type=int, help='STRUDY_PORT yerine')
    ap.add_argument('--host', help='STRUDY_HOST yerine')
    ap.add_argument('--open', action='store_true', help='uygulamayı varsayılan tarayıcıda aç')
    a = ap.parse_args()
    settings = config.load()
    overrides = {k: v for k, v in (('port', a.port), ('host', a.host)) if v}
    if overrides:
        settings = config.Settings(**{**settings.__dict__, **overrides})
    srv = make_server(settings)
    host = 'localhost' if settings.host in ('127.0.0.1', '0.0.0.0') else settings.host
    url = f'http://{host}:{settings.port}/'
    print(f'Strudy ({settings.mode}): {url}  (durdurmak için Ctrl+C)', flush=True)
    if not settings.access_token and settings.mode == 'published':
        print('Uyarı: STRUDY_ACCESS_TOKEN tanımlı değil. Kayıtlar bağlantıyı bilen herkese açık.', file=sys.stderr, flush=True)
    if a.open:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == '__main__':
    main()

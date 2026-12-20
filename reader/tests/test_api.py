"""API v1 ve yayın yapılandırması. Geçici bir output/ klasörüyle gerçek HTTP sunucusu üzerinden sınanır."""
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import api
import config
import serve

TOKEN = 'test-token-0123456789abcdefghij'


def write(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding='utf-8') if not isinstance(data, bytes) else path.write_bytes(data)


def chapter_plan(cid, fp, audio, duration):
    item = dict(src=0, offset=0, text='A sentence.', s=0.0, e=duration, times=[0.0, None])
    return dict(id=cid, fingerprint=fp, audio=audio, duration=duration, contexts={'0': {'text': 'A sentence.', 'parts': [{'page': 0}]}},
                groups=[dict(label='Part', items=[item], s=0.0, e=duration)], reading=[])


def fixture(root: Path):
    up = root / 'updated'
    write(up / 'media.json', [{'id': 'p01_demo', 'title': 'Demo (Doe, 2020)', 'kind': 'paper', 'questions': 2, 'manual': 0}])
    write(up / 'listening.json', {'p01_demo': {'duration': 10, 'audio': 'listen.a.m4a', 'fingerprint': 'f1'}})
    write(up / 'topics.json', {'c1': {'duration': 5, 'audio': 't.m4a', 'fingerprint': 'c1f'}})
    write(up / 'local_status.json', {'phase': 'İzleniyor', 'current': 'x', 'updated': 1, 'errors': {'a': 1}})
    write(up / 'p01_demo' / 'listen.json', {'id': 'p01_demo', 'fingerprint': 'f1', 'audio': 'listen.a.m4a', 'groups': []})
    write(up / 'p01_demo' / 'listen.a.m4a', bytes(range(256)) * 4)
    write(up / 'p01_demo' / 'secret.wav', b'RIFF')
    write(up / 'p01_demo' / 'summary.local.json', {'id': 'p01_demo', 'sections': []})
    write(root / 'p01_demo' / 'book.json', {'id': 'p01_demo', 'pages': []})
    write(up / 'c1' / 'topics.json', chapter_plan('c1', 'c1f', 't.m4a', 5.0))
    write(up / 'whole.json', {'id': 'whole', 'kind': 'collection', 'title': 'Book', 'audio': 'w.m4a', 'duration': 7.4,
                              'chapters': [{'id': 'c1', 'label': 'One', 'fingerprint': 'c1f', 'audio': 't.m4a',
                                            'start': 0.0, 'content': 2.4, 'end': 7.4}]})
    write(up / 'published' / 'studio' / 'p01_demo.listen.json',
          {'catalog': {'fingerprint': 'f1', 'parts': [{'label': 'A', 'start': 0, 'end': 5}], 'title': 'Demo', 'kind': 'paper', 'model': 'm'},
           'inspect': {'0|auto': {'image': '/output/updated/studio/x/orbit.png'}}, 'lesson': None})


class Server:
    def __init__(self, settings):
        self.srv = serve.make_server(settings)
        self.base = f'http://127.0.0.1:{self.srv.server_address[1]}'
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    def call(self, path, data=None, headers=None, method=None):
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request(self.base + path, data=body, method=method, headers=headers or {})
        if body is not None:
            req.add_header('Content-Type', 'application/json')
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()


class ConfigTests(unittest.TestCase):
    def test_env_file_and_environment_precedence(self):
        with tempfile.TemporaryDirectory() as d:
            env = Path(d) / '.env'
            env.write_text('# yorum\nSTRUDY_PORT=9000\nSTRUDY_ALLOWED_ORIGINS="http://a.test, http://b.test/"\nSTRUDY_MODE=published # not\n', encoding='utf-8')
            s = config.load({'STRUDY_PORT': '9100'}, env)
            self.assertEqual(s.port, 9100)
            self.assertEqual(s.mode, 'published')
            self.assertEqual(s.allowed_origins, ('http://a.test', 'http://b.test'))
            self.assertEqual(s.host, '0.0.0.0')
            self.assertTrue(s.cookie_secure)
            self.assertFalse(s.generation)

    def test_local_defaults_stay_on_loopback(self):
        s = config.load({}, Path('missing.env'))
        self.assertEqual((s.mode, s.host, s.generation), ('local', '127.0.0.1', True))

    def test_rejects_unsafe_values(self):
        for env in ({'STRUDY_MODE': 'cloud'}, {'STRUDY_ACCESS_TOKEN': 'short'}, {'STRUDY_PORT': '0'},
                    {'STRUDY_MODE': 'published', 'STRUDY_ACCESS_TOKEN': TOKEN, 'STRUDY_ALLOWED_ORIGINS': '*'}):
            with self.assertRaises(ValueError, msg=env):
                config.load(env, Path('missing.env'))


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        fixture(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def settings(self, **kw):
        base = dict(mode='published', host='127.0.0.1', port=0, output=self.root,
                    allowed_origins=('http://app.test',))
        return config.Settings(**{**base, **kw})

    def test_illustrated_lesson_is_local_and_requires_video(self):
        local = self.settings(mode='local')
        folder = local.updated / 'illustrated' / 'example'
        folder.mkdir(parents=True)
        entry = dict(id='example', title='Test', duration=10)
        (folder.parent / 'index.json').write_text(json.dumps([entry, {'id': '../bad'}, None]))
        lesson = dict(illustrated=True, title='Test')
        (folder / 'lesson.json').write_text(json.dumps(lesson))
        self.assertEqual(api.library(local)['illustrated'], [])
        (folder / 'video.mp4').write_bytes(b'movie')
        self.assertEqual(api.library(local)['illustrated'], [entry])
        result = api.studio(local, 'lesson', dict(id='example', edition='topics'))
        self.assertEqual(result['lesson'], lesson)
        self.assertEqual(api.library(self.settings())['illustrated'], [])
        self.assertIsNone(api.media_path(self.settings(), 'updated/illustrated/example/video.mp4'))

    def test_media_paths_are_confined(self):
        s = self.settings()
        self.assertIsNotNone(api.media_path(s, 'updated/p01_demo/listen.a.m4a'))
        for bad in ('updated/p01_demo/secret.wav', '../etc/passwd', 'updated/../updated/media.json/..',
                    'updated/published/studio/p01_demo.listen.json', 'updated/.hidden', 'C:/x.json', ''):
            self.assertIsNone(api.media_path(s, bad), bad)

    def test_whole_book_is_joined_on_book_timeline(self):
        data = api.record(self.settings(), 'whole', 'topics')
        item = data['groups'][0]['items'][0]
        self.assertEqual((item['s'], item['e'], item['times'], item['src']), (2.4, 7.4, [2.4, None], 'c1:0'))
        self.assertIn('c1:0', data['contexts'])

    def test_published_studio_reads_snapshot_and_refuses_generation(self):
        s = self.settings()
        self.assertEqual(api.studio(s, 'catalog', {'id': 'p01_demo', 'edition': 'listen'})['fingerprint'], 'f1')
        found = api.studio(s, 'inspect', {'id': 'p01_demo', 'edition': 'listen', 'part': 0, 'style': 'auto', 'fingerprint': 'f1'})
        self.assertTrue(found['image'])
        with self.assertRaises(api.Forbidden):
            api.studio(s, 'draw', {'id': 'p01_demo', 'edition': 'listen'})
        with self.assertRaises(ValueError):
            api.studio(s, 'inspect', {'id': 'p01_demo', 'edition': 'listen', 'part': 0, 'style': 'auto', 'fingerprint': 'old'})

    def test_http_endpoints_ranges_and_cors(self):
        srv = Server(self.settings())
        try:
            status, headers, body = srv.call('/api/v1/library', headers={'Origin': 'http://app.test'})
            self.assertEqual(status, 200)
            lib = json.loads(body)
            self.assertEqual(lib['rows'][0]['id'], 'p01_demo')
            self.assertEqual(lib['status']['errors'], 1)
            self.assertEqual(headers['Access-Control-Allow-Origin'], 'http://app.test')
            status, headers, _ = srv.call('/api/v1/library', headers={'Origin': 'http://evil.test'})
            self.assertNotIn('Access-Control-Allow-Origin', headers)
            status, headers, body = srv.call('/output/updated/p01_demo/listen.a.m4a', headers={'Range': 'bytes=10-19'})
            self.assertEqual((status, headers['Content-Range'], len(body)), (206, 'bytes 10-19/1024', 10))
            self.assertEqual(body, bytes(range(10, 20)))
            self.assertEqual(srv.call('/output/updated/p01_demo/listen.a.m4a', headers={'Range': 'bytes=5000-'})[0], 416)
            self.assertEqual(srv.call('/output/updated/p01_demo/secret.wav')[0], 404)
            reading = json.loads(srv.call('/api/v1/reading/p01_demo')[2])
            self.assertEqual((reading['bookBase'], reading['summaryBase']), ('/output/p01_demo/', '/output/updated/p01_demo/'))
            self.assertEqual(json.loads(srv.call('/api/v1/records/p01_demo?edition=listen')[2])['base'], '/output/updated/p01_demo/')
            self.assertEqual(srv.call('/api/v1/records/nope')[0], 404)
            self.assertEqual(srv.call('/api/v1/records/..%2F..?edition=listen')[0], 404)
            self.assertEqual(srv.call('/reader/player/theme.js')[0], 404)
            status, headers, _ = srv.call('/api/v1/library', method='OPTIONS', headers={'Origin': 'http://app.test'})
            self.assertEqual(status, 204)
            self.assertIn('Authorization', headers['Access-Control-Allow-Headers'])
            studio = {'X-Strudy': 'studio'}
            self.assertEqual(srv.call('/api/v1/studio/draw', {'id': 'p01_demo', 'edition': 'listen'}, studio)[0], 403)
            self.assertEqual(srv.call('/api/v1/studio/catalog', {'id': 'p01_demo', 'edition': 'listen'})[0], 403)
            self.assertEqual(srv.call('/api/v1/studio/catalog', {'id': 'p01_demo', 'edition': 'listen'},
                                      {**studio, 'Origin': 'http://evil.test'})[0], 403)
            status, _, body = srv.call('/api/v1/studio/catalog', {'id': 'p01_demo', 'edition': 'listen'}, studio)
            self.assertEqual((status, json.loads(body)['title']), (200, 'Demo'))
            self.assertEqual(srv.call('/api/v1/studio/catalog', {'id': 'p01_demo', 'edition': 'topics'}, studio)[0], 404)
        finally:
            srv.close()

    def test_access_token_by_header_or_cookie(self):
        srv = Server(self.settings(access_token=TOKEN, cookie_secure=False))
        try:
            health = json.loads(srv.call('/api/v1/health')[2])
            self.assertEqual((health['auth'], health['authorized'], health['generation']), (True, False, False))
            self.assertEqual(srv.call('/api/v1/library')[0], 401)
            self.assertEqual(srv.call('/output/updated/media.json')[0], 401)
            self.assertEqual(srv.call('/api/v1/library', headers={'Authorization': 'Bearer wrong'})[0], 401)
            self.assertEqual(srv.call('/api/v1/library', headers={'Authorization': 'Bearer ' + TOKEN})[0], 200)
            self.assertEqual(srv.call('/api/v1/session', {'token': 'wrong'})[0], 401)
            status, headers, _ = srv.call('/api/v1/session', {'token': TOKEN})
            self.assertEqual(status, 200)
            cookie = headers['Set-Cookie'].split(';')[0]
            self.assertNotIn(TOKEN, cookie)
            self.assertIn('HttpOnly', headers['Set-Cookie'])
            self.assertEqual(srv.call('/api/v1/library', headers={'Cookie': cookie})[0], 200)
        finally:
            srv.close()

    def test_app_build_is_served_with_spa_fallback(self):
        app = self.root / 'dist'
        write(app / 'index.html', b'<!doctype html><div id="root"></div>')
        write(app / '_expo' / 'static' / 'js' / 'web' / 'entry-abc.js', b'console.log(1)')
        srv = Server(self.settings(app_dir=app))
        try:
            status, _, body = srv.call('/listen?id=p01_demo')
            self.assertEqual(status, 200)
            self.assertIn(b'root', body)
            status, headers, _ = srv.call('/_expo/static/js/web/entry-abc.js')
            self.assertIn('immutable', headers['Cache-Control'])
            status, _, body = srv.call('/%2E%2E/config.py')  # üst klasöre çıkılamaz
            self.assertEqual(status, 404)
            self.assertNotIn(b'Settings', body)
        finally:
            srv.close()

    def test_old_player_links_open_the_app(self):
        route = serve.legacy_route
        self.assertEqual(route('library.html', ''), '/')
        self.assertEqual(route('listen.html', 'id=p03&t=134.39&edition=deep'), '/listen?id=p03&t=134.39&edition=deep')
        self.assertEqual(route('', 'id=p05&local=1&notes=detail'), '/read?id=p05&local=1&notes=detail')
        self.assertEqual(route('index.html', 'original=1&id=p03'), '/read?original=1&id=p03')
        self.assertEqual(route('studio.html', 'id=p03&edition=topics&lesson=1&review=1'), '/lesson?id=p03&review=1')
        self.assertEqual(route('studio.html', 'id=p03&edition=topics'), '/studio?id=p03&edition=topics')
        self.assertEqual(route('replay.html', ''), '/review')
        self.assertIsNone(route('listen.js', ''))
        srv = Server(self.settings(mode='local'))
        try:
            req = urllib.request.Request(srv.base + '/reader/player/listen.html?id=p01_demo')
            opener = urllib.request.build_opener(type('NoRedirect', (urllib.request.HTTPRedirectHandler,), {'redirect_request': lambda *a: None}))
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                opener.open(req)
            self.assertEqual((ctx.exception.code, ctx.exception.headers['Location']), (301, '/listen?id=p01_demo'))
            self.assertTrue(json.loads(srv.call('/api/v1/health')[2])['generation'])
        finally:
            srv.close()

    def test_reading_offers_edited_automatic_and_earlier_versions(self):
        write = lambda p, d: (p.parent.mkdir(parents=True, exist_ok=True), p.write_text(json.dumps(d), encoding='utf-8'))
        write(self.root / 'updated' / 'p01_demo' / 'summary.local.json', {'title': 'oto'})
        write(self.root / 'p01_demo' / 'summary.json', {'title': 'eski'})
        s = self.settings()
        self.assertEqual(api.reading(s, 'p01_demo')['summary']['title'], 'oto')
        r = api.reading(s, 'p01_demo', 'edited')
        self.assertEqual((r['variant'], r['variants'], r['hasOriginal']), ('edited', ['local', 'edited'], True))
        o = api.reading(s, 'p01_demo', original=True)
        self.assertEqual((o['original'], o['summary']['title'], o['summaryBase']), (True, 'eski', '/output/p01_demo/'))
        with self.assertRaises(ValueError):
            api.reading(s, 'p01_demo', 'nope')

    def upload(self, srv, body, name, query='', **headers):
        req = urllib.request.Request(srv.base + '/api/v1/sources' + query, data=body, method='POST', headers={
            'Content-Type': 'application/pdf', 'X-Strudy': 'upload', 'X-Filename': urllib.parse.quote(name), **headers})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_pdf_upload_writes_into_sources_only_in_local_mode(self):
        sources = self.root / 'src'
        pdf = b'%PDF-1.7\n' + b'x' * 3000
        srv = Server(self.settings(mode='local', sources=sources))
        try:
            self.assertTrue(json.loads(srv.call('/api/v1/health')[2])['upload'])
            status, data = self.upload(srv, pdf, 'C:\\Belgeler\\Yeni: Makale?.pdf')
            self.assertEqual((status, data['name'], data['replaced']), (200, 'Yeni Makale.pdf', False))
            self.assertEqual((sources / data['name']).read_bytes(), pdf)
            self.assertTrue(self.upload(srv, pdf, 'Yeni Makale.pdf')[1]['unchanged'])
            self.assertEqual(self.upload(srv, pdf + b'2', 'Yeni Makale.pdf')[0], 409)
            self.assertTrue(self.upload(srv, pdf + b'2', 'Yeni Makale.pdf', '?replace=1')[1]['replaced'])
            self.assertEqual(self.upload(srv, b'<html>', 'evil.pdf')[0], 422)
            self.assertEqual(self.upload(srv, pdf, '../../x.pdf')[1]['name'], 'x.pdf')
            self.assertEqual(self.upload(srv, pdf, 'a.pdf', **{'X-Strudy': 'studio'})[0], 403)
            self.assertEqual(self.upload(srv, pdf, 'a.pdf', Origin='http://evil.test')[0], 403)
            self.assertEqual(sorted(p.name for p in sources.iterdir()), ['Yeni Makale.pdf', 'x.pdf'])
            # Durum: biri işleniyor, biri üç denemede başarısız; yeniden deneme tarihini yeniler.
            write(self.root / 'updated' / 'local_status.json', {'phase': 'Üretiliyor', 'current': 'x.pdf', 'updated': int(time.time()),
                  'files': {}, 'errors': {'k1': {'name': 'Yeni Makale.pdf', 'attempts': 3, 'detail': 'Ollama kapalı'}}})
            write(self.root / 'updated' / '.queue-progress.json', {'step': 'Seslendirme', 'index': 2, 'total': 11, 'at': 1,
                  'model': 'Kokoro-82M (af_heart)', 'device': 'GPU', 'plan': ['Yerel özet', 'Seslendirme'],
                  'history': [{'step': 'Yerel özet', 'model': 'qwen3:1.7b', 'start': 0, 'end': 1},
                              {'step': 'Seslendirme', 'model': 'Kokoro-82M (af_heart)', 'start': 1, 'end': None}]})
            h = {'X-Strudy': 'upload'}
            listing = json.loads(srv.call('/api/v1/sources', headers=h)[2])
            states = {f['name']: f for f in listing['files']}
            self.assertTrue(listing['watching'])
            self.assertEqual((states['x.pdf']['state'], states['x.pdf']['step'], states['x.pdf']['index']), ('processing', 'Seslendirme', 2))
            self.assertEqual((states['x.pdf']['model'], len(states['x.pdf']['history'])), ('Kokoro-82M (af_heart)', 2))
            self.assertEqual((states['Yeni Makale.pdf']['state'], states['Yeni Makale.pdf']['detail']), ('failed', 'Ollama kapalı'))
            self.assertEqual(srv.call('/api/v1/sources', headers={'Origin': 'http://evil.test'})[0], 403)
            before = (sources / 'Yeni Makale.pdf').stat().st_mtime_ns
            os.utime(sources / 'Yeni Makale.pdf', ns=(before - 10**9, before - 10**9))
            self.assertEqual(srv.call('/api/v1/sources/retry', {'name': 'Yeni Makale.pdf'}, h)[0], 200)
            self.assertGreater((sources / 'Yeni Makale.pdf').stat().st_mtime_ns, before - 10**9)
            self.assertEqual(srv.call('/api/v1/sources/retry', {'name': '../config.py'}, h)[0], 404)
            write(self.root / 'updated' / 'local_status.json', {'phase': 'İzleniyor', 'updated': int(time.time()),
                  'files': {'k2': {'name': 'x.pdf', 'sha256': hashlib.sha256((sources / 'x.pdf').read_bytes()).hexdigest()}}})
            states = {f['name']: f['state'] for f in json.loads(srv.call('/api/v1/sources', headers=h)[2])['files']}
            self.assertEqual(states, {'x.pdf': 'ready', 'Yeni Makale.pdf': 'queued'})
        finally:
            srv.close()
        srv = Server(self.settings(sources=sources))
        try:
            self.assertFalse(json.loads(srv.call('/api/v1/health')[2])['upload'])
            self.assertEqual(self.upload(srv, pdf, 'b.pdf')[0], 403)
        finally:
            srv.close()

    def test_arxiv_download_names_file_and_reports_errors(self):
        import io
        import urllib.error
        atom = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1706.03762v7</id>'
                b'<title>Attention Is All\n  You Need</title><published>2017-06-12T17:57:34Z</published>'
                b'<author><name>Ashish Vaswani</name></author><author><name>Noam Shazeer</name></author>'
                b'<author><name>Niki Parmar</name></author></entry></feed>')
        empty = b'<feed xmlns="http://www.w3.org/2005/Atom"></feed>'
        pdf = b'%PDF-1.5\n' + b'p' * 5000
        calls = []

        class Response(io.BytesIO):
            def __init__(self, body, length=True):
                super().__init__(body)
                self.headers = {'Content-Length': str(len(body))} if length else {}

        def fake(url, timeout=60):
            calls.append(url)
            if 'export.arxiv.org' in url:
                return Response(empty if '9999.99999' in url else atom)
            if url.endswith('/pdf/2101.00001'):
                raise urllib.error.URLError('offline')
            return Response(pdf, length='nolength' not in url)

        original = api._http
        api._http = fake
        sources = self.root / 'src'
        srv = Server(self.settings(mode='local', sources=sources))
        h = {'X-Strudy': 'upload'}
        try:
            status, _, body = srv.call('/api/v1/sources/arxiv', {'id': 'https://arxiv.org/abs/1706.03762v7'}, h)
            data = json.loads(body)
            self.assertEqual((status, data['name'], data['arxiv']), (200, 'Attention Is All You Need (Vaswani et al., 2017).pdf', '1706.03762v7'))
            self.assertEqual((sources / data['name']).read_bytes(), pdf)
            self.assertEqual(calls[-1], 'https://arxiv.org/pdf/1706.03762v7')
            self.assertTrue(json.loads(srv.call('/api/v1/sources/arxiv', {'id': '1706.03762v7'}, h)[2])['unchanged'])
            self.assertEqual(srv.call('/api/v1/sources/arxiv', {'id': '9999.99999'}, h)[0], 404)
            self.assertEqual(srv.call('/api/v1/sources/arxiv', {'id': 'kitap.pdf'}, h)[0], 422)
            self.assertEqual(srv.call('/api/v1/sources/arxiv', {'id': '1706.03762'}, {})[0], 403)
            api._http = lambda url, timeout=60: (_ for _ in ()).throw(urllib.error.URLError('offline'))
            self.assertEqual(srv.call('/api/v1/sources/arxiv', {'id': '2101.00001'}, h)[0], 502)
        finally:
            api._http = original
            srv.close()
        srv = Server(self.settings(sources=sources))
        try:
            self.assertEqual(srv.call('/api/v1/sources/arxiv', {'id': '1706.03762'}, h)[0], 403)
        finally:
            srv.close()

    def test_watcher_liveness_uses_its_process(self):
        s = self.settings(mode='local')
        write(self.root / 'updated' / 'local_status.json', {'phase': 'Üretiliyor', 'updated': 1, 'pid': os.getpid()})
        self.assertTrue(api.watching(s))
        write(self.root / 'updated' / 'local_status.json', {'phase': 'Üretiliyor', 'updated': int(time.time()), 'pid': 2**31 - 2})
        self.assertFalse(api.watching(s))
        write(self.root / 'updated' / 'local_status.json', {'phase': 'Durduruldu', 'pid': os.getpid()})
        self.assertFalse(api.watching(s))

    def test_media_key_opens_only_media_for_another_origin(self):
        token = 'k' * 30
        srv = Server(self.settings(access_token=token))
        try:
            status, headers, body = srv.call('/api/v1/session', {'token': token}, {'Origin': 'http://app.test'})
            key = json.loads(body)['media']
            self.assertEqual(headers.get('Access-Control-Allow-Origin'), 'http://app.test')
            self.assertNotIn(token, key)
            self.assertEqual(srv.call('/output/updated/media.json')[0], 401)
            self.assertEqual(srv.call('/output/updated/media.json?k=' + key)[0], 200)
            self.assertEqual(srv.call('/output/updated/media.json?k=' + 'x' * 40)[0], 401)
            self.assertEqual(srv.call('/api/v1/library?k=' + key)[0], 401)
            self.assertEqual(srv.call('/api/v1/library', headers={'Authorization': 'Bearer ' + token, 'Origin': 'http://app.test'})[0], 200)
        finally:
            srv.close()

    def test_mcp_tools_and_remote_control(self):
        token = 't' * 30
        srv = Server(self.settings(access_token=token))
        auth = {'Authorization': 'Bearer ' + token}
        rpc = lambda method, params=None, i=1, h=auth: srv.call('/mcp', {'jsonrpc': '2.0', 'id': i, 'method': method, 'params': params or {}}, h)
        try:
            self.assertEqual(rpc('tools/list', h={})[0], 401)
            self.assertEqual(rpc('tools/list', h={**auth, 'Origin': 'http://evil.test'})[0], 403)
            status, _, body = rpc('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 't', 'version': '1'}})
            self.assertEqual((status, json.loads(body)['result']['serverInfo']['name']), (200, 'strudy'))
            self.assertEqual(srv.call('/mcp', {'jsonrpc': '2.0', 'method': 'notifications/initialized'}, auth)[0], 202)
            names = {t['name'] for t in json.loads(rpc('tools/list')[2])['result']['tools']}
            self.assertTrue({'library_search', 'app_open', 'app_show', 'app_state', 'add_arxiv'} <= names)
            found = json.loads(rpc('tools/call', {'name': 'library_search', 'arguments': {}})[2])['result']
            self.assertGreaterEqual(found['structuredContent']['total'], 1)
            # Yayın modunda yazan araçlar kapalı.
            self.assertTrue(json.loads(rpc('tools/call', {'name': 'add_arxiv', 'arguments': {'id': '1706.03762'}})[2])['result']['isError'])
            # Uygulamayı yönetme: komut kuyruğa girer, uygulama uzun beklemeyle alır.
            rpc('tools/call', {'name': 'app_open', 'arguments': {'page': 'listen', 'id': 'p01_demo', 't': 12}})
            rpc('tools/call', {'name': 'app_show', 'arguments': {'title': 'Devam?', 'buttons': [{'label': 'Evet', 'event': 'yes'}]}})
            got = json.loads(srv.call('/api/v1/remote?after=0&wait=0', headers=auth)[2])
            self.assertEqual([c['type'] for c in got['commands']], ['navigate', 'surface'])
            self.assertEqual(got['commands'][0]['params'], {'id': 'p01_demo', 't': '12'})
            self.assertEqual(json.loads(srv.call(f"/api/v1/remote?after={got['seq']}&wait=0", headers=auth)[2])['commands'], [])
            self.assertEqual(srv.call('/api/v1/remote?after=0&wait=0')[0], 401)
            # Uygulama durumu ve düğme olayı geri gelir.
            self.assertEqual(srv.call('/api/v1/remote/event', {'name': 'yes'}, auth)[0], 403)
            h = {**auth, 'X-Strudy': 'remote'}
            srv.call('/api/v1/remote/state', {'route': '/listen', 'id': 'p01_demo', 'playing': True}, h)
            srv.call('/api/v1/remote/event', {'name': 'yes', 'surface': 'mcp'}, h)
            state = json.loads(rpc('tools/call', {'name': 'app_state', 'arguments': {}})[2])['result']['structuredContent']
            self.assertEqual((state['app']['route'], [e['name'] for e in state['events']]), ('/listen', ['yes']))
            self.assertEqual(json.loads(rpc('tools/call', {'name': 'app_state', 'arguments': {}})[2])['result']['structuredContent']['events'], [])
            self.assertEqual(json.loads(rpc('nope')[2])['error']['code'], -32601)
        finally:
            srv.close()

    def test_mcp_without_token_is_loopback_only(self):
        srv = Server(self.settings())
        try:
            self.assertEqual(srv.call('/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'})[0], 200)
            self.assertEqual(srv.call('/mcp', method='GET')[0], 405)
        finally:
            srv.close()


if __name__ == '__main__':
    unittest.main()

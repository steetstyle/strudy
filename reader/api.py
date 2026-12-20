"""Strudy HTTP API v1: veri okuma işlevleri.

Sınır şöyle çizilir:
  * Okuma uçları (kütüphane, kayıt, okuma, research) yalnızca output/ altındaki hazır JSON dosyalarını okur.
    Yayın sunucusunda da çalışırlar ve standart kütüphane dışında bağımlılık gerektirmezler.
  * Üretim uçları (stüdyo çizimi, video, ders üretimi) yerel boru hattını (Ollama, modeller, FFmpeg) çağırır.
    Yalnızca STRUDY_MODE=local olan sunucuda açıktır. Yayın sunucusu bunların yerine
    reader/publish.py ile yerelde hazırlanmış anlık görüntüyü (output/updated/published/) sunar.
"""
from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath

from config import Settings

API_VERSION = '1'
EDITIONS = {'listen': 'listening.json', 'topics': 'topics.json', 'deep': 'deep.json'}
STUDIO_ACTIONS = ('catalog', 'inspect', 'draw', 'video', 'lesson', 'produce')
GENERATING = ('draw', 'video', 'produce')
STYLES = ('auto', 'orbit', 'sequence')
DOC = re.compile(r'[a-zA-Z0-9_-]{1,96}')
# Yayınlanan dosya türleri. Kaynak PDF'ler, WAV ara dosyaları, günlükler ve betikler hiçbir zaman sunulmaz.
MEDIA_TYPES = {
    '.json': 'application/json; charset=utf-8', '.m4a': 'audio/mp4', '.mp4': 'video/mp4',
    '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp',
    '.vtt': 'text/vtt; charset=utf-8', '.svg': 'image/svg+xml', '.html': 'text/html; charset=utf-8',
}
HIDDEN_DIRS = {'published'}


class NotFound(LookupError):
    pass


class Forbidden(PermissionError):
    pass


def _read(path: Path):
    try:
        with path.open(encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        raise NotFound(path.name) from None


def _optional(path: Path, fallback=None):
    try:
        return _read(path)
    except (NotFound, json.JSONDecodeError):
        return fallback


def doc_id(value) -> str:
    if not isinstance(value, str) or not DOC.fullmatch(value):
        raise ValueError('id')
    return value


def media_path(s: Settings, relative: str) -> Path | None:
    """/output/<relative> için güvenli dosya yolu; izin verilmeyen her şey için None."""
    parts = [p for p in relative.split('/') if p]
    if not parts or any(p in ('.', '..') or p.startswith('.') or '\\' in p or ':' in p for p in parts):
        return None
    if parts[0] == 'updated' and len(parts) > 1 and parts[1] in HIDDEN_DIRS:
        return None
    if not s.generation and parts[:2] == ['updated', 'illustrated']:
        return None
    path = (s.output / Path(*parts)).resolve()
    if not path.is_relative_to(s.output.resolve()) or path.suffix.lower() not in MEDIA_TYPES or not path.is_file():
        return None
    return path


MAX_UPLOAD = 300 * 2**20
_RESERVED = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


class Conflict(Exception):
    """Aynı adlı farklı bir PDF var."""


def upload_name(raw: str) -> str:
    """Kullanıcının dosya adını sources/ içinde güvenli bir ada çevirir."""
    name = _RESERVED.sub(' ', PurePosixPath(raw.replace('\\', '/')).name).strip(' .')
    stem = re.sub(r'\s+', ' ', name[:-4] if name.lower().endswith('.pdf') else name).strip(' .')[:150]
    if not stem or stem.upper().split('.')[0] in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(10)), *(f'LPT{i}' for i in range(10))}:
        raise ValueError('name')
    return stem + '.pdf'


def store_upload(s: Settings, raw_name: str, stream, size: int, replace: bool = False) -> dict:
    """PDF'i sources/ klasörüne yazar. İzleyici dosyayı bulup işler. Yarım dosya hiçbir zaman .pdf adını almaz."""
    import hashlib
    import os
    import tempfile
    if not 0 < size <= MAX_UPLOAD:
        raise OverflowError()
    name = upload_name(raw_name)
    s.sources.mkdir(parents=True, exist_ok=True)
    target = s.sources / name
    digest = hashlib.sha256()
    fd, tmp = tempfile.mkstemp(prefix='.upload-', suffix='.part', dir=s.sources)
    try:
        with os.fdopen(fd, 'wb') as out:
            left, head = size, b''
            while left:
                chunk = stream.read(min(left, 1 << 20))
                if not chunk:
                    raise ValueError('incomplete')
                if len(head) < 5:
                    head += chunk[:5 - len(head)]
                    if len(head) >= 5 and head != b'%PDF-':
                        raise ValueError('not-pdf')
                digest.update(chunk)
                out.write(chunk)
                left -= len(chunk)
        if head != b'%PDF-':
            raise ValueError('not-pdf')
        existed = target.exists()
        if existed:
            same = hashlib.sha256(target.read_bytes()).hexdigest() == digest.hexdigest()
            if same:
                return {'name': name, 'size': size, 'unchanged': True, 'replaced': False}
            if not replace:
                raise Conflict(name)
        os.replace(tmp, target)
        tmp = None
        return {'name': name, 'size': size, 'unchanged': False, 'replaced': existed}
    finally:
        if tmp:
            Path(tmp).unlink(missing_ok=True)


def _alive(pid) -> bool:
    """Süreç çalışıyor mu. Windows'ta os.kill(pid, 0) süreci sonlandırır, bu yüzden kullanılmaz."""
    import os
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == 'nt':
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        try:
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def watching(s: Settings) -> bool:
    """Yeni PDF izleyicisi çalışıyor mu. Bir PDF işlenirken durum saatlerce yazılmayabilir, o yüzden süreç denetlenir."""
    import time
    q = _optional(s.updated / 'local_status.json', {}) or {}
    if not q.get('phase') or q.get('phase') == 'Durduruldu':
        return False
    if 'pid' in q:
        return _alive(q['pid'])
    return time.time() - (q.get('updated') or 0) < 180


_DIGESTS: dict[tuple[str, int, int], str] = {}


def _digest(path: Path) -> str:
    """local_queue.file_id ile aynı (sha256). Boyut ve tarih değişmedikçe yeniden okunmaz."""
    import hashlib
    st = path.stat()
    key = (str(path), st.st_size, st.st_mtime_ns)
    if key not in _DIGESTS:
        with path.open('rb') as stream:
            _DIGESTS[key] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return _DIGESTS[key]


def sources(s: Settings) -> dict:
    """sources/ klasöründeki her PDF'in üretim durumu (queued, processing, retrying, failed, ready) ve adım geçmişi."""
    import hashlib
    q = _optional(s.updated / 'local_status.json', {}) or {}
    step = _optional(s.updated / '.queue-progress.json', {}) or {}
    rows = {r['id'] for r in (_optional(s.updated / 'media.json', []) or []) if isinstance(r, dict) and 'id' in r}
    entries = lambda field: [(k, v) for k, v in (q.get(field) or {}).items() if isinstance(v, dict)]
    done = {v.get('name'): (k, v.get('sha256')) for k, v in entries('files')}
    failed = {v.get('name'): (k, v) for k, v in entries('errors')}
    live = watching(s)
    items = []
    pdfs = [p for p in s.sources.glob('*.pdf') if p.is_file()] if s.sources.is_dir() else []
    for pdf in sorted(pdfs, key=lambda p: p.stat().st_mtime, reverse=True):
        st = pdf.stat()
        key = (done.get(pdf.name) or failed.get(pdf.name) or (None,))[0] or (
            pdf.stem if pdf.stem in rows else 'paper_' + hashlib.sha256(pdf.name.encode('utf-8')).hexdigest()[:16])
        item = {'name': pdf.name, 'size': st.st_size, 'added': int(st.st_mtime), 'id': key,
                'record': key in rows, 'state': 'queued'}
        if q.get('phase') == 'Üretiliyor' and q.get('current') == pdf.name and live:
            item.update(state='processing', since=q.get('updated'),
                        **{k: step[k] for k in ('step', 'index', 'total', 'at', 'model', 'device', 'plan', 'history') if k in step})
        elif pdf.name in failed:
            error = failed[pdf.name][1]
            attempts = int(error.get('attempts') or 0)
            item.update(state='failed' if attempts >= 3 else 'retrying', attempts=attempts, detail=error.get('detail', ''),
                        **{k: error[k] for k in ('plan', 'history', 'device') if k in error})
        elif pdf.name in done and done[pdf.name][1] == _digest(pdf):
            entry = (q.get('files') or {}).get(done[pdf.name][0]) or {}
            item.update(state='ready', **{k: entry[k] for k in ('plan', 'history', 'device', 'finished') if k in entry})
        items.append(item)
    return {'watching': live, 'phase': q.get('phase'), 'detail': q.get('detail'), 'files': items}


ARXIV_ID = re.compile(r'(\d{4}\.\d{4,5}|[a-z][a-z.-]*(?:\.[A-Z]{2})?/\d{7})(v\d+)?')
ARXIV_AGENT = 'Strudy/2.0 (yerel makale okuyucu)'


class Upstream(Exception):
    """arXiv'e ulaşılamadı veya beklenmeyen yanıt verdi."""


def arxiv_id(text: str) -> str:
    """2401.01234, 2401.01234v2, hep-th/9901001 veya arxiv.org/abs|pdf/... bağlantısı."""
    raw = (text or '').strip()
    raw = re.sub(r'^(?:https?://)?(?:www\.|export\.)?arxiv\.org/(?:abs|pdf|html)/', '', raw, flags=re.I)
    raw = re.sub(r'^arxiv:\s*', '', raw, flags=re.I).removesuffix('.pdf').strip('/ ')
    m = ARXIV_ID.fullmatch(raw)
    if not m:
        raise ValueError('arxiv-id')
    return m[0]


def _http(url: str, timeout: int = 60):
    """Ağ isteği tek yerden yapılır (testlerde değiştirilir). Kişisel bilgi gönderilmez."""
    import urllib.request
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': ARXIV_AGENT}), timeout=timeout)


def arxiv_meta(ident: str) -> dict:
    import urllib.error
    import xml.etree.ElementTree as ET
    from urllib.parse import quote
    ns = {'a': 'http://www.w3.org/2005/Atom'}
    try:
        with _http('https://export.arxiv.org/api/query?id_list=' + quote(ident), 30) as r:
            root = ET.fromstring(r.read(2 * 2**20))
    except (urllib.error.URLError, TimeoutError, ET.ParseError, OSError) as exc:
        raise Upstream('meta') from exc
    entry = root.find('a:entry', ns)
    title = entry.findtext('a:title', '', ns) if entry is not None else ''
    if entry is None or not title.strip() or entry.findtext('a:id', '', ns).endswith('/api/errors'):
        raise NotFound(ident)
    authors = [a.findtext('a:name', '', ns).strip() for a in entry.findall('a:author', ns)]
    year = (entry.findtext('a:published', '', ns) or '')[:4]
    return {'id': ident, 'title': ' '.join(title.split()), 'authors': [a for a in authors if a], 'year': year}


def arxiv_name(meta: dict) -> str:
    """Kütüphanenin başlık biçimi: "Başlık (Soyad et al., Yıl).pdf"."""
    authors = meta['authors']
    who = (authors[0].split()[-1] if authors else 'arXiv') + (' et al.' if len(authors) > 2 else
                                                             f" and {authors[1].split()[-1]}" if len(authors) == 2 else '')
    title = meta['title'][:110].rstrip(' .,:;')
    return f"{title} ({who}, {meta['year'] or meta['id']}).pdf"


def fetch_arxiv(s: Settings, text: str, replace: bool = False) -> dict:
    """arXiv numarasından makaleyi indirip sources/ klasörüne koyar. Makalenin lisansı arXiv sayfasında (abs) yazar."""
    import urllib.error
    ident = arxiv_id(text)
    meta = arxiv_meta(ident)
    try:
        with _http(f'https://arxiv.org/pdf/{ident}', 120) as r:
            size = int(r.headers.get('Content-Length') or 0)
            if size:
                result = store_upload(s, arxiv_name(meta), r, size, replace)
            else:
                import io
                body = r.read(MAX_UPLOAD + 1)
                result = store_upload(s, arxiv_name(meta), io.BytesIO(body), len(body), replace)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise NotFound(ident) from exc
        raise Upstream('pdf') from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise Upstream('pdf') from exc
    return {**result, 'arxiv': ident, 'title': meta['title'], 'authors': meta['authors'][:5], 'year': meta['year'],
            'abs': f'https://arxiv.org/abs/{ident}'}


def retry_source(s: Settings, name: str) -> dict:
    """Başarısız bir PDF'in tarihini yeniler. İzleyici dosyayı yeni bir sürüm sayıp üç denemeye yeniden başlar."""
    import os
    target = s.sources / upload_name(name)
    if target.name != name or not target.is_file():
        raise NotFound(name)
    os.utime(target)
    return {'name': name, 'watching': watching(s)}


def status(s: Settings) -> dict:
    q = _optional(s.updated / 'local_status.json', {}) or {}
    return {'phase': q.get('phase'), 'current': q.get('current'), 'updated': q.get('updated'),
            'errors': len(q.get('errors') or {})}


def local_lessons(s: Settings) -> list:
    """Only explicitly listed, complete local lessons appear in the library."""
    if not s.generation:
        return []
    folder = s.updated / 'illustrated'
    entries = _optional(folder / 'index.json', [])
    if not isinstance(entries, list):
        return []
    return [item for item in entries
            if isinstance(item, dict) and isinstance(item.get('id'), str) and DOC.fullmatch(item['id'])
            and isinstance(item.get('title'), str)
            and media_path(s, f"updated/illustrated/{item['id']}/lesson.json")
            and media_path(s, f"updated/illustrated/{item['id']}/video.mp4")]


def library(s: Settings) -> dict:
    return {
        'rows': _optional(s.updated / 'media.json', []),
        'illustrated': local_lessons(s),
        'topics': _optional(s.updated / 'topics.json', {}),
        'listening': _optional(s.updated / 'listening.json', {}),
        'deep': _optional(s.updated / 'deep.json', {}),
        'whole': _optional(s.updated / 'whole.json'),
        'status': status(s),
    }


def _join(s: Settings, whole: dict) -> dict:
    """Kitap birleştirmesi: bölüm zamanları kitabın tek zaman çizelgesine taşınır."""
    groups, contexts, links, end = [], {}, [], 0.0
    for chapter in whole['chapters']:
        p = _read(s.updated / doc_id(chapter['id']) / 'topics.json')
        if (not p.get('groups') or p['id'] != chapter['id'] or p['fingerprint'] != chapter['fingerprint']
                or p['audio'] != chapter['audio'] or chapter['start'] < end or chapter['content'] <= chapter['start']
                or abs(chapter['content'] + p['duration'] - chapter['end']) > .005):
            raise ValueError('Kitap bölümü değişti')
        end = chapter['end']
        for src, ctx in p['contexts'].items():
            contexts[chapter['id'] + ':' + src] = ctx
        at = lambda t, c=chapter['content']: None if t is None else t + c
        links.append({'chapter': chapter, 'audit': p.get('audit')})
        for index, g in enumerate(p['groups']):
            items = [{**x, 'original': x['src'], 'src': chapter['id'] + ':' + str(x['src']),
                      's': at(x['s']), 'e': at(x['e']), 'times': [at(t) for t in x['times']]} for x in g['items']]
            if not items:
                raise ValueError('Boş pasaj')
            groups.append({**g, 'items': items, 's': at(g['s']), 'e': at(g['e']), 'chapter': chapter, 'index': index,
                           'reading': [n for n in (p.get('reading') or []) if n.get('group') == index]})
    if not groups or abs(groups[-1]['e'] - whole['duration']) > .005:
        raise ValueError('Kapanış eksik')
    return {**whole, 'contexts': contexts, 'groups': groups, 'links': links}


def record(s: Settings, doc: str, edition: str = 'listen') -> dict:
    if edition not in EDITIONS:
        raise ValueError('edition')
    if doc == 'whole':
        whole = _read(s.updated / 'whole.json')
        return {**_join(s, whole), 'base': '/output/updated/'}
    doc = doc_id(doc)
    index = _optional(s.updated / EDITIONS[edition], {}) or {}
    if doc not in index:
        raise NotFound(doc)
    data = _read(s.updated / doc / (edition + '.json'))
    if data.get('id') != doc:
        raise ValueError('stale')
    return {**data, 'base': f'/output/updated/{doc}/'}


def _folders(s: Settings, doc: str, original: bool = False):
    revised = (s.updated / doc, f'/output/updated/{doc}/')
    first = (s.output / doc, f'/output/{doc}/')
    return (first,) if original else (revised, first)


def _first(s: Settings, doc: str, *names: str, original: bool = False) -> tuple[dict | None, str | None]:
    for folder, prefix in _folders(s, doc, original):
        for name in names:
            data = _optional(folder / name)
            if data is not None:
                return data, prefix
    return None, None


SUMMARIES = {'local': 'summary.local.json', 'edited': 'summary.json'}


def reading(s: Settings, doc: str, summary: str = 'auto', original: bool = False) -> dict:
    """Okuma ekranı: sayfa görüntüleri ve kelime kutuları (book), özet (summary) ve kapsamlı özet metni.

    summary: auto (önce otomatik), local (otomatik) veya edited (düzenlenmiş). original: güncellemeden önceki
    kayıtlar (yalnızca output/<kayıt>/, eski oynatıcıdaki ?original=1)."""
    doc = doc_id(doc)
    if summary not in ('auto', *SUMMARIES):
        raise ValueError('summary')
    book, book_base = _first(s, doc, 'book.json', original=original)
    extract, _ = _first(s, doc, 'extract.json', original=original)
    variants = [k for k, name in SUMMARIES.items() if _first(s, doc, name, original=original)[0] is not None]
    chosen = summary if summary in variants else (variants[0] if variants else None)
    text, summary_base = _first(s, doc, SUMMARIES[chosen], original=original) if chosen else (None, None)
    topic_text = None if original else _optional(s.updated / doc / 'topic-text.json')
    if book is None and extract is None and text is None:
        raise NotFound(doc)
    previous = not original and (s.output / doc).is_dir() and (s.updated / doc).is_dir() and any(
        (s.output / doc / n).is_file() for n in ('book.json', *SUMMARIES.values()))
    return {'id': doc, 'book': book, 'bookBase': book_base, 'extract': extract,
            'summary': text, 'summaryBase': summary_base, 'topicText': topic_text,
            'variant': chosen, 'variants': variants, 'original': original, 'hasOriginal': previous}


def review(s: Settings) -> dict:
    return _read(s.updated / 'lessons' / 'all-scenes.json')


def snapshot_path(s: Settings, doc: str, edition: str) -> Path:
    return s.updated / 'published' / 'studio' / f'{doc_id(doc)}.{edition}.json'


def studio(s: Settings, action: str, req: dict) -> dict:
    if action not in STUDIO_ACTIONS:
        raise NotFound(action)
    if s.generation:
        if action == 'lesson' and req.get('edition') == 'topics':
            key = doc_id(req.get('id'))
            if any(item['id'] == key for item in local_lessons(s)):
                return {'lesson': _read(s.updated / 'illustrated' / key / 'lesson.json')}
        from studio import studio as run  # Yerel boru hattı: yalnızca yerel modda içe aktarılır.
        return run(action, req)
    if action in GENERATING:
        raise Forbidden('Bu sunucu yayın modunda. Görsel ve video üretimi yerel bilgisayarda yapılır.')
    edition = req.get('edition')
    if edition not in EDITIONS:
        raise ValueError('edition')
    snap = _read(snapshot_path(s, req.get('id'), edition))
    if action == 'catalog':
        if not snap.get('catalog'):
            raise NotFound('catalog')
        return snap['catalog']
    if action == 'lesson':
        return snap.get('lesson') or {}
    part, style = req.get('part'), req.get('style')
    catalog = snap.get('catalog') or {}
    if type(part) is not int or style not in STYLES or req.get('fingerprint') != catalog.get('fingerprint'):
        raise ValueError('options')
    return (snap.get('inspect') or {}).get(f'{part}|{style}', {})

"""Strudy HTTP API v1: veri okuma işlevleri.

Sınır şöyle çizilir:
  * Okuma uçları (kütüphane, kayıt, okuma, inceleme) yalnızca output/ altındaki hazır JSON dosyalarını okur.
    Yayın sunucusunda da çalışırlar ve standart kütüphane dışında bağımlılık gerektirmezler.
  * Üretim uçları (stüdyo çizimi, video, ders üretimi) yerel boru hattını (Ollama, modeller, FFmpeg) çağırır.
    Yalnızca STRUDY_MODE=local olan sunucuda açıktır. Yayın sunucusu bunların yerine
    reader/publish.py ile yerelde hazırlanmış anlık görüntüyü (output/updated/published/) sunar.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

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
    path = (s.output / Path(*parts)).resolve()
    if not path.is_relative_to(s.output) or path.suffix.lower() not in MEDIA_TYPES or not path.is_file():
        return None
    return path


def status(s: Settings) -> dict:
    q = _optional(s.updated / 'local_status.json', {}) or {}
    return {'phase': q.get('phase'), 'current': q.get('current'), 'updated': q.get('updated'),
            'errors': len(q.get('errors') or {})}


def library(s: Settings) -> dict:
    return {
        'rows': _read(s.updated / 'media.json'),
        'topics': _optional(s.updated / 'topics.json', {}),
        'listening': _optional(s.updated / 'listening.json', {}),
        'deep': _optional(s.updated / 'deep.json', {}),
        'whole': _optional(s.updated / 'whole.json'),
        'status': status(s),
    }


def _join(s: Settings, whole: dict) -> dict:
    """reader/player/collection.js ile aynı birleştirme: bölüm zamanları kitap zaman çizelgesine taşınır."""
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


def _first(s: Settings, doc: str, *names: str) -> tuple[dict | None, str | None]:
    for folder, prefix in ((s.updated / doc, f'/output/updated/{doc}/'), (s.output / doc, f'/output/{doc}/')):
        for name in names:
            data = _optional(folder / name)
            if data is not None:
                return data, prefix
    return None, None


def reading(s: Settings, doc: str) -> dict:
    """Okuma ekranı: sayfa görüntüleri ve kelime kutuları (book), özet (summary) ve kapsamlı özet metni."""
    doc = doc_id(doc)
    book, book_base = _first(s, doc, 'book.json')
    extract, _ = _first(s, doc, 'extract.json')
    summary, summary_base = _first(s, doc, 'summary.local.json', 'summary.json')
    topic_text = _optional(s.updated / doc / 'topic-text.json')
    if book is None and extract is None and summary is None:
        raise NotFound(doc)
    return {'id': doc, 'book': book, 'bookBase': book_base, 'extract': extract,
            'summary': summary, 'summaryBase': summary_base, 'topicText': topic_text}


def review(s: Settings) -> dict:
    return _read(s.updated / 'lessons' / 'all-scenes.json')


def snapshot_path(s: Settings, doc: str, edition: str) -> Path:
    return s.updated / 'published' / 'studio' / f'{doc_id(doc)}.{edition}.json'


def studio(s: Settings, action: str, req: dict) -> dict:
    if action not in STUDIO_ACTIONS:
        raise NotFound(action)
    if s.generation:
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

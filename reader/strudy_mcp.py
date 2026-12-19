"""Strudy MCP sunucusu: dış uygulamalar (Claude, başka MCP istemcileri) kütüphaneyi okur, kaynak ekler ve
açık uygulamayı yönetir. Taşıma: MCP Streamable HTTP, yalnızca JSON yanıt (POST /mcp). Yalnızca standart kitaplık.

Uygulamayı yönetmek için sunucu bir komut kuyruğu tutar. Açık uygulamalar /api/v1/remote adresini dinler,
komutları uygular (sayfa açma, oynatma, A2UI yüzeyi gösterme) ve durumlarını /api/v1/remote/state ile bildirir.
Yüzeydeki düğmelere basıldığında olay /api/v1/remote/event ile gelir ve app_state aracıyla okunur.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any

import api
from config import Settings

PROTOCOL = '2025-06-18'
SUPPORTED = ('2025-06-18', '2025-03-26', '2024-11-05')
EDITIONS = ('listen', 'topics', 'deep', 'read', 'lesson', 'studio')
CATALOG = 'urn:kit:a2ui:catalog:v1'


class Remote:
    """Bellekte komut kuyruğu, uygulama durumu ve yüzey olayları (sunucu süreci boyunca)."""

    def __init__(self, keep: int = 50):
        self.cond = threading.Condition()
        self.seq = 0
        self.commands: list[dict] = []
        self.state: dict = {}
        self.events: list[dict] = []
        self.keep = keep

    def push(self, command: dict) -> dict:
        with self.cond:
            self.seq += 1
            item = {**command, 'seq': self.seq, 'at': int(time.time())}
            self.commands = (self.commands + [item])[-self.keep:]
            self.cond.notify_all()
            return item

    def wait(self, after: int, timeout: float = 25.0) -> dict:
        """Uzun bekleme: after'dan yeni komut gelene kadar en çok timeout saniye bekler."""
        deadline = time.monotonic() + timeout
        with self.cond:
            if after > self.seq:  # Sunucu yeniden başladıysa uygulama sıfırdan başlar.
                after = 0
            while self.seq <= after:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                self.cond.wait(left)
            return {'seq': self.seq, 'commands': [c for c in self.commands if c['seq'] > after]}

    def report(self, state: dict):
        with self.cond:
            self.state = {**{k: state[k] for k in list(state)[:20]}, 'at': int(time.time())}

    def event(self, event: dict):
        with self.cond:
            self.events = (self.events + [{**event, 'at': int(time.time())}])[-self.keep:]

    def drain(self) -> list[dict]:
        with self.cond:
            events, self.events = self.events, []
            return events


def _text(data: Any) -> dict:
    return {'content': [{'type': 'text', 'text': json.dumps(data, ensure_ascii=False, indent=1)}],
            'structuredContent': data if isinstance(data, dict) else {'result': data}}


def _fail(message: str) -> dict:
    return {'content': [{'type': 'text', 'text': message}], 'isError': True}


def card(title: str, text: str = '', buttons: list | None = None, surface: str = 'mcp') -> dict:
    """Başlık, metin ve düğmelerden basit bir A2UI v1.0 yüzeyi. Düğme olayları app_state ile okunur."""
    components: list[dict] = [{'id': 'title', 'component': 'Text', 'variant': 'h3', 'text': title}]
    children = ['title']
    if text:
        components.append({'id': 'body', 'component': 'Text', 'text': text})
        children.append('body')
    for i, b in enumerate((buttons or [])[:6]):
        label = str(b.get('label', '')).strip()[:60] if isinstance(b, dict) else str(b)[:60]
        name = str(b.get('event', label) if isinstance(b, dict) else label)[:60]
        components += [{'id': f'b{i}', 'component': 'Button', 'variant': 'primary' if i == 0 else 'secondary',
                        'child': f'b{i}l', 'action': {'event': {'name': name, 'context': {'label': label}}}},
                       {'id': f'b{i}l', 'component': 'Text', 'text': label}]
        children.append(f'b{i}')
    components.insert(0, {'id': 'root', 'component': 'Column', 'gap': 'sm', 'children': children})
    return {'version': '1.0', 'createSurface': {'surfaceId': surface, 'catalogId': CATALOG, 'components': components, 'dataModel': {}}}


TOOLS = [
    {'name': 'library_search', 'title': 'Kütüphanede ara',
     'description': 'Strudy kütüphanesindeki makale ve kitap bölümlerini listeler. query başlıkta arar, kind paper veya book süzer.',
     'inputSchema': {'type': 'object', 'properties': {'query': {'type': 'string'}, 'kind': {'type': 'string', 'enum': ['paper', 'book']},
                                                     'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100}}},
     'annotations': {'readOnlyHint': True}},
    {'name': 'record_details', 'title': 'Kayıt ayrıntısı',
     'description': 'Bir kaydın sürelerini, sesini, videosunu ve dinleme bölümlerinin başlıklarını verir.',
     'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}}, 'required': ['id']},
     'annotations': {'readOnlyHint': True}},
    {'name': 'sources_status', 'title': 'Kaynaklarım durumu',
     'description': 'Eklenen PDF’lerin üretim durumu: sırada, işleniyor (adım, model, süre), başarısız veya hazır. Yalnızca yerel mod.',
     'inputSchema': {'type': 'object', 'properties': {}}, 'annotations': {'readOnlyHint': True}},
    {'name': 'add_arxiv', 'title': 'arXiv makalesi ekle',
     'description': 'arXiv numarası veya bağlantısıyla makaleyi indirir ve üretim sırasına ekler. Yalnızca yerel mod. '
                    'Makalenin lisansını paylaşmadan önce kontrol et.',
     'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string', 'description': 'ör. 1706.03762'},
                                                     'replace': {'type': 'boolean'}}, 'required': ['id']}},
    {'name': 'retry_source', 'title': 'Kaynağı yeniden dene',
     'description': 'Başarısız olan PDF’i yeniden üretim sırasına alır. Yalnızca yerel mod.',
     'inputSchema': {'type': 'object', 'properties': {'name': {'type': 'string'}}, 'required': ['name']}},
    {'name': 'app_open', 'title': 'Uygulamada aç',
     'description': 'Açık Strudy uygulamalarında bir sayfa açar. page: library, recent, saved, sources veya bir kayıt için '
                    'listen/read/lesson/studio (id gerekir). t saniye cinsinden başlangıç.',
     'inputSchema': {'type': 'object', 'properties': {
         'page': {'type': 'string', 'enum': ['library', 'recent', 'saved', 'sources', 'listen', 'read', 'lesson', 'studio']},
         'id': {'type': 'string'}, 'edition': {'type': 'string', 'enum': ['listen', 'topics', 'deep']},
         't': {'type': 'number', 'minimum': 0}}, 'required': ['page']}},
    {'name': 'app_playback', 'title': 'Oynatmayı yönet',
     'description': 'Açık dinleme sayfasında oynat, duraklat, belirli saniyeye git veya hızı değiştir.',
     'inputSchema': {'type': 'object', 'properties': {'action': {'type': 'string', 'enum': ['play', 'pause', 'toggle', 'seek', 'rate']},
                                                     't': {'type': 'number', 'minimum': 0}, 'rate': {'type': 'number', 'minimum': 0.5, 'maximum': 3}},
                     'required': ['action']}},
    {'name': 'app_show', 'title': 'Uygulamada kart göster',
     'description': 'Açık uygulamada bir A2UI yüzeyi gösterir. Ya title/text/buttons ver (basit kart), ya da surface ile tam bir '
                    'A2UI v1.0 mesajı ({"version":"1.0","createSurface":{...}}). Düğmeye basılınca olay app_state içinde gelir. '
                    'close=true açık kartı kapatır.',
     'inputSchema': {'type': 'object', 'properties': {
         'title': {'type': 'string'}, 'text': {'type': 'string'},
         'buttons': {'type': 'array', 'maxItems': 6, 'items': {'type': 'object', 'properties': {'label': {'type': 'string'}, 'event': {'type': 'string'}}, 'required': ['label']}},
         'surface': {'type': 'object'}, 'close': {'type': 'boolean'}}}},
    {'name': 'app_state', 'title': 'Uygulama durumu',
     'description': 'Açık uygulamanın son bildirdiği sayfa, kayıt, oynatma durumu ve okunmamış kart olayları (okununca silinir).',
     'inputSchema': {'type': 'object', 'properties': {}}, 'annotations': {'readOnlyHint': True}},
]


def _library(s: Settings, args: dict) -> dict:
    rows = api.library(s)['rows']
    q = str(args.get('query') or '').casefold()
    kind = args.get('kind')
    out = []
    for r in rows:
        if not isinstance(r, dict) or (kind and r.get('kind') != kind) or (q and q not in str(r.get('title', '')).casefold()):
            continue
        out.append({'id': r.get('id'), 'title': r.get('title'), 'kind': r.get('kind'),
                    'minutes': round((r.get('seconds') or 0) / 60, 1), 'summaryMinutes': round((r.get('summarySeconds') or 0) / 60, 1),
                    'video': bool(r.get('video')), 'voice': r.get('voice')})
    limit = int(args.get('limit') or 30)
    return {'total': len(out), 'records': out[:limit]}


def _details(s: Settings, args: dict) -> dict:
    ident = str(args.get('id') or '')
    row = next((r for r in api.library(s)['rows'] if isinstance(r, dict) and r.get('id') == ident), None)
    if not row:
        raise api.NotFound(ident)
    data = {k: row.get(k) for k in ('id', 'title', 'kind', 'writer', 'engine', 'voice', 'seconds', 'summarySeconds', 'videoSeconds', 'questions')}
    try:
        listen = api.record(s, ident, 'listen')
        data['sections'] = [{'title': g.get('title'), 'start': g.get('s')} for g in listen.get('groups', [])[:60] if isinstance(g, dict)]
    except (api.NotFound, ValueError, KeyError, OSError):
        data['sections'] = []
    return data


def call(s: Settings, remote: Remote, name: str, args: dict, local: bool) -> dict:
    """Araç çağrısı. local: yerel mod ve bu bilgisayardan gelen istek (yazan araçlar için)."""
    try:
        if name == 'library_search':
            return _text(_library(s, args))
        if name == 'record_details':
            return _text(_details(s, args))
        if name in ('sources_status', 'add_arxiv', 'retry_source') and not local:
            return _fail('Bu araç yalnızca Strudy yerel modda çalışırken ve bu bilgisayardan kullanılabilir.')
        if name == 'sources_status':
            return _text(api.sources(s))
        if name == 'add_arxiv':
            result = api.fetch_arxiv(s, str(args.get('id', '')), bool(args.get('replace')))
            remote.push({'type': 'refresh'})
            return _text(result)
        if name == 'retry_source':
            return _text(api.retry_source(s, str(args.get('name', ''))))
        if name == 'app_open':
            page = args.get('page')
            if page in ('listen', 'read', 'lesson', 'studio') and not args.get('id'):
                return _fail('Bu sayfa için id gerekir. Kayıt numarasını library_search ile bul.')
            params = {k: str(args[k]) for k in ('id', 'edition', 't') if args.get(k) not in (None, '')}
            path = {'library': '/', 'recent': '/', 'saved': '/', 'sources': '/sources'}.get(page, '/' + str(page))
            if page in ('recent', 'saved'):
                params['tab'] = page
            item = remote.push({'type': 'navigate', 'path': path, 'params': params})
            return _text({'sent': item, 'listening': bool(remote.state)})
        if name == 'app_playback':
            action = args.get('action')
            if action not in ('play', 'pause', 'toggle', 'seek', 'rate'):
                return _fail('action: play, pause, toggle, seek veya rate.')
            item = remote.push({'type': 'playback', 'action': action, **{k: float(args[k]) for k in ('t', 'rate') if args.get(k) is not None}})
            return _text({'sent': item})
        if name == 'app_show':
            if args.get('close'):
                return _text({'sent': remote.push({'type': 'surface', 'close': True})})
            message = args.get('surface')
            if message is not None:
                if not isinstance(message, dict) or message.get('version') not in ('1.0', '0.9', '0.9.1') or len(json.dumps(message)) > 64_000:
                    return _fail('surface bir A2UI v1.0 mesajı olmalı (en çok 64 KB).')
            else:
                if not str(args.get('title') or '').strip():
                    return _fail('title veya surface gerekir.')
                message = card(str(args['title'])[:120], str(args.get('text') or '')[:2000], args.get('buttons'))
            return _text({'sent': remote.push({'type': 'surface', 'message': message})})
        if name == 'app_state':
            return _text({'app': remote.state or None, 'events': remote.drain()})
        return _fail('Bilinmeyen araç: ' + str(name))
    except api.NotFound:
        return _fail('Kayıt bulunamadı.')
    except api.Conflict:
        return _fail('Aynı adla farklı bir PDF var. Değiştirmek için replace=true ver.')
    except api.Upstream:
        return _fail("arXiv'e ulaşılamadı.")
    except (ValueError, TypeError, OverflowError) as exc:
        return _fail('Geçersiz istek: ' + str(exc)[:200])


def handle(s: Settings, remote: Remote, message: Any, local: bool) -> dict | None:
    """Tek JSON-RPC mesajı. Bildirimlere (id yok) yanıt dönmez."""
    if not isinstance(message, dict) or message.get('jsonrpc') != '2.0' or not isinstance(message.get('method'), str):
        return {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32600, 'message': 'Invalid Request'}}
    ident, method, params = message.get('id'), message['method'], message.get('params') or {}
    if 'id' not in message:
        return None
    if method == 'initialize':
        asked = params.get('protocolVersion')
        result = {'protocolVersion': asked if asked in SUPPORTED else PROTOCOL,
                  'capabilities': {'tools': {'listChanged': False}},
                  'serverInfo': {'name': 'strudy', 'title': 'Strudy', 'version': str(api.API_VERSION)},
                  'instructions': 'Strudy makale ve kitap özetlerini sesli dinleten bir uygulama. library_search ile kaydı bul, '
                                  'app_open ile açık uygulamada aç, app_playback ile oynat, app_show ile kart göster, '
                                  'app_state ile kullanıcının düğme seçimini oku. add_arxiv ile makale ekle, sources_status ile '
                                  'üretim adımını ve modelini izle.'}
    elif method == 'ping':
        result = {}
    elif method == 'tools/list':
        result = {'tools': TOOLS}
    elif method == 'tools/call':
        if not isinstance(params.get('name'), str) or not isinstance(params.get('arguments', {}), dict):
            return {'jsonrpc': '2.0', 'id': ident, 'error': {'code': -32602, 'message': 'Invalid params'}}
        result = call(s, remote, params['name'], params.get('arguments') or {}, local)
    elif method in ('resources/list', 'prompts/list'):
        result = {method.split('/')[0]: []}
    else:
        return {'jsonrpc': '2.0', 'id': ident, 'error': {'code': -32601, 'message': 'Method not found'}}
    return {'jsonrpc': '2.0', 'id': ident, 'result': result}

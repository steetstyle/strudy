"""API v1 ve yayın yapılandırması. Geçici bir output/ klasörüyle gerçek HTTP sunucusu üzerinden sınanır."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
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
            self.assertFalse(s.legacy_player)
            self.assertFalse(s.generation)

    def test_local_defaults_stay_on_loopback(self):
        s = config.load({}, Path('missing.env'))
        self.assertEqual((s.mode, s.host, s.generation, s.legacy_player), ('local', '127.0.0.1', True, True))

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
        base = dict(mode='published', host='127.0.0.1', port=0, output=self.root, legacy_player=False,
                    allowed_origins=('http://app.test',))
        return config.Settings(**{**base, **kw})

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
            self.assertEqual(srv.call('/reader/player/library.html')[0], 404)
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

    def test_local_mode_keeps_the_legacy_player(self):
        srv = Server(self.settings(mode='local', legacy_player=True))
        try:
            self.assertEqual(srv.call('/reader/player/library.html')[0], 200)
            self.assertTrue(json.loads(srv.call('/api/v1/health')[2])['generation'])
        finally:
            srv.close()


if __name__ == '__main__':
    unittest.main()

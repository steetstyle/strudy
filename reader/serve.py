"""Local static server with HTTP Range support (browsers need it to seek in audio/video).

    python reader/serve.py            # http://localhost:8765/reader/player/
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import webbrowser
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class RangeHandler(SimpleHTTPRequestHandler):
    def do_POST(self):
        # No CORS. Only the local UI may submit bounded catalogue selections.
        port = self.server.server_port
        host = self.headers.get('Host')
        if (host not in {f'127.0.0.1:{port}', f'localhost:{port}'}
                or self.headers.get('Origin') != f'http://{host}'
                or self.headers.get('X-Strudy') != 'studio'
                or self.headers.get_content_type() != 'application/json'):
            return self.send_error(403)
        route = re.fullmatch(r'/api/studio/(catalog|inspect|draw|video|lesson|produce)', self.path)
        if not route:
            return self.send_error(404)
        status = 200
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 2048:
                return self.send_error(413)
            request = json.loads(self.rfile.read(size))
            if not isinstance(request, dict):
                raise ValueError()
            from studio import studio
            data = studio(route[1], request)
        except BlockingIOError:
            status, data = 409, {'error':'Another render is running. Please try again shortly.'}
        except (KeyError, ValueError, TypeError, FileNotFoundError):
            status, data = 422, {'error':'The recording or model output could not be read. Refresh and retry.'}
        except Exception as exc:
            print('Studio:', type(exc).__name__, file=sys.stderr, flush=True)
            status, data = 503, {'error':'Generation failed. Check Ollama, the local models and FFmpeg.'}
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('X-Strudy-Review','all-scenes-v1')
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_head(self):
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        if not rng or os.path.isdir(path) or not os.path.exists(path):
            return super().send_head()
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())
        size = os.path.getsize(path)
        if not m:
            self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
            return None
        a, b = m.groups()
        if a == "":
            start, end = max(0, size - int(b)), size - 1
        else:
            start, end = int(a), min(int(b) if b else size - 1, size - 1)
        if start > end or start >= size:
            self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return None
        f = open(path, "rb")
        f.seek(start)
        self.send_response(HTTPStatus.PARTIAL_CONTENT)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        self._remaining = end - start + 1
        return f

    def end_headers(self):
        if not hasattr(self, "_remaining"):
            self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def copyfile(self, source, outputfile):
        remaining = getattr(self, "_remaining", None)
        if remaining is None:
            return super().copyfile(source, outputfile)
        try:
            while remaining > 0:
                buf = source.read(min(256 * 1024, remaining))
                if not buf:
                    break
                outputfile.write(buf)
                remaining -= len(buf)
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass

    def log_message(self, fmt, *args):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="open the player in the default browser")
    a = ap.parse_args()
    handler = partial(RangeHandler, directory=str(ROOT))
    handler.extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".m4a": "audio/mp4", ".mp4": "video/mp4"}
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), handler)
    url = f"http://localhost:{a.port}/reader/player/"
    print(f"Oynatıcı: {url}  (durdurmak için Ctrl+C)", flush=True)
    if a.open:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()

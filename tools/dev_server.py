"""Bezel's playtest server: serves the web build over HTTPS on the LAN, and lets the in-game map
editor save maps straight into the project (data/maps), so a map placed in the browser is the
same file Claude edits and the generators read.

  python3 -I tools/dev_server.py <cert.pem> <key.pem> [--port 8443]

  GET  /maps/            -> ["route2", ...]
  GET  /maps/<name>.json -> the map (header X-Mtime: seconds since the epoch, for hot reload)
  HEAD /maps/<name>.json -> just X-Mtime
  PUT  /maps/<name>.json -> write it (must be a JSON object; name: letters, digits, - and _)
  POST /lb/run, GET /lb/board, GET /lb/ghost -> the leaderboard API (server/leaderboard/board.py,
                            boards in build/lb-data), a dev fallback for the hosted one
  anything else          -> build/web
"""
import argparse
import functools
import http.server
import json
import os
import re
import ssl
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "build" / "web"
MAPS = ROOT / "data" / "maps"
NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
sys.path.insert(0, str(ROOT / "server" / "leaderboard"))
import board as lb  # noqa: E402
BOARDS = lb.Board(ROOT / "build" / "lb-data")


class Handler(http.server.SimpleHTTPRequestHandler):
    # The leaderboard (same endpoints as the hosted API, under /lb).
    def _lb(self, method):
        path, _, query = self.path.partition("?")
        if not path.startswith("/lb/"):
            return False
        raw = b""
        if method == "POST":
            n = int(self.headers.get("Content-Length", "0") or 0)
            if n > lb.MAX_BODY:
                self._send(413, b'{"ok": false, "error": "too big"}')
                return True
            raw = self.rfile.read(n)
        status, out = BOARDS.handle(method, path[3:], query, raw, self.client_address[0])
        self._send(status, json.dumps(out).encode(), lb.cors_headers(self.headers.get("Origin")))
        return True

    def do_POST(self):
        if not self._lb("POST"):
            self._send(404, b"{}")

    def do_OPTIONS(self):
        self.send_response(204)
        for k, v in lb.cors_headers(self.headers.get("Origin")).items():
            self.send_header(k, v)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _map_path(self):
        if not self.path.startswith("/maps/"):
            return None
        name = self.path[len("/maps/"):].split("?")[0]
        if name == "":
            return ""
        if not name.endswith(".json") or not NAME.match(name[:-5]):
            return False
        return MAPS / name

    def _send(self, code, body=b"", headers=None):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    # Precompressed: a build file with a .gz beside it (tools/web_export.py writes them for the
    # engine, its JS and the pack) goes out gzipped when the browser takes gzip (2026-11-20:
    # the 39.5 MB engine is 10 MB gzipped).
    def _gz(self):
        path = self.translate_path(self.path.split("?", 1)[0])
        if "gzip" not in self.headers.get("Accept-Encoding", "") or not os.path.isfile(path + ".gz"):
            return False
        ctype = "application/wasm" if path.endswith(".wasm") else self.guess_type(path)
        data = open(path + ".gz", "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(data)
        return True

    def do_GET(self):
        if self._lb("GET"):
            return
        p = self._map_path()
        if p is None:
            if self._gz():
                return
            return super().do_GET()
        if p == "":
            names = sorted(f.stem for f in MAPS.glob("*.json") if not f.name.endswith(".autosave.json"))
            return self._send(200, json.dumps(names).encode())
        if p is False or not p.exists():
            return self._send(404, b"{}")
        return self._send(200, p.read_bytes(), {"X-Mtime": str(int(p.stat().st_mtime))})

    def do_HEAD(self):
        p = self._map_path()
        if p is None:
            if self._gz():
                return
            return super().do_HEAD()
        if not p or not p.exists():
            return self._send(404)
        return self._send(200, b"", {"X-Mtime": str(int(p.stat().st_mtime))})

    def do_PUT(self):
        p = self._map_path()
        if not p:
            return self._send(400, b'{"error": "bad map name"}')
        n = int(self.headers.get("Content-Length", "0"))
        if n <= 0 or n > 8_000_000:
            return self._send(400, b'{"error": "bad length"}')
        raw = self.rfile.read(n)
        try:
            data = json.loads(raw)
            assert isinstance(data, dict)
        except Exception:
            return self._send(400, b'{"error": "not a JSON object"}')
        MAPS.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(raw)
        os.replace(tmp, p)
        return self._send(200, json.dumps({"ok": True, "mtime": int(p.stat().st_mtime)}).encode())

    def log_message(self, fmt, *args):
        if self.command == "PUT":
            super().log_message(fmt, *args)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cert")
    ap.add_argument("key")
    ap.add_argument("--port", type=int, default=8443)
    a = ap.parse_args()
    h = functools.partial(Handler, directory=str(WEB))
    s = http.server.ThreadingHTTPServer(("0.0.0.0", a.port), h)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(a.cert, a.key)
    s.socket = ctx.wrap_socket(s.socket, server_side=True)
    print(f"serving {WEB} and {MAPS} on https://0.0.0.0:{a.port}")
    s.serve_forever()


if __name__ == "__main__":
    main()

"""The leaderboard API on its own, standard library only (board.py over a folder):

  python3 -I server/leaderboard/serve.py [--port 8787] [--data lb-data]
"""
import argparse
import http.server
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import board  # noqa: E402


def make_handler(b):
    class H(http.server.BaseHTTPRequestHandler):
        def _reply(self, status, out):
            data = json.dumps(out).encode()
            self.send_response(status)
            for k, v in board.cors_headers(self.headers.get("Origin")).items():
                self.send_header(k, v)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _go(self, method):
            path, _, query = self.path.partition("?")
            path = path[3:] if path.startswith("/lb") else path
            raw = b""
            if method == "POST":
                n = int(self.headers.get("Content-Length", "0") or 0)
                if n > board.MAX_BODY:
                    return self._reply(413, {"ok": False, "error": "too big"})
                raw = self.rfile.read(n)
            self._reply(*b.handle(method, path or "/", query, raw, self.client_address[0]))

        def do_GET(self):
            self._go("GET")

        def do_POST(self):
            self._go("POST")

        def do_OPTIONS(self):
            self.send_response(204)
            for k, v in board.cors_headers(self.headers.get("Origin")).items():
                self.send_header(k, v)
            self.send_header("Content-Length", "0")
            self.end_headers()

    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--data", default="lb-data")
    a = ap.parse_args()
    s = http.server.ThreadingHTTPServer(("0.0.0.0", a.port), make_handler(board.Board(a.data)))
    print(f"bezel leaderboard on http://0.0.0.0:{a.port} (data in {a.data})")
    s.serve_forever()


if __name__ == "__main__":
    main()

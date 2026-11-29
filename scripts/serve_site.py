"""Serve jnu-trees/site on the tailnet with UTF-8 types and no caching.
Usage: python3 serve_site.py [HOST=127.0.0.1] [PORT=8765]   (pass your Tailscale IP as HOST to share on a tailnet)
"""
import sys, os, functools
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

SITE = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "site")
HOST = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8765


class H(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8",
                      ".csv": "text/csv; charset=utf-8", ".md": "text/markdown; charset=utf-8",
                      ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Pragma", "no-cache")
        super().end_headers()

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    os.chdir(SITE)
    ThreadingHTTPServer((HOST, PORT), functools.partial(H, directory=SITE)).serve_forever()

#!/usr/bin/env python3
"""Apollo server.

Serves the Apollo web app and passes API + audio requests through to
Navidrome, so the app and the music come from one address.

Settings (environment variables):
  APOLLO_PORT     port Apollo listens on        (default 8090)
  NAVIDROME_URL   where Navidrome is running    (default http://127.0.0.1:4533)
"""
import http.server
import os
import urllib.error
import urllib.request

PORT = int(os.environ.get("APOLLO_PORT", "8090"))
NAVIDROME = os.environ.get("NAVIDROME_URL", "http://127.0.0.1:4533").rstrip("/")
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")

# Headers that belong to a single connection and must not be passed along.
HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "host",
}
PROXIED = ("/rest/", "/auth/")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


class ApolloHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".webmanifest": "application/manifest+json",
        ".js": "text/javascript",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def log_message(self, fmt, *args):
        # Keep the journal quiet: only log errors.
        pass

    def _is_proxied(self):
        return self.path.startswith(PROXIED)

    def do_GET(self):
        if self._is_proxied():
            return self._proxy()
        return super().do_GET()

    def do_HEAD(self):
        if self._is_proxied():
            return self._proxy()
        return super().do_HEAD()

    def do_POST(self):
        if self._is_proxied():
            return self._proxy()
        self.send_error(405)

    def end_headers(self):
        if not self._is_proxied():
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def _proxy(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        req = urllib.request.Request(NAVIDROME + self.path, data=body, method=self.command)
        for key, value in self.headers.items():
            if key.lower() not in HOP_BY_HOP:
                req.add_header(key, value)
        try:
            resp = OPENER.open(req, timeout=120)
        except urllib.error.HTTPError as err:
            resp = err
        except Exception:
            self.send_error(502, "Can't reach Navidrome at " + NAVIDROME)
            return
        try:
            self.send_response(resp.status if hasattr(resp, "status") else resp.code)
            for key, value in resp.headers.items():
                if key.lower() not in HOP_BY_HOP and key.lower() not in ("server", "date"):
                    self.send_header(key, value)
            self.send_header("Connection", "close")
            super().end_headers()
            if self.command == "HEAD":
                return
            while True:
                chunk = resp.read(64 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass  # listener skipped or closed the tab
        finally:
            resp.close()


def main():
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), ApolloHandler)
    server.daemon_threads = True
    print(f"Apollo is up on http://localhost:{PORT}  (Navidrome: {NAVIDROME})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

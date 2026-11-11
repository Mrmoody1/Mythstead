#!/usr/bin/env python3
"""Clio server.

Serves the Clio web app (audiobooks, e-books and podcasts) and passes requests under /abs/ through to
Audiobookshelf, so the app and the books come from one address.

Settings (environment variables):
  CLIO_PORT     port Clio listens on                 (default 8098)
  ABS_URL       where Audiobookshelf is running      (default http://127.0.0.1:13378)
"""
import http.client
import http.server
import json
import os
import urllib.error
import urllib.request

PORT = int(os.environ.get("CLIO_PORT", "8098"))
BACKEND = os.environ.get("ABS_URL", "http://127.0.0.1:13378").rstrip("/")
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")

# Headers that belong to a single connection and must not be passed along.
HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "host",
}
PROXIED = ("/abs/",)
# Books dropped onto Clio go to Olympus's inbox and are filed for you, the same as its drop box
OLYMPUS_PORT = int(os.environ.get("PORT_OLYMPUS", "8097"))


# Echo (voice control) runs on this PC only; its requests come through here
ECHO_URL = f"http://127.0.0.1:{os.environ.get('PORT_ECHO', '8093')}"
_ECHO_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def echo_pass(handler):
    """Send /api/echo/... to Echo with the caller's sign-in and address (so it knows which device spoke)."""
    n = int(handler.headers.get("Content-Length") or 0)
    big = handler.path.startswith("/api/echo/voices/upload")       # your own voice: up to 300 MB
    if n > (300 * 1024 * 1024 if big else 2_400_000):              # else 12 s of speech at the microphone's own rate
        handler.rfile.read(n)
        handler.send_error(413)
        return
    body = handler.rfile.read(n) if n else None
    req = urllib.request.Request(ECHO_URL + handler.path[len("/api/echo"):], data=body if handler.command == "POST" else None,
                                 method=handler.command)
    for key in ("X-Abs-Token", "X-Echo-App", "Content-Type"):
        if handler.headers.get(key):
            req.add_header(key, handler.headers[key])
    req.add_header("X-Forwarded-For", (handler.headers.get("X-Forwarded-For") or handler.client_address[0]).split(",")[0].strip())
    try:
        with _ECHO_OPENER.open(req, timeout=900 if "/voices/" in handler.path else 40) as r:
            code, ctype, data = r.status, r.headers.get("Content-Type", "application/json"), r.read()
    except urllib.error.HTTPError as e:
        code, ctype, data = e.code, e.headers.get("Content-Type", "application/json"), e.read()
    except Exception:
        code, ctype, data = 503, "application/json", b'{"error": "Echo (voice control) isn\'t running on the PC"}'
    try:
        handler.send_response(code)
        handler.send_header("Content-Type", ctype)
        handler.send_header("Content-Length", str(len(data)))
        handler.send_header("Cache-Control", "no-cache")
        handler.end_headers()
        handler.wfile.write(data)
    except (BrokenPipeError, ConnectionResetError):
        pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


class BooksHandler(http.server.SimpleHTTPRequestHandler):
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

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        http.server.SimpleHTTPRequestHandler.end_headers(self)
        self.wfile.write(body)

    def _read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return {}

    def do_GET(self):
        if self.path.startswith("/api/echo/"):
            return echo_pass(self)
        if self._is_proxied():
            return self._proxy()
        return super().do_GET()

    def do_HEAD(self):
        if self._is_proxied():
            return self._proxy()
        return super().do_HEAD()

    def do_PUT(self):
        if self.path.startswith("/api/inbox/upload?"):
            return self._to_olympus()
        self.send_error(405)

    def _to_olympus(self):
        """Pass a drop-box request to Olympus on this PC, streaming the file through (audiobooks can be big)."""
        length = int(self.headers.get("Content-Length") or 0)
        conn = http.client.HTTPConnection("127.0.0.1", OLYMPUS_PORT, timeout=3600)
        try:
            conn.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
            conn.putheader("Host", f"127.0.0.1:{OLYMPUS_PORT}")
            for key in ("Content-Length", "Content-Type", "X-Abs-Token"):
                if self.headers.get(key):
                    conn.putheader(key, self.headers[key])
            conn.endheaders()
            left = length
            while left > 0:
                chunk = self.rfile.read(min(1024 * 1024, left))
                if not chunk:
                    break
                conn.send(chunk)
                left -= len(chunk)
            resp = conn.getresponse()
            body = resp.read()
        except Exception:
            self.send_error(502, "Olympus isn't answering, so the book can't be added just now")
            return
        finally:
            conn.close()
        self.send_response(resp.status)
        self.send_header("Content-Type", resp.getheader("Content-Type") or "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.startswith("/api/echo/"):
            return echo_pass(self)
        if self.path == "/api/inbox/file":
            return self._to_olympus()
        if self._is_proxied():
            return self._proxy()
        self.send_error(405)

    def do_PATCH(self):
        if self._is_proxied():
            return self._proxy()
        self.send_error(405)

    def do_DELETE(self):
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
        req = urllib.request.Request(BACKEND + self.path[4:], data=body, method=self.command)
        for key, value in self.headers.items():
            if key.lower() not in HOP_BY_HOP:
                req.add_header(key, value)
        try:
            resp = OPENER.open(req, timeout=120)
        except urllib.error.HTTPError as err:
            resp = err
        except Exception:
            self.send_error(502, "Can't reach Audiobookshelf at " + BACKEND)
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
            pass  # listener skipped ahead or closed the tab
        finally:
            resp.close()


def main():
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), BooksHandler)
    server.daemon_threads = True
    print(f"Clio is up on http://localhost:{PORT}  (Audiobookshelf: {BACKEND})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

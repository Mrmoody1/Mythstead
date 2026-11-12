#!/usr/bin/env python3
"""Apollo server.

Serves the Apollo web app and passes API + audio requests through to
Navidrome, so the app and the music come from one address.

Settings (environment variables):
  APOLLO_PORT     port Apollo listens on        (default 8090)
  NAVIDROME_URL   where Navidrome is running    (default http://127.0.0.1:4533)
"""
import http.client
import http.server
import json
import os
import urllib.error
import urllib.request

PORT = int(os.environ.get("APOLLO_PORT", "8090"))
NAVIDROME = os.environ.get("NAVIDROME_URL", "http://127.0.0.1:4533").rstrip("/")
# Olympus files what you drop in (music dropped onto Apollo goes to Olympus's inbox, the same as its drop box)
OLYMPUS_PORT = int(os.environ.get("PORT_OLYMPUS", "8097"))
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

# ---------- Echo (voice control): passed through to the Echo service on this PC ----------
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
    for key in ("X-Nav-U", "X-Nav-T", "X-Nav-S", "X-Jf-Token", "X-Echo-App", "Content-Type"):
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
        if self.path.startswith("/api/echo/"):
            return echo_pass(self)
        if self._is_proxied():
            return self._proxy()
        return super().do_GET()

    def do_HEAD(self):
        if self._is_proxied():
            return self._proxy()
        return super().do_HEAD()

    def do_POST(self):
        if self.path.startswith("/api/echo/"):
            return echo_pass(self)
        if self.path in ("/api/inbox/file", "/api/inbox/name"):
            return self._to_olympus()
        if self.path in ("/api/library/edit", "/api/library/remove", "/api/library/lyrics", "/api/library/covers", "/api/library/cover"):
            return self._library()
        if self._is_proxied():
            return self._proxy()
        self.send_error(405)

    def do_PUT(self):
        if self.path.startswith("/api/inbox/upload?"):
            return self._to_olympus()
        self.send_error(405)

    def _to_olympus(self):
        """Pass a drop-box request to Olympus on this PC, streaming the file through (songs can be big)."""
        length = int(self.headers.get("Content-Length") or 0)
        conn = http.client.HTTPConnection("127.0.0.1", OLYMPUS_PORT, timeout=900)
        try:
            conn.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
            conn.putheader("Host", f"127.0.0.1:{OLYMPUS_PORT}")
            for key, value in self.headers.items():
                if key.lower() not in HOP_BY_HOP:
                    conn.putheader(key, value)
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
            left = max(length, 0)
            self.send_error(502, "Olympus isn't answering, so the music can't be added just now")
            return
        finally:
            conn.close()
        self.send_response(resp.status)
        self.send_header("Content-Type", resp.getheader("Content-Type") or "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        super().end_headers()
        self.wfile.write(body)

    def _library(self):
        """Fix a song's or album's details (the file is retagged and moved) or remove songs. Admin only."""
        import library_edit as L
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) if 0 < n < (15_000_000 if self.path.endswith("/cover") else 200_000) else b"{}")
            cred = (self.headers["X-Nav-U"], self.headers["X-Nav-T"], self.headers["X-Nav-S"])
            ids = [str(i) for i in body.get("ids") or []][:500]
            if self.path.endswith("/lyrics"):
                out = L.lyrics(cred, str(body.get("id", ""))[:64])
            elif self.path.endswith("/covers"):
                out = L.cover_options(cred, str(body.get("album", ""))[:64])
            elif self.path.endswith("/cover"):
                out = L.set_cover(cred, str(body.get("album", ""))[:64], body.get("group"), body.get("image"))
            elif self.path.endswith("/edit"):
                out = L.edit(cred, ids, body.get("title"), body.get("artist"), body.get("album"), body.get("year"))
            else:
                out = L.remove(cred, ids)
            code = 200
        except L.Refused as e:
            out, code = {"error": str(e)}, e.code
        except (KeyError, ValueError, TypeError):
            out, code = {"error": "Sign in to Apollo again, then try once more."}, 400
        except Exception as e:
            out, code = {"error": f"That didn't work: {str(e)[:160]}"}, 500
        data = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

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

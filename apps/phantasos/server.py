#!/usr/bin/env python3
"""Phantasos server.

Serves the Phantasos web app and passes requests under /jf/ through to
Jellyfin, so the app and the films come from one address.

Settings (environment variables):
  PHANTASOS_PORT      port Phantasos listens on         (default 8095)
  JELLYFIN_URL    where Jellyfin is running     (default http://127.0.0.1:8096)
"""
import http.client
import http.server
import json
import os
import random
import threading
import time
import urllib.error
import urllib.request

PORT = int(os.environ.get("PHANTASOS_PORT", "8095"))
BACKEND = os.environ.get("JELLYFIN_URL", "http://127.0.0.1:8096").rstrip("/")
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")

# Headers that belong to a single connection and must not be passed along.
HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "host",
}
PROXIED = ("/jf/",)
# Films dropped onto Phantasos go to Olympus's inbox and are filed for you, the same as its drop box
OLYMPUS_PORT = int(os.environ.get("PORT_OLYMPUS", "8097"))


# ---------- Watch together ----------
# A room is a tiny shared state: what's playing, where, paused or not.
# Every device in the room long-polls it and nudges its own player to match.
ROOMS = {}
ROOMS_LOCK = threading.Condition()
CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_code():
    while True:
        code = "".join(random.choice(CODE_CHARS) for _ in range(4))
        if code not in ROOMS:
            return code


def room_view(room, me=None):
    now = time.time()
    members = [{"id": k, "name": v["name"], "me": k == me} for k, v in room["members"].items() if now - v["seen"] < 25]
    return {"v": room["v"], "state": room["state"], "members": members, "now": now}


def tidy_rooms():
    now = time.time()
    for code in [c for c, r in ROOMS.items() if now - r["touched"] > 6 * 3600]:
        del ROOMS[code]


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


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


class FilmsHandler(http.server.SimpleHTTPRequestHandler):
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

    def _remove(self):
        """Remove a film, show or episode from the library and delete its files from the PC.
        Only for an admin of the film server: checked with their own sign-in, then done with the household key
        (Jellyfin's own users often aren't allowed to delete, even admins)."""
        body = self._read_json() or {}
        item, token = str(body.get("id", "")), self.headers.get("X-Jf-Token", "")
        if not item.isalnum() or not token or len(token) > 200:
            return self._json({"error": "bad request"}, 400)
        def jf(method, path, tok):
            req = urllib.request.Request(BACKEND + path, method=method, headers={
                "Authorization": f'MediaBrowser Client="Phantasos", Device="PC", DeviceId="phantasos-server", Version="1", Token="{tok}"'})
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
            return json.loads(raw) if raw.strip() else {}
        try:
            me = jf("GET", "/Users/Me", token)
        except Exception:
            return self._json({"error": "Sign in to Phantasos again, then try once more."}, 401)
        if not (me.get("Policy") or {}).get("IsAdministrator"):
            return self._json({"error": "Only the main (admin) account can remove films."}, 403)
        try:
            key = open(os.path.expanduser("~/.mythstead/jellyfin-key")).read().strip()
        except OSError:
            key = ""
        try:
            jf("DELETE", f"/Items/{item}", key or token)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return self._json({"ok": True, "gone": True})
            return self._json({"error": f"The film server wouldn't remove it ({e.code})."}, 502)
        except Exception:
            return self._json({"error": "Couldn't reach the film server."}, 502)
        return self._json({"ok": True})

    def _read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return {}

    def _together(self):
        obj, code = self._room_logic()
        return self._json(obj, code)

    def _room_logic(self):
        # /together/new  |  /together/<CODE>?since=<v>&me=<id>  |  POST /together/<CODE>
        from urllib.parse import urlparse, parse_qs
        u = urlparse(self.path)
        parts = u.path.strip("/").split("/")
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        with ROOMS_LOCK:
            tidy_rooms()
            if self.command == "POST" and parts[1:] == ["new"]:
                code = new_code()
                ROOMS[code] = {"v": 1, "state": None, "members": {}, "touched": time.time()}
                return {"code": code}, 200
            code = (parts[1] if len(parts) > 1 else "").upper()
            room = ROOMS.get(code)
            if not room:
                return {"error": "No room with that code"}, 404
            room["touched"] = time.time()
            if self.command == "POST":
                body = self._read_json()
                me = str(body.get("me", ""))[:40]
                if me:
                    room["members"][me] = {"name": str(body.get("name", "Someone"))[:30], "seen": time.time()}
                if body.get("leave"):
                    room["members"].pop(me, None)
                elif "state" in body and body["state"]:
                    st = body["state"]
                    room["state"] = {"itemId": str(st.get("itemId", ""))[:64], "pos": float(st.get("pos") or 0),
                                     "paused": bool(st.get("paused")), "at": time.time(), "by": me,
                                     "title": str(st.get("title", ""))[:120]}
                room["v"] += 1
                ROOMS_LOCK.notify_all()
                return room_view(room, me), 200
            me = q.get("me", "")
            if me in room["members"]:
                room["members"][me]["seen"] = time.time()
            since = int(q.get("since", "0") or 0)
            deadline = time.time() + 20
            while room["v"] <= since and time.time() < deadline:
                ROOMS_LOCK.wait(timeout=deadline - time.time())
            return room_view(room, me), 200

    def do_GET(self):
        if self.path.startswith("/api/echo/"):
            return echo_pass(self)
        if self.path.startswith("/together/"):
            return self._together()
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
        """Pass a drop-box request to Olympus on this PC, streaming the file through (films are big)."""
        length = int(self.headers.get("Content-Length") or 0)
        conn = http.client.HTTPConnection("127.0.0.1", OLYMPUS_PORT, timeout=3600)
        try:
            conn.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
            conn.putheader("Host", f"127.0.0.1:{OLYMPUS_PORT}")
            for key in ("Content-Length", "Content-Type", "X-Jf-Token"):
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
            self.send_error(502, "Olympus isn't answering, so the film can't be added just now")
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
        if self.path == "/api/remove":
            return self._remove()
        if self.path == "/api/inbox/file":
            return self._to_olympus()
        if self.path.startswith("/together/"):
            return self._together()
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
        req = urllib.request.Request(BACKEND + self.path[3:], data=body, method=self.command)
        for key, value in self.headers.items():
            if key.lower() not in HOP_BY_HOP:
                req.add_header(key, value)
        try:
            resp = OPENER.open(req, timeout=120)
        except urllib.error.HTTPError as err:
            resp = err
        except Exception:
            self.send_error(502, "Can't reach Jellyfin at " + BACKEND)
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
            pass  # viewer skipped ahead or closed the tab
        finally:
            resp.close()


def main():
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), FilmsHandler)
    server.daemon_threads = True
    print(f"Phantasos is up on http://localhost:{PORT}  (Jellyfin: {BACKEND})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

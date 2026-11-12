#!/usr/bin/env python3
"""Hermes: your files and folders, on every device. Mythstead's own Drive app.

Hermes is the app you use; Nextcloud stays underneath it and keeps doing the syncing (its phone and computer
apps keep a folder in step with your Drive) and the share links. Your files are ordinary files in
<media>/drive, as before.

Sign in with your Hermes (Drive) account. Hermes asks Nextcloud for an app password of its own, keeps it here
on the PC (never in the browser) and gives it back when you sign out, so your real password isn't stored.

Settings (environment variables):
  HERMES_PORT     port to listen on                                  (default 8099)
  NEXTCLOUD_URL   Nextcloud on this PC                               (default http://127.0.0.1:8081)
  HERMES_PUBLIC   Nextcloud's address over Tailscale, for share links and the sync apps
  HERMES_DATA     where Hermes keeps its sign-ins                    (default ~/.mythstead/hermes)
"""
import base64
import datetime as dt
import email.utils
import json
import os
import posixpath
import re
import secrets
import shutil
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("HERMES_PORT", "8099"))
NC = os.environ.get("NEXTCLOUD_URL", "http://127.0.0.1:8081").rstrip("/")
PUBLIC = os.environ.get("HERMES_PUBLIC", "").rstrip("/")
DATA = os.path.expanduser(os.environ.get("HERMES_DATA", "~/.mythstead/hermes"))
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
CHUNK_MAX = 64 * 1024 * 1024          # one piece of a big upload (the app sends 32 MB)
SMALL_MAX = 200 * 1024 * 1024         # bigger than this comes in pieces
os.makedirs(DATA, exist_ok=True)
DB_PATH = os.path.join(DATA, "hermes.db")
NS = {"d": "DAV:", "oc": "http://owncloud.org/ns", "nc": "http://nextcloud.org/ns"}
PROPS = """<d:getlastmodified/><d:getcontentlength/><d:getcontenttype/><d:resourcetype/><d:getetag/><d:displayname/>
<oc:fileid/><oc:size/><oc:favorite/><oc:share-types/><oc:permissions/><nc:has-preview/><nc:mount-type/>"""
ATHENA_INBOX = os.environ.get("ATHENA_INBOX", "").rstrip("/")     # Athena reads what's put here (letters, bills)
CHRYSOS_INBOX = os.environ.get("CHRYSOS_INBOX", "").rstrip("/")   # Chrysos offers bank statements put here for import
CHRYSOS_TYPES = {".csv", ".ofx", ".qfx", ".qif", ".tsv"}
ATHENA_MOUNT = "/Letters & bills"                                # Athena's documents, read-only in your Drive
ATHENA_TYPES = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".tif", ".tiff"}
NOOP = urllib.request.build_opener(type("NoRedirect", (urllib.request.HTTPRedirectHandler,), {"redirect_request": lambda *a, **k: None}))


# ================================================================ sign-ins (kept on this PC)
def db():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


def setup_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, login TEXT, uid TEXT, name TEXT,
                     apppw TEXT, expires REAL)""")
    os.chmod(DB_PATH, 0o600)


# ================================================================ talking to Nextcloud
class Answer:
    def __init__(self, status, headers, body=b"", stream=None):
        self.status, self.headers, self.body, self.stream = status, headers, body, stream

    def json(self):
        try:
            return json.loads(self.body or b"{}")
        except ValueError:
            return {}


def call(method, path, auth=None, body=None, headers=None, stream=False, timeout=120, ip=None):
    """One request to Nextcloud. auth: (login, password). body: bytes, or a file to read from."""
    req = urllib.request.Request(NC + path, data=body, method=method)
    if auth:
        req.add_header("Authorization", "Basic " + base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode())
    req.add_header("OCS-APIRequest", "true")
    if ip:
        req.add_header("X-Forwarded-For", ip)            # so Nextcloud's sign-in protection counts each device apart
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        r = NOOP.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        return Answer(e.code, e.headers, e.read() if not stream else b"")
    except (urllib.error.URLError, OSError) as e:
        return Answer(0, {}, str(e).encode())
    if stream:
        return Answer(r.status, r.headers, stream=r)
    with r:
        return Answer(r.status, r.headers, r.read())


def dav(uid, path=""):
    return "/remote.php/dav/files/" + urllib.parse.quote(uid) + urllib.parse.quote(path, safe="/")


def clean(path):
    """A path in your Drive: always starts with /, never climbs out with '..'."""
    path = "/" + str(path or "").replace("\\", "/").lstrip("/")
    path = posixpath.normpath(path)
    if path in ("/.", "//"):
        path = "/"
    if any(p in ("..",) for p in path.split("/")):
        raise ValueError("bad path")
    return path


def name_ok(name):
    name = str(name or "").strip()
    if not name or name in (".", "..") or "/" in name or "\\" in name or len(name) > 250 or any(ord(ch) < 32 for ch in name):
        return ""
    return name


def when(s):
    try:
        return email.utils.parsedate_to_datetime(s).timestamp()
    except (TypeError, ValueError):
        return 0


def parse(xml_bytes, uid, base=None):
    """WebDAV's answer → a list of files and folders."""
    out = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return out
    prefix = base or ("/remote.php/dav/files/" + uid)
    for r in root.findall("d:response", NS):
        href = urllib.parse.unquote(r.findtext("d:href", "", NS))
        prop = None
        for ps in r.findall("d:propstat", NS):
            if "200" in (ps.findtext("d:status", "", NS) or ""):
                prop = ps.find("d:prop", NS)
        if prop is None:
            continue
        path = href[len(prefix):] if href.startswith(prefix) else href
        is_dir = prop.find("d:resourcetype/d:collection", NS) is not None
        path = "/" + path.strip("/")
        if any(part.startswith(".") for part in path.split("/")):
            continue                                   # hidden things (an app's own working files) stay hidden
        size = prop.findtext("oc:size", None, NS) or prop.findtext("d:getcontentlength", None, NS) or "0"
        shares = [s.text for s in prop.findall("oc:share-types/oc:share-type", NS)]
        out.append({
            "path": path, "name": posixpath.basename(path) or "My files", "dir": is_dir,
            "size": int(size) if str(size).lstrip("-").isdigit() else 0,
            "mtime": when(prop.findtext("d:getlastmodified", "", NS)),
            "type": "folder" if is_dir else (prop.findtext("d:getcontenttype", "", NS) or "application/octet-stream"),
            "id": int(prop.findtext("oc:fileid", "0", NS) or 0),
            "etag": (prop.findtext("d:getetag", "", NS) or "").strip('"'),
            "star": prop.findtext("oc:favorite", "0", NS) == "1",
            "shared": bool(shares), "link": "3" in shares,
            "preview": prop.findtext("nc:has-preview", "false", NS) == "true",
            "perms": prop.findtext("oc:permissions", "", NS) or "",
            "ext": prop.findtext("nc:mount-type", "", NS) == "external",
            "_prop": prop,
        })
    return out


def public(item):
    item = dict(item)
    item.pop("_prop", None)
    return item


def sort_items(items):
    return sorted(items, key=lambda i: (not i["dir"], i["name"].lower()))


# ================================================================ the web server
TRIES = {}


class Handler(SimpleHTTPRequestHandler):
    server_version = "Hermes"

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=WEB, **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        super().end_headers()

    # ---------- small things
    def ip(self):
        return self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()

    def j(self, obj, code=200, headers=None):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def body(self, limit=2_000_000):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            raise ValueError("too big")
        raw = self.rfile.read(n) if n else b""
        return json.loads(raw or b"{}")

    def session(self):
        m = re.search(r"(?:^|;\s*)hermes=([A-Za-z0-9_-]{20,})", self.headers.get("Cookie") or "")
        if not m:
            return None
        with db() as c:
            s = c.execute("SELECT * FROM sessions WHERE token=? AND expires > ?", (m.group(1), time.time())).fetchone()
        return dict(s) if s else None

    def nc(self, s, method, path, **kw):
        a = call(method, path, (s["login"], s["apppw"]), ip=self.ip(), **kw)
        if a.status == 401:
            raise SignedOut()
        return a

    def fail(self, a, what="That didn't work"):
        if a.status == 0:
            return self.j({"error": "Can't reach Nextcloud (the Drive underneath Hermes). Is it running?  docker ps"}, 502)
        if a.status == 404:
            return self.j({"error": "That isn't there any more. It may have been moved or deleted on another device."}, 404)
        if a.status == 403:
            return self.j({"error": "You aren't allowed to change that."}, 403)
        if a.status == 507:
            return self.j({"error": "There isn't enough space left in your Drive."}, 507)
        return self.j({"error": f"{what} (Nextcloud said {a.status})."}, 502)

    # ---------- routing
    def route(self, method):
        u = urllib.parse.urlsplit(self.path)
        if not u.path.startswith("/api/"):
            if method == "GET":
                return super().do_GET()
            return self.j({"error": "Not found"}, 404)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}
        name = u.path[5:]
        if name == "health":
            ok = call("GET", "/status.php", timeout=5).status == 200
            return self.j({"ok": True, "nextcloud": ok})
        if name == "login" and method == "POST":
            return self.login()
        s = self.session()
        if not s:
            return self.j({"error": "Sign in first."}, 401)
        fn = getattr(self, f"{method.lower()}_{name.replace('/', '_').replace('-', '_')}", None)
        if not fn:
            return self.j({"error": "Not found"}, 404)
        try:
            return fn(s, q)
        except SignedOut:
            with db() as c:
                c.execute("DELETE FROM sessions WHERE token=?", (s["token"],))
            return self.j({"error": "Your sign-in to the Drive ended. Sign in again."}, 401)
        except json.JSONDecodeError:
            return self.j({"error": "That didn't make sense."}, 400)
        except ValueError as e:
            return self.j({"error": "That didn't make sense." if str(e) in ("bad path", "too big") else str(e)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def do_DELETE(self):
        self.route("DELETE")

    # ---------- signing in: your Drive (Nextcloud) account
    def login(self):
        ip, now = self.ip(), time.time()
        TRIES[ip] = [t for t in TRIES.get(ip, []) if now - t < 300]
        if len(TRIES[ip]) >= 8:
            return self.j({"error": "Too many tries. Wait five minutes, then try again."}, 429)
        try:
            b = self.body(10_000)
            user, pw = str(b.get("username", "")).strip()[:100], str(b.get("password", ""))[:300]
        except ValueError:
            return self.j({"error": "That didn't make sense."}, 400)
        if not user or not pw:
            return self.j({"error": "Type your username and password."}, 400)
        a = call("GET", "/ocs/v2.php/core/getapppassword?format=json", (user, pw), ip=ip, timeout=30)
        if a.status == 0:
            return self.j({"error": "Can't reach Nextcloud (the Drive underneath Hermes). Is it running?"}, 502)
        if a.status != 200:
            TRIES[ip].append(now)
            msg = ("That username or password isn't right. Forgotten it? On the PC, run:  mythstead drive-password" if a.status in (401, 403)
                   else "Too many tries for now. Wait a few minutes, then try again." if a.status == 429
                   else "Nextcloud turned Hermes away (it doesn't trust this address yet). Run the update again, then try." if a.status == 400
                   else f"Couldn't sign in (Nextcloud said {a.status}).")
            return self.j({"error": msg}, 401)
        apppw = (a.json().get("ocs", {}).get("data") or {}).get("apppassword")
        if not apppw:                        # signed in with an app password already: use it as it is
            apppw = pw
        me = call("GET", "/ocs/v2.php/cloud/user?format=json", (user, apppw), ip=ip).json().get("ocs", {}).get("data") or {}
        uid = me.get("id") or user
        tok = secrets.token_urlsafe(32)
        with db() as c:
            c.execute("DELETE FROM sessions WHERE expires < ?", (now,))
            c.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?)", (tok, user, uid, me.get("displayname") or uid, apppw, now + 60 * 86400))
        return self.j({"user": uid, "name": me.get("displayname") or uid},
                      headers={"Set-Cookie": f"hermes={tok}; Path=/; Max-Age={60 * 86400}; HttpOnly; SameSite=Lax"})

    def post_logout(self, s, q):
        call("DELETE", "/ocs/v2.php/core/apppassword", (s["login"], s["apppw"]), ip=self.ip(), timeout=10)   # give it back
        with db() as c:
            c.execute("DELETE FROM sessions WHERE token=?", (s["token"],))
        return self.j({"ok": True}, headers={"Set-Cookie": "hermes=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"})

    def get_me(self, s, q):
        a = self.nc(s, "PROPFIND", dav(s["uid"], "/"), headers={"Depth": "0", "Content-Type": "text/xml"},
                    body=b'<d:propfind xmlns:d="DAV:"><d:prop><d:quota-used-bytes/><d:quota-available-bytes/></d:prop></d:propfind>')
        used = free = None
        if a.status == 207:
            root = ET.fromstring(a.body)
            used = int(root.findtext(".//d:quota-used-bytes", "0", NS) or 0)
            f = int(root.findtext(".//d:quota-available-bytes", "-3", NS) or -3)
            free = f if f >= 0 else None
        disk = None
        try:
            du = shutil.disk_usage(os.environ.get("MEDIA_DIR") or "/")
            disk = {"total": du.total, "free": du.free}
        except OSError:
            pass
        athena = None
        if ATHENA_INBOX:
            m = self.propfind(s, ATHENA_MOUNT, "0")
            athena = {"mount": ATHENA_MOUNT if m.status == 207 else None, "port": int(os.environ.get("ATHENA_PORT_LOCAL", "8010")),
                      "ts": int(os.environ.get("TS_ATHENA", "8843"))}
        chrysos = {"port": int(os.environ.get("CHRYSOS_PORT_LOCAL") or os.environ.get("PORT_CHRYSOS") or 8089),
                   "ts": int(os.environ.get("TS_BUDGET") or 5443)} if CHRYSOS_INBOX else None
        return self.j({"user": s["uid"], "name": s["name"], "used": used, "free": free, "disk": disk, "athena": athena, "chrysos": chrysos,
                       "sync": PUBLIC or None, "classic": (PUBLIC or "") + "/index.php/apps/files/"})

    # ---------- handing letters and bills to Athena (it reads them and files them)
    def to_inbox(self, s, name, source, length=None):
        name = name_ok(posixpath.basename(name))
        if not name or posixpath.splitext(name)[1].lower() not in ATHENA_TYPES:
            return f"“{name or 'That'}” isn't a PDF or a photo, so Athena can't read it."
        os.makedirs(ATHENA_INBOX, exist_ok=True)
        dest = os.path.join(ATHENA_INBOX, f"{int(time.time() * 1000)}-{name}")
        with open(dest + ".athena.json", "w") as f:                      # who it's from (Athena reads this with the file)
            json.dump({"owner": s["uid"], "shared": True, "name": name}, f)
        tmp = dest + ".part"
        with open(tmp, "wb") as f:
            if length is None:
                shutil.copyfileobj(source, f, 1 << 20)
            else:
                left = length
                while left > 0:
                    chunk = source.read(min(1 << 20, left))
                    if not chunk:
                        break
                    f.write(chunk); left -= len(chunk)
                if left:
                    os.remove(tmp); os.remove(dest + ".athena.json")
                    return "The upload was cut off."
        os.replace(tmp, dest)
        return None

    def post_to_athena(self, s, q):
        """Files from your Drive to Athena (a copy: they stay in your Drive too)."""
        if not ATHENA_INBOX:
            return self.j({"error": "Athena isn't on this PC."}, 404)
        done, errors = [], []
        for p in (self.body().get("paths") or [])[:500]:
            p = clean(p)
            a = self.nc(s, "GET", dav(s["uid"], p), stream=True, timeout=600)
            if a.status != 200:
                errors.append(f"“{posixpath.basename(p)}” couldn't be opened."); continue
            with a.stream:
                err = self.to_inbox(s, posixpath.basename(p), a.stream)
            (errors.append(err) if err else done.append(p))
        return self.j({"done": done, "errors": errors[:5]})

    def post_to_chrysos(self, s, q):
        """Bank statements from your Drive to Chrysos, to look through and add (a copy: they stay here too)."""
        if not CHRYSOS_INBOX:
            return self.j({"error": "Chrysos isn't on this PC."}, 404)
        done, errors = [], []
        os.makedirs(CHRYSOS_INBOX, exist_ok=True)
        for p in (self.body().get("paths") or [])[:50]:
            p = clean(p)
            name = name_ok(posixpath.basename(p))
            if not name or posixpath.splitext(name)[1].lower() not in CHRYSOS_TYPES:
                errors.append(f"“{name or p}” isn't a bank statement file (CSV, OFX or QIF)."); continue
            a = self.nc(s, "GET", dav(s["uid"], p), stream=True, timeout=300)
            if a.status != 200:
                errors.append(f"“{name}” couldn't be opened."); continue
            stem, ext = posixpath.splitext(name)
            dest, n = os.path.join(CHRYSOS_INBOX, name), 2
            while os.path.exists(dest):
                dest, n = os.path.join(CHRYSOS_INBOX, f"{stem} ({n}){ext}"), n + 1
            with a.stream, open(dest + ".part", "wb") as f:
                copied = 0
                while True:
                    chunk = a.stream.read(1 << 20)
                    if not chunk:
                        break
                    copied += len(chunk)
                    if copied > 20_000_000:
                        break
                    f.write(chunk)
            if copied > 20_000_000:
                os.remove(dest + ".part"); errors.append(f"“{name}” is over 20 MB."); continue
            os.replace(dest + ".part", dest)
            done.append(p)
        return self.j({"done": done, "errors": errors[:5]})

    def put_athena_upload(self, s, q):
        """A file from your computer straight to Athena."""
        if not ATHENA_INBOX:
            return self.j({"error": "Athena isn't on this PC."}, 404)
        n = int(self.headers.get("Content-Length") or 0)
        err = self.to_inbox(s, q.get("name") or "", self.rfile, n)
        if err:
            return self.j({"error": err}, 400)
        return self.j({"ok": True})

    # ---------- looking at your files
    def propfind(self, s, path, depth="1"):
        return self.nc(s, "PROPFIND", dav(s["uid"], path), headers={"Depth": depth, "Content-Type": "text/xml"},
                       body=f'<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns" xmlns:nc="http://nextcloud.org/ns"><d:prop>{PROPS}</d:prop></d:propfind>'.encode())

    def get_list(self, s, q):
        path = clean(q.get("path"))
        a = self.propfind(s, path)
        if a.status != 207:
            return self.fail(a, "Couldn't open that folder")
        items = parse(a.body, s["uid"])
        here = next((i for i in items if i["path"] == path), None)
        if here and not here["dir"]:
            return self.j({"file": public(here)})
        kids = [public(i) for i in items if i["path"] != path]
        return self.j({"path": path, "items": sort_items(kids), "here": public(here) if here else None})

    def search(self, s, where, order="", limit=200):
        body = f"""<?xml version="1.0"?><d:searchrequest xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns" xmlns:nc="http://nextcloud.org/ns">
<d:basicsearch><d:select><d:prop>{PROPS}</d:prop></d:select>
<d:from><d:scope><d:href>/files/{s['uid']}</d:href><d:depth>infinity</d:depth></d:scope></d:from>
<d:where>{where}</d:where><d:orderby>{order}</d:orderby><d:limit><d:nresults>{limit}</d:nresults></d:limit></d:basicsearch></d:searchrequest>"""
        a = self.nc(s, "SEARCH", "/remote.php/dav", body=body.encode(), headers={"Content-Type": "text/xml"})
        return a, (parse(a.body, s["uid"]) if a.status == 207 else [])

    def get_search(self, s, q):
        text = str(q.get("q") or "").strip()[:100]
        if not text:
            return self.j({"items": []})
        lit = text.replace("&", "&amp;").replace("<", "&lt;").replace("%", "").replace("_", " ")
        a, items = self.search(s, f"<d:like><d:prop><d:displayname/></d:prop><d:literal>%{lit}%</d:literal></d:like>")
        if a.status != 207:
            return self.fail(a, "Couldn't search")
        items = [i for i in items if i["path"] != "/"]
        tl = text.lower()
        items.sort(key=lambda i: (not i["name"].lower().startswith(tl), not i["dir"], -i["mtime"]))
        return self.j({"items": [public(i) for i in items]})

    def get_recent(self, s, q):
        a, items = self.search(s, "<d:not><d:is-collection/></d:not>",
                               "<d:order><d:prop><d:getlastmodified/></d:prop><d:descending/></d:order>", int(q.get("n") or 60))
        if a.status != 207:
            return self.fail(a, "Couldn't find recent files")
        return self.j({"items": [public(i) for i in items]})

    def get_starred(self, s, q):
        body = f"""<?xml version="1.0"?><oc:filter-files xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns" xmlns:nc="http://nextcloud.org/ns">
<d:prop>{PROPS}</d:prop><oc:filter-rules><oc:favorite>1</oc:favorite></oc:filter-rules></oc:filter-files>"""
        a = self.nc(s, "REPORT", dav(s["uid"], "/"), body=body.encode(), headers={"Content-Type": "text/xml"})
        if a.status != 207:
            return self.fail(a, "Couldn't find starred files")
        return self.j({"items": sort_items([public(i) for i in parse(a.body, s["uid"])])})

    def get_shared(self, s, q):
        a = self.nc(s, "GET", "/ocs/v2.php/apps/files_sharing/api/v1/shares?format=json")
        if a.status != 200:
            return self.fail(a, "Couldn't find your shared files")
        seen, items = set(), []
        for sh in a.json().get("ocs", {}).get("data") or []:
            p = "/" + str(sh.get("path") or "").strip("/")
            if p in seen:
                continue
            seen.add(p)
            items.append({"path": p, "name": posixpath.basename(p), "dir": sh.get("item_type") == "folder",
                          "type": "folder" if sh.get("item_type") == "folder" else sh.get("mimetype") or "", "size": 0,
                          "mtime": sh.get("stime") or 0, "id": sh.get("item_source") or 0, "etag": "", "star": False,
                          "shared": True, "link": sh.get("share_type") == 3, "preview": sh.get("has_preview", False), "perms": ""})
        return self.j({"items": items})

    def get_folders(self, s, q):
        """Just the folders in one folder (for 'Move to…')."""
        path = clean(q.get("path"))
        a = self.propfind(s, path)
        if a.status != 207:
            return self.fail(a, "Couldn't open that folder")
        return self.j({"path": path, "items": sort_items([public(i) for i in parse(a.body, s["uid"]) if i["dir"] and i["path"] != path])})

    # ---------- a file itself: to look at, play or download
    SAFE_INLINE = re.compile(r"^(image/(png|jpe?g|gif|webp|avif|bmp|heic|heif)|video/|audio/|application/pdf|text/plain)")

    def get_file(self, s, q):
        path = clean(q.get("path"))
        hdr = {}
        if self.headers.get("Range"):
            hdr["Range"] = self.headers["Range"]
        a = self.nc(s, "GET", dav(s["uid"], path), headers=hdr, stream=True, timeout=600)
        if a.status not in (200, 206):
            return self.fail(a, "Couldn't open that file")
        ctype = a.headers.get("Content-Type", "application/octet-stream").split(";")[0].strip()
        inline = q.get("dl") != "1" and bool(self.SAFE_INLINE.match(ctype))
        self.send_response(a.status)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype == "text/plain" else ""))
        for k in ("Content-Length", "Content-Range", "Accept-Ranges", "ETag", "Last-Modified"):
            if a.headers.get(k):
                self.send_header(k, a.headers[k])
        name = posixpath.basename(path)
        self.send_header("Content-Disposition", f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{urllib.parse.quote(name)}")
        if not ctype.startswith("application/pdf"):
            self.send_header("Content-Security-Policy", "sandbox; default-src 'none'; img-src 'self' data:; media-src 'self'; style-src 'unsafe-inline'")
        self.send_header("Cache-Control", "private, no-cache")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            shutil.copyfileobj(a.stream, self.wfile, 1 << 20)
        finally:
            a.stream.close()

    def get_thumb(self, s, q):
        fid = int(q.get("id") or 0)
        size = min(max(int(q.get("s") or 256), 32), 1024)
        a = self.nc(s, "GET", f"/index.php/core/preview?fileId={fid}&x={size}&y={size}&a=1&forceIcon=0", timeout=60)
        if a.status != 200 or not a.headers.get("Content-Type", "").startswith("image/"):
            self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers(); return
        self.send_response(200)
        self.send_header("Content-Type", a.headers["Content-Type"])
        self.send_header("Content-Length", str(len(a.body)))
        self.send_header("Cache-Control", "private, max-age=604800")       # the address changes when the file does
        self.end_headers()
        self.wfile.write(a.body)

    def get_zip(self, s, q):
        """Folders or several files as one .zip, made as it downloads (nothing waits on the PC's disk)."""
        paths = [clean(p) for p in json.loads(q.get("paths") or "[]")][:2000]
        if not paths:
            return self.j({"error": "Nothing to download."}, 400)
        files = []                                  # (path in Drive, name in the zip)

        def walk(p, inside):
            a = self.propfind(s, p)
            if a.status != 207:
                return
            for i in parse(a.body, s["uid"]):
                if i["path"] == p:
                    continue
                if i["dir"]:
                    files.append((None, inside + i["name"] + "/"))
                    walk(i["path"], inside + i["name"] + "/")
                else:
                    files.append((i["path"], inside + i["name"]))
        for p in paths:
            a = self.propfind(s, p, "0")
            items = parse(a.body, s["uid"]) if a.status == 207 else []
            if not items:
                continue
            if items[0]["dir"]:
                files.append((None, items[0]["name"] + "/"))
                walk(p, items[0]["name"] + "/")
            else:
                files.append((p, items[0]["name"]))
        if not files:
            return self.j({"error": "Nothing to download."}, 404)
        title = (posixpath.basename(paths[0]) if len(paths) == 1 else f"Hermes - {len(paths)} items") + ".zip"
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{urllib.parse.quote(title)}")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        with zipfile.ZipFile(Unseekable(self.wfile), "w", zipfile.ZIP_STORED, allowZip64=True) as z:
            for path, arc in files:
                if path is None:
                    z.writestr(arc, b"")
                    continue
                a = self.nc(s, "GET", dav(s["uid"], path), stream=True, timeout=600)
                if a.status != 200:
                    continue
                info = zipfile.ZipInfo(arc, time.localtime(when(a.headers.get("Last-Modified", "")) or time.time())[:6])
                with a.stream, z.open(info, "w", force_zip64=True) as out:
                    shutil.copyfileobj(a.stream, out, 1 << 20)

    # ---------- changing things
    def exists(self, s, path):
        return self.nc(s, "PROPFIND", dav(s["uid"], path), headers={"Depth": "0"},
                       body=b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/></d:prop></d:propfind>').status == 207

    def free_name(self, s, path, taken=None):
        """path, or 'name (2).ext' if something's already called that."""
        folder, name = posixpath.split(path)
        stem, ext = posixpath.splitext(name)
        if ext and not stem:
            stem, ext = name, ""
        n, cand = 1, path
        while (taken is not None and cand.lower() in taken) or self.exists(s, cand):
            n += 1
            cand = posixpath.join(folder, f"{stem} ({n}){ext}")
        return cand

    def post_mkdir(self, s, q):
        b = self.body()
        path = clean(b.get("path"))
        if not name_ok(posixpath.basename(path)):
            return self.j({"error": "That can't be a folder's name."}, 400)
        if b.get("parents"):                          # a whole folder tree (from a dropped folder)
            cur = ""
            for part in path.strip("/").split("/"):
                cur += "/" + part
                a = self.nc(s, "MKCOL", dav(s["uid"], cur))
                if a.status not in (201, 405):
                    return self.fail(a, "Couldn't make that folder")
            return self.j({"path": path})
        if b.get("unique"):
            path = self.free_name(s, path)
        a = self.nc(s, "MKCOL", dav(s["uid"], path))
        if a.status == 405:
            return self.j({"error": f"There's already something called “{posixpath.basename(path)}” here."}, 409)
        if a.status != 201:
            return self.fail(a, "Couldn't make that folder")
        return self.j({"path": path, "name": posixpath.basename(path)})

    def post_move(self, s, q):
        """Move, copy or rename. items: [{from, to}] (to = the new full path), or paths + into (a folder).
        If something's already called that there, keeps both (adds a number), unless replace is set."""
        b = self.body()
        copy = bool(b.get("copy"))
        items = b.get("items") or [{"from": p, "to": posixpath.join(clean(b.get("into")), posixpath.basename(clean(p)))} for p in b.get("paths") or []]
        done, errors = [], []
        for it in items[:2000]:
            src, dst = clean(it.get("from")), clean(it.get("to"))
            if src == "/" or (src == dst and not copy):
                continue
            if not name_ok(posixpath.basename(dst)):
                errors.append("That can't be a name."); continue
            if (dst + "/").startswith(src + "/"):
                errors.append(f"Can't put “{posixpath.basename(src)}” inside itself."); continue
            if not b.get("replace") and (copy or dst.lower() != src.lower()):
                dst = self.free_name(s, dst)
            a = self.nc(s, "COPY" if copy else "MOVE", dav(s["uid"], src),
                        headers={"Destination": NC + dav(s["uid"], dst), "Overwrite": "T" if b.get("replace") else "F"}, timeout=1800)
            if a.status in (201, 204):
                done.append({"from": src, "to": dst})
            elif a.status == 412:
                errors.append(f"There's already something called “{posixpath.basename(dst)}” there.")
            elif a.status == 404:
                errors.append(f"“{posixpath.basename(src)}” isn't there any more.")
            elif a.status == 507:
                errors.append("There isn't enough space left.")
            else:
                errors.append(f"“{posixpath.basename(src)}” couldn't be {'copied' if copy else 'moved'} (Nextcloud said {a.status}).")
        return self.j({"done": done, "errors": errors[:5]})

    def post_delete(self, s, q):
        """To the Drive's bin (kept 30 days, and on every device). Returns what's needed to put them back."""
        b = self.body()
        gone, errors = [], []
        for p in b.get("paths") or []:
            p = clean(p)
            if p == "/":
                continue
            a = self.nc(s, "DELETE", dav(s["uid"], p))
            if a.status in (200, 204):
                gone.append(p)
            else:
                errors.append(f"“{posixpath.basename(p)}” couldn't be deleted ({a.status}).")
        bin_ids = []
        if gone:
            for i in self.bin_items(s):
                if "/" + i["orig"].strip("/") in gone:
                    bin_ids.append((i["orig"], i["deleted"], i["bin"]))
            newest = {}
            for orig, t, bid in bin_ids:
                if t >= newest.get(orig, (0, ""))[0]:
                    newest[orig] = (t, bid)
            bin_ids = [v[1] for v in newest.values()]
        return self.j({"done": gone, "bin": bin_ids, "errors": errors[:5]})

    def post_star(self, s, q):
        b = self.body()
        on = "1" if b.get("on") else "0"
        n = 0
        for p in b.get("paths") or []:
            a = self.nc(s, "PROPPATCH", dav(s["uid"], clean(p)), headers={"Content-Type": "text/xml"},
                        body=f'<d:propertyupdate xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"><d:set><d:prop><oc:favorite>{on}</oc:favorite></d:prop></d:set></d:propertyupdate>'.encode())
            n += a.status == 207
        return self.j({"done": n})

    # ---------- adding files: small ones in one go, big ones in pieces (so a dropped connection doesn't lose it all)
    def target(self, s, folder, name, conflict):
        folder, name = clean(folder), name_ok(name)
        if not name:
            raise ValueError("That can't be a file's name.")
        path = posixpath.join(folder, name)
        if conflict == "replace":
            return path
        if self.exists(s, path):
            if conflict == "skip":
                return None
            return self.free_name(s, path)
        return path

    def put_upload(self, s, q):
        n = int(self.headers.get("Content-Length") or 0)
        if n > SMALL_MAX:
            return self.j({"error": "Too big to send in one go."}, 413)
        path = self.target(s, q.get("folder"), q.get("name"), q.get("conflict") or "keep")
        if path is None:
            self.rfile.read(n)
            return self.j({"skipped": True})
        hdr = {"Content-Length": str(n), "Content-Type": "application/octet-stream"}
        if str(q.get("mtime") or "").isdigit():
            hdr["X-OC-Mtime"] = q["mtime"]              # keeps the file's own date
        a = self.nc(s, "PUT", dav(s["uid"], path), body=Limited(self.rfile, n), headers=hdr, timeout=3600)
        if a.status not in (201, 204):
            return self.fail(a, "Couldn't save that file")
        return self.j({"path": path, "name": posixpath.basename(path)})

    def post_upload_start(self, s, q):
        b = self.body()
        path = self.target(s, b.get("folder"), b.get("name"), b.get("conflict") or "keep")
        if path is None:
            return self.j({"skipped": True})
        up = uuid.uuid4().hex
        dest = NC + dav(s["uid"], path)
        a = self.nc(s, "MKCOL", f"/remote.php/dav/uploads/{urllib.parse.quote(s['uid'])}/hermes-{up}", headers={"Destination": dest})
        if a.status != 201:
            return self.fail(a, "Couldn't start sending that file")
        return self.j({"id": up, "path": path, "name": posixpath.basename(path)})

    def put_upload_chunk(self, s, q):
        up, part = re.sub(r"[^a-f0-9]", "", q.get("id") or ""), int(q.get("n") or 0)
        n = int(self.headers.get("Content-Length") or 0)
        if not up or not 1 <= part <= 10000 or n > CHUNK_MAX:
            return self.j({"error": "That didn't make sense."}, 400)
        dest = NC + dav(s["uid"], clean(q.get("path")))
        a = self.nc(s, "PUT", f"/remote.php/dav/uploads/{urllib.parse.quote(s['uid'])}/hermes-{up}/{part:05d}",
                    body=Limited(self.rfile, n), headers={"Content-Length": str(n), "Destination": dest,
                                                          "OC-Total-Length": str(q.get("total") or "")}, timeout=1800)
        if a.status not in (201, 204):
            return self.fail(a, "A piece of the file didn't arrive")
        return self.j({"ok": True})

    def post_upload_finish(self, s, q):
        b = self.body()
        up = re.sub(r"[^a-f0-9]", "", b.get("id") or "")
        path = clean(b.get("path"))
        hdr = {"Destination": NC + dav(s["uid"], path), "Overwrite": "T"}
        if str(b.get("total") or "").isdigit():
            hdr["OC-Total-Length"] = str(b["total"])
        if str(b.get("mtime") or "").isdigit():
            hdr["X-OC-Mtime"] = str(b["mtime"])
        a = self.nc(s, "MOVE", f"/remote.php/dav/uploads/{urllib.parse.quote(s['uid'])}/hermes-{up}/.file", headers=hdr, timeout=3600)
        if a.status not in (201, 204):
            return self.fail(a, "Couldn't put the file together")
        return self.j({"path": path, "name": posixpath.basename(path)})

    def post_upload_cancel(self, s, q):
        up = re.sub(r"[^a-f0-9]", "", self.body().get("id") or "")
        if up:
            self.nc(s, "DELETE", f"/remote.php/dav/uploads/{urllib.parse.quote(s['uid'])}/hermes-{up}")
        return self.j({"ok": True})

    def post_conflicts(self, s, q):
        """Which of these names are already in that folder (to ask before replacing anything)."""
        b = self.body()
        folder = clean(b.get("folder"))
        a = self.propfind(s, folder)
        if a.status == 404:
            return self.j({"taken": []})
        if a.status != 207:
            return self.fail(a, "Couldn't look in that folder")
        have = {i["name"].lower() for i in parse(a.body, s["uid"]) if i["path"] != folder}
        return self.j({"taken": [n for n in b.get("names") or [] if str(n).lower() in have]})

    # ---------- share links
    def link_of(self, sh):
        tok = sh.get("token") or ""
        base = PUBLIC or (sh.get("url") or "").split("/s/")[0]
        return {"id": sh.get("id"), "url": f"{base}/s/{tok}" if tok else sh.get("url"), "expires": (sh.get("expiration") or "")[:10],
                "password": bool(sh.get("password")), "upload": bool(int(sh.get("permissions") or 1) & 4)}

    def get_share(self, s, q):
        path = clean(q.get("path"))
        a = self.nc(s, "GET", "/ocs/v2.php/apps/files_sharing/api/v1/shares?format=json&path=" + urllib.parse.quote(path))
        if a.status == 404:
            return self.j({"links": []})
        if a.status != 200:
            return self.fail(a, "Couldn't look up sharing")
        links = [self.link_of(x) for x in a.json().get("ocs", {}).get("data") or [] if x.get("share_type") == 3]
        return self.j({"links": links, "public": bool(PUBLIC)})

    def post_share(self, s, q):
        b = self.body()
        form = {"path": clean(b.get("path")), "shareType": "3"}
        if b.get("expires") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", b["expires"]):
            form["expireDate"] = b["expires"]
        if b.get("password"):
            form["password"] = str(b["password"])[:200]
        a = self.nc(s, "POST", "/ocs/v2.php/apps/files_sharing/api/v1/shares?format=json", body=urllib.parse.urlencode(form).encode(),
                    headers={"Content-Type": "application/x-www-form-urlencoded"})
        if a.status != 200:
            msg = (a.json().get("ocs", {}).get("meta") or {}).get("message")
            return self.j({"error": msg or "Couldn't make a link."}, 400) if a.status in (400, 403) else self.fail(a, "Couldn't make a link")
        return self.j(self.link_of(a.json()["ocs"]["data"]))

    def put_share(self, s, q):
        b = self.body()
        sid = int(b.get("id") or 0)
        for key, val in (("expireDate", b.get("expires")), ("password", b.get("password")), ("permissions", b.get("permissions"))):
            if val is None:
                continue
            a = self.nc(s, "PUT", f"/ocs/v2.php/apps/files_sharing/api/v1/shares/{sid}?format=json",
                        body=urllib.parse.urlencode({key: str(val)}).encode(), headers={"Content-Type": "application/x-www-form-urlencoded"})
            if a.status != 200:
                msg = (a.json().get("ocs", {}).get("meta") or {}).get("message")
                return self.j({"error": msg or "Couldn't change the link."}, 400)
        a = self.nc(s, "GET", f"/ocs/v2.php/apps/files_sharing/api/v1/shares/{sid}?format=json")
        data = (a.json().get("ocs", {}).get("data") or [{}])
        return self.j(self.link_of(data[0] if isinstance(data, list) and data else {}))

    def delete_share(self, s, q):
        a = self.nc(s, "DELETE", f"/ocs/v2.php/apps/files_sharing/api/v1/shares/{int(q.get('id') or 0)}?format=json")
        if a.status != 200:
            return self.fail(a, "Couldn't stop sharing")
        return self.j({"ok": True})

    # ---------- the bin (Nextcloud's: the same on every device, kept 30 days)
    def bin_items(self, s):
        base = f"/remote.php/dav/trashbin/{s['uid']}/trash"
        a = self.nc(s, "PROPFIND", "/remote.php/dav/trashbin/" + urllib.parse.quote(s["uid"]) + "/trash", headers={"Depth": "1", "Content-Type": "text/xml"},
                    body=f'<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns" xmlns:nc="http://nextcloud.org/ns"><d:prop>{PROPS}<nc:trashbin-filename/><nc:trashbin-original-location/><nc:trashbin-deletion-time/></d:prop></d:propfind>'.encode())
        out = []
        for i in parse(a.body, s["uid"], base) if a.status == 207 else []:
            if i["path"] == "/":
                continue
            p = i["_prop"]
            out.append({**public(i), "bin": i["path"].strip("/"), "name": p.findtext("nc:trashbin-filename", i["name"], NS),
                        "orig": "/" + (p.findtext("nc:trashbin-original-location", "", NS) or "").strip("/"),
                        "deleted": int(p.findtext("nc:trashbin-deletion-time", "0", NS) or 0)})
        return sorted(out, key=lambda x: -x["deleted"])

    def get_bin(self, s, q):
        return self.j({"items": self.bin_items(s)})

    def post_bin_restore(self, s, q):
        done, errors = [], []
        u = urllib.parse.quote(s["uid"])
        for bid in self.body().get("ids") or []:
            bid = str(bid)
            if "/" in bid or bid in ("", ".", ".."):
                continue
            a = self.nc(s, "MOVE", f"/remote.php/dav/trashbin/{u}/trash/{urllib.parse.quote(bid)}",
                        headers={"Destination": f"{NC}/remote.php/dav/trashbin/{u}/restore/{urllib.parse.quote(bid)}"})
            (done.append(bid) if a.status in (201, 204) else errors.append(f"Couldn't put one back ({a.status})."))
        return self.j({"done": done, "errors": errors[:5]})

    def post_bin_delete(self, s, q):
        """Gone for good: one or more, or everything (all=1)."""
        b = self.body()
        u = urllib.parse.quote(s["uid"])
        if b.get("all"):
            a = self.nc(s, "DELETE", f"/remote.php/dav/trashbin/{u}/trash")
            return self.j({"ok": a.status in (200, 204)})
        n = 0
        for bid in b.get("ids") or []:
            bid = str(bid)
            if "/" in bid or bid in ("", ".", ".."):
                continue
            n += self.nc(s, "DELETE", f"/remote.php/dav/trashbin/{u}/trash/{urllib.parse.quote(bid)}").status in (200, 204)
        return self.j({"done": n})


class SignedOut(Exception):
    pass


class Limited:
    """Reads exactly n bytes of an upload, and no further (the connection may carry more)."""
    def __init__(self, f, n):
        self.f, self.left = f, n

    def read(self, size=-1):
        if self.left <= 0:
            return b""
        size = self.left if size < 0 else min(size, self.left)
        data = self.f.read(size)
        self.left -= len(data)
        return data


class Unseekable:
    """The browser connection, for writing a .zip straight into."""
    def __init__(self, f):
        self.f, self.n = f, 0

    def write(self, b):
        self.f.write(b)
        self.n += len(b)
        return len(b)

    def tell(self):
        return self.n

    def flush(self):
        self.f.flush()

    def seekable(self):
        return False


if __name__ == "__main__":
    setup_db()
    srv = ThreadingHTTPServer(("0.0.0.0" if os.environ.get("HERMES_ALL") else "127.0.0.1", PORT), Handler)
    srv.daemon_threads = True
    print(f"Hermes is up on http://localhost:{PORT}  (Nextcloud: {NC})", flush=True)
    srv.serve_forever()

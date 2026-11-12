#!/usr/bin/env python3
"""Athena: your letters, bills and scans, read and searchable. Mythstead's own documents app.

Documents dropped into the inbox (Olympus's "Drop letters, bills or scans", or <media>/inbox/documents)
or added here are read (every word, even on a photo of a letter), named, and filed as PDFs:

    <media>/documents/2025/2025-03-12 Octopus Energy - Bill, March 2025.pdf

Everything Athena knows about them (the words, who they're from, tags) is in <media>/documents/.athena/,
next to the documents, so a backup of the documents folder has all of it.

Sign in with your Mythstead account (the one for Olympus and Apollo).

Settings (environment variables):
  ATHENA_PORT     port to listen on                (default 8010)
  MEDIA_DIR       the media folder                 (default /srv/media)
  NAVIDROME_URL   checks Mythstead accounts        (default http://127.0.0.1:4533)
  JELLYFIN_URL    checks accounts if there's no Navidrome (default http://127.0.0.1:8096)
"""
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reader  # noqa: E402

PORT = int(os.environ.get("ATHENA_PORT", "8010"))
MEDIA = os.environ.get("MEDIA_DIR", "/srv/media").rstrip("/")
LIB = os.environ.get("ATHENA_DIR", os.path.join(MEDIA, "documents")).rstrip("/")
DROP = os.environ.get("ATHENA_INBOX", os.path.join(MEDIA, "inbox", "documents")).rstrip("/")
DATA = os.path.join(LIB, ".athena")
DB_PATH = os.path.join(DATA, "athena.db")
NAVIDROME = os.environ.get("NAVIDROME_URL", "http://127.0.0.1:4533").rstrip("/")
JELLYFIN = os.environ.get("JELLYFIN_URL", "http://127.0.0.1:8096").rstrip("/")
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
SETTLE = 8                                     # seconds a dropped file must sit still before it's read
TRASH_DAYS = 30
MAX_UPLOAD = 200 * 1024 * 1024

os.makedirs(DATA, exist_ok=True)
for d in ("thumbs", "pages", "originals", "trash", "work"):
    os.makedirs(os.path.join(DATA, d), exist_ok=True)


# ================================================================ the index
def db():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    return c


def setup_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS docs (
          id INTEGER PRIMARY KEY, title TEXT, sender TEXT DEFAULT '', kind TEXT DEFAULT 'Letter',
          date TEXT DEFAULT '', due TEXT DEFAULT '', amount TEXT DEFAULT '', paid INTEGER DEFAULT 0,
          tags TEXT DEFAULT '[]', notes TEXT DEFAULT '', file TEXT, original TEXT DEFAULT '', pages INTEGER DEFAULT 1,
          size INTEGER DEFAULT 0, sha TEXT UNIQUE, owner TEXT DEFAULT '', shared INTEGER DEFAULT 1,
          added REAL, problem TEXT DEFAULT '', deleted REAL);
        CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(title, sender, kind, tags, notes, body, tokenize='porter unicode61');
        CREATE TABLE IF NOT EXISTS senders (name TEXT PRIMARY KEY, marks TEXT DEFAULT '[]');
        CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user TEXT, admin INTEGER, expires REAL);
        CREATE TABLE IF NOT EXISTS prefs (user TEXT PRIMARY KEY, data TEXT DEFAULT '{}');
        """)


def row(d, full=False):
    out = {k: d[k] for k in ("id", "title", "sender", "kind", "date", "due", "amount", "paid", "pages", "size", "owner", "shared", "added", "problem")}
    out["tags"] = json.loads(d["tags"] or "[]")
    out["notes"] = d["notes"]
    out["paid"] = bool(d["paid"]); out["shared"] = bool(d["shared"])
    out["original"] = bool(d["original"])
    if full:
        out["file"] = d["file"]
    return out


def learned():
    with db() as c:
        return {r["name"]: json.loads(r["marks"] or "[]") for r in c.execute("SELECT * FROM senders")}


def remember_sender(name, text):
    if not name:
        return
    with db() as c:
        old = c.execute("SELECT marks FROM senders WHERE name=?", (name,)).fetchone()
        marks = set(json.loads(old["marks"]) if old else []) | set(reader.marks_of(text, name))
        c.execute("INSERT OR REPLACE INTO senders (name, marks) VALUES (?, ?)", (name, json.dumps(sorted(marks)[:40])))


def body_of(doc_id):
    with db() as c:
        r = c.execute("SELECT body FROM words WHERE rowid=?", (doc_id,)).fetchone()
    return r["body"] if r else ""


def index(c, doc_id, d, body=None):
    if body is None:
        r = c.execute("SELECT body FROM words WHERE rowid=?", (doc_id,)).fetchone()
        body = r["body"] if r else ""
    c.execute("DELETE FROM words WHERE rowid=?", (doc_id,))
    c.execute("INSERT INTO words (rowid, title, sender, kind, tags, notes, body) VALUES (?,?,?,?,?,?,?)",
              (doc_id, d["title"], d["sender"], d["kind"], " ".join(json.loads(d["tags"] or "[]")), d["notes"], body))


# ================================================================ where files go
def safe(name, fallback="Document"):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(name or "")).strip(" .")
    return re.sub(r"\s{2,}", " ", name)[:90] or fallback


def file_name(d):
    date = d.get("date") or dt.date.fromtimestamp(d.get("added") or time.time()).isoformat()
    year = date[:4]
    who = f"{safe(d['sender'])} - " if d.get("sender") else ""
    return os.path.join(year, f"{date} {who}{safe(d['title'])}.pdf")


def place(src, rel, keep=None):
    """Move a file into the library at rel (or rel with a number if that's taken). Returns the rel path used."""
    base, ext = os.path.splitext(rel)
    n, final = 1, rel
    while os.path.exists(os.path.join(LIB, final)) and os.path.realpath(os.path.join(LIB, final)) != os.path.realpath(keep or ""):
        n += 1
        final = f"{base} ({n}){ext}"
    os.makedirs(os.path.dirname(os.path.join(LIB, final)), exist_ok=True)
    shutil.move(src, os.path.join(LIB, final))
    return final


def tidy_empty(folder):
    while folder.startswith(LIB + os.sep) and folder != LIB:
        try:
            os.rmdir(folder)
        except OSError:
            return
        folder = os.path.dirname(folder)


# ================================================================ reading new documents
ACTIVITY = []                 # what's happened lately: shown in the app ("Reading…", "Added", "Already have")
NOW_READING = {}
LOCK = threading.Lock()


def note(kind, text, doc=None):
    with LOCK:
        ACTIVITY.insert(0, {"at": time.time(), "kind": kind, "text": text, "doc": doc})
        del ACTIVITY[40:]


def sha_of(paths):
    h = hashlib.sha256()
    for p in paths:
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def add(sources, label, owner="", shared=True, meta=None, already_read=False):
    """Read and file one document made of `sources` (a PDF, or photos of its pages).
    meta: details already known (from Paperless, say): title, sender, kind, date, tags, body.
    Returns (doc id or None, message)."""
    sha = sha_of(sources)
    with db() as c:
        dup = c.execute("SELECT id, title, deleted FROM docs WHERE sha=?", (sha,)).fetchone()
    if dup and not dup["deleted"]:
        return dup["id"], f"Already have it: {dup['title']}"
    work = tempfile.mkdtemp(dir=os.path.join(DATA, "work"))
    NOW_READING[work] = label
    try:
        joined = os.path.join(work, "in.pdf")
        problem = reader.to_pdf(sources, joined, work)
        if problem:
            return None, f"{label}: {problem}"
        out = os.path.join(work, "out.pdf")
        warn = None
        if already_read:
            shutil.copyfile(joined, out)
        else:
            warn = reader.read_pdf(joined, out)
        body = (meta or {}).get("body") or reader.text_of(out)
        guess = reader.details(body, learned())
        d = {**guess, **{k: v for k, v in (meta or {}).items() if k in ("title", "sender", "kind", "date", "due", "amount") and v}}
        if meta and meta.get("title") and not meta.get("kind"):
            d["kind"] = guess["kind"]
        tags = sorted(set((meta or {}).get("tags") or []))
        d.update({"tags": json.dumps(tags), "notes": "", "added": (meta or {}).get("added") or time.time()})
        rel = place(out, file_name(d))
        original = ""
        if not (len(sources) == 1 and sources[0].lower().endswith(".pdf") and already_read):
            # keep what you gave it (the photos, or the PDF before its words were added), out of the way
            keep = os.path.join(DATA, "originals", sha[:16] + (os.path.splitext(sources[0])[1].lower() if len(sources) == 1 else ".pdf"))
            if len(sources) == 1:
                shutil.copyfile(sources[0], keep)
            else:
                shutil.copyfile(joined, keep)
            original = os.path.relpath(keep, LIB)
        full = os.path.join(LIB, rel)
        with db() as c:
            if dup:                                               # it was in the bin: this brings it back as new
                c.execute("DELETE FROM docs WHERE id=?", (dup["id"],)); c.execute("DELETE FROM words WHERE rowid=?", (dup["id"],))
            cur = c.execute("""INSERT INTO docs (title, sender, kind, date, due, amount, tags, notes, file, original, pages, size, sha,
                               owner, shared, added, problem) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (d["title"], d["sender"], d["kind"], d["date"], d.get("due", ""), d.get("amount", ""), d["tags"], "",
                             rel, original, reader.pages_of(full), os.path.getsize(full), sha, owner, 1 if shared else 0,
                             d["added"], warn or ""))
            doc_id = cur.lastrowid
            index(c, doc_id, d, body)
        reader.picture(full, 1, os.path.join(DATA, "thumbs", f"{doc_id}.jpg"), 480)
        if meta and meta.get("sender"):
            remember_sender(meta["sender"], body)
        return doc_id, f"Added {d['title']}" + (f" from {d['sender']}" if d["sender"] else "") + (f" ({warn})" if warn else "")
    except Exception as e:
        return None, f"{label}: couldn't be read ({str(e)[:120]})"
    finally:
        NOW_READING.pop(work, None)
        shutil.rmtree(work, ignore_errors=True)


def settled(p):
    try:
        return time.time() - os.path.getmtime(p) > SETTLE
    except OSError:
        return False


def drop_items():
    """What's waiting in the inbox: single files, or a folder of photos sent as one document (a scan)."""
    items = []
    if not os.path.isdir(DROP):
        return items
    for root, dirs, files in os.walk(DROP):
        dirs[:] = [x for x in dirs if not x.startswith(".") or x.startswith(".scan-")]
        if os.path.basename(root).startswith(".scan-"):
            if "done" in files:
                pages = sorted(os.path.join(root, f) for f in files if os.path.splitext(f)[1].lower() in reader.IMAGES | reader.PDF)
                if pages and all(settled(p) for p in pages):
                    items.append(("scan", root, pages))
            dirs[:] = []
            continue
        for f in sorted(files):
            p = os.path.join(root, f)
            if f.startswith(".") or f.endswith(".athena.json") or not settled(p):
                continue
            items.append(("file", p, [p]))
    return items


def worker():
    while True:
        try:
            for kind, where, sources in drop_items():
                info = {}
                side = where + ".athena.json" if kind == "file" else os.path.join(where, "info.json")
                try:
                    info = json.load(open(side))
                except (OSError, ValueError):
                    pass
                label = info.get("name") or os.path.basename(where if kind == "file" else sources[0])
                doc_id, msg = add(sources, label, info.get("owner", ""), info.get("shared", True))
                if doc_id:                                        # filed (or one we already have): out of the inbox
                    for x in sources:
                        try: os.remove(x)
                        except OSError: pass
                    if kind == "scan":
                        shutil.rmtree(where, ignore_errors=True)
                elif kind == "file" and os.path.exists(where):
                    # couldn't read it: set it aside (so it isn't tried every few seconds); the app says why
                    aside = os.path.join(DROP, ".not-read")
                    os.makedirs(aside, exist_ok=True)
                    try: shutil.move(where, os.path.join(aside, os.path.basename(where)))
                    except OSError: pass
                elif kind == "scan":
                    aside = os.path.join(DROP, ".not-read")
                    os.makedirs(aside, exist_ok=True)
                    try: shutil.move(where, os.path.join(aside, "scan " + os.path.basename(where)[6:]))
                    except OSError: pass
                if kind == "file":
                    try: os.remove(side)
                    except OSError: pass
                    tidy_inbox(os.path.dirname(where))
                note("added" if doc_id and msg.startswith("Added") else "same" if doc_id else "problem", msg, doc_id)
            empty_bin()
        except Exception as e:
            note("problem", f"Reading new documents stopped for a moment: {str(e)[:120]}")
        time.sleep(5)


def tidy_inbox(folder):
    while folder.startswith(DROP + os.sep):
        try:
            os.rmdir(folder)
        except OSError:
            return
        folder = os.path.dirname(folder)


def empty_bin():
    """Documents in the bin for more than 30 days go for good."""
    cutoff = time.time() - TRASH_DAYS * 86400
    with db() as c:
        old = c.execute("SELECT * FROM docs WHERE deleted IS NOT NULL AND deleted < ?", (cutoff,)).fetchall()
        for d in old:
            for p in (os.path.join(DATA, "trash", f"{d['id']}.pdf"), os.path.join(LIB, d["original"]) if d["original"] else ""):
                if p:
                    try: os.remove(p)
                    except OSError: pass
            c.execute("DELETE FROM docs WHERE id=?", (d["id"],)); c.execute("DELETE FROM words WHERE rowid=?", (d["id"],))


# ================================================================ accounts (your Mythstead account)
TRIES = {}


def check_account(user, password):
    """(ok, admin): asks Navidrome (Mythstead's accounts), or Jellyfin when there's no Navidrome."""
    salt = secrets.token_hex(6)
    tok = hashlib.md5((password + salt).encode()).hexdigest()
    q = urllib.parse.urlencode({"u": user, "t": tok, "s": salt, "v": "1.16.1", "c": "athena", "f": "json", "username": user})
    try:
        with urllib.request.urlopen(f"{NAVIDROME}/rest/getUser.view?{q}", timeout=10) as r:
            resp = json.load(r).get("subsonic-response", {})
        if resp.get("status") == "ok":
            return True, bool(resp.get("user", {}).get("adminRole"))
        if (resp.get("error") or {}).get("code") in (40, 41):
            return False, False
    except Exception:
        pass
    try:
        body = json.dumps({"Username": user, "Pw": password}).encode()
        req = urllib.request.Request(f"{JELLYFIN}/Users/AuthenticateByName", data=body, headers={
            "Content-Type": "application/json",
            "Authorization": 'MediaBrowser Client="Athena", Device="Server", DeviceId="athena", Version="1.0"'})
        with urllib.request.urlopen(req, timeout=10) as r:
            u = json.load(r).get("User") or {}
        return True, bool((u.get("Policy") or {}).get("IsAdministrator"))
    except Exception:
        return False, False


def session_of(handler):
    cookie = handler.headers.get("Cookie") or ""
    m = re.search(r"(?:^|;\s*)athena=([A-Za-z0-9_-]{20,})", cookie)
    tok = m.group(1) if m else (handler.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
    if not tok:
        return None
    with db() as c:
        s = c.execute("SELECT * FROM sessions WHERE token=? AND expires > ?", (tok, time.time())).fetchone()
    return {"user": s["user"], "admin": bool(s["admin"]), "token": tok} if s else None


def can_see(sess, d):
    return sess["admin"] or d["shared"] or d["owner"] == sess["user"]


# ================================================================ the web server
class Handler(SimpleHTTPRequestHandler):
    server_version = "Athena"

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=WEB, **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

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

    def body(self, limit=1_000_000):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            raise ValueError("too big")
        raw = self.rfile.read(n) if n else b""
        return json.loads(raw or b"{}")

    def file_out(self, path, ctype, name=None, inline=True, cache=False):
        try:
            size = os.path.getsize(path)
            f = open(path, "rb")
        except OSError:
            return self.j({"error": "That file isn't on the PC any more."}, 404)
        with f:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", "private, max-age=86400" if cache else "no-store")
            if name:
                q = urllib.parse.quote(name)
                self.send_header("Content-Disposition", f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{q}")
            self.end_headers()
            try:
                shutil.copyfileobj(f, self.wfile)
            except (BrokenPipeError, ConnectionResetError):
                pass

    # ---------- routing
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        if not u.path.startswith("/api/"):
            return super().do_GET()
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        sess = session_of(self)
        if u.path == "/api/me":
            return self.j({"user": sess["user"], "admin": sess["admin"]} if sess else {"user": None})
        if u.path == "/api/health":
            return self.j({"ok": True})
        if not sess:
            return self.j({"error": "Sign in first."}, 401)
        m = re.fullmatch(r"/api/docs/(\d+)(?:/(file|original|thumb|page/(\d+)))?", u.path)
        if m:
            return self.doc_get(sess, int(m.group(1)), m.group(2), int(m.group(3) or 0), q)
        if u.path == "/api/docs":
            return self.j(search(sess, q))
        if u.path == "/api/home":
            return self.j(home(sess))
        if u.path == "/api/facets":
            return self.j(facets(sess))
        if u.path == "/api/activity":
            with LOCK:
                act = [a for a in ACTIVITY if time.time() - a["at"] < 3600][:20]
            pending = len(drop_items())
            return self.j({"reading": list(NOW_READING.values()), "waiting": pending, "recent": act,
                           "not_read": sorted(os.listdir(os.path.join(DROP, ".not-read"))) if os.path.isdir(os.path.join(DROP, ".not-read")) else []})
        if u.path == "/api/bin":
            with db() as c:
                rows = c.execute("SELECT * FROM docs WHERE deleted IS NOT NULL ORDER BY deleted DESC").fetchall()
            return self.j({"docs": [row(d) for d in rows if can_see(sess, d)]})
        return self.j({"error": "Not found"}, 404)

    def do_POST(self):
        u = urllib.parse.urlsplit(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.path == "/api/login":
            return self.login()
        sess = session_of(self)
        if not sess:
            return self.j({"error": "Sign in first."}, 401)
        if u.path == "/api/logout":
            with db() as c:
                c.execute("DELETE FROM sessions WHERE token=?", (sess["token"],))
            return self.j({"ok": True}, headers={"Set-Cookie": "athena=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"})
        if u.path == "/api/upload":
            return self.upload(sess, q)
        m = re.fullmatch(r"/api/docs/(\d+)/(restore|reread)", u.path)
        if m:
            return self.doc_action(sess, int(m.group(1)), m.group(2))
        return self.j({"error": "Not found"}, 404)

    def do_PATCH(self):
        sess = session_of(self)
        if not sess:
            return self.j({"error": "Sign in first."}, 401)
        m = re.fullmatch(r"/api/docs/(\d+)", urllib.parse.urlsplit(self.path).path)
        if not m:
            return self.j({"error": "Not found"}, 404)
        try:
            change = self.body()
        except ValueError:
            return self.j({"error": "That didn't make sense."}, 400)
        return self.j(*edit(sess, int(m.group(1)), change))

    def do_DELETE(self):
        sess = session_of(self)
        if not sess:
            return self.j({"error": "Sign in first."}, 401)
        u = urllib.parse.urlsplit(self.path)
        m = re.fullmatch(r"/api/docs/(\d+)", u.path)
        if not m:
            return self.j({"error": "Not found"}, 404)
        forever = "forever=1" in (u.query or "")
        return self.j(*remove(sess, int(m.group(1)), forever))

    # ---------- signing in
    def login(self):
        ip = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()
        now = time.time()
        TRIES[ip] = [t for t in TRIES.get(ip, []) if now - t < 300]
        if len(TRIES[ip]) >= 8:
            return self.j({"error": "Too many tries. Wait five minutes, then try again."}, 429)
        try:
            b = self.body(10_000)
            user, pw = str(b.get("username", "")).strip()[:100], str(b.get("password", ""))[:200]
        except ValueError:
            return self.j({"error": "That didn't make sense."}, 400)
        ok, admin = check_account(user, pw) if user and pw else (False, False)
        if not ok:
            TRIES[ip].append(now)
            return self.j({"error": "That username or password isn't right."}, 401)
        tok = secrets.token_urlsafe(32)
        with db() as c:
            c.execute("DELETE FROM sessions WHERE expires < ?", (now,))
            c.execute("INSERT INTO sessions VALUES (?,?,?,?)", (tok, user, 1 if admin else 0, now + 30 * 86400))
        return self.j({"user": user, "admin": admin},
                      headers={"Set-Cookie": f"athena={tok}; Path=/; Max-Age={30 * 86400}; HttpOnly; SameSite=Lax"})

    # ---------- adding documents (from the app: a file, or a phone scan of several pages)
    def upload(self, sess, q):
        n = int(self.headers.get("Content-Length") or 0)
        name = os.path.basename(str(q.get("name") or "document.pdf"))[:150] or "document.pdf"
        ext = os.path.splitext(name)[1].lower()
        if not n or n > MAX_UPLOAD:
            return self.j({"error": "That file is empty or over 200 MB."}, 400)
        if ext not in reader.IMAGES | reader.PDF:
            return self.j({"error": "Athena reads PDFs and photos of pages."}, 400)
        scan = re.sub(r"[^A-Za-z0-9]", "", str(q.get("scan") or ""))[:32]
        shared = q.get("shared", "1") != "0"
        info = {"owner": sess["user"], "shared": shared, "name": q.get("title") or name}
        if scan:
            folder = os.path.join(DROP, f".scan-{scan}")
            os.makedirs(folder, exist_ok=True)
            dest = os.path.join(folder, f"{int(q.get('page') or 0):03d}{ext}")
        else:
            os.makedirs(DROP, exist_ok=True)
            dest = os.path.join(DROP, f"{int(time.time() * 1000)}-{safe(os.path.splitext(name)[0], 'document')}{ext}")
        tmp = dest + ".part"
        left = n
        with open(tmp, "wb") as f:
            while left > 0:
                chunk = self.rfile.read(min(1 << 20, left))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        if left:
            os.remove(tmp)
            return self.j({"error": "The upload was cut off. Try again."}, 400)
        # written in full: give it its details, then let the reader have it
        if scan:
            json.dump(info, open(os.path.join(os.path.dirname(dest), "info.json"), "w"))
        else:
            json.dump(info, open(dest + ".athena.json", "w"))
        os.replace(tmp, dest)
        if scan and q.get("last") == "1":
            open(os.path.join(os.path.dirname(dest), "done"), "w").close()
        return self.j({"ok": True})

    # ---------- one document
    def doc_get(self, sess, doc_id, what, page, q):
        with db() as c:
            d = c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()
        if not d or not can_see(sess, d):
            return self.j({"error": "That document isn't here."}, 404)
        full = os.path.join(LIB, d["file"]) if not d["deleted"] else os.path.join(DATA, "trash", f"{doc_id}.pdf")
        nice = os.path.basename(d["file"])
        if what is None:
            out = row(d)
            out["text"] = body_of(doc_id)[:60000]
            out["path"] = d["file"]
            with db() as c:
                same = c.execute("SELECT * FROM docs WHERE sender=? AND sender!='' AND id!=? AND deleted IS NULL ORDER BY date DESC LIMIT 12",
                                 (d["sender"], doc_id)).fetchall()
            out["related"] = [row(x) for x in same if can_see(sess, x)]
            return self.j(out)
        if what == "file":
            return self.file_out(full, "application/pdf", nice, inline=q.get("download") != "1")
        if what == "original":
            if not d["original"]:
                return self.file_out(full, "application/pdf", nice, inline=False)
            p = os.path.join(LIB, d["original"])
            ext = os.path.splitext(p)[1].lower()
            types = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
                     ".tif": "image/tiff", ".tiff": "image/tiff", ".heic": "image/heic"}
            return self.file_out(p, types.get(ext, "application/octet-stream"), os.path.splitext(nice)[0] + " (as added)" + ext, inline=False)
        if what == "thumb":
            t = os.path.join(DATA, "thumbs", f"{doc_id}.jpg")
            if not os.path.exists(t):
                reader.picture(full, 1, t, 480)
            return self.file_out(t, "image/jpeg", cache=True)
        # a page as a picture (phones can't show PDFs inside a page)
        width = 1600 if q.get("w") == "big" else 900
        if not 1 <= page <= max(1, d["pages"]):
            return self.j({"error": "No such page."}, 404)
        p = os.path.join(DATA, "pages", f"{doc_id}-{page}-{width}.jpg")
        if not os.path.exists(p) and not reader.picture(full, page, p, width):
            return self.j({"error": "Couldn't show that page."}, 500)
        return self.file_out(p, "image/jpeg", cache=True)

    def doc_action(self, sess, doc_id, action):
        with db() as c:
            d = c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()
        if not d or not can_see(sess, d):
            return self.j({"error": "That document isn't here."}, 404)
        if action == "restore":
            if not d["deleted"]:
                return self.j({"ok": True})
            rel = place(os.path.join(DATA, "trash", f"{doc_id}.pdf"), d["file"])
            with db() as c:
                c.execute("UPDATE docs SET deleted=NULL, file=? WHERE id=?", (rel, doc_id))
            return self.j({"ok": True})
        # read again: the words, and the guesses (keeps what you've set yourself)
        full = os.path.join(LIB, d["file"])
        work = tempfile.mkdtemp(dir=os.path.join(DATA, "work"))
        try:
            out = os.path.join(work, "out.pdf")
            src = os.path.join(LIB, d["original"]) if d["original"] and d["original"].endswith(".pdf") else full
            warn = reader.read_pdf(src, out)
            body = reader.text_of(out)
            shutil.move(out, full)
            with db() as c:
                c.execute("UPDATE docs SET problem=?, pages=?, size=? WHERE id=?", (warn or "", reader.pages_of(full), os.path.getsize(full), doc_id))
                index(c, doc_id, dict(c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()), body)
            for f in os.listdir(os.path.join(DATA, "pages")):
                if f.startswith(f"{doc_id}-"):
                    os.remove(os.path.join(DATA, "pages", f))
            reader.picture(full, 1, os.path.join(DATA, "thumbs", f"{doc_id}.jpg"), 480)
            return self.j({"ok": True, "problem": warn or ""})
        finally:
            shutil.rmtree(work, ignore_errors=True)


# ================================================================ finding documents
SORTS = {"date": "date DESC, added DESC", "added": "added DESC", "title": "title COLLATE NOCASE", "sender": "sender COLLATE NOCASE, date DESC",
         "due": "CASE WHEN due='' THEN 1 ELSE 0 END, due"}


def visible(sess):
    return ("1=1", ()) if sess["admin"] else ("(shared=1 OR owner=?)", (sess["user"],))


def fts_query(text):
    words = re.findall(r"[\w£.'-]+", text.lower())[:12]
    return " ".join(f'"{w.replace(chr(34), "")}"*' for w in words if w)


def search(sess, q):
    where, args = ["deleted IS NULL"], []
    v, va = visible(sess); where.append(v); args += va
    for key, col in (("sender", "sender"), ("kind", "kind")):
        if q.get(key):
            where.append(f"{col}=?"); args.append(q[key])
    if q.get("year"):
        where.append("substr(date,1,4)=?"); args.append(q["year"][:4])
    if q.get("tag"):
        where.append("EXISTS (SELECT 1 FROM json_each(docs.tags) WHERE value=?)"); args.append(q["tag"])
    if q.get("unpaid"):
        where.append("paid=0 AND (due!='' OR kind IN ('Bill','Council tax'))")
    text = (q.get("q") or "").strip()
    order = SORTS.get(q.get("sort") or "date", SORTS["date"])
    limit, offset = min(int(q.get("limit") or 60), 200), int(q.get("offset") or 0)
    with db() as c:
        if text:
            fq = fts_query(text)
            if not fq:
                return {"total": 0, "docs": []}
            sql = (f"SELECT docs.*, snippet(words, 5, '[[', ']]', ' … ', 18) AS snip, bm25(words, 8, 6, 3, 4, 2, 1) AS rank "
                   f"FROM words JOIN docs ON docs.id = words.rowid WHERE words MATCH ? AND {' AND '.join(where)}")
            rows = c.execute(sql + (" ORDER BY rank" if not q.get("sort") else f" ORDER BY {order}"), [fq] + args).fetchall()
        else:
            rows = c.execute(f"SELECT * FROM docs WHERE {' AND '.join(where)} ORDER BY {order}", args).fetchall()
    out = []
    for d in rows[offset:offset + limit]:
        r = row(d)
        if text:
            r["snippet"] = d["snip"]
        out.append(r)
    return {"total": len(rows), "docs": out}


def home(sess):
    v, va = visible(sess)
    today = dt.date.today()
    with db() as c:
        recent = c.execute(f"SELECT * FROM docs WHERE deleted IS NULL AND {v} ORDER BY added DESC LIMIT 12", va).fetchall()
        due = c.execute(f"""SELECT * FROM docs WHERE deleted IS NULL AND {v} AND paid=0 AND due!='' AND due >= ? AND due <= ?
                            ORDER BY due LIMIT 12""", (*va, (today - dt.timedelta(days=14)).isoformat(), (today + dt.timedelta(days=45)).isoformat())).fetchall()
        n = c.execute(f"SELECT COUNT(*) FROM docs WHERE deleted IS NULL AND {v}", va).fetchone()[0]
        month = c.execute(f"SELECT COUNT(*) FROM docs WHERE deleted IS NULL AND {v} AND added > ?", (*va, time.time() - 30 * 86400)).fetchone()[0]
    return {"recent": [row(d) for d in recent], "due": [row(d) for d in due], "count": n, "this_month": month}


def facets(sess):
    v, va = visible(sess)
    with db() as c:
        base = f"FROM docs WHERE deleted IS NULL AND {v}"
        senders = [{"name": r[0], "n": r[1]} for r in c.execute(f"SELECT sender, COUNT(*) {base} AND sender!='' GROUP BY sender ORDER BY COUNT(*) DESC, sender", va)]
        kinds = [{"name": r[0], "n": r[1]} for r in c.execute(f"SELECT kind, COUNT(*) {base} GROUP BY kind ORDER BY COUNT(*) DESC", va)]
        years = [r[0] for r in c.execute(f"SELECT DISTINCT substr(date,1,4) {base} AND date!='' ORDER BY 1 DESC", va)]
        tags = [{"name": r[0], "n": r[1]} for r in c.execute(
            f"SELECT value, COUNT(*) FROM docs, json_each(docs.tags) WHERE deleted IS NULL AND {v} GROUP BY value ORDER BY COUNT(*) DESC", va)]
        bin_n = c.execute(f"SELECT COUNT(*) FROM docs WHERE deleted IS NOT NULL AND {v}", va).fetchone()[0]
    return {"senders": senders, "kinds": kinds, "years": years, "tags": tags, "bin": bin_n,
            "all_kinds": [k for k, _ in reader.KINDS] + ["Letter", "Other"]}


def edit(sess, doc_id, change):
    with db() as c:
        d = c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()
    if not d or d["deleted"] or not can_see(sess, d):
        return {"error": "That document isn't here."}, 404
    new = dict(d)
    for k in ("title", "sender", "kind", "notes"):
        if k in change:
            new[k] = str(change[k] or "").strip()[:300 if k != "notes" else 5000]
    for k in ("date", "due"):
        if k in change:
            v = str(change[k] or "").strip()
            if v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                return {"error": "Dates look like 2025-03-12."}, 400
            new[k] = v
    if "amount" in change:
        new["amount"] = str(change["amount"] or "").strip()[:30]
    if "paid" in change:
        new["paid"] = 1 if change["paid"] else 0
    if "tags" in change:
        tags = sorted({str(t).strip()[:40] for t in (change["tags"] or []) if str(t).strip()})[:30]
        new["tags"] = json.dumps(tags)
    if "shared" in change and (sess["admin"] or d["owner"] == sess["user"]):
        new["shared"] = 1 if change["shared"] else 0
    if not new["title"]:
        return {"error": "Give it a name."}, 400
    # its file is named after its details: rename it to match
    want = file_name(new)
    rel = d["file"]
    if os.path.dirname(want) != os.path.dirname(d["file"]) or os.path.splitext(os.path.basename(want))[0] not in os.path.basename(d["file"]):
        rel = place(os.path.join(LIB, d["file"]), want, keep=os.path.join(LIB, d["file"]))
        tidy_empty(os.path.dirname(os.path.join(LIB, d["file"])))
    new["file"] = rel
    with db() as c:
        c.execute("""UPDATE docs SET title=?, sender=?, kind=?, date=?, due=?, amount=?, paid=?, tags=?, notes=?, shared=?, file=?
                     WHERE id=?""", (new["title"], new["sender"], new["kind"], new["date"], new["due"], new["amount"], new["paid"],
                                     new["tags"], new["notes"], new["shared"], rel, doc_id))
        index(c, doc_id, new)
    if "sender" in change and new["sender"] and new["sender"] != d["sender"]:
        remember_sender(new["sender"], body_of(doc_id))           # next time, letters like this are from them
    with db() as c:
        return row(c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()), 200


def remove(sess, doc_id, forever=False):
    with db() as c:
        d = c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()
    if not d or not can_see(sess, d):
        return {"error": "That document isn't here."}, 404
    if not (sess["admin"] or d["owner"] == sess["user"]):
        return {"error": "Only the person who added it, or the main account, can delete it."}, 403
    trash = os.path.join(DATA, "trash", f"{doc_id}.pdf")
    if d["deleted"] or forever:
        gone = [trash if d["deleted"] else os.path.join(LIB, d["file"])]
        if d["original"]:
            gone.append(os.path.join(LIB, d["original"]))
        for p in gone:
            try: os.remove(p)
            except OSError: pass
        if not d["deleted"]:
            tidy_empty(os.path.dirname(os.path.join(LIB, d["file"])))
        with db() as c:
            c.execute("DELETE FROM docs WHERE id=?", (doc_id,)); c.execute("DELETE FROM words WHERE rowid=?", (doc_id,))
        return {"ok": True, "gone": True}, 200
    shutil.move(os.path.join(LIB, d["file"]), trash)
    tidy_empty(os.path.dirname(os.path.join(LIB, d["file"])))
    with db() as c:
        c.execute("UPDATE docs SET deleted=? WHERE id=?", (time.time(), doc_id))
    return {"ok": True, "days": TRASH_DAYS}, 200


# ================================================================ bringing documents across from Paperless-ngx
def import_paperless(export):
    """Every document in a Paperless-ngx export (document_exporter), with its title, who it's from, its type,
    tags, date, notes and the words Paperless read. Safe to run again: ones already here are skipped."""
    manifest = json.load(open(os.path.join(export, "manifest.json")))
    by = {}
    for o in manifest:
        by.setdefault(o.get("model"), {})[o.get("pk")] = o
    name = lambda model, pk: ((by.get(model, {}).get(pk) or {}).get("fields") or {}).get("name", "") if pk else ""
    users = {pk: (o.get("fields") or {}).get("username", "") for pk, o in by.get("auth.user", {}).items()}
    notes = {}
    for o in by.get("documents.note", {}).values():
        f = o.get("fields") or {}
        if f.get("note"):
            notes.setdefault(f.get("document"), []).append(f["note"])
    docs = list(by.get("documents.document", {}).values())
    added = same = failed = 0
    print(f"{len(docs)} documents to bring across", flush=True)
    for i, o in enumerate(docs, 1):
        f = o.get("fields") or {}
        arch = o.get("__exported_archive_name__")
        orig = o.get("__exported_file_name__")
        src = os.path.join(export, arch) if arch and os.path.exists(os.path.join(export, arch)) else os.path.join(export, orig or "")
        if not os.path.isfile(src):
            failed += 1; print(f"  ✗ {f.get('title')}: its file wasn't in the export", flush=True); continue
        created = str(f.get("created") or "")[:10]
        try:
            when = dt.datetime.fromisoformat(str(f.get("added")).replace("Z", "+00:00")).timestamp()
        except (ValueError, TypeError):
            when = time.time()
        meta = {"title": f.get("title") or os.path.splitext(os.path.basename(orig or src))[0],
                "sender": name("documents.correspondent", f.get("correspondent")),
                "kind": name("documents.documenttype", f.get("document_type")),
                "date": created if re.fullmatch(r"\d{4}-\d{2}-\d{2}", created) else "",
                "tags": [name("documents.tag", t) for t in f.get("tags") or [] if name("documents.tag", t)],
                "body": f.get("content") or "", "added": when}
        pdf_ready = src.lower().endswith(".pdf") and (arch or (f.get("content") or "").strip())
        doc_id, msg = add([src], meta["title"], users.get(f.get("owner"), ""), True, meta, already_read=bool(pdf_ready))
        if doc_id and msg.startswith("Already"):
            same += 1
        elif doc_id:
            added += 1
            if notes.get(o.get("pk")):
                with db() as c:
                    c.execute("UPDATE docs SET notes=? WHERE id=?", ("\n\n".join(notes[o["pk"]])[:5000], doc_id))
                    index(c, doc_id, dict(c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()))
        else:
            failed += 1
            print(f"  ✗ {msg}", flush=True)
        if i % 25 == 0:
            print(f"  … {i} of {len(docs)}", flush=True)
    print(f"Brought across {added}" + (f", {same} already here" if same else "") + (f", {failed} couldn't be" if failed else ""), flush=True)
    return failed == 0


def backup_copy():
    """A consistent copy of the index for the nightly backup (the live one can be mid-change)."""
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(os.path.join(DATA, "athena-backup.db"))
    with dst:
        src.backup(dst)
    src.close(); dst.close()


if __name__ == "__main__":
    setup_db()
    if len(sys.argv) > 2 and sys.argv[1] == "--import-paperless":
        sys.exit(0 if import_paperless(sys.argv[2]) else 1)
    if len(sys.argv) > 1 and sys.argv[1] == "--backup-copy":
        backup_copy(); sys.exit(0)
    threading.Thread(target=worker, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0" if os.environ.get("ATHENA_ALL") else "127.0.0.1", PORT), Handler)
    srv.daemon_threads = True
    print(f"Athena is up on http://localhost:{PORT}  (documents: {LIB}, inbox: {DROP})", flush=True)
    srv.serve_forever()

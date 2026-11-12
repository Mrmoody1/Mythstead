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


def _db_path():
    """The index lives next to the documents, except on a Windows drive seen from WSL (/mnt/c, /mnt/d…): SQLite
    can't lock files reliably there, so it lives in ~/.mythstead/athena and a nightly copy goes next to the documents."""
    if os.environ.get("ATHENA_DB"):
        return os.environ["ATHENA_DB"]
    on_windows_drive = re.match(r"^/mnt/[a-z]/", LIB + "/") and "microsoft" in open("/proc/sys/kernel/osrelease").read().lower() \
        if os.path.exists("/proc/sys/kernel/osrelease") else False
    if not on_windows_drive:
        return os.path.join(DATA, "athena.db")
    home = os.path.expanduser("~/.mythstead/athena")
    os.makedirs(home, exist_ok=True)
    p = os.path.join(home, "athena.db")
    old = os.path.join(DATA, "athena.db")
    if not os.path.exists(p) and os.path.exists(old):      # an earlier version kept it on the Windows drive
        src, dst = sqlite3.connect(old), sqlite3.connect(p)
        with dst:
            src.backup(dst)
        src.close(); dst.close()
    return p


DB_PATH = _db_path()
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
        CREATE TABLE IF NOT EXISTS folders (name TEXT PRIMARY KEY COLLATE NOCASE, added REAL);
        CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT);
        """)
        if "folder" not in {r[1] for r in c.execute("PRAGMA table_info(docs)")}:
            c.execute("ALTER TABLE docs ADD COLUMN folder TEXT DEFAULT ''")


def row(d, full=False):
    out = {k: d[k] for k in ("id", "title", "sender", "kind", "date", "due", "amount", "paid", "pages", "size", "owner", "shared", "added", "problem", "folder")}
    out["folder"] = out["folder"] or ""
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


# How documents are named and sorted on the PC (Settings → Naming). Changing it renames every document to match.
NAME_STYLES = {                     # what a file is called
    "date-sender-title": "{date} {sender} - {title}",
    "sender-title-date": "{sender} - {title} ({date})",
    "title-sender-date": "{title} - {sender} - {date}",
    "date-title": "{date} {title}",
}
LAYOUTS = {                         # which folders it goes in (inside your own folder, if it's in one)
    "year": ["{year}"],
    "year-sender": ["{year}", "{sender}"],
    "sender": ["{sender}"],
    "kind": ["{kind}"],
    "none": [],
}
NAMING_DEFAULT = {"name": "date-sender-title", "layout": "year"}


def naming():
    with db() as c:
        got = {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM config WHERE key IN ('name', 'layout')")}
    return {"name": got.get("name") if got.get("name") in NAME_STYLES else NAMING_DEFAULT["name"],
            "layout": got.get("layout") if got.get("layout") in LAYOUTS else NAMING_DEFAULT["layout"]}


def folder_name(name):
    """A folder name that's safe on any PC, or '' if it can't be one."""
    name = safe(name, "")[:60].strip()
    return "" if name.lower() in ("inbox", "athena") else name


def file_name(d, n=None):
    n = n or naming()
    date = d.get("date") or dt.date.fromtimestamp(d.get("added") or time.time()).isoformat()
    parts = {"date": date, "year": date[:4], "title": safe(d.get("title")), "sender": safe(d.get("sender"), ""),
             "kind": safe(d.get("kind"), "Other")}
    base = NAME_STYLES[n["name"]].format(**parts)
    if not parts["sender"]:                                   # nobody to name: no dangling " - "
        base = NAME_STYLES[n["name"]].replace("{sender} - ", "").replace(" - {sender}", "").format(**parts)
    base = re.sub(r"\s{2,}", " ", base).strip(" .-")[:180]
    dirs = [folder_name(d["folder"])] if d.get("folder") and folder_name(d["folder"]) else []
    dirs += [x.format(**{**parts, "sender": parts["sender"] or "Unknown sender"}) for x in LAYOUTS[n["layout"]]]
    return os.path.join(*dirs, base + ".pdf")


def refile(old_rel, d, n=None):
    """Move a document's file to where its details say it should be. Returns the path it's at now."""
    want = file_name(d, n)
    old_stem, want_stem = os.path.splitext(os.path.basename(old_rel))[0], os.path.splitext(os.path.basename(want))[0]
    if os.path.dirname(want) == os.path.dirname(old_rel) and re.fullmatch(re.escape(want_stem) + r"( \(\d+\))?", old_stem):
        return old_rel
    src = os.path.join(LIB, old_rel)
    if not os.path.exists(src):
        return old_rel
    rel = place(src, want, keep=src)
    tidy_empty(os.path.dirname(src))
    return rel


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
        folder = folder_name((meta or {}).get("folder") or "")
        if folder:
            with db() as c:
                have = c.execute("SELECT name FROM folders WHERE name=?", (folder,)).fetchone()
            folder = have["name"] if have else folder
        d.update({"tags": json.dumps(tags), "notes": "", "added": (meta or {}).get("added") or time.time(),
                  "folder": folder})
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
            if d["folder"]:
                c.execute("INSERT OR IGNORE INTO folders VALUES (?, ?)", (d["folder"], time.time()))
            cur = c.execute("""INSERT INTO docs (title, sender, kind, date, due, amount, tags, notes, file, original, pages, size, sha,
                               owner, shared, added, problem, folder) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (d["title"], d["sender"], d["kind"], d["date"], d.get("due", ""), d.get("amount", ""), d["tags"], "",
                             rel, original, reader.pages_of(full), os.path.getsize(full), sha, owner, 1 if shared else 0,
                             d["added"], warn or "", d["folder"]))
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
                doc_id, msg = add(sources, label, info.get("owner", ""), info.get("shared", True),
                                  {"folder": info["folder"]} if info.get("folder") else None)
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
            hermes = {"port": int(os.environ["PORT_HERMES"]), "ts": int(os.environ.get("TS_HERMES") or 7844)} if str(os.environ.get("PORT_HERMES", "")).isdigit() else None
            chrysos = {"port": int(os.environ["PORT_CHRYSOS"]), "ts": int(os.environ.get("TS_BUDGET") or 5443)} if str(os.environ.get("PORT_CHRYSOS", "")).isdigit() else None
            return self.j({"user": sess["user"], "admin": sess["admin"], "hermes": hermes, "chrysos": chrysos} if sess else {"user": None})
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
        if u.path == "/api/naming":
            n = naming()
            sample = {"title": "Bill, March 2025", "sender": "Octopus Energy", "kind": "Bill", "date": "2025-03-12", "folder": ""}
            return self.j({**n, "admin": sess["admin"],
                           "names": [{"id": k, "example": file_name(sample, {**n, "name": k})} for k in NAME_STYLES],
                           "layouts": [{"id": k, "example": file_name(sample, {**n, "layout": k})} for k in LAYOUTS]})
        if u.path == "/api/zip":
            return self.zip_out(sess, q)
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
        if u.path in ("/api/bulk", "/api/merge", "/api/folders", "/api/naming"):
            try:
                b = self.body()
            except ValueError:
                return self.j({"error": "That didn't make sense."}, 400)
            fn = {"/api/bulk": bulk, "/api/merge": merge, "/api/folders": make_folder, "/api/naming": set_naming}[u.path]
            return self.j(*fn(sess, b))
        m = re.fullmatch(r"/api/docs/(\d+)/(restore|reread)", u.path)
        if m:
            return self.doc_action(sess, int(m.group(1)), m.group(2))
        return self.j({"error": "Not found"}, 404)

    def do_PATCH(self):
        sess = session_of(self)
        if not sess:
            return self.j({"error": "Sign in first."}, 401)
        path = urllib.parse.urlsplit(self.path).path
        try:
            change = self.body()
        except ValueError:
            return self.j({"error": "That didn't make sense."}, 400)
        m = re.fullmatch(r"/api/docs/(\d+)", path)
        if m:
            return self.j(*edit(sess, int(m.group(1)), change))
        m = re.fullmatch(r"/api/folders/([^/]+)", path)
        if m:
            return self.j(*rename_folder(sess, urllib.parse.unquote(m.group(1)), change.get("name")))
        return self.j({"error": "Not found"}, 404)

    def do_DELETE(self):
        sess = session_of(self)
        if not sess:
            return self.j({"error": "Sign in first."}, 401)
        u = urllib.parse.urlsplit(self.path)
        m = re.fullmatch(r"/api/folders/([^/]+)", u.path)
        if m:
            return self.j(*remove_folder(sess, urllib.parse.unquote(m.group(1))))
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
        info = {"owner": sess["user"], "shared": shared, "name": q.get("title") or name, "folder": folder_name(q.get("folder") or "")}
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

    def zip_out(self, sess, q):
        """Several documents in one .zip, to download in one go."""
        ids = [int(x) for x in re.findall(r"\d+", q.get("ids") or "")][:500]
        with db() as c:
            docs = [d for d in (c.execute("SELECT * FROM docs WHERE id=? AND deleted IS NULL", (i,)).fetchone() for i in ids) if d and can_see(sess, d)]
        if not docs:
            return self.j({"error": "Nothing to download."}, 404)
        import zipfile
        tmp = tempfile.NamedTemporaryFile(dir=os.path.join(DATA, "work"), suffix=".zip", delete=False)
        try:
            used = set()
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:       # PDFs are already squeezed
                for d in docs:
                    name, n = os.path.basename(d["file"]), 1
                    while name.lower() in used:
                        n += 1; name = f"{os.path.splitext(os.path.basename(d['file']))[0]} ({n}).pdf"
                    used.add(name.lower())
                    try: z.write(os.path.join(LIB, d["file"]), name)
                    except OSError: pass
            tmp.close()
            self.file_out(tmp.name, "application/zip", f"Athena - {len(docs)} documents.zip", inline=False)
        finally:
            try: os.remove(tmp.name)
            except OSError: pass

    def doc_action(self, sess, doc_id, action):
        with db() as c:
            d = c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()
        if not d or not can_see(sess, d):
            return self.j({"error": "That document isn't here."}, 404)
        if action == "restore":
            return self.j(*restore(sess, doc_id))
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
         "kind": "kind COLLATE NOCASE, date DESC", "folder": "CASE WHEN folder='' THEN 1 ELSE 0 END, folder COLLATE NOCASE, date DESC",
         "oldest": "date, added",
         "due": "CASE WHEN due='' THEN 1 ELSE 0 END, due"}


def visible(sess):
    return ("1=1", ()) if sess["admin"] else ("(shared=1 OR owner=?)", (sess["user"],))


def fts_query(text):
    words = re.findall(r"[\w£.'-]+", text.lower())[:12]
    return " ".join(f'"{w.replace(chr(34), "")}"*' for w in words if w)


def search(sess, q):
    where, args = ["deleted IS NULL"], []
    v, va = visible(sess); where.append(v); args += va
    if q.get("folder"):
        where.append("folder=? COLLATE NOCASE"); args.append(q["folder"])
    if q.get("unfiled"):
        where.append("folder=''")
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
    limit, offset = min(int(q.get("limit") or 60), 1000), int(q.get("offset") or 0)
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
        counts = {r[0].lower(): r[1] for r in c.execute(f"SELECT folder, COUNT(*) {base} AND folder!='' GROUP BY folder COLLATE NOCASE", va)}
        folders = [{"name": r[0], "n": counts.get(r[0].lower(), 0)} for r in c.execute("SELECT name FROM folders ORDER BY name COLLATE NOCASE")]
        unfiled = c.execute(f"SELECT COUNT(*) {base} AND folder=''", va).fetchone()[0]
    return {"senders": senders, "kinds": kinds, "years": years, "tags": tags, "bin": bin_n, "folders": folders, "unfiled": unfiled,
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
        with db() as c:                                  # "house" joins an existing "House"
            known = {r[0].lower(): r[0] for r in c.execute("SELECT DISTINCT value FROM docs, json_each(docs.tags) WHERE docs.id != ?", (doc_id,))}
        tags = {}
        for t in change["tags"] or []:
            t = str(t).strip()[:40]
            if t:
                tags.setdefault(t.lower(), known.get(t.lower(), t))
        tags = sorted(tags.values())[:30]
        new["tags"] = json.dumps(tags)
    if "shared" in change and (sess["admin"] or d["owner"] == sess["user"]):
        new["shared"] = 1 if change["shared"] else 0
    if "folder" in change:
        new["folder"] = folder_name(change["folder"] or "")
        if change["folder"] and not new["folder"]:
            return {"error": "That can't be a folder's name."}, 400
    if not new["title"]:
        return {"error": "Give it a name."}, 400
    if new.get("folder"):
        with db() as c:
            have = c.execute("SELECT name FROM folders WHERE name=?", (new["folder"],)).fetchone()
            if have:
                new["folder"] = have["name"]                       # "car" goes in "Car"
            else:
                c.execute("INSERT INTO folders VALUES (?, ?)", (new["folder"], time.time()))
    # its file is named after its details (and kept in its folder): move and rename it to match
    rel = refile(d["file"], new)
    new["file"] = rel
    with db() as c:
        c.execute("""UPDATE docs SET title=?, sender=?, kind=?, date=?, due=?, amount=?, paid=?, tags=?, notes=?, shared=?, file=?, folder=?
                     WHERE id=?""", (new["title"], new["sender"], new["kind"], new["date"], new["due"], new["amount"], new["paid"],
                                     new["tags"], new["notes"], new["shared"], rel, new.get("folder") or "", doc_id))
        index(c, doc_id, new)
    if "sender" in change and new["sender"] and new["sender"] != d["sender"]:
        remember_sender(new["sender"], body_of(doc_id))           # next time, letters like this are from them
    with db() as c:
        x = c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()
    return {**row(x), "path": x["file"]}, 200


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


def restore(sess, doc_id):
    with db() as c:
        d = c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()
    if not d or not can_see(sess, d):
        return {"error": "That document isn't here."}, 404
    if not d["deleted"]:
        return {"ok": True}, 200
    rel = place(os.path.join(DATA, "trash", f"{doc_id}.pdf"), file_name(dict(d)))
    with db() as c:
        c.execute("UPDATE docs SET deleted=NULL, file=? WHERE id=?", (rel, doc_id))
    return {"ok": True}, 200


# ================================================================ organising lots at once
EDITABLE = ("title", "sender", "kind", "date", "due", "amount", "paid", "tags", "notes", "shared", "folder")


def bulk(sess, b):
    """The same change to many documents, or one change each ("items", which is how Undo puts things back).
    Returns what each was before, so it can be undone."""
    action = b.get("action") or "edit"
    items = b.get("items") or [{"id": i, "change": b.get("change") or {}} for i in b.get("ids") or []]
    before, errors, done = [], [], 0
    for it in items[:1000]:
        try:
            doc_id = int(it.get("id"))
        except (TypeError, ValueError):
            continue
        with db() as c:
            d = c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()
        if not d or not can_see(sess, d):
            continue
        if action == "edit":
            ch = dict(it.get("change") or {})
            if "add_tags" in ch or "remove_tags" in ch:
                tags = set(json.loads(d["tags"] or "[]")) | {str(t).strip()[:40] for t in ch.pop("add_tags", []) or [] if str(t).strip()}
                ch["tags"] = sorted(tags - set(ch.pop("remove_tags", []) or []))
            ch = {k: v for k, v in ch.items() if k in EDITABLE}
            old = {k: (json.loads(d[k] or "[]") if k == "tags" else bool(d[k]) if k in ("paid", "shared") else d[k] or "") for k in ch}
            res, code = edit(sess, doc_id, ch)
        elif action == "delete":
            old = None
            res, code = remove(sess, doc_id, bool(b.get("forever")))
        elif action == "restore":
            old = None
            res, code = restore(sess, doc_id)
        else:
            return {"error": "Not something Athena can do."}, 400
        if code == 200:
            done += 1
            before.append({"id": doc_id, "change": old} if old is not None else {"id": doc_id})
        elif res.get("error") not in errors:
            errors.append(res.get("error"))
    return {"done": done, "before": before, "errors": errors[:5]}, 200


def merge(sess, b):
    """Join documents into one (pages in the order given): for a letter whose pages were added one at a time.
    The new one takes the first one's details; the separate ones go to the bin, so it can be undone."""
    ids = [int(x) for x in b.get("ids") or [] if str(x).isdigit()][:50]
    with db() as c:
        docs = [c.execute("SELECT * FROM docs WHERE id=? AND deleted IS NULL", (i,)).fetchone() for i in ids]
    docs = [d for d in docs if d and can_see(sess, d)]
    if len(docs) < 2:
        return {"error": "Pick two or more documents to join."}, 400
    if not sess["admin"] and any(d["owner"] != sess["user"] for d in docs):
        return {"error": "You can only join documents you added."}, 403
    work = tempfile.mkdtemp(dir=os.path.join(DATA, "work"))
    try:
        out = os.path.join(work, "joined.pdf")
        problem = reader.join_pdfs([os.path.join(LIB, d["file"]) for d in docs], out)
        if problem:
            return {"error": "Athena " + problem + "."}, 500
        first = dict(docs[0])
        body = "\n\n".join(body_of(d["id"]) for d in docs)
        tags = sorted({t for d in docs for t in json.loads(d["tags"] or "[]")})
        notes = "\n\n".join(d["notes"] for d in docs if d["notes"])[:5000]
        new = {**first, "tags": json.dumps(tags), "notes": notes, "added": time.time()}
        sha = sha_of([out])
        for d in docs:                                   # the separate ones to the bin first, so the new one takes their name
            remove(sess, d["id"])
        rel = place(out, file_name(new))
        full = os.path.join(LIB, rel)
        with db() as c:
            cur = c.execute("""INSERT INTO docs (title, sender, kind, date, due, amount, paid, tags, notes, file, original, pages, size, sha,
                               owner, shared, added, problem, folder) VALUES (?,?,?,?,?,?,?,?,?,?,'',?,?,?,?,?,?,'',?)""",
                            (new["title"], new["sender"], new["kind"], new["date"], new["due"], new["amount"], new["paid"], new["tags"],
                             notes, rel, reader.pages_of(full), os.path.getsize(full), sha, new["owner"], new["shared"], new["added"],
                             new["folder"] or ""))
            doc_id = cur.lastrowid
            index(c, doc_id, new, body)
        reader.picture(full, 1, os.path.join(DATA, "thumbs", f"{doc_id}.jpg"), 480)
        return {"id": doc_id, "parts": [d["id"] for d in docs], "pages": reader.pages_of(full)}, 200
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------- your own folders
def make_folder(sess, b):
    name = folder_name(b.get("name") or "")
    if not name:
        return {"error": "Give the folder a name."}, 400
    with db() as c:
        have = c.execute("SELECT name FROM folders WHERE name=?", (name,)).fetchone()
        if have:
            return {"name": have["name"], "existed": True}, 200
        c.execute("INSERT INTO folders VALUES (?, ?)", (name, time.time()))
    return {"name": name}, 200


def in_folder(name):
    with db() as c:
        return c.execute("SELECT * FROM docs WHERE folder=? COLLATE NOCASE", (name,)).fetchall()


def rename_folder(sess, old, new):
    new = folder_name(new or "")
    if not new:
        return {"error": "Give the folder a name."}, 400
    with db() as c:
        f = c.execute("SELECT name FROM folders WHERE name=?", (old,)).fetchone()
        if not f:
            return {"error": "That folder isn't here."}, 404
        clash = c.execute("SELECT name FROM folders WHERE name=? AND name!=?", (new, f["name"])).fetchone()
    docs = in_folder(f["name"])
    if not sess["admin"] and any(not can_see(sess, d) or (d["owner"] and d["owner"] != sess["user"]) for d in docs):
        return {"error": "Someone else has documents in this folder: ask the main account to rename it."}, 403
    target = clash["name"] if clash else new                          # renaming onto another folder joins them
    with db() as c:
        c.execute("DELETE FROM folders WHERE name=?", (f["name"],))
        c.execute("INSERT OR IGNORE INTO folders VALUES (?, ?)", (target, time.time()))
    n = naming()
    for d in docs:
        nd = {**dict(d), "folder": target}
        rel = refile(d["file"], nd, n) if not d["deleted"] else d["file"]
        with db() as c:
            c.execute("UPDATE docs SET folder=?, file=? WHERE id=?", (target, rel, d["id"]))
    return {"name": target, "moved": len(docs), "joined": bool(clash)}, 200


def remove_folder(sess, name):
    """The folder goes; what's in it stays, out of the folder (nothing is deleted)."""
    with db() as c:
        f = c.execute("SELECT name FROM folders WHERE name=?", (name,)).fetchone()
    if not f:
        return {"ok": True}, 200
    docs = in_folder(f["name"])
    if not sess["admin"] and any(d["owner"] and d["owner"] != sess["user"] for d in docs):
        return {"error": "Someone else has documents in this folder: ask the main account to remove it."}, 403
    n = naming()
    for d in docs:
        nd = {**dict(d), "folder": ""}
        rel = refile(d["file"], nd, n) if not d["deleted"] else d["file"]
        with db() as c:
            c.execute("UPDATE docs SET folder='', file=? WHERE id=?", (rel, d["id"]))
    with db() as c:
        c.execute("DELETE FROM folders WHERE name=?", (f["name"],))
    return {"ok": True, "moved": len(docs)}, 200


# ---------- how files are named on the PC
def set_naming(sess, b):
    if not sess["admin"]:
        return {"error": "Only the main account can change how files are named."}, 403
    n = naming()
    if b.get("name") in NAME_STYLES:
        n["name"] = b["name"]
    if b.get("layout") in LAYOUTS:
        n["layout"] = b["layout"]
    with db() as c:
        for k in ("name", "layout"):
            c.execute("INSERT OR REPLACE INTO config VALUES (?, ?)", (k, n[k]))
        docs = c.execute("SELECT * FROM docs WHERE deleted IS NULL").fetchall()
    moved = 0
    for d in docs:                                                    # every document, renamed to match
        rel = refile(d["file"], dict(d), n)
        if rel != d["file"]:
            moved += 1
            with db() as c:
                c.execute("UPDATE docs SET file=? WHERE id=?", (rel, d["id"]))
    return {**n, "renamed": moved}, 200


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
    missed = []
    t0 = time.time()
    print(f"{len(docs)} documents to bring across", flush=True)
    for i, o in enumerate(docs, 1):
        f = o.get("fields") or {}
        arch = o.get("__exported_archive_name__")
        orig = o.get("__exported_file_name__")
        src = os.path.join(export, arch) if arch and os.path.exists(os.path.join(export, arch)) else os.path.join(export, orig or "")
        if not os.path.isfile(src):
            failed += 1; missed.append(f"{f.get('title')}: its file wasn't in the export"); print(f"  ✗ {missed[-1]}", flush=True); continue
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
            missed.append(f"{f.get('title')} ({orig or src}): {msg}")
            print(f"  ✗ {msg}", flush=True)
        if i % 50 == 0 and i < len(docs):
            left = (time.time() - t0) / i * (len(docs) - i)
            print(f"  … {i} of {len(docs)}, about {max(1, round(left / 60))} min to go", flush=True)
    print(f"Brought across {added}" + (f", {same} already here" if same else "") + (f", {failed} couldn't be" if failed else ""), flush=True)
    if missed:
        note_file = os.path.join(DATA, "not-brought-across.txt")
        with open(note_file, "w") as fh:
            fh.write("These couldn't be brought across from Paperless. Their files are kept in /opt/athena/paperless-files\n"
                     "(and in /opt/athena/export): add them to Athena by hand if you need them.\n\n" + "\n".join(missed) + "\n")
        print(f"  The ones that couldn't be are listed in {note_file}", flush=True)
    # a handful that won't read (a damaged file, say) shouldn't hold everything else back: their files are kept
    return failed <= max(3, len(docs) // 100)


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

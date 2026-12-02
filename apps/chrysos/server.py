#!/usr/bin/env python3
"""Chrysos: your money, at home. Mythstead's own budget app.

  * Monthly limits per category, and what's left to spend
  * Bank statement files (CSV, OFX, QIF from any UK bank app) sorted into categories by themselves
  * Quick add on your phone
  * Bills: Athena's letters with an amount and a due date, and your regular payments, ticked off when they're paid
  * Your savings and investments (from Ghostfolio, kept up to date by the Trading 212 sync), next to the budget

Sign in with your Mythstead account (the one for Olympus and Apollo).

Settings (environment variables):
  CHRYSOS_PORT    port to listen on                 (default 8089)
  CHRYSOS_DATA    where the budget is kept           (default ~/.mythstead/chrysos)
  MEDIA_DIR       the media folder                   (default /srv/media)
  CHRYSOS_INBOX   statements put here are offered for import (default <media>/inbox/statements)
  ATHENA_DB       Athena's index, for bills in letters (default <media>/documents/.athena/athena.db)
"""
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import money  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("CHRYSOS_PORT", "8089"))
DATA = os.path.expanduser(os.environ.get("CHRYSOS_DATA", "~/.mythstead/chrysos"))
DB_PATH = os.path.join(DATA, "chrysos.db")
MEDIA = os.environ.get("MEDIA_DIR", "/srv/media").rstrip("/")
INBOX = os.environ.get("CHRYSOS_INBOX", os.path.join(MEDIA, "inbox", "statements")).rstrip("/")
ATHENA_DB = os.environ.get("ATHENA_DB") or next((p for p in (os.path.expanduser("~/.mythstead/athena/athena.db"),   # Windows (WSL)
                                                     os.path.join(MEDIA, "documents", ".athena", "athena.db")) if os.path.exists(p)),
                                                    os.path.join(MEDIA, "documents", ".athena", "athena.db"))
GF_CONF = os.environ.get("CHRYSOS_GF_CONF", os.path.join(HERE, "..", "olympus", "chrysos.json"))
NAVIDROME = os.environ.get("NAVIDROME_URL", "http://127.0.0.1:4533").rstrip("/")
JELLYFIN = os.environ.get("JELLYFIN_URL", "http://127.0.0.1:8096").rstrip("/")
WEB = os.path.join(HERE, "web")
STATEMENT_EXT = {".csv", ".ofx", ".qfx", ".qif", ".txt", ".tsv"}
BIN_DAYS = 30
LINKS = {   # the other apps, for links (this PC's port, and the phone address port)
    "athena": (int(os.environ.get("PORT_ATHENA") or os.environ.get("ATHENA_PORT_LOCAL") or 8010), int(os.environ.get("TS_ATHENA") or 8843)),
    "hermes": (int(os.environ.get("PORT_HERMES") or 8099), int(os.environ.get("TS_HERMES") or 7844)),
    "olympus": (int(os.environ.get("PORT_OLYMPUS") or 8097), int(os.environ.get("TS_OLYMPUS") or 9443)),
    "investments": (int(os.environ.get("PORT_INVESTMENTS") or 3333), int(os.environ.get("TS_INVESTMENTS") or 3443)),
}

os.makedirs(DATA, mode=0o700, exist_ok=True)


# ================================================================ the budget
def db():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


def setup_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY, name TEXT, kind TEXT DEFAULT 'current', opening INTEGER DEFAULT 0,
          opened TEXT DEFAULT '', owner TEXT DEFAULT '', shared INTEGER DEFAULT 1, closed INTEGER DEFAULT 0, sort INTEGER DEFAULT 0,
          ext TEXT DEFAULT '', last_import REAL);
        CREATE TABLE IF NOT EXISTS categories (id INTEGER PRIMARY KEY, name TEXT, grp TEXT DEFAULT 'Everyday', icon TEXT DEFAULT 'dots',
          kind TEXT DEFAULT 'spend', sort INTEGER DEFAULT 0, hidden INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS limits (cat INTEGER, month TEXT, amount INTEGER, PRIMARY KEY (cat, month));
        CREATE TABLE IF NOT EXISTS tx (id INTEGER PRIMARY KEY, account INTEGER, date TEXT, amount INTEGER, payee TEXT DEFAULT '',
          raw TEXT DEFAULT '', cat INTEGER, note TEXT DEFAULT '', ext TEXT, letter INTEGER, bill INTEGER, added REAL, by TEXT DEFAULT '',
          deleted REAL, UNIQUE (account, ext));
        CREATE INDEX IF NOT EXISTS tx_date ON tx (date);
        CREATE TABLE IF NOT EXISTS rules (key TEXT PRIMARY KEY, cat INTEGER, payee TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS bills (id INTEGER PRIMARY KEY, name TEXT, amount INTEGER DEFAULT 0, every TEXT DEFAULT 'month',
          next TEXT, cat INTEGER, account INTEGER, letter INTEGER, match TEXT DEFAULT '', last TEXT DEFAULT '', last_tx INTEGER,
          added REAL, ended INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS hidden_suggestions (key TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user TEXT, admin INTEGER, expires REAL);
        CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT);
        """)
        if not c.execute("SELECT 1 FROM categories LIMIT 1").fetchone():
            for i, (grp, name, icon, kind) in enumerate(money.DEFAULT_CATEGORIES):
                c.execute("INSERT INTO categories (name, grp, icon, kind, sort) VALUES (?,?,?,?,?)", (name, grp, icon, kind, i))
    key = os.path.join(DATA, "olympus.key")       # Olympus (on this PC, same user) reads this to show your month on its home page
    if not os.path.exists(key):
        fd = os.open(key, os.O_WRONLY | os.O_CREAT, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_urlsafe(32))


def conf(key, default=None):
    with db() as c:
        r = c.execute("SELECT value FROM config WHERE key=?", (key,)).fetchone()
    return json.loads(r["value"]) if r else default


def set_conf(key, value):
    with db() as c:
        c.execute("INSERT OR REPLACE INTO config VALUES (?,?)", (key, json.dumps(value)))


def today():
    return dt.date.today()


def month_of(d):
    return str(d)[:7]


def month_bounds(m):
    y, mo = int(m[:4]), int(m[5:7])
    start = dt.date(y, mo, 1)
    end = dt.date(y + (mo == 12), mo % 12 + 1, 1)
    return start.isoformat(), end.isoformat()


def add_months(d, n):
    y, m = d.year + (d.month - 1 + n) // 12, (d.month - 1 + n) % 12 + 1
    last = [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return dt.date(y, m, min(d.day, last))


def advance(date_s, every):
    d = dt.date.fromisoformat(date_s)
    return {"week": d + dt.timedelta(days=7), "fortnight": d + dt.timedelta(days=14), "month": add_months(d, 1),
            "quarter": add_months(d, 3), "year": add_months(d, 12)}.get(every, d).isoformat()


# ---------------------------------------------------------------- who can see what
def visible_accounts(c, sess):
    rows = c.execute("SELECT * FROM accounts ORDER BY closed, sort, id").fetchall()
    return [a for a in rows if a["shared"] or a["owner"] == sess["user"] or sess["admin"]]


def acc_ids(c, sess):
    return [a["id"] for a in visible_accounts(c, sess)]


def qmarks(ids):
    return ",".join("?" * len(ids)) or "NULL"


def cats(c):
    return {r["id"]: dict(r) for r in c.execute("SELECT * FROM categories ORDER BY sort, id")}


def limit_for(c, cat, m):
    r = c.execute("SELECT amount FROM limits WHERE cat=? AND month<=? ORDER BY month DESC LIMIT 1", (cat, m)).fetchone()
    return r["amount"] if r else 0


def tx_out(r, cmap=None, letters=None):
    d = {k: r[k] for k in ("id", "account", "date", "amount", "payee", "cat", "note", "letter", "bill")}
    d["raw"] = r["raw"] if r["raw"] and r["raw"] != r["payee"] else ""
    d["imported"] = bool(r["ext"]) and not str(r["ext"]).startswith("q:")
    if letters and r["letter"] in letters:
        d["letterTitle"] = letters[r["letter"]]
    return d


# ================================================================ Athena: bills and receipts in your letters
def athena():
    if not os.path.exists(ATHENA_DB):
        return None
    c = sqlite3.connect(f"file:{ATHENA_DB}?mode=ro", uri=True, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def pence_of(s):
    p = money.parse_pence(str(s or "").replace("£", ""))
    return abs(p) if p else 0


def athena_can_see(sess, d):
    return sess["admin"] or d["shared"] or d["owner"] == sess["user"]


def athena_bills(sess, since=None, until=None):
    """Letters that are bills, with an amount and a due date, not yet paid."""
    a = athena()
    if not a:
        return []
    try:
        rows = a.execute("""SELECT id, title, sender, kind, date, due, amount, paid, owner, shared FROM docs
                            WHERE deleted IS NULL AND paid=0 AND due!='' AND amount!='' AND due>=? AND due<=? ORDER BY due""",
                         (since or "0000", until or "9999")).fetchall()
    except sqlite3.Error:
        return []
    finally:
        a.close()
    return [dict(r) for r in rows if athena_can_see(sess, r) and pence_of(r["amount"])]


def athena_letters(sess, q="", ids=None):
    a = athena()
    if not a:
        return []
    try:
        if ids:
            rows = a.execute(f"SELECT id, title, sender, kind, date, due, amount, paid, owner, shared FROM docs WHERE id IN ({qmarks(ids)})", ids).fetchall()
        elif q:
            like = f"%{q}%"
            rows = a.execute("""SELECT id, title, sender, kind, date, due, amount, paid, owner, shared FROM docs WHERE deleted IS NULL
                                AND (title LIKE ? OR sender LIKE ? OR amount LIKE ?) ORDER BY date DESC LIMIT 30""", (like, like, like)).fetchall()
        else:
            rows = a.execute("""SELECT id, title, sender, kind, date, due, amount, paid, owner, shared FROM docs WHERE deleted IS NULL
                                AND kind IN ('Bill','Receipt','Council tax','Insurance','Tax') ORDER BY date DESC LIMIT 30""").fetchall()
    except sqlite3.Error:
        return []
    finally:
        a.close()
    return [dict(r) for r in rows if athena_can_see(sess, r)]


def athena_mark_paid(doc_id):
    """Tick the letter off in Athena too."""
    if not os.path.exists(ATHENA_DB):
        return False
    try:
        a = sqlite3.connect(ATHENA_DB, timeout=10)
        with a:
            a.execute("UPDATE docs SET paid=1 WHERE id=? AND paid=0", (doc_id,))
        a.close()
        return True
    except sqlite3.Error:
        return False


def similar(a, b):
    """Do two names look like the same company? ('OCTOPUS ENERGY LTD' and 'Octopus Energy')"""
    wa = {w for w in re.findall(r"[a-z0-9]{3,}", str(a).lower()) if w not in ("ltd", "limited", "plc", "the", "payment", "direct", "debit", "bill")}
    wb = {w for w in re.findall(r"[a-z0-9]{3,}", str(b).lower()) if w not in ("ltd", "limited", "plc", "the", "payment", "direct", "debit", "bill")}
    return bool(wa & wb)


# ================================================================ sorting new payments, and ticking off bills
def learn(c, payee, cat):
    k = money.payee_key(payee)
    if k:
        c.execute("INSERT OR REPLACE INTO rules (key, cat, payee) VALUES (?,?,?)", (k, cat, payee))


def guess(c, payee, raw, amount, cmap=None):
    k = money.payee_key(payee)
    r = c.execute("SELECT cat FROM rules WHERE key=?", (k,)).fetchone() if k else None
    if r and r["cat"]:
        return r["cat"]
    # what you've chosen for this payee before
    r = c.execute("SELECT cat, COUNT(*) n FROM tx WHERE deleted IS NULL AND cat IS NOT NULL AND payee=? GROUP BY cat ORDER BY n DESC LIMIT 1", (payee,)).fetchone()
    if r:
        return r["cat"]
    by_name = {v["name"].lower(): k for k, v in (cmap or cats(c)).items()}
    return money.guess_category(payee, raw, amount, by_name)


def match_new(c, sess, ids):
    """New payments: tick off the bills and letters they pay, and pair up money moved between your own accounts."""
    if not ids:
        return {"bills": 0, "letters": 0, "transfers": 0}
    got = {"bills": 0, "letters": 0, "transfers": 0}
    rows = c.execute(f"SELECT * FROM tx WHERE id IN ({qmarks(ids)}) AND deleted IS NULL ORDER BY date", ids).fetchall()
    cm = cats(c)
    transfer_cat = next((k for k, v in cm.items() if v["kind"] == "transfer"), None)
    # your regular payments
    for b in c.execute("SELECT * FROM bills WHERE ended=0").fetchall():
        for t in rows:
            if t["amount"] >= 0 or t["bill"]:
                continue
            near = abs((dt.date.fromisoformat(t["date"]) - dt.date.fromisoformat(b["next"])).days) <= 12
            amt_ok = not b["amount"] or abs(-t["amount"] - b["amount"]) <= max(100, b["amount"] * 0.25)
            name_ok = (b["match"] and b["match"] in money.payee_key(t["payee"]) + " " + t["raw"].lower()) or similar(b["name"], t["payee"])
            if near and amt_ok and name_ok and (not b["last"] or t["date"] > b["last"]):
                c.execute("UPDATE tx SET bill=? WHERE id=?", (b["id"], t["id"]))
                c.execute("UPDATE bills SET last=?, last_tx=?, next=? WHERE id=?", (t["date"], t["id"], advance(b["next"], b["every"]), b["id"]))
                if b["cat"] and not t["cat"]:
                    c.execute("UPDATE tx SET cat=? WHERE id=?", (b["cat"], t["id"]))
                if b["letter"]:
                    athena_mark_paid(b["letter"])
                got["bills"] += 1
                break
    # letters in Athena with exactly this amount, due around then
    first = min((t["date"] for t in rows), default=today().isoformat())
    letters = athena_bills(sess, (dt.date.fromisoformat(first) - dt.timedelta(days=15)).isoformat(),
                           (today() + dt.timedelta(days=60)).isoformat())
    for t in rows:
        if t["amount"] >= 0 or t["letter"]:
            continue
        cands = [L for L in letters if pence_of(L["amount"]) == -t["amount"]
                 and -25 <= (dt.date.fromisoformat(t["date"]) - dt.date.fromisoformat(L["due"])).days <= 12]
        best = [L for L in cands if similar(L["sender"] or L["title"], t["payee"] + " " + t["raw"])] or (cands if len(cands) == 1 else [])
        if best:
            L = best[0]
            c.execute("UPDATE tx SET letter=? WHERE id=?", (L["id"], t["id"]))
            athena_mark_paid(L["id"])
            letters.remove(L)
            got["letters"] += 1
    # money moved between your own accounts: the same amount out of one and into another within 4 days
    if transfer_cat:
        for t in rows:
            if t["cat"] and t["cat"] != transfer_cat:
                continue
            o = c.execute("""SELECT id FROM tx WHERE deleted IS NULL AND account!=? AND amount=? AND ABS(julianday(date)-julianday(?))<=4
                             AND (cat IS NULL OR cat=?) LIMIT 1""", (t["account"], -t["amount"], t["date"], transfer_cat)).fetchone()
            if o:
                c.execute(f"UPDATE tx SET cat=? WHERE id IN (?,?)", (transfer_cat, t["id"], o["id"]))
                got["transfers"] += 1
    return got


# ================================================================ the month at a glance
def overview(sess, m):
    start, end = month_bounds(m)
    with db() as c:
        ids = acc_ids(c, sess)
        cm = cats(c)
        sums = {r["cat"]: r for r in c.execute(f"""SELECT cat, SUM(amount) total, SUM(CASE WHEN amount<0 THEN -amount ELSE 0 END) outs,
                 SUM(CASE WHEN amount>0 THEN amount ELSE 0 END) ins, COUNT(*) n FROM tx WHERE deleted IS NULL AND date>=? AND date<?
                 AND account IN ({qmarks(ids)}) GROUP BY cat""", [start, end, *ids])}
        out_cats, budget, spent_limited, spent_all, income = [], 0, 0, 0, 0
        for k, v in cm.items():
            s = sums.get(k)
            tot = s["total"] if s else 0
            if v["kind"] == "income":
                income += tot
            if v["kind"] != "spend":
                continue
            spent = -tot
            lim = limit_for(c, k, m)
            spent_all += spent
            if lim:
                budget += lim
                spent_limited += spent
            if v["hidden"] and not spent and not lim:
                continue
            out_cats.append({"id": k, "name": v["name"], "grp": v["grp"], "icon": v["icon"], "limit": lim, "spent": spent, "n": s["n"] if s else 0})
        un = sums.get(None)
        unsorted = {"out": un["outs"] if un else 0, "in": un["ins"] if un else 0, "n": un["n"] if un else 0}
        spent_all += unsorted["out"]
        accounts = account_list(c, sess)
        recent = [tx_out(r) for r in c.execute(f"""SELECT * FROM tx WHERE deleted IS NULL AND account IN ({qmarks(ids)})
                  ORDER BY date DESC, id DESC LIMIT 8""", ids)]
        # how this month compares with the last three, at the same point
        prev = []
        t = today()
        for back in (1, 2, 3):
            pm = add_months(dt.date.fromisoformat(start), -back)
            ps, pe = month_bounds(pm.isoformat()[:7])
            cut = min(add_months(t, -back), dt.date.fromisoformat(pe) - dt.timedelta(days=1)).isoformat() if m == month_of(t) else (dt.date.fromisoformat(pe) - dt.timedelta(days=1)).isoformat()
            r = c.execute(f"""SELECT -SUM(t.amount) s FROM tx t LEFT JOIN categories k ON k.id=t.cat WHERE t.deleted IS NULL
                          AND (k.kind='spend' OR (t.cat IS NULL AND t.amount<0)) AND date>=? AND date<=? AND account IN ({qmarks(ids)})""", [ps, cut, *ids]).fetchone()
            prev.append(r["s"] or 0)
    s_, e_ = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    days_left = (e_ - t).days if s_ <= t < e_ else (0 if t >= e_ else (e_ - s_).days)
    return {"month": m, "income": income, "budget": budget, "spentLimited": spent_limited, "spent": spent_all,
            "left": budget - spent_limited, "daysLeft": days_left, "daysIn": (e_ - s_).days, "cats": out_cats, "unsorted": unsorted,
            "accounts": accounts, "recent": recent, "usual": round(statistics.mean(prev)) if any(prev) else 0,
            "upcoming": upcoming(sess, 35)[:6], "waiting": len(inbox_files())}


def account_list(c, sess):
    out = []
    for a in visible_accounts(c, sess):
        r = c.execute("SELECT COALESCE(SUM(amount),0) s, MAX(date) last FROM tx WHERE deleted IS NULL AND account=?", (a["id"],)).fetchone()
        out.append({"id": a["id"], "name": a["name"], "kind": a["kind"], "balance": a["opening"] + r["s"], "opening": a["opening"],
                    "last": r["last"], "closed": bool(a["closed"]), "shared": bool(a["shared"]), "owner": a["owner"],
                    "lastImport": a["last_import"]})
    return out


def upcoming(sess, days=35):
    """Bills to pay in the next few weeks: your regular payments, and letters with a due date."""
    t = today()
    until = (t + dt.timedelta(days=days)).isoformat()
    out = []
    with db() as c:
        bills = c.execute("SELECT * FROM bills WHERE ended=0 AND next<=? ORDER BY next", (until,)).fetchall()
        linked = {b["letter"] for b in c.execute("SELECT letter FROM bills WHERE letter IS NOT NULL")}
        linked |= {r["letter"] for r in c.execute("SELECT letter FROM tx WHERE letter IS NOT NULL AND deleted IS NULL")}
    for b in bills:
        out.append({"type": "bill", "id": b["id"], "name": b["name"], "amount": b["amount"], "due": b["next"], "every": b["every"],
                    "late": b["next"] < t.isoformat(), "letter": b["letter"], "cat": b["cat"]})
    for L in athena_bills(sess, (t - dt.timedelta(days=45)).isoformat(), until):
        if L["id"] in linked:
            continue
        out.append({"type": "letter", "id": L["id"], "name": L["sender"] or L["title"], "title": L["title"], "amount": pence_of(L["amount"]),
                    "due": L["due"], "late": L["due"] < t.isoformat(), "letter": L["id"]})
    return sorted(out, key=lambda x: x["due"])


def suggestions(sess):
    """Payments that look regular (3+ months running) and aren't a bill yet."""
    since = (today() - dt.timedelta(days=130)).isoformat()
    with db() as c:
        ids = acc_ids(c, sess)
        known = [b["match"] or money.payee_key(b["name"]) for b in c.execute("SELECT * FROM bills WHERE ended=0")]
        hidden = {r["key"] for r in c.execute("SELECT key FROM hidden_suggestions")}
        rows = c.execute(f"""SELECT t.payee, t.date, t.amount, t.cat FROM tx t LEFT JOIN categories k ON k.id=t.cat WHERE t.deleted IS NULL AND t.amount<0
                             AND t.date>=? AND t.account IN ({qmarks(ids)}) AND (k.kind IS NULL OR k.kind='spend') ORDER BY t.date""", [since, *ids]).fetchall()
    by = {}
    for r in rows:
        by.setdefault(money.payee_key(r["payee"]), []).append(r)
    out = []
    for k, rs in by.items():
        if not k or k in hidden or any(k == m or (m and m in k) for m in known) or len(rs) < 3:
            continue
        months = {r["date"][:7] for r in rs}
        if len(months) < 3:
            continue
        amts = [-r["amount"] for r in rs]
        med = statistics.median(amts)
        steady = sum(1 for a in amts if abs(a - med) <= max(100, med * 0.2)) >= len(amts) * 0.75
        per_month = len(rs) / len(months)
        if not steady or per_month > 1.5:
            continue
        last = dt.date.fromisoformat(rs[-1]["date"])
        out.append({"key": k, "name": rs[-1]["payee"], "amount": round(med), "every": "month", "next": add_months(last, 1).isoformat(),
                    "cat": rs[-1]["cat"], "times": len(rs)})
    return sorted(out, key=lambda x: -x["amount"])[:8]


# ================================================================ statements waiting in the inbox (from Hermes or Olympus)
def inbox_files():
    try:
        return sorted(f for f in os.listdir(INBOX) if not f.startswith(".") and os.path.splitext(f)[1].lower() in STATEMENT_EXT
                      and os.path.isfile(os.path.join(INBOX, f)))
    except OSError:
        return []


PREVIEWS = {}


def preview(sess, raw, name, account=None, mapping=None, source=None):
    r = money.read_file(raw, mapping)
    with db() as c:
        accs = visible_accounts(c, sess)
        acct = None
        if account:
            acct = next((a for a in accs if a["id"] == int(account)), None)
        if not acct and r.get("account"):
            acct = next((a for a in accs if a["ext"] and a["ext"] == r["account"]), None)
        if not acct:
            low = name.lower()
            acct = next((a for a in accs if a["name"].lower() in low or any(w in low for w in a["name"].lower().split() if len(w) > 3)), None)
        if not acct and accs:
            acct = max((a for a in accs if not a["closed"]), key=lambda a: a["last_import"] or 0, default=None)
        cm = cats(c)
        rows = []
        for x in r["rows"]:
            st = ""
            if acct:
                if c.execute("SELECT 1 FROM tx WHERE account=? AND ext=? AND deleted IS NULL", (acct["id"], x["ext"])).fetchone():
                    st = "have"
                else:
                    m = c.execute("""SELECT id FROM tx WHERE account=? AND (ext IS NULL OR ext LIKE 'q:%' OR ext LIKE 'actual:%') AND amount=? AND deleted IS NULL
                                     AND ABS(julianday(date)-julianday(?))<=4 LIMIT 1""", (acct["id"], x["amount"], x["date"])).fetchone()
                    if m:
                        st = "added"            # you added it by hand already: the bank's copy fills it in
            rows.append({**x, "cat": guess(c, x["payee"], x["raw"], x["amount"], cm), "state": st})
    tok = secrets.token_urlsafe(12)
    PREVIEWS[tok] = {"rows": rows, "user": sess["user"], "at": time.time(), "name": name, "source": source, "acct_tail": r.get("account", "")}
    for k in [k for k, v in PREVIEWS.items() if time.time() - v["at"] > 3600]:
        PREVIEWS.pop(k, None)
    dates = [x["date"] for x in rows]
    return {"token": tok, "format": r.get("format"), "account": acct["id"] if acct else None, "rows": rows[:500], "count": len(rows),
            "new": sum(1 for x in rows if not x["state"]), "have": sum(1 for x in rows if x["state"] == "have"),
            "from": min(dates) if dates else None, "to": max(dates) if dates else None, "problem": r.get("problem", ""),
            "header": r.get("header"), "mapping": r.get("mapping"), "sample": r.get("sample"), "flipped": r.get("flipped", False), "name": name}


def commit_import(sess, b):
    p = PREVIEWS.get(str(b.get("token", "")))
    if not p or p["user"] != sess["user"]:
        return {"error": "That preview has run out. Add the file again."}, 400
    with db() as c:
        accs = {a["id"]: a for a in visible_accounts(c, sess)}
        acct = int(b.get("account") or 0)
        if acct not in accs:
            return {"error": "Pick which account this statement is for."}, 400
        skip = set(int(i) for i in b.get("skip") or [])
        change = {int(k): v for k, v in (b.get("cats") or {}).items()}
        new_ids, filled, same = [], 0, 0
        for i, x in enumerate(p["rows"]):
            if i in skip:
                continue
            cat = change.get(i, x["cat"])
            cat = int(cat) if cat else None
            if c.execute("SELECT 1 FROM tx WHERE account=? AND ext=?", (acct, x["ext"])).fetchone():
                same += 1
                continue
            m = c.execute("""SELECT id FROM tx WHERE account=? AND (ext IS NULL OR ext LIKE 'q:%' OR ext LIKE 'actual:%') AND amount=? AND deleted IS NULL
                             AND ABS(julianday(date)-julianday(?))<=4 ORDER BY ABS(julianday(date)-julianday(?)) LIMIT 1""",
                          (acct, x["amount"], x["date"], x["date"])).fetchone()
            if m:
                c.execute("UPDATE tx SET ext=?, raw=?, date=? WHERE id=?", (x["ext"], x["raw"], x["date"], m["id"]))
                filled += 1
                continue
            cur = c.execute("""INSERT INTO tx (account, date, amount, payee, raw, cat, note, ext, added, by) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                            (acct, x["date"], x["amount"], x["payee"], x["raw"], cat, x.get("note", ""), x["ext"], time.time(), sess["user"]))
            new_ids.append(cur.lastrowid)
            if i in change and cat:
                learn(c, x["payee"], cat)
        c.execute("UPDATE accounts SET last_import=?, ext=CASE WHEN ?!='' THEN ? ELSE ext END WHERE id=?",
                  (time.time(), p["acct_tail"], p["acct_tail"], acct))
        got = match_new(c, sess, new_ids)
    if p.get("source"):
        src = os.path.join(INBOX, p["source"])
        done = os.path.join(INBOX, ".imported")
        try:
            os.makedirs(done, exist_ok=True)
            os.replace(src, os.path.join(done, f"{time.strftime('%Y-%m-%d')} {p['source']}"))
        except OSError:
            pass
    PREVIEWS.pop(str(b.get("token")), None)
    return {"ok": True, "added": len(new_ids), "filled": filled, "same": same, **got}, 200


# ================================================================ bringing a budget across from Actual
def import_actual(src, user=""):
    import actual
    data = actual.read(src)
    with db() as c:
        cm = {v["name"].lower(): k for k, v in cats(c).items()}
        map_c = {}
        for aid, a in data["categories"].items():
            k = cm.get(a["name"].lower())
            if not k:
                kind = "income" if a["income"] else "spend"
                k = c.execute("INSERT INTO categories (name, grp, icon, kind, sort, hidden) VALUES (?,?,?,?,?,?)",
                              (a["name"], a["group"] if not a["income"] else "Income", "dots", kind, 500, 1 if a["hidden"] else 0)).lastrowid
                cm[a["name"].lower()] = k
            map_c[aid] = k
        transfer_cat = next((k for k, v in cats(c).items() if v["kind"] == "transfer"), None)
        map_a = {}
        for aid, a in data["accounts"].items():
            ex = c.execute("SELECT id FROM accounts WHERE ext=?", ("actual:" + aid,)).fetchone()
            if ex:
                map_a[aid] = ex["id"]
                continue
            low = a["name"].lower()
            kind = "savings" if re.search(r"sav|isa|pot|invest|rainy", low) or a["offbudget"] else "credit" if re.search(r"credit|card|amex|barclaycard", low) else "current"
            map_a[aid] = c.execute("INSERT INTO accounts (name, kind, opening, opened, owner, shared, closed, ext) VALUES (?,?,?,?,?,1,?,?)",
                                   (a["name"], kind, a["opening"], a.get("opened", ""), user, 1 if a["closed"] else 0, "actual:" + aid)).lastrowid
        added = 0
        for t in data["transactions"]:
            cat = transfer_cat if t["transfer"] else map_c.get(t["cat"])
            try:
                c.execute("""INSERT INTO tx (account, date, amount, payee, raw, cat, note, ext, added, by) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                          (map_a[t["account"]], t["date"], t["amount"], t["payee"], "", cat, t["note"], "actual:" + t["id"], time.time(), "Actual"))
                added += 1
            except sqlite3.IntegrityError:
                pass
        for mth, cat, amt in data["limits"]:
            if cat in map_c:
                c.execute("INSERT OR REPLACE INTO limits (cat, month, amount) VALUES (?,?,?)", (map_c[cat], mth, amt))
        # what you'd chosen for each payee, so new statements sort the same way
        for t in data["transactions"]:
            if t["cat"] in map_c and not t["transfer"]:
                learn(c, t["payee"], map_c[t["cat"]])
    set_conf("from_actual", {"at": time.time(), "name": data["name"], "tx": added, "accounts": len(data["accounts"])})
    return {"name": data["name"], "accounts": len(data["accounts"]), "transactions": added, "categories": len(data["categories"])}


# ================================================================ savings and investments (Ghostfolio)
_gf = {"jwt": None, "at": 0, "cache": None, "cache_at": 0}


def gf_conf():
    try:
        with open(GF_CONF) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def gf_call(method, path, body=None):
    c = gf_conf()
    if not c or not c.get("ghostfolio_token"):
        raise RuntimeError("not set up")
    base = c.get("ghostfolio_url", "http://127.0.0.1:3333").rstrip("/")

    def raw(m, p, b=None, auth=True):
        h = {"Content-Type": "application/json"} if b is not None else {}
        if auth:
            h["Authorization"] = "Bearer " + _gf["jwt"]
        req = urllib.request.Request(base + p, method=m, data=json.dumps(b).encode() if b is not None else None, headers=h)
        with urllib.request.urlopen(req, timeout=20) as r:
            d = r.read()
            return json.loads(d) if d else None

    if not _gf["jwt"] or time.time() - _gf["at"] > 3600:
        _gf["jwt"] = raw("POST", "/api/v1/auth/anonymous", {"accessToken": c["ghostfolio_token"]}, auth=False)["authToken"]
        _gf["at"] = time.time()
    return raw(method, path, body)


def investments(fresh=False):
    if not fresh and _gf["cache"] and time.time() - _gf["cache_at"] < 300:
        return _gf["cache"]
    c = gf_conf()
    if not c:
        return {"setup": False}
    try:
        res = gf_call("GET", "/api/v1/accounts")
        manual = set(c.get("manual_accounts", []))
        accs = []
        for a in res.get("accounts", []):
            if a.get("isExcluded"):
                continue
            val = a.get("valueInBaseCurrency", a.get("value", a.get("balance", 0))) or 0
            accs.append({"id": a["id"], "name": a["name"], "value": round(val * 100), "cash": round((a.get("balanceInBaseCurrency", a.get("balance", 0)) or 0) * 100),
                         "manual": a["id"] in manual, "platform": (a.get("platform") or {}).get("name", "")})
        total = res.get("totalValueInBaseCurrency")
        out = {"setup": True, "accounts": accs, "total": round(total * 100) if total is not None else sum(a["value"] for a in accs)}
        try:
            perf = gf_call("GET", "/api/v2/portfolio/performance?range=ytd").get("performance", {})
            out["ytd"] = round((perf.get("netPerformance") or 0) * 100)
            out["ytdPct"] = perf.get("netPerformancePercentage")
        except Exception:
            pass
    except Exception as e:
        out = {"setup": True, "error": "Couldn't reach your investments right now." if not isinstance(e, urllib.error.HTTPError) else f"Investments said no ({e.code})."}
    _gf["cache"], _gf["cache_at"] = out, time.time()
    return out


# ================================================================ accounts (Mythstead's)
TRIES = {}


def check_account(user, password):
    salt = secrets.token_hex(6)
    tok = hashlib.md5((password + salt).encode()).hexdigest()
    q = urllib.parse.urlencode({"u": user, "t": tok, "s": salt, "v": "1.16.1", "c": "chrysos", "f": "json", "username": user})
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
            "Authorization": 'MediaBrowser Client="Chrysos", Device="Server", DeviceId="chrysos", Version="1.0"'})
        with urllib.request.urlopen(req, timeout=10) as r:
            u = json.load(r).get("User") or {}
        return True, bool((u.get("Policy") or {}).get("IsAdministrator"))
    except Exception:
        return False, False


def session_of(handler):
    cookie = handler.headers.get("Cookie") or ""
    m = re.search(r"(?:^|;\s*)chrysos=([A-Za-z0-9_-]{20,})", cookie)
    tok = m.group(1) if m else ""
    if not tok:
        return None
    with db() as c:
        s = c.execute("SELECT * FROM sessions WHERE token=? AND expires > ?", (tok, time.time())).fetchone()
    return {"user": s["user"], "admin": bool(s["admin"]), "token": tok} if s else None


def olympus_glance(handler):
    """Olympus's home page: this month in one line (it signs with the key only it and Chrysos can read)."""
    try:
        with open(os.path.join(DATA, "olympus.key")) as f:
            key = f.read().strip()
    except OSError:
        return False
    return secrets.compare_digest(handler.headers.get("X-Chrysos-Key", ""), key)


# ================================================================ the web server
def num(v, lo=None, hi=None):
    n = int(round(float(v)))
    if (lo is not None and n < lo) or (hi is not None and n > hi):
        raise ValueError("out of range")
    return n


def valid_date(s):
    return dt.date.fromisoformat(str(s)[:10]).isoformat()


class Handler(SimpleHTTPRequestHandler):
    server_version = "Chrysos"

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=WEB, **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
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

    def body(self, limit=2_000_000):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            raise ValueError("too big")
        raw = self.rfile.read(n) if n else b""
        return json.loads(raw or b"{}")

    def raw_body(self, limit=20_000_000):
        n = int(self.headers.get("Content-Length") or 0)
        if not n or n > limit:
            raise ValueError("That file is empty or over 20 MB.")
        return self.rfile.read(n)

    def route(self, method):
        u = urllib.parse.urlsplit(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        path = u.path
        if method == "GET" and path == "/api/health":
            return self.j({"ok": True})
        if method == "GET" and path == "/api/glance":
            if not olympus_glance(self):
                return self.j({"error": "No"}, 403)
            m = month_of(today())
            o = overview({"user": "", "admin": True}, m)
            return self.j({k: o[k] for k in ("month", "budget", "spent", "spentLimited", "left", "daysLeft", "income")}
                          | {"unsorted": o["unsorted"]["n"], "waiting": o["waiting"], "late": sum(1 for x in o["upcoming"] if x["late"]),
                             "dueSoon": [{"name": x["name"], "amount": x["amount"], "due": x["due"]} for x in o["upcoming"][:3]]})
        if method == "POST" and path == "/api/login":
            return self.login()
        sess = session_of(self)
        if not sess:
            return self.j({"error": "Sign in first."}, 401)
        name = f"{method.lower()}_" + path[5:].strip("/").replace("/", "_").replace("-", "_")
        m = re.fullmatch(r"(.*?)_(\d+)(_[a-z_]+)?", name)
        arg = None
        if m:
            name, arg = m.group(1) + (m.group(3) or ""), int(m.group(2))
        fn = getattr(self, name, None) if path.startswith("/api/") else None
        if not fn:
            return self.j({"error": "Not found"}, 404)
        try:
            out = fn(sess, q, arg) if arg is not None else fn(sess, q)
        except ValueError as e:
            return self.j({"error": str(e) if str(e) and not str(e).startswith(("invalid", "could not")) else "That didn't make sense."}, 400)
        if isinstance(out, tuple):
            return self.j(*out)
        if out is not None:
            return self.j(out)

    def do_GET(self):
        if not self.path.startswith("/api/"):
            return super().do_GET()
        return self.route("GET")

    def do_POST(self):
        return self.route("POST")

    def do_PATCH(self):
        return self.route("PATCH")

    def do_DELETE(self):
        return self.route("DELETE")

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
                      headers={"Set-Cookie": f"chrysos={tok}; Path=/; Max-Age={30 * 86400}; HttpOnly; SameSite=Lax"})

    def post_logout(self, sess, q):
        with db() as c:
            c.execute("DELETE FROM sessions WHERE token=?", (sess["token"],))
        return self.j({"ok": True}, headers={"Set-Cookie": "chrysos=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"})

    def get_me(self, sess, q):
        with db() as c:
            n_acc = c.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
            n_tx = c.execute("SELECT COUNT(*) FROM tx WHERE deleted IS NULL").fetchone()[0]
        return {"user": sess["user"], "admin": sess["admin"], "links": {k: {"port": p, "ts": t} for k, (p, t) in LINKS.items()},
                "athena": os.path.exists(ATHENA_DB), "investments": bool(gf_conf()), "fresh": not n_acc and not n_tx,
                "actual": actual_available(), "fromActual": conf("from_actual"), "today": today().isoformat()}

    # ---------- the month
    def get_overview(self, sess, q):
        m = q.get("month") or month_of(today())
        if not re.fullmatch(r"\d{4}-\d{2}", m):
            raise ValueError("Which month?")
        return overview(sess, m)

    # ---------- payments
    def get_tx(self, sess, q):
        with db() as c:
            ids = acc_ids(c, sess)
            where, args = [f"deleted IS NULL AND account IN ({qmarks(ids)})"], list(ids)
            if q.get("month"):
                s, e = month_bounds(q["month"])
                where.append("date>=? AND date<?"); args += [s, e]
            if q.get("account"):
                where.append("account=?"); args.append(int(q["account"]))
            if q.get("cat") == "none":
                where.append("cat IS NULL")
            elif q.get("cat"):
                where.append("cat=?"); args.append(int(q["cat"]))
            if q.get("q"):
                like = f"%{q['q']}%"
                where.append("(payee LIKE ? OR raw LIKE ? OR note LIKE ? OR printf('%.2f', abs(amount)/100.0) LIKE ?)"); args += [like, like, like, like]
            lim = min(int(q.get("limit") or 200), 1000)
            off = int(q.get("offset") or 0)
            rows = c.execute(f"SELECT * FROM tx WHERE {' AND '.join(where)} ORDER BY date DESC, id DESC LIMIT ? OFFSET ?", args + [lim + 1, off]).fetchall()
            total = c.execute(f"SELECT COALESCE(SUM(amount),0) s, COUNT(*) n FROM tx WHERE {' AND '.join(where)}", args).fetchone()
        letters = {L["id"]: L["title"] for L in athena_letters(sess, ids=[r["letter"] for r in rows if r["letter"]])} if any(r["letter"] for r in rows) else {}
        return {"tx": [tx_out(r, letters=letters) for r in rows[:lim]], "more": len(rows) > lim, "sum": total["s"], "n": total["n"]}

    def post_tx(self, sess, q):
        """Quick add: an amount, a category, and (optionally) who it was."""
        b = self.body()
        with db() as c:
            ids = acc_ids(c, sess)
            acct = int(b.get("account") or 0) or conf(f"last_account:{sess['user']}") or (ids[0] if ids else None)
            if not acct or acct not in ids:
                if ids:
                    raise ValueError("Pick an account.")
                acct = c.execute("INSERT INTO accounts (name, kind, owner) VALUES ('Cash', 'cash', ?)", (sess["user"],)).lastrowid
            amount = num(b.get("amount"), -100_000_000, 100_000_000)
            if not amount:
                raise ValueError("How much?")
            cat = int(b["cat"]) if b.get("cat") else None
            payee = str(b.get("payee") or "").strip()[:80]
            if not payee and cat:
                payee = cats(c).get(cat, {}).get("name", "")
            date = valid_date(b.get("date") or today().isoformat())
            cur = c.execute("""INSERT INTO tx (account, date, amount, payee, cat, note, ext, letter, added, by) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                            (acct, date, amount, payee or "Payment", cat, str(b.get("note") or "")[:500], "q:" + secrets.token_hex(6),
                             int(b["letter"]) if b.get("letter") else None, time.time(), sess["user"]))
            if cat and payee:
                learn(c, payee, cat)
            got = match_new(c, sess, [cur.lastrowid])
            if b.get("letter"):
                athena_mark_paid(int(b["letter"]))
            r = c.execute("SELECT * FROM tx WHERE id=?", (cur.lastrowid,)).fetchone()
        set_conf(f"last_account:{sess['user']}", acct)
        return {"ok": True, "tx": tx_out(r), **got}

    def patch_tx(self, sess, q, tid):
        b = self.body()
        with db() as c:
            r = c.execute("SELECT * FROM tx WHERE id=? AND deleted IS NULL", (tid,)).fetchone()
            if not r or r["account"] not in acc_ids(c, sess):
                return {"error": "That payment isn't here."}, 404
            sets, args = [], []
            for k in ("payee", "note"):
                if k in b:
                    sets.append(f"{k}=?"); args.append(str(b[k] or "").strip()[:500 if k == "note" else 80])
            if "date" in b:
                sets.append("date=?"); args.append(valid_date(b["date"]))
            if "amount" in b:
                sets.append("amount=?"); args.append(num(b["amount"], -100_000_000, 100_000_000))
            if "account" in b:
                if int(b["account"]) not in acc_ids(c, sess):
                    raise ValueError("Pick an account.")
                sets.append("account=?"); args.append(int(b["account"]))
            if "letter" in b:
                sets.append("letter=?"); args.append(int(b["letter"]) if b["letter"] else None)
            more = 0
            if "cat" in b:
                cat = int(b["cat"]) if b["cat"] else None
                sets.append("cat=?"); args.append(cat)
                if cat and b.get("learn", True):
                    learn(c, b.get("payee", r["payee"]), cat)
                    # the others from the same place, still unsorted, follow
                    same = [x["id"] for x in c.execute("SELECT id, payee FROM tx WHERE cat IS NULL AND deleted IS NULL AND id!=?", (tid,))
                            if money.payee_key(x["payee"]) == money.payee_key(r["payee"])]
                    if same:
                        c.execute(f"UPDATE tx SET cat=? WHERE id IN ({qmarks(same)})", [cat, *same])
                        more = len(same)
            if sets:
                c.execute(f"UPDATE tx SET {', '.join(sets)} WHERE id=?", args + [tid])
            if b.get("letter"):
                athena_mark_paid(int(b["letter"]))
            r = c.execute("SELECT * FROM tx WHERE id=?", (tid,)).fetchone()
        return {"ok": True, "tx": tx_out(r), "alsoSorted": more}

    def delete_tx(self, sess, q, tid):
        with db() as c:
            r = c.execute("SELECT * FROM tx WHERE id=? AND deleted IS NULL", (tid,)).fetchone()
            if not r or r["account"] not in acc_ids(c, sess):
                return {"error": "That payment isn't here."}, 404
            c.execute("UPDATE tx SET deleted=? WHERE id=?", (time.time(), tid))
        return {"ok": True}

    def post_tx_restore(self, sess, q, tid):
        with db() as c:
            r = c.execute("SELECT * FROM tx WHERE id=?", (tid,)).fetchone()
            if not r or r["account"] not in acc_ids(c, sess):
                return {"error": "That payment isn't here."}, 404
            c.execute("UPDATE tx SET deleted=NULL WHERE id=?", (tid,))
        return {"ok": True}

    def post_bulk(self, sess, q):
        """Several payments at once: a category, or the bin. Returns what they were, for Undo."""
        b = self.body()
        ids = [int(i) for i in b.get("ids") or []][:2000]
        with db() as c:
            mine = set(acc_ids(c, sess))
            rows = [r for r in c.execute(f"SELECT * FROM tx WHERE id IN ({qmarks(ids)})", ids) if r["account"] in mine]
            ids = [r["id"] for r in rows]
            before = [{"id": r["id"], "cat": r["cat"], "deleted": r["deleted"]} for r in rows]
            if b.get("undo"):
                for x in b["undo"]:
                    if int(x["id"]) in mine_ids(rows):
                        c.execute("UPDATE tx SET cat=?, deleted=? WHERE id=?", (x.get("cat"), x.get("deleted"), int(x["id"])))
                return {"ok": True}
            if b.get("delete"):
                c.execute(f"UPDATE tx SET deleted=? WHERE id IN ({qmarks(ids)})", [time.time(), *ids])
            elif "cat" in b:
                cat = int(b["cat"]) if b["cat"] else None
                c.execute(f"UPDATE tx SET cat=? WHERE id IN ({qmarks(ids)})", [cat, *ids])
                if cat and b.get("learn", True):
                    for r in rows:
                        learn(c, r["payee"], cat)
        return {"ok": True, "n": len(ids), "before": before}

    # ---------- categories and limits
    def get_categories(self, sess, q):
        m = q.get("month") or month_of(today())
        with db() as c:
            out = []
            for k, v in cats(c).items():
                out.append({**v, "limit": limit_for(c, k, m), "rules": c.execute("SELECT COUNT(*) FROM rules WHERE cat=?", (k,)).fetchone()[0]})
        return {"categories": out}

    def post_categories(self, sess, q):
        b = self.body()
        name = str(b.get("name") or "").strip()[:40]
        if not name:
            raise ValueError("Give it a name.")
        kind = b.get("kind") if b.get("kind") in ("spend", "income", "transfer") else "spend"
        with db() as c:
            if c.execute("SELECT 1 FROM categories WHERE name=? COLLATE NOCASE", (name,)).fetchone():
                raise ValueError("There's already a category called that.")
            k = c.execute("INSERT INTO categories (name, grp, icon, kind, sort) VALUES (?,?,?,?,?)",
                          (name, str(b.get("grp") or "Everyday")[:30], str(b.get("icon") or "dots")[:20], kind,
                           (c.execute("SELECT MAX(sort) FROM categories").fetchone()[0] or 0) + 1)).lastrowid
            if b.get("limit"):
                c.execute("INSERT OR REPLACE INTO limits VALUES (?,?,?)", (k, month_of(today()), num(b["limit"], 0, 100_000_000)))
        return {"ok": True, "id": k}

    def patch_categories(self, sess, q, cid):
        b = self.body()
        with db() as c:
            if not c.execute("SELECT 1 FROM categories WHERE id=?", (cid,)).fetchone():
                return {"error": "No such category."}, 404
            for k in ("name", "grp", "icon"):
                if k in b and str(b[k]).strip():
                    c.execute(f"UPDATE categories SET {k}=? WHERE id=?", (str(b[k]).strip()[:40], cid))
            if "hidden" in b:
                c.execute("UPDATE categories SET hidden=? WHERE id=?", (1 if b["hidden"] else 0, cid))
            if "sort" in b:
                c.execute("UPDATE categories SET sort=? WHERE id=?", (int(b["sort"]), cid))
            if "limit" in b:
                # from this month on (earlier months keep what they had)
                m = b.get("month") or month_of(today())
                c.execute("INSERT OR REPLACE INTO limits VALUES (?,?,?)", (cid, m, num(b["limit"] or 0, 0, 100_000_000)))
        return {"ok": True}

    def delete_categories(self, sess, q, cid):
        move = int(q["to"]) if q.get("to") else None
        with db() as c:
            n = c.execute("SELECT COUNT(*) FROM tx WHERE cat=? AND deleted IS NULL", (cid,)).fetchone()[0]
            c.execute("UPDATE tx SET cat=? WHERE cat=?", (move, cid))
            c.execute("UPDATE rules SET cat=? WHERE cat=?", (move, cid))
            c.execute("UPDATE bills SET cat=? WHERE cat=?", (move, cid))
            c.execute("DELETE FROM limits WHERE cat=?", (cid,))
            c.execute("DELETE FROM categories WHERE id=?", (cid,))
        return {"ok": True, "moved": n}

    def post_limits_copy(self, sess, q):
        """Use last month's limits for this month too (handy after changing them for one month)."""
        b = self.body()
        m = b.get("month") or month_of(today())
        prev = add_months(dt.date.fromisoformat(m + "-01"), -1).isoformat()[:7]
        with db() as c:
            for k in cats(c):
                c.execute("INSERT OR REPLACE INTO limits VALUES (?,?,?)", (k, m, limit_for(c, k, prev)))
        return {"ok": True}

    def get_limits_suggest(self, sess, q):
        """What you usually spend per category (the last three full months), to start limits from."""
        t = today()
        with db() as c:
            ids = acc_ids(c, sess)
            out = {}
            s = month_bounds(add_months(t.replace(day=1), -3).isoformat()[:7])[0]
            e = month_bounds(add_months(t.replace(day=1), -1).isoformat()[:7])[1]
            for r in c.execute(f"""SELECT cat, -SUM(amount) s FROM tx t JOIN categories k ON k.id=t.cat WHERE t.deleted IS NULL AND k.kind='spend'
                                  AND date>=? AND date<? AND account IN ({qmarks(ids)}) GROUP BY cat""", [s, e, *ids]):
                if r["s"] and r["s"] > 0:
                    out[r["cat"]] = int(round(r["s"] / 3 / 500.0) * 500)       # to the nearest £5
        return {"usual": out}

    # ---------- accounts
    def get_accounts(self, sess, q):
        with db() as c:
            return {"accounts": account_list(c, sess)}

    def post_accounts(self, sess, q):
        b = self.body()
        name = str(b.get("name") or "").strip()[:40]
        if not name:
            raise ValueError("Give it a name.")
        kind = b.get("kind") if b.get("kind") in ("current", "savings", "credit", "cash") else "current"
        bal = num(b.get("balance") or 0, -100_000_000, 100_000_000)
        with db() as c:
            k = c.execute("INSERT INTO accounts (name, kind, opening, opened, owner, shared, sort) VALUES (?,?,?,?,?,?,?)",
                          (name, kind, bal, today().isoformat(), sess["user"], 0 if b.get("private") else 1,
                           (c.execute("SELECT MAX(sort) FROM accounts").fetchone()[0] or 0) + 1)).lastrowid
        return {"ok": True, "id": k}

    def patch_accounts(self, sess, q, aid):
        b = self.body()
        with db() as c:
            a = c.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
            if not a or aid not in acc_ids(c, sess):
                return {"error": "No such account."}, 404
            if "name" in b and str(b["name"]).strip():
                c.execute("UPDATE accounts SET name=? WHERE id=?", (str(b["name"]).strip()[:40], aid))
            if b.get("kind") in ("current", "savings", "credit", "cash"):
                c.execute("UPDATE accounts SET kind=? WHERE id=?", (b["kind"], aid))
            if "closed" in b:
                c.execute("UPDATE accounts SET closed=? WHERE id=?", (1 if b["closed"] else 0, aid))
            if "private" in b and (a["owner"] == sess["user"] or sess["admin"]):
                c.execute("UPDATE accounts SET shared=? WHERE id=?", (0 if b["private"] else 1, aid))
            if "balance" in b:
                # "the bank says I have £x": the difference goes in as an adjustment, so past months stay as they were
                want = num(b["balance"], -100_000_000, 100_000_000)
                have = a["opening"] + c.execute("SELECT COALESCE(SUM(amount),0) FROM tx WHERE account=? AND deleted IS NULL", (aid,)).fetchone()[0]
                if want != have:
                    tc = next((k for k, v in cats(c).items() if v["kind"] == "transfer"), None)
                    c.execute("INSERT INTO tx (account, date, amount, payee, cat, ext, added, by) VALUES (?,?,?,?,?,?,?,?)",
                              (aid, today().isoformat(), want - have, "Balance correction", tc, "q:" + secrets.token_hex(6), time.time(), sess["user"]))
        return {"ok": True}

    def delete_accounts(self, sess, q, aid):
        with db() as c:
            if aid not in acc_ids(c, sess):
                return {"error": "No such account."}, 404
            n = c.execute("SELECT COUNT(*) FROM tx WHERE account=? AND deleted IS NULL", (aid,)).fetchone()[0]
            if n and q.get("sure") != "1":
                return {"error": f"It has {n} payments. Close it instead to keep them, or confirm to remove it and its payments.", "n": n}, 409
            c.execute("UPDATE tx SET deleted=? WHERE account=?", (time.time(), aid))
            c.execute("DELETE FROM accounts WHERE id=?", (aid,))
        return {"ok": True}

    # ---------- bills
    def get_bills(self, sess, q):
        with db() as c:
            bills = [dict(r) for r in c.execute("SELECT * FROM bills WHERE ended=0 ORDER BY next")]
        letters = {L["id"]: L["title"] for L in athena_letters(sess, ids=[b["letter"] for b in bills if b["letter"]])} if any(b["letter"] for b in bills) else {}
        for b in bills:
            b["letterTitle"] = letters.get(b["letter"], "")
        return {"bills": bills, "upcoming": upcoming(sess, 62), "suggestions": suggestions(sess),
                "monthly": sum(b["amount"] * {"week": 52 / 12, "fortnight": 26 / 12, "month": 1, "quarter": 1 / 3, "year": 1 / 12}.get(b["every"], 0) for b in bills)}

    def post_bills(self, sess, q):
        b = self.body()
        name = str(b.get("name") or "").strip()[:60]
        if not name:
            raise ValueError("Who's it to?")
        every = b.get("every") if b.get("every") in ("week", "fortnight", "month", "quarter", "year", "once") else "month"
        with db() as c:
            k = c.execute("""INSERT INTO bills (name, amount, every, next, cat, account, letter, match, added) VALUES (?,?,?,?,?,?,?,?,?)""",
                          (name, num(b.get("amount") or 0, 0, 100_000_000), every, valid_date(b.get("next") or today().isoformat()),
                           int(b["cat"]) if b.get("cat") else None, int(b["account"]) if b.get("account") else None,
                           int(b["letter"]) if b.get("letter") else None, money.payee_key(b.get("match") or name), time.time())).lastrowid
            if b.get("key"):
                c.execute("INSERT OR IGNORE INTO hidden_suggestions VALUES (?)", (b["key"],))
            # already paid this time? (a payment that came in before the bill was added)
            recent = [r["id"] for r in c.execute("SELECT id FROM tx WHERE deleted IS NULL AND amount<0 AND date>=?", ((today() - dt.timedelta(days=12)).isoformat(),))]
            match_new(c, sess, recent)
        return {"ok": True, "id": k}

    def patch_bills(self, sess, q, bid):
        b = self.body()
        with db() as c:
            r = c.execute("SELECT * FROM bills WHERE id=?", (bid,)).fetchone()
            if not r:
                return {"error": "No such bill."}, 404
            if b.get("paid"):
                # paid some other way (cash, a card not in Chrysos): on to the next one
                nxt = advance(r["next"], r["every"]) if r["every"] != "once" else r["next"]
                c.execute("UPDATE bills SET last=?, next=?, ended=? WHERE id=?", (r["next"], nxt, 1 if r["every"] == "once" else 0, bid))
                if r["letter"]:
                    athena_mark_paid(r["letter"])
                return {"ok": True}
            for k in ("name", "match"):
                if k in b:
                    c.execute(f"UPDATE bills SET {k}=? WHERE id=?", (str(b[k]).strip()[:60] if k == "name" else money.payee_key(b[k]), bid))
            if "amount" in b:
                c.execute("UPDATE bills SET amount=? WHERE id=?", (num(b["amount"] or 0, 0, 100_000_000), bid))
            if "next" in b:
                c.execute("UPDATE bills SET next=? WHERE id=?", (valid_date(b["next"]), bid))
            if b.get("every") in ("week", "fortnight", "month", "quarter", "year", "once"):
                c.execute("UPDATE bills SET every=? WHERE id=?", (b["every"], bid))
            if "cat" in b:
                c.execute("UPDATE bills SET cat=? WHERE id=?", (int(b["cat"]) if b["cat"] else None, bid))
            if "letter" in b:
                c.execute("UPDATE bills SET letter=? WHERE id=?", (int(b["letter"]) if b["letter"] else None, bid))
        return {"ok": True}

    def delete_bills(self, sess, q, bid):
        with db() as c:
            c.execute("UPDATE bills SET ended=1 WHERE id=?", (bid,))
        return {"ok": True}

    def post_suggestions_hide(self, sess, q):
        b = self.body()
        with db() as c:
            c.execute("INSERT OR IGNORE INTO hidden_suggestions VALUES (?)", (str(b.get("key", ""))[:80],))
        return {"ok": True}

    def post_letters_paid(self, sess, q, lid):
        """A letter in Athena paid some other way: tick it off (in Athena too)."""
        if not any(L["id"] == lid for L in athena_letters(sess, ids=[lid])):
            return {"error": "That letter isn't here."}, 404
        return {"ok": athena_mark_paid(lid)}

    def get_letters(self, sess, q):
        return {"letters": [{**L, "pence": pence_of(L["amount"])} for L in athena_letters(sess, q.get("q", "").strip()[:60])]}

    # ---------- statements
    def post_import_preview(self, sess, q):
        raw = self.raw_body()
        mapping = json.loads(q["mapping"]) if q.get("mapping") else None
        return preview(sess, raw, os.path.basename(q.get("name") or "statement.csv"), q.get("account"), mapping)

    def get_inbox(self, sess, q):
        out = []
        for f in inbox_files():
            p = os.path.join(INBOX, f)
            out.append({"name": f, "size": os.path.getsize(p), "added": os.path.getmtime(p)})
        return {"files": out}

    def post_inbox_preview(self, sess, q):
        name = os.path.basename(q.get("name") or "")
        if name not in inbox_files():
            return {"error": "That statement isn't waiting any more."}, 404
        with open(os.path.join(INBOX, name), "rb") as f:
            raw = f.read(20_000_000)
        mapping = json.loads(q["mapping"]) if q.get("mapping") else None
        return preview(sess, raw, name, q.get("account"), mapping, source=name)

    def delete_inbox(self, sess, q):
        name = os.path.basename(q.get("name") or "")
        if name not in inbox_files():
            return {"error": "That statement isn't waiting any more."}, 404
        done = os.path.join(INBOX, ".imported")
        os.makedirs(done, exist_ok=True)
        os.replace(os.path.join(INBOX, name), os.path.join(done, f"{time.strftime('%Y-%m-%d')} (not imported) {name}"))
        return {"ok": True}

    def post_import(self, sess, q):
        return commit_import(sess, self.body())

    # ---------- from Actual
    def post_actual(self, sess, q):
        if not sess["admin"]:
            return {"error": "Only an admin can bring a budget across."}, 403
        raw = self.raw_body(200_000_000)
        import actual
        tmp = os.path.join(DATA, "actual-upload.zip")
        with open(tmp, "wb") as f:
            f.write(raw)
        try:
            return {"ok": True, **import_actual(tmp, sess["user"])}
        except actual.NotReadable as e:
            return {"error": str(e)}, 400
        finally:
            os.remove(tmp)

    def post_actual_server(self, sess, q):
        """The copy of Actual's folder the update left for Chrysos (see setup.sh)."""
        if not sess["admin"]:
            return {"error": "Only an admin can bring a budget across."}, 403
        src = os.path.join(DATA, "from-actual")
        if not os.path.isdir(src):
            return {"error": "There's no Actual budget on this PC to bring across."}, 404
        import actual
        try:
            return {"ok": True, **import_actual(src, sess["user"])}
        except actual.NotReadable as e:
            return {"error": str(e)}, 400

    # ---------- savings and investments
    def get_investments(self, sess, q):
        return investments(q.get("fresh") == "1")

    def post_investments_balance(self, sess, q):
        b = self.body()
        c = gf_conf() or {}
        if b.get("id") not in c.get("manual_accounts", []):
            return {"error": "That one updates by itself."}, 403
        bal = round(float(b["balance"]), 2)
        if bal < 0 or bal > 10_000_000:
            raise ValueError("That balance doesn't look right.")
        gf_call("POST", f"/api/v1/accounts/{b['id']}/balances", {"balance": bal, "date": today().isoformat()})
        _gf["cache"] = None
        return {"ok": True}

    # ---------- trends: spending by month, for the chart
    def get_trends(self, sess, q):
        t = today().replace(day=1)
        months = [add_months(t, -i).isoformat()[:7] for i in range(11, -1, -1)]
        with db() as c:
            ids = acc_ids(c, sess)
            out = []
            for m in months:
                s, e = month_bounds(m)
                r = c.execute(f"""SELECT SUM(CASE WHEN k.kind='spend' OR (t.cat IS NULL AND t.amount<0) THEN -t.amount ELSE 0 END) spent,
                                  SUM(CASE WHEN k.kind='income' THEN t.amount ELSE 0 END) inc FROM tx t LEFT JOIN categories k ON k.id=t.cat
                                  WHERE t.deleted IS NULL AND date>=? AND date<? AND account IN ({qmarks(ids)})""", [s, e, *ids]).fetchone()
                out.append({"month": m, "spent": r["spent"] or 0, "income": r["inc"] or 0})
            cat = int(q["cat"]) if q.get("cat") else None
            by = []
            if cat:
                for m in months:
                    s, e = month_bounds(m)
                    r = c.execute(f"SELECT -SUM(amount) s FROM tx WHERE deleted IS NULL AND cat=? AND date>=? AND date<? AND account IN ({qmarks(ids)})", [cat, s, e, *ids]).fetchone()
                    by.append({"month": m, "spent": r["s"] or 0, "limit": limit_for(c, cat, m)})
        return {"months": out, "cat": by}

    def get_export(self, sess, q):
        """Every payment you can see, as a spreadsheet file."""
        import csv
        import io
        with db() as c:
            ids = acc_ids(c, sess)
            cm = cats(c)
            an = {a["id"]: a["name"] for a in visible_accounts(c, sess)}
            rows = c.execute(f"SELECT * FROM tx WHERE deleted IS NULL AND account IN ({qmarks(ids)}) ORDER BY date, id", ids).fetchall()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Date", "Account", "Payee", "Category", "Amount", "Note", "As the bank wrote it"])
        for r in rows:
            w.writerow([r["date"], an.get(r["account"], ""), r["payee"], cm.get(r["cat"], {}).get("name", ""), f"{r['amount'] / 100:.2f}", r["note"], r["raw"]])
        data = buf.getvalue().encode("utf-8-sig")
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f"attachment; filename=\"Chrysos {today().isoformat()}.csv\"")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def mine_ids(rows):
    return {r["id"] for r in rows}


def actual_available():
    return os.path.isdir(os.path.join(DATA, "from-actual")) and not conf("from_actual")


# ================================================================ housekeeping
def housekeeping():
    while True:
        try:
            with db() as c:
                c.execute("DELETE FROM tx WHERE deleted IS NOT NULL AND deleted < ?", (time.time() - BIN_DAYS * 86400,))
                c.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
            done = os.path.join(INBOX, ".imported")
            if os.path.isdir(done):
                for f in os.listdir(done):
                    p = os.path.join(done, f)
                    if os.path.getmtime(p) < time.time() - 90 * 86400:
                        os.remove(p)
            backup_copy()
        except Exception as e:
            print("housekeeping:", e, flush=True)
        time.sleep(6 * 3600)


def backup_copy():
    """A consistent copy for the nightly backup (the live file can be mid-change)."""
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(os.path.join(DATA, "chrysos-backup.db"))
    with dst:
        src.backup(dst)
    src.close(); dst.close()
    os.chmod(os.path.join(DATA, "chrysos-backup.db"), 0o600)


if __name__ == "__main__":
    setup_db()
    os.chmod(DB_PATH, 0o600)
    if len(sys.argv) > 2 and sys.argv[1] == "--import-actual":
        import actual
        try:
            r = import_actual(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "")
            print(f"Brought across \"{r['name']}\": {r['accounts']} accounts, {r['transactions']} payments, {r['categories']} categories")
        except actual.NotReadable as e:
            print(e); sys.exit(1)
        sys.exit(0)
    if len(sys.argv) > 1 and sys.argv[1] == "--backup-copy":
        backup_copy(); sys.exit(0)
    os.makedirs(INBOX, exist_ok=True)
    threading.Thread(target=housekeeping, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0" if os.environ.get("CHRYSOS_ALL") else "127.0.0.1", PORT), Handler)
    srv.daemon_threads = True
    print(f"Chrysos is up on http://localhost:{PORT}  (budget: {DB_PATH}, statements inbox: {INBOX})", flush=True)
    srv.serve_forever()

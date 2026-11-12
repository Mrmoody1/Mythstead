"""Bringing a budget across from Actual Budget (what Chrysos used before it had its own app).

Reads, never changes, any of:
  * Actual's server folder (/opt/chrysos/actual, copied somewhere readable first): server-files/account.sqlite,
    user-files/file-<id>.blob (the budget as last uploaded) and user-files/group-<id>.sqlite (every change since)
  * a budget exported from Actual (Settings -> Export data: a .zip with db.sqlite inside)
  * a plain db.sqlite
"""
import datetime as dt
import io
import os
import shutil
import sqlite3
import tempfile
import zipfile


class NotReadable(Exception):
    pass


# ---------------------------------------------------------------- Actual's sync messages (protobuf, read by hand)
def _varint(b, i):
    n = s = 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 0x7F) << s
        s += 7
        if not x & 0x80:
            return n, i


def _fields(b):
    out, i = {}, 0
    while i < len(b):
        key, i = _varint(b, i)
        f, t = key >> 3, key & 7
        if t == 2:
            n, i = _varint(b, i)
            out[f] = b[i:i + n]
            i += n
        elif t == 0:
            out[f], i = _varint(b, i)
        elif t == 1:
            i += 8
        elif t == 5:
            i += 4
        else:
            break
    return out


def decode_message(content):
    """Message { dataset = 1; row = 2; column = 3; value = 4; } -> (dataset, row, column, python value)."""
    f = _fields(bytes(content))
    s = lambda k: f.get(k, b"").decode("utf-8", "replace") if isinstance(f.get(k, b""), (bytes, bytearray)) else ""
    raw = s(4)
    kind, _, val = raw.partition(":")
    value = None if kind == "0" else float(val) if kind == "N" else val
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return s(1), s(2), s(3), value


def apply_messages(db_path, group_path):
    """Changes made after the budget was last uploaded (Actual keeps them apart): applied in order, newest wins."""
    g = sqlite3.connect(f"file:{group_path}?mode=ro", uri=True)
    try:
        msgs = g.execute("SELECT timestamp, is_encrypted, content FROM messages_binary ORDER BY timestamp").fetchall()
    finally:
        g.close()
    if any(enc for _, enc, _ in msgs):
        raise NotReadable("This Actual budget is end-to-end encrypted, so Chrysos can't read it. In Actual: Settings → "
                          "Export data, then add that .zip in Chrysos (Settings → Bring in from Actual).")
    d = sqlite3.connect(db_path)
    try:
        cols = {}
        known = {}
        try:
            for ds, row, col, ts in d.execute("SELECT dataset, row, column, MAX(timestamp) FROM messages_crdt GROUP BY dataset, row, column"):
                known[(ds, row, col)] = ts
        except sqlite3.Error:
            pass
        applied = 0
        for ts, _, content in msgs:
            try:
                ds, row, col, val = decode_message(content)
            except Exception:
                continue
            if not ds or not row or not col or known.get((ds, row, col), "") >= ts:
                continue
            if ds not in cols:
                try:
                    cols[ds] = {r[1] for r in d.execute(f'PRAGMA table_info("{ds}")')}
                except sqlite3.Error:
                    cols[ds] = set()
            if col not in cols[ds]:
                continue
            d.execute(f'INSERT OR IGNORE INTO "{ds}" (id) VALUES (?)', (row,))
            d.execute(f'UPDATE "{ds}" SET "{col}"=? WHERE id=?', (val, row))
            applied += 1
        d.commit()
        return applied
    finally:
        d.close()


# ---------------------------------------------------------------- finding the budget
def _from_zip(data, work):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return None
    name = next((n for n in z.namelist() if n.endswith("db.sqlite")), None)
    if not name:
        return None
    p = os.path.join(work, "db.sqlite")
    with open(p, "wb") as f:
        f.write(z.read(name))
    return p


def locate(src, work):
    """(db.sqlite path ready to read, name of the budget) from a folder, a .zip/.blob or a db.sqlite."""
    if os.path.isdir(src):
        uf = next((os.path.join(src, d) for d in ("user-files", "data/user-files", ".") if os.path.isdir(os.path.join(src, d))), src)
        sf = next((os.path.join(src, d) for d in ("server-files", "data/server-files") if os.path.isdir(os.path.join(src, d))), "")
        files = []          # (id, group, name)
        acc = os.path.join(sf, "account.sqlite") if sf else ""
        if acc and os.path.exists(acc):
            a = sqlite3.connect(f"file:{acc}?mode=ro", uri=True)
            try:
                for fid, gid, name, deleted, enc in a.execute("SELECT id, group_id, name, deleted, encrypt_keyid FROM files"):
                    if not deleted:
                        files.append((fid, gid, name or "Budget", enc))
            finally:
                a.close()
        blobs = [f for f in files if os.path.exists(os.path.join(uf, f"file-{f[0]}.blob"))]
        if not blobs:
            loose = sorted((os.path.join(uf, f) for f in os.listdir(uf) if f.endswith(".blob")), key=os.path.getmtime, reverse=True)
            if not loose:
                raise NotReadable("There's no Actual budget in that folder.")
            blobs = [(os.path.basename(loose[0])[5:-5], None, "Budget", None)]
        # the one used most recently
        fid, gid, name, enc = max(blobs, key=lambda f: max(os.path.getmtime(os.path.join(uf, f"file-{f[0]}.blob")),
                                                             os.path.getmtime(os.path.join(uf, f"group-{f[1]}.sqlite")) if f[1] and os.path.exists(os.path.join(uf, f"group-{f[1]}.sqlite")) else 0))
        if enc:
            raise NotReadable("This Actual budget is end-to-end encrypted, so Chrysos can't read it. In Actual: Settings → "
                              "Export data, then add that .zip in Chrysos (Settings → Bring in from Actual).")
        with open(os.path.join(uf, f"file-{fid}.blob"), "rb") as f:
            p = _from_zip(f.read(), work)
        if not p:
            raise NotReadable("Couldn't open the Actual budget file.")
        g = os.path.join(uf, f"group-{gid}.sqlite") if gid else ""
        if g and os.path.exists(g):
            apply_messages(p, g)
        return p, name
    with open(src, "rb") as f:
        data = f.read()
    if data[:16].startswith(b"SQLite format 3"):
        p = os.path.join(work, "db.sqlite")
        shutil.copy(src, p)
        return p, "Budget"
    p = _from_zip(data, work)
    if not p:
        raise NotReadable("That isn't an Actual budget (a .zip from Actual's Export data, or its db.sqlite).")
    try:
        import json
        meta = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("metadata.json"))
        return p, meta.get("budgetName") or "Budget"
    except Exception:
        return p, "Budget"


# ---------------------------------------------------------------- what's in it
def _date(n):
    s = str(int(n or 0))
    try:
        return dt.date(int(s[:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except ValueError:
        return None


def read(src):
    """Everything worth bringing across, in plain terms."""
    work = tempfile.mkdtemp(prefix="chrysos-actual-")
    try:
        path, name = locate(src, work)
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        has = lambda t: c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()
        alive = lambda r: not r["tombstone"]
        groups = {r["id"]: r["name"] for r in c.execute("SELECT * FROM category_groups") if alive(r)}
        cats = {}
        for r in c.execute("SELECT * FROM categories ORDER BY sort_order"):
            if alive(r) and r["name"] != "Starting Balances":
                cats[r["id"]] = {"name": r["name"], "group": groups.get(r["cat_group"], "Other"), "income": bool(r["is_income"]),
                                 "hidden": bool(r["hidden"] if "hidden" in r.keys() else 0)}
        cmap = {r["id"]: r["transferId"] for r in c.execute("SELECT * FROM category_mapping")} if has("category_mapping") else {}
        accounts = {}
        for r in c.execute("SELECT * FROM accounts ORDER BY sort_order"):
            if alive(r):
                accounts[r["id"]] = {"name": r["name"], "closed": bool(r["closed"]), "offbudget": bool(r["offbudget"]), "opening": 0}
        pmap = {r["id"]: r["targetId"] for r in c.execute("SELECT * FROM payee_mapping")} if has("payee_mapping") else {}
        payees = {}
        for r in c.execute("SELECT * FROM payees"):
            nm = r["name"] or ""
            if r["transfer_acct"] and r["transfer_acct"] in accounts:
                nm = "Transfer: " + accounts[r["transfer_acct"]]["name"]
            payees[r["id"]] = (nm, r["transfer_acct"])
        rows = c.execute("SELECT * FROM transactions WHERE tombstone=0 OR tombstone IS NULL").fetchall()
        parents = {r["id"]: r for r in rows if r["isParent"]}
        tx = []
        for r in rows:
            if r["isParent"] or r["acct"] not in accounts:
                continue
            if r["isChild"] and r["parent_id"] and r["parent_id"] not in parents:
                continue                          # a split whose parent was deleted
            pid = r["description"] or (parents[r["parent_id"]]["description"] if r["isChild"] and r["parent_id"] in parents else None)
            pid = pmap.get(pid, pid)
            pname, transfer = payees.get(pid, ("", None))
            date = _date(r["date"])
            if not date:
                continue
            if r["starting_balance_flag"]:
                accounts[r["acct"]]["opening"] += int(r["amount"] or 0)
                accounts[r["acct"]]["opened"] = date
                continue
            cat = cmap.get(r["category"], r["category"])
            tx.append({"id": r["id"], "account": r["acct"], "date": date, "amount": int(r["amount"] or 0),
                       "payee": pname or (r["imported_description"] or "") or "Unknown", "note": r["notes"] or "",
                       "cat": cat if cat in cats else None, "transfer": bool(transfer or r["transferred_id"])})
        limits = []
        for table in ("zero_budgets", "reflect_budgets"):
            if has(table):
                for r in c.execute(f"SELECT month, category, amount FROM {table}"):
                    cat = cmap.get(r["category"], r["category"])
                    if cat in cats and r["amount"]:
                        m = str(r["month"])
                        limits.append((f"{m[:4]}-{m[4:6]}", cat, int(r["amount"])))
        c.close()
        return {"name": name, "accounts": accounts, "categories": cats, "transactions": tx, "limits": limits}
    finally:
        shutil.rmtree(work, ignore_errors=True)

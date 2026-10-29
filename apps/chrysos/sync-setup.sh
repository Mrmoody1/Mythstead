#!/usr/bin/env bash
# Chrysos sync setup: Trading 212 Stocks & Shares ISA -> Ghostfolio, automatically twice a day.
#   bash chrysos-sync-setup.sh               set up (asks for your keys once)
#   bash chrysos-sync-setup.sh --reconfigure enter new keys
#   bash chrysos-sync-setup.sh --account     just pick which Ghostfolio account it syncs into
#   bash chrysos-sync-setup.sh --olympus     let Olympus update your hand-kept balances (Moneybox, Cash ISA)
set -euo pipefail
CONF_DIR=/etc/chrysos-sync
say(){ printf '\n\033[38;2;224;128;95m▸ %s\033[0m\n' "$*"; }
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
curl -fsS -m 5 http://127.0.0.1:3333/api/v1/health >/dev/null || { echo "Ghostfolio isn't running — run chrysos-setup.sh first."; exit 1; }
sudo -v

if [ "${1:-}" = --olympus ]; then
  sudo test -s "$CONF_DIR/config.json" || { echo "Run this script once without --olympus first."; exit 1; }
  [ -d "$HOME/olympus" ] || { echo "Olympus isn't in ~/olympus."; exit 1; }
  say "Which Ghostfolio accounts do you update by hand?"
  CFG="$(sudo cat "$CONF_DIR/config.json")" OUT="$HOME/olympus/chrysos.json" python3 - <<'PY'
import json, os, re, urllib.request
c = json.loads(os.environ["CFG"])
def call(m, path, h={}, b=None):
    r = urllib.request.Request("http://127.0.0.1:3333" + path, method=m, data=json.dumps(b).encode() if b else None,
                               headers=dict({"Content-Type": "application/json"}, **h))
    with urllib.request.urlopen(r, timeout=20) as x: return json.loads(x.read())
jwt = call("POST", "/api/v1/auth/anonymous", b={"accessToken": c["ghostfolio_token"]})["authToken"]
accs = [a for a in call("GET", "/api/v1/accounts", {"Authorization": "Bearer " + jwt})["accounts"] if a["id"] != c.get("account_id")]
guess = [i for i, a in enumerate(accs, 1) if re.search(r"moneybox|lifetime|lisa|cash", a["name"], re.I)]
for i, a in enumerate(accs, 1):
    print(f"  {i}) {a['name']} ({a.get('currency', '')})")
default = ",".join(map(str, guess)) or "1"
print(f"Numbers, comma-separated [{default}]: ", end="", flush=True)
pick = open("/dev/tty").readline().strip() or default
chosen = [accs[int(n) - 1] for n in pick.replace(" ", "").split(",") if n]
out = {"ghostfolio_url": "http://127.0.0.1:3333", "ghostfolio_token": c["ghostfolio_token"],
       "manual_accounts": [a["id"] for a in chosen]}
fd = os.open(os.environ["OUT"], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump(out, f, indent=1)
os.chmod(os.environ["OUT"], 0o600)
print("✓ Olympus can now update: " + ", ".join(a["name"] for a in chosen))
PY
  sudo systemctl restart olympus
  echo "✓ Olympus restarted. Open Chrysos → Update balances."
  exit 0
fi

say "Installing the chrysos-sync command"
sudo tee /usr/local/bin/chrysos-sync >/dev/null <<'PYEOF'
#!/usr/bin/env python3
"""
Chrysos sync: Trading 212 Stocks & Shares ISA  ->  Ghostfolio.

Every run it:
  * reads filled buys/sells and dividends from the Trading 212 API (read-only use),
  * adds the ones Ghostfolio doesn't have yet to your S&S ISA account,
  * sets that account's cash balance to the uninvested cash in Trading 212,
  * sends a phone alert when something new arrived or something went wrong.

  chrysos-sync            sync now
  chrysos-sync --dry-run  show what would be added, change nothing
  chrysos-sync --repair   re-file trades that were saved under the wrong fund listing
"""
import base64, datetime as dt, json, os, sys, time, urllib.error, urllib.parse, urllib.request

CONF_DIR = "/etc/chrysos-sync"
CONF = os.path.join(CONF_DIR, "config.json")
SYMBOLS = os.path.join(CONF_DIR, "symbols.json")      # your overrides: {"VUAGl_EQ": "VUAG.L"}
CACHE = "/var/lib/chrysos-sync/symbol-cache.json"
T212 = os.environ.get("CHRYSOS_T212_URL", "https://live.trading212.com")
UA = {"User-Agent": "chrysos-sync/1.0"}

# Trading 212 ticker suffix -> Yahoo exchange suffix
EXCHANGE = {"l": ".L", "d": ".DE", "p": ".PA", "a": ".AS", "m": ".MI", "e": ".MC", "s": ".SW", "b": ".BR"}


def log(*a):
    print(*a, flush=True)


def http(method, url, headers=None, body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    h = dict(UA, **(headers or {}))
    if data is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:400]
        raise RuntimeError(f"{method} {urllib.parse.urlsplit(url).path} -> HTTP {e.code}: {detail}") from None


class Trading212:
    def __init__(self, key, secret):
        self.h = {"Authorization": "Basic " + base64.b64encode(f"{key}:{secret}".encode()).decode()}

    def get(self, path):
        for attempt in range(5):
            try:
                return http("GET", T212 + path, self.h)
            except RuntimeError as e:
                if "HTTP 429" in str(e) and attempt < 4:
                    time.sleep(15)
                    continue
                raise

    def pages(self, first):
        path, out = first, []
        while path:
            res = self.get(path)
            out += res.get("items") or []
            path = res.get("nextPagePath")
            if path:
                time.sleep(1.5)        # history endpoints: stay well under the rate limit
        return out


class Ghostfolio:
    def __init__(self, url, token):
        self.url = url.rstrip("/")
        res = http("POST", self.url + "/api/v1/auth/anonymous", body={"accessToken": token})
        self.h = {"Authorization": "Bearer " + res["authToken"]}

    def get(self, path):
        return http("GET", self.url + path, self.h)

    def post(self, path, body, timeout=300):
        return http("POST", self.url + path, self.h, body, timeout=timeout)

    def delete_activity(self, aid):
        try:
            return http("DELETE", f"{self.url}/api/v1/activities/{aid}", self.h)
        except RuntimeError as e:
            if "HTTP 404" not in str(e):
                raise
            return http("DELETE", f"{self.url}/api/v1/order/{aid}", self.h)


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def norm_ccy(c):
    return {"GBX": "GBp", "GBp": "GBp"}.get(c, c)


def quote_ccy(gf, symbol):
    """Ask Ghostfolio for one Yahoo symbol directly; returns its currency or None."""
    try:
        r = gf.get("/api/v1/symbol/YAHOO/" + urllib.parse.quote(symbol))
        return r.get("currency") if r and r.get("marketPrice") is not None else None
    except RuntimeError:
        return None


def resolve_symbol(gf, instrument, overrides, cache):
    """Trading 212 instrument -> (Yahoo symbol, currency) that Ghostfolio knows."""
    ticker, isin = instrument.get("ticker", ""), instrument.get("isin", "")
    if ticker in overrides:
        sym = overrides[ticker]
        prof = cache.get("profile:" + sym)
        if not prof:
            ccy = quote_ccy(gf, sym)
            if not ccy:
                raise LookupError(f"{sym} (from {SYMBOLS}) isn't a symbol Yahoo knows")
            prof = {"symbol": sym, "currency": ccy}
            cache["profile:" + sym] = prof
        return prof["symbol"], prof["currency"]
    base, _, rest = ticker.partition("_")
    want = None
    if rest == "US_EQ":
        want = base
    elif ticker.endswith("_EQ") and base and base[-1].islower() and base[-1] in EXCHANGE:
        want = base[:-1] + EXCHANGE[base[-1]]

    # Remembered from an earlier run? Only trust it if it's Trading 212's own listing.
    if ticker in cache and (not want or cache[ticker]["symbol"] == want):
        return cache[ticker]["symbol"], cache[ticker]["currency"]

    # 1) Trading 212's own listing (e.g. VWRPl_EQ -> VWRP.L), so we never land on a twin
    #    listing of the same fund in another currency (VWRA.L is VWRP in dollars).
    if want:
        try:
            hits = [i for i in gf.get("/api/v1/symbol/lookup?query=" + urllib.parse.quote(want)).get("items", [])
                    if i.get("dataSource") == "YAHOO" and i.get("symbol") == want]
        except RuntimeError:
            hits = []
        ccy = hits[0]["currency"] if hits else quote_ccy(gf, want)
        if ccy:
            cache[ticker] = {"symbol": want, "currency": ccy}
            return want, ccy

    # 2) Otherwise search by ISIN / name.
    items = []
    for q in filter(None, [isin, want]):
        try:
            items = [i for i in gf.get("/api/v1/symbol/lookup?query=" + urllib.parse.quote(q)).get("items", [])
                     if i.get("dataSource") == "YAHOO"]
        except RuntimeError:
            items = []
        if items:
            break
    pick = next((i for i in items if want and i["symbol"] == want), None)
    if not pick and want and "." in want:
        pick = next((i for i in items if i["symbol"].endswith(want[want.index("."):])), None)
    pick = pick or (items[0] if items else None)
    if not pick and want:            # search came back empty: try the expected symbol directly
        ccy = quote_ccy(gf, want)
        if ccy:
            pick = {"symbol": want, "currency": ccy}
    if not pick:
        raise LookupError(f"can't find {instrument.get('name')} ({ticker}, {isin}) on Yahoo. "
                          f"Add it to {SYMBOLS}, e.g. {{\"{ticker}\": \"SYMBOL.L\"}}")
    cache[ticker] = {"symbol": pick["symbol"], "currency": pick["currency"]}
    return pick["symbol"], pick["currency"]


def to_asset_ccy(value, value_ccy, asset_ccy):
    """Convert between GBP and GBp; anything else must already match."""
    v, a = norm_ccy(value_ccy), norm_ccy(asset_ccy)
    if v == a:
        return value
    if v == "GBP" and a == "GBp":
        return value * 100
    if v == "GBp" and a == "GBP":
        return value / 100
    return None


def build(gf, t212_orders, t212_divs, account_id, existing_ids, overrides, cache):
    acts, skipped, problems = [], [], []
    for it in t212_orders:
        o, f = it.get("order") or {}, it.get("fill") or {}
        fid = f.get("id")
        if not fid or f.get("type") != "TRADE" or not f.get("quantity"):
            if f.get("type") and f.get("type") != "TRADE":
                skipped.append(f"{o.get('ticker')}: {f.get('type')} (not a trade, check it by hand)")
            continue
        ref = f"Trading 212 fill {fid}"
        if ref in existing_ids:
            continue
        inst = o.get("instrument") or {"ticker": o.get("ticker")}
        try:
            symbol, ccy = resolve_symbol(gf, inst, overrides, cache)
        except LookupError as e:
            problems.append(str(e)); continue
        qty = abs(float(f["quantity"]))
        # Record the trade in the currency Trading 212 actually priced it in (GBP, GBp or USD);
        # Ghostfolio converts to the fund's own quote currency itself.
        ccy = norm_ccy(inst.get("currency") or ccy)
        price = float(f["price"])
        wi = f.get("walletImpact") or {}
        fee_gbp = sum(abs(float(t.get("quantity") or 0)) for t in wi.get("taxes") or [])  # T212 reports fees as negative
        fee = to_asset_ccy(fee_gbp, wi.get("currency", "GBP"), ccy)
        if fee is None:     # e.g. a USD share: turn the GBP fee into dollars with this trade's own rate
            net = abs(float(wi.get("netValue") or 0))
            fee = fee_gbp * (price * qty / net) if net and price is not None else 0.0
        side = (o.get("side") or ("BUY" if float(f["quantity"]) > 0 else "SELL")).upper()
        acts.append({"accountId": account_id, "comment": ref, "currency": ccy, "dataSource": "YAHOO",
                     "date": f.get("filledAt") or o.get("createdAt"), "fee": round(abs(fee), 6),
                     "quantity": qty, "symbol": symbol, "type": "SELL" if side == "SELL" else "BUY",
                     "unitPrice": round(price, 6)})

    for d in t212_divs:
        inst = d.get("instrument") or {"ticker": d.get("ticker")}
        if not inst.get("ticker") or not d.get("quantity"):
            continue                          # cash interest etc: shows up in the cash balance instead
        ref = f"Trading 212 dividend {d.get('reference') or (d.get('ticker'), d.get('paidOn'))}"
        if ref in existing_ids:
            continue
        try:
            symbol, ccy = resolve_symbol(gf, inst, overrides, cache)
        except LookupError as e:
            problems.append(str(e)); continue
        qty = float(d["quantity"])
        ccy = norm_ccy(d.get("currency") or "GBP")          # what actually landed in your account
        per = float(d.get("amount") or 0) / qty
        acts.append({"accountId": account_id, "comment": ref, "currency": ccy, "dataSource": "YAHOO",
                     "date": d.get("paidOn"), "fee": 0, "quantity": qty, "symbol": symbol,
                     "type": "DIVIDEND", "unitPrice": round(per, 6)})
    acts.sort(key=lambda a: a["date"])
    return acts, skipped, problems


def sym(a):
    return (a.get("assetProfile") or {}).get("symbol") or a.get("symbol") or "?"


def notify(conf, title, msg, prio="default", tags="moneybag"):
    url = conf.get("ntfy_url")
    if not url:
        return
    try:
        req = urllib.request.Request(url, data=msg.encode(), method="POST",
                                     headers={"Title": title, "Priority": prio, "Tags": tags})
        urllib.request.urlopen(req, timeout=10).close()
    except Exception:
        pass


def main():
    dry = "--dry-run" in sys.argv
    conf = load(CONF, None)
    if not conf:
        sys.exit(f"No settings in {CONF}. Run chrysos-sync-setup.sh first.")
    overrides, cache = load(SYMBOLS, {}), load(CACHE, {})
    try:
        gf = Ghostfolio(conf.get("ghostfolio_url", "http://127.0.0.1:3333"), conf["ghostfolio_token"])
        t = Trading212(conf["t212_key"], conf["t212_secret"])
        acc = conf["account_id"]

        log("Reading Trading 212…")
        orders = t.pages("/api/v0/equity/history/orders?limit=50")
        time.sleep(1.5)
        divs = t.pages("/api/v0/equity/history/dividends?limit=50")
        time.sleep(1.5)
        summary = t.get("/api/v0/equity/account/summary")

        log("Reading Ghostfolio…")
        existing = gf.get(f"/api/v1/activities?accounts={acc}&take=100000").get("activities", [])
        existing_ids = {a.get("comment") for a in existing if (a.get("comment") or "").startswith("Trading 212 ")}

        if "--repair" in sys.argv:
            fills = {f"Trading 212 fill {(it.get('fill') or {}).get('id')}": it for it in orders if it.get("fill")}
            fixed = 0
            for a in existing:
                it = fills.get(a.get("comment"))
                if not it:
                    continue
                o = it.get("order") or {}
                right, _ = resolve_symbol(gf, o.get("instrument") or {"ticker": o.get("ticker")}, overrides, cache)
                now = (a.get("SymbolProfile") or a.get("assetProfile") or {}).get("symbol")
                if now and now != right:
                    log(f"  re-filing {str(a.get('date'))[:10]} {now} -> {right}")
                    if not dry:
                        gf.delete_activity(a["id"])
                    existing_ids.discard(a.get("comment"))
                    fixed += 1
            log(f"{fixed} trade(s) to re-file." if fixed else "Nothing to repair.")

        acts, skipped, problems = build(gf, orders, divs, acc, existing_ids, overrides, cache)
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        with open(CACHE, "w") as f:
            json.dump(cache, f, indent=1)

        cash = summary.get("cash") or {}
        balance = round(sum(float(cash.get(k) or 0) for k in ("availableToTrade", "reservedForOrders", "inPies")), 2)

        added = 0
        if acts:
            preview = gf.post("/api/v1/import?dryRun=true", {"activities": acts})
            errs = [a for a in preview.get("activities", []) if a.get("error") and a["error"].get("code") != "IS_DUPLICATE"]
            for e in errs:
                problems.append(f"Ghostfolio refused {sym(e)} on {str(e.get('date'))[:10]}: {e['error']}")
            new = [a for a in preview.get("activities", []) if not a.get("error")]
            buys = sum(1 for a in new if a.get("type") == "BUY")
            sells = sum(1 for a in new if a.get("type") == "SELL")
            divn = sum(1 for a in new if a.get("type") == "DIVIDEND")
            log(f"New: {buys} buys, {sells} sells, {divn} dividends")
            for a in new[:15]:
                log(f"  {str(a.get('date'))[:10]}  {a.get('type'):8} {a.get('quantity'):>12} × {sym(a):10} @ {a.get('unitPrice')} {a.get('currency')}")
            if len(new) > 15:
                log(f"  … and {len(new) - 15} more")
            if new and not dry:
                if errs:   # don't half-import: send only the clean ones
                    ok_refs = {a.get("comment") for a in new}
                    acts = [a for a in acts if a["comment"] in ok_refs]
                gf.post("/api/v1/import", {"activities": acts})
                added = len(new)
        else:
            log("Nothing new.")

        log(f"Uninvested cash in Trading 212: £{balance:,.2f}")
        if not dry:
            gf.post(f"/api/v1/accounts/{acc}/balances", {"balance": balance, "date": dt.date.today().isoformat()})

        problems = list(dict.fromkeys(problems))
        for s in skipped:
            log("  note: " + s)
        if problems:
            for p in problems:
                log("  ✗ " + p)
            if not dry:
                notify(conf, "Chrysos sync: needs a look", "\n".join(problems[:6]), "high", "warning,moneybag")
            return 1
        if added and not dry:
            notify(conf, "Chrysos: Trading 212 synced", f"{added} new {'activity' if added == 1 else 'activities'} added to Ghostfolio. Cash £{balance:,.2f}.")
        log("Dry run: nothing was changed." if dry else "✓ Done")
        return 0
    except Exception as e:
        log(f"✗ {e}")
        if not dry:
            notify(conf, "Chrysos sync failed", str(e)[:300], "high", "warning,moneybag")
        return 1


if __name__ == "__main__":
    sys.exit(main())
PYEOF
sudo chmod 755 /usr/local/bin/chrysos-sync
sudo install -d -m 700 "$CONF_DIR"
sudo install -d -m 700 /var/lib/chrysos-sync
sudo test -f "$CONF_DIR/symbols.json" || echo '{}' | sudo tee "$CONF_DIR/symbols.json" >/dev/null

if [ "${1:-}" = --account ] && sudo test -s "$CONF_DIR/config.json"; then
  say "Pick the Ghostfolio account to sync into"
  sudo python3 - <<'PY'
import json, urllib.request
p = "/etc/chrysos-sync/config.json"; c = json.load(open(p))
def call(m, path, h={}, b=None):
    r = urllib.request.Request("http://127.0.0.1:3333" + path, method=m, data=json.dumps(b).encode() if b else None,
                               headers=dict({"Content-Type": "application/json"}, **h))
    with urllib.request.urlopen(r, timeout=20) as x: return json.loads(x.read())
jwt = call("POST", "/api/v1/auth/anonymous", b={"accessToken": c["ghostfolio_token"]})["authToken"]
accs = call("GET", "/api/v1/accounts", {"Authorization": "Bearer " + jwt})["accounts"]
default = next((i for i, a in enumerate(accs, 1) if "invest" in a["name"].lower()), 1)
for i, a in enumerate(accs, 1):
    print(f"  {i}) {a['name']} ({a.get('currency','')})")
print(f"Number [{default}]: ", end="", flush=True)
n = open("/dev/tty").readline().strip() or str(default)
a = accs[int(n) - 1]
c["account_id"] = a["id"]; json.dump(c, open(p, "w"), indent=1)
print("✓ Syncing into: " + a["name"])
PY
fi

if ! sudo test -s "$CONF_DIR/config.json" || [ "${1:-}" = --reconfigure ]; then
  say "Your keys (typing is hidden — paste with Ctrl+Shift+V, then Enter)"
  read -rsp "Trading 212 API key: " T_KEY </dev/tty; echo
  read -rsp "Trading 212 API secret: " T_SECRET </dev/tty; echo
  read -rsp "Ghostfolio security token: " G_TOKEN </dev/tty; echo
  export T_KEY T_SECRET G_TOKEN
  # Check both logins and list the Ghostfolio accounts, without writing anything yet.
  ACCOUNTS=$(python3 - <<'PY'
import base64, json, os, sys, urllib.request, urllib.error
def call(method, url, headers=None, body=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                                 headers=dict({"Content-Type": "application/json", "User-Agent": "chrysos-sync/1.0"}, **(headers or {})))
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read() or b"null")
try:
    auth = "Basic " + base64.b64encode(f"{os.environ['T_KEY']}:{os.environ['T_SECRET']}".encode()).decode()
    s = call("GET", "https://live.trading212.com/api/v0/equity/account/summary", {"Authorization": auth})
    print(f"✓ Trading 212 key works. This key's account is worth {s.get('currency')} {s.get('totalValue', 0):,.2f}", file=sys.stderr)
    print("  ↳ Check that matches your Stocks ISA total in the app. If it's your Invest total, the key was made on the wrong account.", file=sys.stderr)
except urllib.error.HTTPError as e:
    sys.exit(f"✗ Trading 212 said HTTP {e.code} — check the key and secret, and that the key was made on the Stocks ISA account")
try:
    jwt = call("POST", "http://127.0.0.1:3333/api/v1/auth/anonymous", body={"accessToken": os.environ["G_TOKEN"]})["authToken"]
    accs = call("GET", "http://127.0.0.1:3333/api/v1/accounts", {"Authorization": "Bearer " + jwt})["accounts"]
    print("✓ Ghostfolio token works", file=sys.stderr)
except urllib.error.HTTPError as e:
    sys.exit(f"✗ Ghostfolio said HTTP {e.code} — check the security token")
for a in accs:
    print(f"{a['id']}\t{a['name']}\t{a.get('currency','')}")
PY
)
  [ -n "$ACCOUNTS" ] || { echo "No accounts in Ghostfolio yet — create your Stocks & Shares ISA account there first."; exit 1; }
  echo; echo "Which Ghostfolio account matches the Trading 212 account this key is for?"
  i=0; DEFAULT=1
  while IFS=$'\t' read -r id name ccy; do
    i=$((i+1)); printf '  %d) %s (%s)\n' "$i" "$name" "$ccy"
    echo "$name" | grep -qiE 'invest|stock|s&s|shares' && DEFAULT=$i
  done <<< "$ACCOUNTS"
  read -rp "Number [$DEFAULT]: " N </dev/tty; N=${N:-$DEFAULT}
  ACC_ID=$(sed -n "${N}p" <<< "$ACCOUNTS" | cut -f1)
  ACC_NAME=$(sed -n "${N}p" <<< "$ACCOUNTS" | cut -f2)
  [ -n "$ACC_ID" ] || { echo "Not a valid choice."; exit 1; }
  export ACC_ID
  python3 -c 'import json,os; print(json.dumps({"t212_key":os.environ["T_KEY"],"t212_secret":os.environ["T_SECRET"],"ghostfolio_token":os.environ["G_TOKEN"],"ghostfolio_url":"http://127.0.0.1:3333","account_id":os.environ["ACC_ID"],"ntfy_url":os.environ.get("NTFY_URL","http://127.0.0.1:8091/HomeLab")},indent=1))' \
    | sudo tee "$CONF_DIR/config.json" >/dev/null
  sudo chmod 600 "$CONF_DIR/config.json"
  unset T_KEY T_SECRET G_TOKEN
  echo "✓ Saved. Syncing into: $ACC_NAME"
fi

say "Checking what would be added (nothing is changed yet)"
sudo /usr/local/bin/chrysos-sync --dry-run || true
echo
read -rp "Add these to Ghostfolio now? [Y/n] " yn </dev/tty
if [[ ! "$yn" =~ ^[Nn] ]]; then
  say "Importing"
  sudo /usr/local/bin/chrysos-sync || true
fi

say "Scheduling it twice a day (7am and 7pm, or at start-up if the PC was off)"
sudo tee /etc/systemd/system/chrysos-sync.service >/dev/null <<'EOF'
[Unit]
Description=Chrysos sync (Trading 212 -> Ghostfolio)
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=oneshot
ExecStartPre=/bin/sh -c 'for i in $(seq 1 40); do curl -fsS -m 3 http://127.0.0.1:3333/api/v1/health >/dev/null && exit 0; sleep 5; done; exit 0'
ExecStart=/usr/local/bin/chrysos-sync
EOF
sudo tee /etc/systemd/system/chrysos-sync.timer >/dev/null <<'EOF'
[Unit]
Description=Chrysos sync twice a day

[Timer]
OnCalendar=*-*-* 07,19:00
Persistent=true
RandomizedDelaySec=15m

[Install]
WantedBy=timers.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now chrysos-sync.timer >/dev/null
systemctl list-timers chrysos-sync.timer --no-pager 2>/dev/null | head -2 || true
say "Done. Sync by hand any time with:  sudo chrysos-sync   (or  sudo chrysos-sync --dry-run)"

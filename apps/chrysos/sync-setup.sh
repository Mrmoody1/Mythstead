#!/usr/bin/env bash
# Chrysos sync setup: Trading 212 Stocks & Shares ISA -> Ghostfolio, automatically twice a day.
#   bash chrysos-sync-setup.sh               set up (asks for your keys once)
#   bash chrysos-sync-setup.sh --reconfigure enter new keys
#   bash chrysos-sync-setup.sh --account     just pick which Ghostfolio account it syncs into
#   bash chrysos-sync-setup.sh --olympus     let Olympus update your hand-kept balances (Moneybox, Cash ISA)
set -euo pipefail
CONF_DIR=/etc/chrysos-sync
export GF="http://127.0.0.1:${PORT_INVESTMENTS:-3333}"   # Ghostfolio on this PC
say(){ printf '\n\033[38;2;224;128;95m▸ %s\033[0m\n' "$*"; }
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
curl -fsS -m 5 "$GF/api/v1/health" >/dev/null || { echo "Ghostfolio isn't running — run chrysos-setup.sh first."; exit 1; }
sudo -v

if [ "${1:-}" = --olympus ]; then
  sudo test -s "$CONF_DIR/config.json" || { echo "Run this script once without --olympus first."; exit 1; }
  [ -d "$HOME/olympus" ] || { echo "Olympus isn't in ~/olympus."; exit 1; }
  say "Which Ghostfolio accounts do you update by hand?"
  CFG="$(sudo cat "$CONF_DIR/config.json")" OUT="${OLYMPUS_DIR:-$HOME/mythstead/apps/olympus}/chrysos.json" python3 - <<'PY'
import json, os, re, urllib.request
c = json.loads(os.environ["CFG"])
def call(m, path, h={}, b=None):
    r = urllib.request.Request(os.environ["GF"] + path, method=m, data=json.dumps(b).encode() if b else None,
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
out = {"ghostfolio_url": os.environ["GF"], "ghostfolio_token": c["ghostfolio_token"],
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
sudo install -m 755 "$(cd "$(dirname "$0")" && pwd)/sync.py" /usr/local/bin/chrysos-sync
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
    r = urllib.request.Request(os.environ["GF"] + path, method=m, data=json.dumps(b).encode() if b else None,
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
    jwt = call("POST", os.environ["GF"] + "/api/v1/auth/anonymous", body={"accessToken": os.environ["G_TOKEN"]})["authToken"]
    accs = call("GET", os.environ["GF"] + "/api/v1/accounts", {"Authorization": "Bearer " + jwt})["accounts"]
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
  python3 -c 'import json,os; print(json.dumps({"t212_key":os.environ["T_KEY"],"t212_secret":os.environ["T_SECRET"],"ghostfolio_token":os.environ["G_TOKEN"],"ghostfolio_url":"http://127.0.0.1:"+os.environ.get("PORT_INVESTMENTS","3333"),"account_id":os.environ["ACC_ID"],"ntfy_url":os.environ.get("NTFY_URL","http://127.0.0.1:8091").rstrip("/")+"/"+os.environ.get("NTFY_TOPIC","mythstead")},indent=1))' \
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
sudo sed -i "s#http://127.0.0.1:3333#$GF#" /etc/systemd/system/chrysos-sync.service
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

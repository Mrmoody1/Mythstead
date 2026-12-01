#!/usr/bin/env bash
# Chrysos budget: Mythstead's own budget app (replaces Actual Budget). Safe to run again; the update runs it.
#   - runs as you, on this PC only (port PORT_BUDGET), and on your phone over Tailscale (TS_BUDGET)
#   - brings an Actual budget across by itself the first time (Actual is left in place until  mythstead cleanup)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SETTINGS="$HOME/.mythstead/settings.env"
. "$(dirname "${BASH_SOURCE[0]}")/../../tools/look.sh"   # say, quiet, chatter: one tidy block per app under the installer
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
setting(){ grep -E "^$1=" "$SETTINGS" 2>/dev/null | tail -n1 | cut -d= -f2- | tr -d '"' || true; }
set_s(){ mkdir -p "$(dirname "$SETTINGS")"; touch "$SETTINGS"
  if grep -qE "^$1=" "$SETTINGS"; then sed -i "s|^$1=.*|$1=$2|" "$SETTINGS"; else echo "$1=$2" >> "$SETTINGS"; fi; }
in_use(){ ss -ltnH 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$1\$"; }
sudo -v

MEDIA_DIR=$(setting MEDIA_DIR); MEDIA_DIR=${MEDIA_DIR:-/srv/media}
DATA="$HOME/.mythstead/chrysos"
TB=$(setting TS_BUDGET); TB=${TB:-5443}
ACTUAL=0; sudo docker ps -a --format '{{.Names}}' 2>/dev/null | grep -qx chrysos-actual && ACTUAL=1

# ---------- which port: keep the one it has; otherwise the budget's (unless Actual still sits on it)
PORT=$(grep -oP 'CHRYSOS_PORT=\K[0-9]+' /etc/systemd/system/chrysos.service 2>/dev/null || true)
if [ -z "$PORT" ]; then
  PORT=$(setting PORT_BUDGET); PORT=${PORT:-5006}
  if [ "$ACTUAL" = 1 ] || in_use "$PORT"; then PORT=8089; fi
  TAKEN=" $(grep -oE '^PORT_[A-Z_]+=[0-9]+' "$SETTINGS" 2>/dev/null | grep -vE '^PORT_(BUDGET|CHRYSOS)=' | cut -d= -f2 | tr '\n' ' ') "
  while in_use "$PORT" || [[ "$TAKEN" == *" $PORT "* ]]; do PORT=$((PORT + 1)); done
fi

say "Setting up Chrysos, your budget (port $PORT)"
mkdir -p "$DATA"; chmod 700 "$DATA"
sudo mkdir -p "$MEDIA_DIR/inbox/statements"
sudo chown "$USER:" "$MEDIA_DIR/inbox/statements"

sudo systemctl stop chrysos 2>/dev/null || true
sudo tee /etc/systemd/system/chrysos.service >/dev/null <<UNIT
[Unit]
Description=Chrysos: your budget
After=network-online.target
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$HERE
ExecStart=/usr/bin/python3 $HERE/server.py
EnvironmentFile=-$SETTINGS
Environment=CHRYSOS_PORT=$PORT
Environment=CHRYSOS_DATA=$DATA
Environment=MEDIA_DIR=$MEDIA_DIR
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
set_s PORT_BUDGET "$PORT"
set_s PORT_CHRYSOS "$PORT"
set_s BUDGET_URL "http://127.0.0.1:$PORT"
set_s TS_BUDGET "$TB"

# ---------- your Actual budget, brought across once (Actual itself stays until  mythstead cleanup)
if [ "$ACTUAL" = 1 ] && sudo test -d /opt/chrysos/actual/user-files && [ ! -f "$DATA/from-actual/.done" ]; then
  say "Bringing your budget across from Actual"
  rm -rf "$DATA/from-actual"; mkdir -p "$DATA/from-actual"
  # a copy while it isn't changing (Actual pauses for a moment)
  sudo docker stop -t 20 chrysos-actual >/dev/null 2>&1 || true
  sudo cp -a /opt/chrysos/actual/server-files /opt/chrysos/actual/user-files "$DATA/from-actual/" 2>/dev/null || true
  sudo docker start chrysos-actual >/dev/null 2>&1 || true
  sudo chown -R "$USER:" "$DATA/from-actual"; chmod -R go-rwx "$DATA/from-actual"
  ACC=$(setting ACCOUNT_USER)
  if CHRYSOS_DATA="$DATA" MEDIA_DIR="$MEDIA_DIR" python3 "$HERE/server.py" --import-actual "$DATA/from-actual" "$ACC" | sed 's/^/  /'; then
    touch "$DATA/from-actual/.done"
    echo "  ✓ Your accounts, payments, categories and limits are in Chrysos now."
    echo "    Actual is still there, untouched. When you're happy:  mythstead cleanup"
  else
    echo "  ⚠ Couldn't bring it across by itself. In Chrysos: Settings → From Actual Budget."
  fi
fi

sudo systemctl daemon-reload
sudo systemctl enable chrysos >/dev/null 2>&1
sudo systemctl restart chrysos
for _ in $(seq 1 20); do curl -fsS -m 2 "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1 && break; sleep 1; done
curl -fsS -m 2 "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1 && echo "  ✓ Chrysos is running" || echo "  ⚠ Chrysos didn't start. See why:  journalctl -u chrysos -n 30"

# ---------- on your phone: the budget's Tailscale address now opens Chrysos
if command -v tailscale >/dev/null && tailscale status >/dev/null 2>&1; then
  timeout 30 sudo tailscale serve --bg --https="$TB" "$PORT" >/dev/null 2>&1 \
    && echo "  ✓ On your phone: https://$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null):$TB" \
    || echo "  ⚠ No phone address yet: turn on HTTPS Certificates in the Tailscale admin page (DNS), then run the update again"
fi
# the apps that link to Chrysos pick up its address
for s in athena olympus; do systemctl is-active --quiet "$s" && sudo systemctl restart "$s" || true; done

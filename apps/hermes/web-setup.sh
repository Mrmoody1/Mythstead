#!/usr/bin/env bash
# Hermes's own app: your files and folders in Mythstead's style, on top of Nextcloud.
# Runs as a small service (hermes) on this PC; Nextcloud stays underneath for syncing (its phone and computer
# apps) and share links, on its usual address.
#   called by Hermes's setup and by every update
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
SETTINGS="$HOME/.mythstead/settings.env"
setting(){ grep -E "^$1=" "$SETTINGS" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d '"'; }
set_s(){ mkdir -p "$(dirname "$SETTINGS")"; touch "$SETTINGS"; grep -q "^$1=" "$SETTINGS" && sed -i "s|^$1=.*|$1=$2|" "$SETTINGS" || echo "$1=$2" >> "$SETTINGS"; }
NC_PORT=8081       # Nextcloud on this PC
NC_TS=7843         # Nextcloud over Tailscale (the sync apps use this, so it stays as it is)
in_use(){ ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$1\$" || ! python3 -c 'import socket,sys; s=socket.socket(); s.bind(("0.0.0.0", int(sys.argv[1])))' "$1" 2>/dev/null; }   # also sees a port Windows holds (WSL)
HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)

# its port: the one it already has, else 8099 or the next free one
PORT=$(grep -oP 'HERMES_PORT=\K[0-9]+' /etc/systemd/system/hermes.service 2>/dev/null || true)
if [ -z "$PORT" ]; then
  PORT=$(setting PORT_HERMES); PORT=${PORT:-8099}
  TAKEN=" $(grep -oE '^PORT_[A-Z_]+=[0-9]+' "$SETTINGS" 2>/dev/null | grep -v '^PORT_HERMES=' | cut -d= -f2 | tr '\n' ' ') "
  while in_use "$PORT" || [[ "$TAKEN" == *" $PORT "* ]]; do PORT=$((PORT + 1)); done
fi

# Nextcloud must answer Hermes on this PC's own address (127.0.0.1)
if sudo docker ps --format '{{.Names}}' 2>/dev/null | grep -qx hermes; then
  have=$(sudo docker exec -u www-data hermes php occ config:system:get trusted_domains 2>/dev/null || true)
  n=$(printf '%s\n' "$have" | grep -c . || true)
  for d in 127.0.0.1 localhost; do
    printf '%s\n' "$have" | grep -qx "$d" || { sudo docker exec -u www-data hermes php occ config:system:set trusted_domains "$n" --value="$d" >/dev/null 2>&1; n=$((n + 1)); }
  done
fi

sudo systemctl stop hermes 2>/dev/null || true
sudo tee /etc/systemd/system/hermes.service >/dev/null <<UNIT
[Unit]
Description=Hermes: your files and folders (on top of Nextcloud)
After=network-online.target docker.service
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$DIR
ExecStart=/usr/bin/python3 $DIR/server.py
EnvironmentFile=-$SETTINGS
Environment=HERMES_PORT=$PORT
Environment=NEXTCLOUD_URL=http://127.0.0.1:$NC_PORT
Environment=HERMES_PUBLIC=${HOST:+https://$HOST:$NC_TS}
Environment=HERMES_DATA=$HOME/.mythstead/hermes
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable hermes >/dev/null 2>&1
sudo systemctl restart hermes
set_s PORT_HERMES "$PORT"
set_s HERMES_URL "http://127.0.0.1:$PORT"
set_s NEXTCLOUD_URL "http://127.0.0.1:$NC_PORT"
TS=$(setting TS_HERMES); TS=${TS:-7844}; set_s TS_HERMES "$TS"
set_s TS_NEXTCLOUD "$NC_TS"
for _ in $(seq 1 10); do curl -fs -m 2 -o /dev/null "http://127.0.0.1:$PORT/api/health" && break; sleep 1; done
if curl -fs -m 2 -o /dev/null "http://127.0.0.1:$PORT/api/health"; then
  echo "  Hermes is running on http://localhost:$PORT"
  # on your phone: https over Tailscale
  if [ -n "$HOST" ]; then
    timeout 30 sudo tailscale serve --bg --https="$TS" "$PORT" >/dev/null 2>&1 && echo "  On your phone: https://$HOST:$TS" \
      || echo "  (No phone address for Hermes yet: turn on HTTPS Certificates in the Tailscale admin page.)"
  fi
  echo "  Sign in with your Hermes (Drive) account. Nextcloud stays at https://${HOST:-<this PC>}:$NC_TS for its phone and computer apps."
else
  echo "  Hermes didn't start. See why with:  journalctl -u hermes -n 30 --no-pager"
fi
sudo systemctl try-restart olympus 2>/dev/null || true

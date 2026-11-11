#!/usr/bin/env bash
# Clio's own app: audiobooks, e-books and podcasts in Mythstead's style, on top of Audiobookshelf.
# Runs as a small service (clio) on this PC; Audiobookshelf stays underneath for the books, and for its phone app.
#   called by Clio's setup and by every update
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
SETTINGS="$HOME/.mythstead/settings.env"
setting(){ grep -E "^$1=" "$SETTINGS" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d '"'; }
set_s(){ mkdir -p "$(dirname "$SETTINGS")"; touch "$SETTINGS"; grep -q "^$1=" "$SETTINGS" && sed -i "s|^$1=.*|$1=$2|" "$SETTINGS" || echo "$1=$2" >> "$SETTINGS"; }
ABS_PORT=13378
in_use(){ ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$1\$" || ! python3 -c 'import socket,sys; s=socket.socket(); s.bind(("0.0.0.0", int(sys.argv[1])))' "$1" 2>/dev/null; }   # also sees a port Windows holds (WSL)

# its port: the one it already has, else 8098 or the next free one
PORT=$(grep -oP 'CLIO_PORT=\K[0-9]+' /etc/systemd/system/clio.service 2>/dev/null || true)
if [ -z "$PORT" ]; then
  PORT=$(setting PORT_CLIO); PORT=${PORT:-8098}
  TAKEN=" $(grep -oE '^PORT_[A-Z_]+=[0-9]+' "$SETTINGS" 2>/dev/null | grep -v '^PORT_CLIO=' | cut -d= -f2 | tr '\n' ' ') "
  while in_use "$PORT" || [[ "$TAKEN" == *" $PORT "* ]]; do PORT=$((PORT + 1)); done
fi
sudo systemctl stop clio 2>/dev/null || true
sudo tee /etc/systemd/system/clio.service >/dev/null <<UNIT
[Unit]
Description=Clio: audiobooks, e-books and podcasts
After=network-online.target docker.service
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$DIR
ExecStart=/usr/bin/python3 $DIR/server.py
EnvironmentFile=-$SETTINGS
Environment=CLIO_PORT=$PORT
Environment=ABS_URL=http://127.0.0.1:$ABS_PORT
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable clio >/dev/null 2>&1
sudo systemctl restart clio
set_s PORT_CLIO "$PORT"
set_s CLIO_URL "http://127.0.0.1:$PORT"
TS=$(setting TS_CLIO); TS=${TS:-4444}; set_s TS_CLIO "$TS"
for _ in $(seq 1 10); do curl -fsS -m 2 -o /dev/null "http://127.0.0.1:$PORT/" && break; sleep 1; done
if curl -fsS -m 2 -o /dev/null "http://127.0.0.1:$PORT/"; then
  echo "  Clio is running on http://localhost:$PORT"
  # on your phone: https over Tailscale
  timeout 30 sudo tailscale serve --bg --https="$TS" "$PORT" >/dev/null 2>&1 || echo "  (No phone address for Clio yet: turn on HTTPS Certificates in the Tailscale admin page.)"
else
  echo "  Clio didn't start. See why with:  journalctl -u clio -n 30 --no-pager"
fi
sudo systemctl try-restart olympus 2>/dev/null || true

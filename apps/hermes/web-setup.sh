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

MEDIA_DIR=$(setting MEDIA_DIR); MEDIA_DIR=${MEDIA_DIR:-/srv/media}
occ(){ sudo docker exec -u www-data hermes php occ "$@"; }
# Nextcloud must answer Hermes on this PC's own address (127.0.0.1)
if sudo docker ps --format '{{.Names}}' 2>/dev/null | grep -qx hermes; then
  # new accounts start empty: no Nextcloud sample photos, templates or manual  (mythstead cleanup removes ones already there)
  occ config:system:set skeletondirectory --value= >/dev/null 2>&1
  occ config:system:set templatedirectory --value= >/dev/null 2>&1
  # on Windows (WSL) your Drive lives on a Windows drive, where Linux file permissions can't be set exactly as Nextcloud wants
  case "$MEDIA_DIR/" in /mnt/[a-z]/*) occ config:system:set check_data_directory_permissions --value=false --type=boolean >/dev/null 2>&1 ;; esac

  # Athena's letters and bills, in your Drive as a read-only folder "Letters & bills" (copy them into your own folders)
  if systemctl cat athena.service >/dev/null 2>&1; then
    COMPOSE=/opt/hermes/docker-compose.yml
    if ! sudo grep -q '/mnt/athena' "$COMPOSE"; then
      echo "  Showing Athena's letters and bills in your Drive (Nextcloud restarts for a moment)"
      sudo mkdir -p "$MEDIA_DIR/documents"
      sudo python3 - "$COMPOSE" "$MEDIA_DIR/documents" <<'PY'
import sys
p, docs = sys.argv[1], sys.argv[2]
out = []
for line in open(p).read().splitlines():
    out.append(line)
    if line.strip().endswith(":/var/www/html/data"):
        out.append(line[:len(line) - len(line.lstrip())] + f"- {docs}:/mnt/athena:ro")
open(p, "w").write("\n".join(out) + "\n")
PY
      (cd /opt/hermes && sudo docker compose up -d >/dev/null 2>&1)
      for _ in $(seq 1 40); do occ status --output=json 2>/dev/null | grep -q '"installed":true' && break; sleep 3; done
    fi
    occ app:enable files_external >/dev/null 2>&1
    MID=$(occ files_external:list --output=json 2>/dev/null | python3 -c 'import json,sys
for m in json.load(sys.stdin):
    if m.get("mount_point") == "/Letters & bills": print(m["mount_id"]); break' 2>/dev/null)
    if [ -z "$MID" ]; then
      MID=$(occ files_external:create "Letters & bills" local null::null -c datadir=/mnt/athena 2>/dev/null | grep -oE '[0-9]+$')
      [ -n "$MID" ] && occ files_external:applicable --add-group=admin "$MID" >/dev/null 2>&1   # the main account(s): Athena keeps some letters private
    fi
    [ -n "$MID" ] && { occ files_external:option "$MID" readonly true >/dev/null 2>&1; occ files_external:option "$MID" enable_sharing false >/dev/null 2>&1; }
    # Athena's own working folder stays out of sight
    occ config:system:get blacklisted_files 2>/dev/null | grep -qx '.athena' || {
      occ config:system:set blacklisted_files 0 --value=.htaccess >/dev/null 2>&1
      occ config:system:set blacklisted_files 1 --value=.athena >/dev/null 2>&1; }
    [ -n "$MID" ] && [ -z "${MYTHSTEAD_UPDATE:-}" ] && echo "  Athena's letters and bills are in your Drive, in Letters & bills (read-only: copy them into your own folders)"
  fi

  have=$(sudo docker exec -u www-data hermes php occ config:system:get trusted_domains 2>/dev/null || true)
  n=$(printf '%s\n' "$have" | grep -c . || true)
  for d in 127.0.0.1 localhost; do
    printf '%s\n' "$have" | grep -qx "$d" || { sudo docker exec -u www-data hermes php occ config:system:set trusted_domains "$n" --value="$d" >/dev/null 2>&1; n=$((n + 1)); }
  done
fi

# Chrysos (your budget): bank statements in your Drive can be sent to it
CHRYSOS_ENV=""
if systemctl cat chrysos.service >/dev/null 2>&1; then
  CHRYSOS_ENV="Environment=CHRYSOS_INBOX=$MEDIA_DIR/inbox/statements"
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
Environment=ATHENA_INBOX=$MEDIA_DIR/inbox/documents
$CHRYSOS_ENV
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
  echo "  ✓ Hermes is running:  http://localhost:$PORT"
  # on your phone: https over Tailscale
  if [ -n "$HOST" ]; then
    timeout 30 sudo tailscale serve --bg --https="$TS" "$PORT" >/dev/null 2>&1 && { [ -n "${MYTHSTEAD:-}" ] || echo "  On your phone: https://$HOST:$TS"; } \
      || echo "  (No phone address for Hermes yet: turn on HTTPS Certificates in the Tailscale admin page.)"
  fi
  [ -n "${MYTHSTEAD:-}" ] || echo "  Sign in with your Hermes (Drive) account. Nextcloud stays at https://${HOST:-<this PC>}:$NC_TS for its phone and computer apps."
else
  echo "  Hermes didn't start. See why with:  journalctl -u hermes -n 30 --no-pager"
fi
sudo systemctl try-restart olympus 2>/dev/null || true

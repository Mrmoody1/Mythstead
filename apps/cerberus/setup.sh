#!/usr/bin/env bash
# Cerberus: your own password manager (Vaultwarden, works with the Bitwarden apps).
#   bash cerberus-setup.sh          install / update, open for sign-up
#   bash cerberus-setup.sh lock     close sign-ups once your account exists
set -euo pipefail
V="$(cd "$(dirname "$0")/../.." && pwd)/versions.conf"; [ -f "$V" ] && . "$V"   # the tested versions
DIR=/opt/cerberus
PORT=${PORT_CERBERUS:-8222}      # on this PC only
TS_PORT=${TS_CERBERUS:-7443}     # https over Tailscale
. "$(dirname "${BASH_SOURCE[0]}")/../../tools/look.sh"   # say, quiet, chatter: one tidy block per app under the installer
wd(){ printf '\n  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "$*"; }   # yellow = goes on your emergency kit
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
command -v docker >/dev/null || { echo "Docker isn't installed."; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Needs 'docker compose' (the Compose plugin)."; exit 1; }

HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
[ -n "$HOST" ] || { echo "Couldn't get this PC's Tailscale name — is Tailscale running? (tailscale status)"; exit 1; }
URL="https://$HOST:$TS_PORT"

write_compose(){ # $1 = true/false for sign-ups
sudo tee "$DIR/docker-compose.yml" >/dev/null <<EOF
services:
  vaultwarden:
    image: ${IMG_VAULTWARDEN:-vaultwarden/server:latest}
    container_name: cerberus
    restart: unless-stopped
    environment:
      DOMAIN: "$URL"
      SIGNUPS_ALLOWED: "$1"
      INVITATIONS_ALLOWED: "false"
      SHOW_PASSWORD_HINT: "false"
      PASSWORD_HINTS_ALLOWED: "false"
      LOG_LEVEL: "warn"
    volumes:
      - $DIR/data:/data
    ports:
      - "127.0.0.1:$PORT:80"
EOF
}

up(){
  bash "$(dirname "${BASH_SOURCE[0]}")/../../tools/compose-pull.sh" "$DIR" && (cd "$DIR" && sudo docker compose up -d 2>&1 | chatter 3)
  printf '  Waiting for Cerberus to start'
  for _ in $(seq 1 40); do
    curl -fsS -m 2 "http://127.0.0.1:$PORT/alive" >/dev/null 2>&1 && { echo " ✓"; return 0; }
    printf '.'; sleep 2
  done
  echo; echo "  ✗ It didn't start. See why with:  docker logs cerberus --tail 30"; exit 1
}

if [ "${1:-}" = lock ]; then
  say "Closing sign-ups"
  write_compose false; up
  echo "Done. Nobody else can create an account. Your vault is unchanged."
  exit 0
fi

sudo -v
say "Setting up Cerberus in $DIR"
sudo install -d -m 755 "$DIR"
sudo install -d -m 700 "$DIR/data"
# Keep sign-ups closed if they were already closed.
SIGNUPS=true
sudo grep -q 'SIGNUPS_ALLOWED: "false"' "$DIR/docker-compose.yml" 2>/dev/null && SIGNUPS=false
write_compose "$SIGNUPS"
up

say "Making it reachable on your phone over Tailscale (https, port $TS_PORT)"
timeout 30 sudo tailscale serve --bg --https=$TS_PORT $PORT >/dev/null 2>&1 || echo "  ⚠ No phone (https) address yet: turn on HTTPS Certificates in the Tailscale admin page (DNS), then run: bash install.sh again"
# check the phone address from here even when this system can't look up .ts.net names (Windows' WSL replaces its DNS)
ts_resolve(){ local hp=${1#https://}; hp=${hp%%/*}; local h=${hp%%:*} p=${hp##*:} ip; [ "$p" = "$hp" ] && p=443
  ip=$(tailscale ip -4 2>/dev/null | head -1); [ -n "$ip" ] && echo "--resolve $h:$p:$ip"; return 0; }
curl -fsS -m 10 $(ts_resolve "$URL") -o /dev/null "$URL/alive" && echo "  ✓ $URL is answering" || echo "  ⚠ Tailscale https isn't answering yet — give it a minute."

# From the installer these last steps are in its closing to-do list and emergency kit instead
if ! by_installer; then
say "Done"
echo "  Open:  $URL"
if [ "$SIGNUPS" = true ]; then
  echo
  echo "  1. Click 'Create account'. Pick a long master password you can remember, different from your others."
  wd "Your Cerberus master password. It can't be reset: lose it and the vault is gone."
  echo "  2. Then close sign-ups so nobody else can make an account:"
  if [ -n "${MYTHSTEAD:-}" ]; then echo "       mythstead cerberus-lock"; else echo "       bash $(readlink -f "$0") lock"; fi
else
  echo "  Sign-ups are closed."
fi
echo
echo "  Backed up nightly with everything else (the backup pauses it for a few seconds)."
fi

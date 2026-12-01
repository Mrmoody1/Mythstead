#!/usr/bin/env bash
# Mnemosyne: your own photos app (Immich), on your own PC.
# Your phone's photos back up to $MEDIA_DIR/photos automatically with the Immich app.
#   mythstead add mnemosyne          install, or update within the same Immich version
set -euo pipefail
V="$(cd "$(dirname "$0")/../.." && pwd)/versions.conf"; [ -f "$V" ] && . "$V"   # the tested versions
# Mythstead: use the media folder chosen when Mythstead was installed
MEDIA_DIR="${MEDIA_DIR:-$(grep -oP '^MEDIA_DIR=\K.*' "$HOME/.mythstead/settings.env" 2>/dev/null | tr -d '"' || true)}"; MEDIA_DIR="${MEDIA_DIR:-$MEDIA_DIR}"
DIR=/opt/mnemosyne
PHOTOS=$MEDIA_DIR/photos
PORT=2283      # on this PC only
TS_PORT=6443   # https over Tailscale, for your phone
RELEASE=https://github.com/immich-app/immich/releases/latest/download
[ -n "${IMMICH_TAG:-}" ] && RELEASE=https://github.com/immich-app/immich/releases/download/$IMMICH_TAG
. "$(dirname "${BASH_SOURCE[0]}")/../../tools/look.sh"   # say, quiet, chatter: one tidy block per app under the installer
wd(){ printf '\n  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "$*"; }   # yellow = goes on your emergency kit
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
command -v docker >/dev/null || { echo "Docker isn't installed."; exit 1; }
docker compose version >/dev/null 2>&1 || sudo docker compose version >/dev/null 2>&1 || { echo "Needs 'docker compose' (the Compose plugin)."; exit 1; }

HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
[ -n "$HOST" ] || { echo "Couldn't get this PC's Tailscale name. Is Tailscale running? (tailscale status)"; exit 1; }
URL="https://$HOST:$TS_PORT"

sudo -v
say "Setting up Mnemosyne in $DIR (photos go in $PHOTOS)"
sudo install -d -m 755 "$DIR"
sudo mkdir -p "$PHOTOS"
FREE_GB=$(( $(df -B1G --output=avail "$PHOTOS" | tail -1 | tr -d ' ') ))
[ "$FREE_GB" -lt 20 ] && echo "  ⚠ Only ${FREE_GB} GB free where photos will go. Photo libraries grow quickly."

if sudo test -f "$DIR/.env"; then
  echo "  Already set up: keeping your settings and database password."
else
  # Immich's own official files, straight from its latest release
  sudo curl -fsSL "$RELEASE/docker-compose.yml" -o "$DIR/docker-compose.yml"
  sudo curl -fsSL "$RELEASE/example.env" -o "$DIR/.env.example"
  DBPASS=$(python3 -c 'import secrets,string;print("".join(secrets.choice(string.ascii_letters+string.digits) for _ in range(32)))')
  TZNAME=$(timedatectl show -p Timezone --value 2>/dev/null || echo Europe/London)
  sudo python3 - "$DIR" "$PHOTOS" "$DBPASS" "$TZNAME" "${IMMICH_TAG:-}" <<'PY'
import re, sys
d, photos, dbpass, tz, tag = sys.argv[1:]
s = open(f"{d}/.env.example").read()
s = re.sub(r"(?m)^UPLOAD_LOCATION=.*$", f"UPLOAD_LOCATION={photos}", s)
s = re.sub(r"(?m)^DB_DATA_LOCATION=.*$", f"DB_DATA_LOCATION={d}/postgres", s)
s = re.sub(r"(?m)^DB_PASSWORD=.*$", f"DB_PASSWORD={dbpass}", s)
s = re.sub(r"(?m)^#?\s*TZ=.*$", f"TZ={tz}", s)
for need in ("UPLOAD_LOCATION=", "DB_DATA_LOCATION=", "DB_PASSWORD="):
    if need not in s:
        sys.exit(f"Immich's example.env has changed ({need} is missing). Not continuing.")
if tag: s = re.sub(r"(?m)^IMMICH_VERSION=.*$", f"IMMICH_VERSION={tag}", s)
open(f"{d}/.env", "w").write(s)
PY
  sudo chmod 600 "$DIR/.env"
  sudo rm -f "$DIR/.env.example"
fi

# Only reachable on this PC (and through Tailscale), never straight from the home network
if sudo grep -qE "^\s*-\s*['\"]?$PORT:$PORT['\"]?\s*$" "$DIR/docker-compose.yml"; then
  sudo sed -i -E "s#^(\s*-\s*)['\"]?$PORT:$PORT['\"]?\s*\$#\1'127.0.0.1:$PORT:$PORT'#" "$DIR/docker-compose.yml"
fi
sudo grep -q "127.0.0.1:$PORT:$PORT" "$DIR/docker-compose.yml" || echo "  ⚠ Couldn't limit Mnemosyne to this PC; check the ports line in $DIR/docker-compose.yml"

# Older Docker can't read one health-check setting in Immich's file
DOCKER_MAJOR=$(sudo docker version --format '{{.Server.Version}}' 2>/dev/null | cut -d. -f1 || echo 0)
if [ "${DOCKER_MAJOR:-0}" -lt 25 ] 2>/dev/null; then
  sudo sed -i -E 's/^(\s*)start_interval:/\1# start_interval:/' "$DIR/docker-compose.yml"
fi

say "Downloading and starting (the first time takes a few minutes)"
bash "$(dirname "${BASH_SOURCE[0]}")/../../tools/compose-pull.sh" "$DIR" && (cd "$DIR" && sudo docker compose up -d 2>&1 | chatter 4)
printf '  Waiting for Mnemosyne to start'
for _ in $(seq 1 90); do
  curl -fsS -m 2 "http://127.0.0.1:$PORT/api/server/ping" 2>/dev/null | grep -q pong && { echo " ✓"; break; }
  printf '.'; sleep 2
done
curl -fsS -m 2 "http://127.0.0.1:$PORT/api/server/ping" 2>/dev/null | grep -q pong || {
  echo; echo "  ✗ It didn't start. See why with:  cd $DIR && sudo docker compose logs --tail 40"; exit 1; }

say "Making it reachable on your phone over Tailscale (https, port $TS_PORT)"
timeout 30 sudo tailscale serve --bg --https=$TS_PORT $PORT >/dev/null 2>&1 || echo "  ⚠ No phone (https) address yet: turn on HTTPS Certificates in the Tailscale admin page (DNS), then run: bash install.sh again"
# check the phone address from here even when this system can't look up .ts.net names (Windows' WSL replaces its DNS)
ts_resolve(){ local hp=${1#https://}; hp=${hp%%/*}; local h=${hp%%:*} p=${hp##*:} ip; [ "$p" = "$hp" ] && p=443
  ip=$(tailscale ip -4 2>/dev/null | head -1); [ -n "$ip" ] && echo "--resolve $h:$p:$ip"; return 0; }
curl -fsS -m 10 $(ts_resolve "$URL") "$URL/api/server/ping" 2>/dev/null | grep -q pong && echo "  ✓ $URL is answering" || echo "  ⚠ Tailscale https isn't answering yet. Give it a minute."

# From the installer these last steps are in its closing to-do list and emergency kit instead
if ! by_installer; then
say "Done"
echo "  On this PC:  http://localhost:$PORT      Anywhere:  $URL"
echo
echo "  1. Open it and create your account. The first account is the admin."
wd "Your Mnemosyne email and password."
echo "  2. On your phone: install 'Immich' from the Play Store. Server address:"
echo "       $URL"
echo "     Log in, tap the cloud icon (top right), choose your camera album, turn on backup."
echo "  Photos are stored in $PHOTOS and backed up nightly with everything else."
fi

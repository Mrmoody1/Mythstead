#!/usr/bin/env bash
# Hestia: your smart home (Home Assistant). Plugs, lights, heating and sensors from any brand, in one place,
# with your most-used switches right on the Olympus home screen.
#   mythstead add hestia            install, or update to the latest Home Assistant
#   mythstead hestia-connect    let Olympus show your lights and plugs (once, after setting up)
set -euo pipefail
V="$(cd "$(dirname "$0")/../.." && pwd)/versions.conf"; [ -f "$V" ] && . "$V"   # the tested versions
# Mythstead: use the media folder chosen when Mythstead was installed
MEDIA_DIR="${MEDIA_DIR:-$(grep -oP '^MEDIA_DIR=\K.*' "$HOME/.mythstead/settings.env" 2>/dev/null | tr -d '"' || true)}"; MEDIA_DIR="${MEDIA_DIR:-$MEDIA_DIR}"
DIR=/opt/hestia
PORT=8123      # Home Assistant's own port (it uses the home network to find your devices)
TS_PORT=9123   # https over Tailscale, for your phone
CONF="$HOME/.mythstead/hestia.json"
. "$(dirname "${BASH_SOURCE[0]}")/../../tools/look.sh"   # say, quiet, chatter: one tidy block per app under the installer
wd(){ printf '\n  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "$*"; }   # yellow = goes on your emergency kit
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }

if [ "${1:-}" = connect ]; then
  say "Connecting Olympus to Hestia"
  echo "  1. Open http://localhost:$PORT, click your name (bottom left) → Security tab."
  echo "  2. At the bottom: Long-lived access tokens → Create token → name it Olympus → OK."
  echo "  3. Copy the token and paste it below (hidden). Don't share it with anyone."
  read -rsp "Token: " TOKEN </dev/tty; echo
  [ -n "$TOKEN" ] || { echo "Nothing entered, nothing changed."; exit 1; }
  CODE=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:$PORT/api/")
  [ "$CODE" = 200 ] || { echo "  ✗ Home Assistant didn't accept that token ($CODE). Copy all of it and try again."; exit 1; }
  mkdir -p "$(dirname "$CONF")"
  ( umask 077; HESTIA_TOKEN="$TOKEN" python3 -c 'import json,os,sys; json.dump({"url":"http://127.0.0.1:"+sys.argv[1],"token":os.environ["HESTIA_TOKEN"]}, open(sys.argv[2],"w"))' "$PORT" "$CONF" )
  unset TOKEN
  sudo systemctl restart olympus 2>/dev/null || true
  echo "  ✓ Connected. Your lights and plugs now show on the Olympus home screen."
  exit 0
fi

command -v docker >/dev/null || { echo "Docker isn't installed."; exit 1; }
sudo docker compose version >/dev/null 2>&1 || { echo "Needs 'docker compose' (the Compose plugin)."; exit 1; }
HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
[ -n "$HOST" ] || { echo "Couldn't get this PC's Tailscale name. Is Tailscale running? (tailscale status)"; exit 1; }
URL="https://$HOST:$TS_PORT"
TZNAME=$(timedatectl show -p Timezone --value 2>/dev/null || echo Europe/London)

sudo -v
say "Setting up Hestia in $DIR"
sudo mkdir -p "$DIR/config"
# Home Assistant's official container setup: host networking so it can find devices on your Wi-Fi
sudo tee "$DIR/docker-compose.yml" >/dev/null <<EOF
services:
  homeassistant:
    image: ${IMG_HOME_ASSISTANT:-ghcr.io/home-assistant/home-assistant:stable}
    container_name: hestia
    restart: unless-stopped
    privileged: true
    network_mode: host
    environment:
      TZ: $TZNAME
    volumes:
      - $DIR/config:/config
      - /etc/localtime:/etc/localtime:ro
      - /run/dbus:/run/dbus:ro
EOF

say "Downloading and starting (the first time takes a few minutes)"
bash "$(dirname "${BASH_SOURCE[0]}")/../../tools/compose-pull.sh" "$DIR" && (cd "$DIR" && sudo docker compose up -d 2>&1 | chatter 3)
printf '  Waiting for Hestia to start'
for _ in $(seq 1 90); do
  curl -fsS -m 2 -o /dev/null "http://127.0.0.1:$PORT/manifest.json" 2>/dev/null && { echo " ✓"; break; }
  printf '.'; sleep 3
done
curl -fsS -m 2 -o /dev/null "http://127.0.0.1:$PORT/manifest.json" || { echo; echo "  ✗ It didn't start. See why with:  sudo docker logs hestia --tail 40"; exit 1; }

# Allow it to be opened through Tailscale's https (Home Assistant refuses proxies it hasn't been told about)
if ! sudo grep -q "use_x_forwarded_for" "$DIR/config/configuration.yaml" 2>/dev/null; then
  printf '\n# Added by Hestia: reachable through Tailscale https\nhttp:\n  use_x_forwarded_for: true\n  trusted_proxies:\n    - 127.0.0.1\n    - ::1\n' | sudo tee -a "$DIR/config/configuration.yaml" >/dev/null
  sudo docker restart hestia >/dev/null
  for _ in $(seq 1 40); do curl -fsS -m 2 -o /dev/null "http://127.0.0.1:$PORT/manifest.json" 2>/dev/null && break; sleep 3; done
fi

say "Making it reachable on your phone over Tailscale (https, port $TS_PORT)"
timeout 30 sudo tailscale serve --bg --https=$TS_PORT $PORT >/dev/null 2>&1 && echo "  ✓ $URL" || echo "  ⚠ No phone (https) address yet: turn on HTTPS Certificates in the Tailscale admin page (DNS), then run: bash install.sh again"

# From the installer these last steps are in its closing to-do list and emergency kit instead
if ! by_installer; then
say "Done"
echo "  On this PC:  http://localhost:$PORT      Anywhere:  $URL"
echo
echo "  1. Open it and follow its welcome steps: create your account,"
echo "     set your home's location, and it lists the smart devices it has already found."
echo "  2. On your phone: install 'Home Assistant' (Play Store), server address $URL"
wd "Your Hestia (Home Assistant) username and password."
echo "  3. Then put your lights and plugs on the Olympus home screen:  mythstead hestia-connect"
fi

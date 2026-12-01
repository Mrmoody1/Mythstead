#!/usr/bin/env bash
# Clio: your own audiobooks, e-books and podcasts. Its own app (web-setup.sh) on top of Audiobookshelf, which
# keeps the books and works with the Audiobookshelf phone app.
# Books live in $MEDIA_DIR/books/{audiobooks,ebooks,podcasts}.
#   mythstead add clio          install, or update to the latest Audiobookshelf
set -euo pipefail
V="$(cd "$(dirname "$0")/../.." && pwd)/versions.conf"; [ -f "$V" ] && . "$V"   # the tested versions
# Mythstead: use the media folder chosen when Mythstead was installed
MEDIA_DIR="${MEDIA_DIR:-$(grep -oP '^MEDIA_DIR=\K.*' "$HOME/.mythstead/settings.env" 2>/dev/null | tr -d '"' || true)}"; MEDIA_DIR="${MEDIA_DIR:-$MEDIA_DIR}"
DIR=/opt/clio
BOOKS=$MEDIA_DIR/books
PORT=13378     # on this PC only
TS_PORT=4443   # https over Tailscale, for your phone
. "$(dirname "${BASH_SOURCE[0]}")/../../tools/look.sh"   # say, quiet, chatter: one tidy block per app under the installer
wd(){ printf '\n  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "$*"; }   # yellow = goes on your emergency kit
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
command -v docker >/dev/null || { echo "Docker isn't installed."; exit 1; }
sudo docker compose version >/dev/null 2>&1 || { echo "Needs 'docker compose' (the Compose plugin)."; exit 1; }

HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
[ -n "$HOST" ] || { echo "Couldn't get this PC's Tailscale name. Is Tailscale running? (tailscale status)"; exit 1; }
URL="https://$HOST:$TS_PORT"
TZNAME=$(timedatectl show -p Timezone --value 2>/dev/null || echo Europe/London)

sudo -v
say "Setting up Clio in $DIR (books go in $BOOKS)"
sudo mkdir -p "$BOOKS/audiobooks" "$BOOKS/ebooks" "$BOOKS/podcasts" "$DIR/config" "$DIR/metadata"
sudo chown -R "$(id -u):$(id -g)" "$BOOKS" "$DIR/config" "$DIR/metadata"
sudo chmod 755 "$BOOKS" "$BOOKS"/*

# Audiobookshelf's official image, run as you so the files stay yours.
sudo tee "$DIR/docker-compose.yml" >/dev/null <<EOF
services:
  audiobookshelf:
    image: ${IMG_AUDIOBOOKSHELF:-ghcr.io/advplyr/audiobookshelf:latest}
    container_name: clio
    restart: unless-stopped
    user: "$(id -u):$(id -g)"
    environment:
      - TZ=$TZNAME
    ports:
      - "127.0.0.1:$PORT:80"
    volumes:
      - $BOOKS/audiobooks:/audiobooks
      - $BOOKS/ebooks:/ebooks
      - $BOOKS/podcasts:/podcasts
      - $DIR/config:/config
      - $DIR/metadata:/metadata
EOF

say "Downloading and starting"
bash "$(dirname "${BASH_SOURCE[0]}")/../../tools/compose-pull.sh" "$DIR" && (cd "$DIR" && sudo docker compose up -d 2>&1 | chatter 3)
printf '  Waiting for Clio to start'
for _ in $(seq 1 60); do
  curl -fsS -m 2 "http://127.0.0.1:$PORT/ping" 2>/dev/null | grep -q success && { echo " ✓"; break; }
  printf '.'; sleep 2
done
curl -fsS -m 2 "http://127.0.0.1:$PORT/ping" 2>/dev/null | grep -q success || {
  echo; echo "  ✗ It didn't start. See why with:  cd $DIR && sudo docker compose logs --tail 40"; exit 1; }

say "Making it reachable on your phone over Tailscale (https, port $TS_PORT)"
timeout 30 sudo tailscale serve --bg --https=$TS_PORT $PORT >/dev/null 2>&1 || echo "  ⚠ No phone (https) address yet: turn on HTTPS Certificates in the Tailscale admin page (DNS), then run: bash install.sh again"
# check the phone address from here even when this system can't look up .ts.net names (Windows' WSL replaces its DNS)
ts_resolve(){ local hp=${1#https://}; hp=${hp%%/*}; local h=${hp%%:*} p=${hp##*:} ip; [ "$p" = "$hp" ] && p=443
  ip=$(tailscale ip -4 2>/dev/null | head -1); [ -n "$ip" ] && echo "--resolve $h:$p:$ip"; return 0; }
curl -fsS -m 10 $(ts_resolve "$URL") "$URL/ping" 2>/dev/null | grep -q success && echo "  ✓ $URL is answering" || echo "  ⚠ Tailscale https isn't answering yet. Give it a minute."

say "Filing new books from the inbox every 5 minutes"
sudo mkdir -p "$MEDIA_DIR/inbox" && sudo chown "$(id -u):$(id -g)" "$MEDIA_DIR/inbox"
HERE="$(cd "$(dirname "$0")" && pwd)"
sudo tee /etc/systemd/system/clio-tidy.service >/dev/null <<EOF
[Unit]
Description=Clio: file new e-books and audiobooks from the inbox

[Service]
Type=oneshot
User=$USER
EnvironmentFile=-$HOME/.mythstead/settings.env
ExecStart=/usr/bin/python3 $HERE/tidy-books.py --media $MEDIA_DIR --quiet
EOF
sudo tee /etc/systemd/system/clio-tidy.timer >/dev/null <<EOF
[Unit]
Description=Check the inbox for new books every 5 minutes

[Timer]
OnBootSec=5min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now clio-tidy.timer >/dev/null 2>&1 && echo "  ✓ On"

MADE=0   # 1 = Clio has its account (made now, or kept from before)
if [ -n "${MYTHSTEAD_PASS:-}" ]; then
  OUT=$(python3 "$(cd "$(dirname "$0")/../.." && pwd)/tools/first-accounts.py" clio "http://127.0.0.1:$PORT" "$MEDIA_DIR" 2>&1) && rc=0 || rc=$?
  if [ $rc = 0 ] || [ $rc = 3 ]; then MADE=1; echo "  ✓ $OUT"; else echo "  ⚠ $OUT"; fi
elif curl -fsS -m 5 "http://127.0.0.1:$PORT/status" 2>/dev/null | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("isInit") else 1)' 2>/dev/null; then
  MADE=1; echo "  ✓ Books already has an account (kept)"
fi

say "Clio's own app (the same look as Apollo and Phantasos)"
bash "$(dirname "${BASH_SOURCE[0]}")/web-setup.sh"
CPORT=$(grep -oP '^PORT_CLIO=\K[0-9]+' "$HOME/.mythstead/settings.env" 2>/dev/null || echo 8098)
CTS=$(grep -oP '^TS_CLIO=\K[0-9]+' "$HOME/.mythstead/settings.env" 2>/dev/null || echo 4444)

# From the installer these last steps are in its closing to-do list and emergency kit instead
if ! by_installer || [ "$MADE" = 0 ]; then
say "Done"
echo "  Clio:  http://localhost:$CPORT      Anywhere:  https://$HOST:$CTS"
echo "  (Audiobookshelf, underneath, for its phone app:  $URL)"
echo
if [ $MADE = 0 ]; then
echo "  1. Open Audiobookshelf at http://localhost:$PORT and create your account (the first one is the admin)."
wd "Your Clio username and password."
echo "  2. Add your libraries (Settings → Libraries → Add Library):"
echo "       Audiobooks  → folder /audiobooks   (type: Books)"
echo "       E-books     → folder /ebooks       (type: Books)"
echo "       Podcasts    → folder /podcasts     (type: Podcasts)"
else
echo "  Open Clio and sign in with your Mythstead account. Your Audiobooks, E-books and Podcasts libraries are ready."
fi
echo "  On your phone: open Clio's address and Add to Home screen. For offline listening, the 'Audiobookshelf' app, server address:"
echo "       $URL"
echo "  New books: drop them in $MEDIA_DIR/inbox (or the Olympus drop box). They're filed by author and title."
fi

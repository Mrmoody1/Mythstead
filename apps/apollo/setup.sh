#!/usr/bin/env bash
# Apollo installer for Debian / Ubuntu / Linux Mint.
#   - installs Navidrome (the music server) if it isn't already there
#   - makes the music folder
#   - runs Apollo as a background service that starts with the computer
#
# Options (environment variables):
#   APOLLO_PORT     port for Apollo                (default 8090)
#   MUSIC_DIR       where your music lives          (default /srv/media/music)
#   NAVIDROME_URL   an existing Navidrome to use    (default http://127.0.0.1:4533)
#   SKIP_NAVIDROME  set to 1 to never install Navidrome
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
MUSIC_DIR="${MUSIC_DIR:-/srv/media/music}"
NAVIDROME_URL="${NAVIDROME_URL:-http://127.0.0.1:4533}"
bold() { printf '\033[1m%s\033[0m\n' "$*"; }
# From the installer: download and package messages go to the install log, not the screen (shown if something fails)
quiet(){
  [ -n "${MYTHSTEAD:-}" ] || { "$@"; return; }
  local out rc; out=$("$@" 2>&1) && rc=0 || rc=$?
  printf '%s\n' "$out" >>"${MYTHSTEAD_LOG:-/dev/null}"
  [ $rc = 0 ] || printf '%s\n' "$out" | tail -n 15
  return $rc
}

command -v python3 >/dev/null || { echo "python3 is missing: sudo apt install python3"; exit 1; }
command -v systemctl >/dev/null || { echo "This installer needs systemd (Ubuntu, Debian, Mint…)."; exit 1; }

# ---------- port: keep the one already in use by Apollo, else 8090 or the next free one ----------
EXISTING=$(grep -oP 'APOLLO_PORT=\K[0-9]+' /etc/systemd/system/apollo.service 2>/dev/null || true)
if [ -n "$EXISTING" ] && { [ -z "$APOLLO_PORT" ] || [ "$APOLLO_PORT" = "$EXISTING" ]; }; then PORT=$EXISTING
else
  PORT="${APOLLO_PORT:-8090}"
  busy(){ ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$1\$" || ! python3 -c 'import socket,sys; s=socket.socket(); s.bind(("0.0.0.0", int(sys.argv[1])))' "$1" 2>/dev/null; }   # also sees a port Windows holds (WSL)
  while busy "$PORT"; do PORT=$((PORT + 1)); done
fi

# ---------- Navidrome ----------
if [ "${SKIP_NAVIDROME:-0}" != "1" ] && ! dpkg -s navidrome >/dev/null 2>&1 && ! curl -fs "$NAVIDROME_URL/ping" >/dev/null 2>&1; then
  if [ -n "$MYTHSTEAD" ]; then yn=y; echo "  Installing Navidrome (the music server Apollo uses)…"
  else bold "Navidrome (the music server Apollo uses) isn't installed."; read -r -p "Install it now? [Y/n] " yn; fi
  if [[ ! "$yn" =~ ^[Nn] ]]; then
    ARCH=$(dpkg --print-architecture)
    URL=$(curl -fsSL https://api.github.com/repos/navidrome/navidrome/releases/latest \
          | grep -oP '"browser_download_url":\s*"\K[^"]+_linux_'"$ARCH"'\.deb' | head -1)
    [ -n "$URL" ] || { echo "Couldn't find a Navidrome download for $ARCH. Install it by hand from https://www.navidrome.org"; exit 1; }
    TMP=$(mktemp -d)
    quiet curl -fL "$URL" -o "$TMP/navidrome.deb"
    quiet sudo apt-get install -y "$TMP/navidrome.deb"
    rm -rf "$TMP"
    sudo mkdir -p "$MUSIC_DIR"
    sudo chown -R "$USER:$USER" "$MUSIC_DIR"
    sudo chmod 755 "$(dirname "$MUSIC_DIR")" "$MUSIC_DIR"
    CONF=/etc/navidrome/navidrome.toml
    if [ -f "$CONF" ] && grep -q '^MusicFolder' "$CONF"; then
      sudo sed -i "s#^MusicFolder.*#MusicFolder = \"$MUSIC_DIR\"#" "$CONF"
    else
      echo "MusicFolder = \"$MUSIC_DIR\"" | sudo tee -a "$CONF" >/dev/null
    fi
    sudo systemctl enable navidrome >/dev/null 2>&1 || true
    sudo systemctl restart navidrome
    NEW_NAVIDROME=1
  fi
fi
# On Windows (WSL) the music folder is a Windows folder, where Navidrome can't always see changes as they happen:
# also look for new music every 5 minutes
if grep -qi microsoft /proc/version 2>/dev/null && [ -f /etc/navidrome/navidrome.toml ] \
   && ! sudo grep -qE '^(ScanSchedule|Scanner\.Schedule)' /etc/navidrome/navidrome.toml; then
  echo 'ScanSchedule = "@every 5m"' | sudo tee -a /etc/navidrome/navidrome.toml >/dev/null
  sudo systemctl restart navidrome 2>/dev/null || true
fi
mkdir -p "$MUSIC_DIR" 2>/dev/null || sudo mkdir -p "$MUSIC_DIR"

# ---------- Music inbox: songs dropped in <media>/inbox are filed every 5 minutes ----------
# fpcalc lets Lyra tell, on this PC, when a song with no details sounds the same as one you already have
command -v fpcalc >/dev/null || sudo apt-get install -y -q libchromaprint-tools >/dev/null 2>&1 || true
MEDIA_DIR="$(dirname "$MUSIC_DIR")"
sudo mkdir -p "$MEDIA_DIR/inbox" && sudo chown "$USER:$USER" "$MEDIA_DIR/inbox"
sudo tee /etc/systemd/system/apollo-tidy.service >/dev/null <<EOF
[Unit]
Description=Apollo: file new music from the inbox into the library

[Service]
Type=oneshot
User=$USER
EnvironmentFile=-$HOME/.mythstead/settings.env
ExecStart=/usr/bin/python3 $DIR/tidy-music.py --media $MEDIA_DIR --music $MUSIC_DIR --quiet
EOF
sudo tee /etc/systemd/system/apollo-tidy.timer >/dev/null <<EOF
[Unit]
Description=Check the inbox for new music every 5 minutes

[Timer]
OnBootSec=4min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now apollo-tidy.timer >/dev/null 2>&1

# ---------- Apollo service ----------
[ -n "$MYTHSTEAD" ] || bold "Installing Apollo from $DIR (port $PORT)…"
sudo tee /etc/systemd/system/apollo.service >/dev/null <<EOF
[Unit]
Description=Apollo music hub
After=network-online.target navidrome.service
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$DIR
ExecStart=/usr/bin/python3 $DIR/server.py
EnvironmentFile=-$HOME/.mythstead/settings.env
Environment=APOLLO_PORT=$PORT
Environment=NAVIDROME_URL=$NAVIDROME_URL
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable apollo >/dev/null 2>&1
sudo systemctl restart apollo
sleep 1

if ! systemctl is-active --quiet apollo; then
  echo "Apollo didn't start. See why with:  journalctl -u apollo -n 30 --no-pager"; exit 1
fi

if [ -n "$MYTHSTEAD" ]; then
  echo "  ✓ Apollo is running:  http://localhost:$PORT"   # the installer makes the account and says the rest
elif [ -n "$NEW_NAVIDROME" ]; then
  echo; bold "  Apollo is running:  http://localhost:$PORT"; echo
  echo "  1. Open http://localhost:4533 and create your Navidrome admin account."
  echo "  2. Put your music in $MUSIC_DIR (Artist/Album/Song.mp3)."
  echo "  3. Open Apollo and sign in with that account."
else
  echo; bold "  Apollo is running:  http://localhost:$PORT"; echo
  echo "  Sign in with your Navidrome username and password."
fi
[ -n "$MYTHSTEAD" ] || echo
[ -n "$MYTHSTEAD" ] && echo "APOLLO_PORT=$PORT" > "${MYTHSTEAD_RESULT:-/dev/null}"
true

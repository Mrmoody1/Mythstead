#!/usr/bin/env bash
# Phantasos installer for Debian / Ubuntu / Linux Mint.
#   - installs Jellyfin (the film server) if it isn't already there
#   - makes /srv/media/movies and /srv/media/shows
#   - runs Phantasos as a background service that starts with the computer
#
# Options (environment variables):
#   PHANTASOS_PORT     port for Phantasos                  (default 8095)
#   JELLYFIN_URL   an existing Jellyfin to use     (default http://127.0.0.1:8096)
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
JELLYFIN_URL="${JELLYFIN_URL:-http://127.0.0.1:8096}"
MEDIA_DIR="${MEDIA_DIR:-/srv/media}"

if ! command -v python3 >/dev/null; then
  echo "python3 is missing — install it with: sudo apt install python3"; exit 1
fi

# From the installer: download and package messages go to the install log, not the screen (shown if something fails)
quiet(){
  [ -n "${MYTHSTEAD:-}" ] || { "$@"; return; }
  local out rc; out=$("$@" 2>&1) && rc=0 || rc=$?
  printf '%s\n' "$out" >>"${MYTHSTEAD_LOG:-/dev/null}"
  [ $rc = 0 ] || printf '%s\n' "$out" | tail -n 15
  return $rc
}

# ---------- 1. Jellyfin ----------
if ! dpkg -s jellyfin >/dev/null 2>&1; then
  echo "  Installing Jellyfin (the films server Phantasos uses, about 150 MB)…"
  . /etc/os-release
  # Ubuntu family (Mint 22 -> noble) uses Jellyfin's ubuntu repo; Debian, Raspberry Pi OS and LMDE use its debian one
  if [ -n "${UBUNTU_CODENAME:-}" ]; then DISTRO=ubuntu; SUITE=$UBUNTU_CODENAME; else DISTRO=debian; SUITE="${DEBIAN_CODENAME:-$VERSION_CODENAME}"; fi
  quiet sudo apt-get update || { sleep 20; quiet sudo apt-get update || true; }
  quiet sudo apt-get install -y ca-certificates curl gpg
  curl -fsSL https://repo.jellyfin.org/jellyfin_team.gpg.key | gpg --dearmor | sudo tee /usr/share/keyrings/jellyfin.gpg >/dev/null
  sudo tee /etc/apt/sources.list.d/jellyfin.sources >/dev/null <<EOF
Types: deb
URIs: https://repo.jellyfin.org/$DISTRO
Suites: $SUITE
Components: main
Architectures: $(dpkg --print-architecture)
Signed-By: /usr/share/keyrings/jellyfin.gpg
EOF
  quiet sudo apt-get update || { sleep 20; quiet sudo apt-get update || true; }
  quiet sudo apt-get install -y jellyfin
  quiet sudo systemctl enable --now jellyfin
else
  echo "Jellyfin is already installed."
fi

# ---------- 2. Media folders ----------
sudo mkdir -p "$MEDIA_DIR/movies" "$MEDIA_DIR/shows" "$MEDIA_DIR/inbox"
sudo chown -R "$USER:$USER" "$MEDIA_DIR/movies" "$MEDIA_DIR/shows" "$MEDIA_DIR/inbox"
sudo chmod 755 "$MEDIA_DIR" "$MEDIA_DIR/movies" "$MEDIA_DIR/shows" "$MEDIA_DIR/inbox"

# ---------- 2b. Inbox: drop films/episodes in, they get renamed and filed every 5 minutes ----------
sudo tee /etc/systemd/system/phantasos-tidy.service >/dev/null <<EOF
[Unit]
Description=Phantasos: rename and file new films and episodes from the inbox

[Service]
Type=oneshot
User=$USER
EnvironmentFile=-$HOME/.mythstead/settings.env
Environment=MEDIA_DIR=$MEDIA_DIR
ExecStart=/usr/bin/python3 $DIR/tidy.py --quiet
EOF
sudo tee /etc/systemd/system/phantasos-tidy.timer >/dev/null <<EOF
[Unit]
Description=Check the films inbox every 5 minutes

[Timer]
OnBootSec=3min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now phantasos-tidy.timer >/dev/null 2>&1

# ---------- 3. Phantasos service ----------
# keep the port Phantasos already uses; otherwise 8095 or the next free one
EXISTING=$(grep -oP 'PHANTASOS_PORT=\K[0-9]+' /etc/systemd/system/phantasos.service 2>/dev/null || true)
if [ -n "$EXISTING" ] && { [ -z "$PHANTASOS_PORT" ] || [ "$PHANTASOS_PORT" = "$EXISTING" ]; }; then PORT=$EXISTING
else
  PORT="${PHANTASOS_PORT:-8095}"
  busy(){ ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$1\$" || ! python3 -c 'import socket,sys; s=socket.socket(); s.bind(("0.0.0.0", int(sys.argv[1])))' "$1" 2>/dev/null; }   # also sees a port Windows holds (WSL)
  while busy "$PORT"; do PORT=$((PORT + 1)); done
fi
[ -n "$MYTHSTEAD" ] || echo "Installing Phantasos from $DIR (port $PORT)…"
sudo tee /etc/systemd/system/phantasos.service >/dev/null <<EOF
[Unit]
Description=Phantasos film hub
After=network-online.target jellyfin.service
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$DIR
ExecStart=/usr/bin/python3 $DIR/server.py
EnvironmentFile=-$HOME/.mythstead/settings.env
Environment=PHANTASOS_PORT=$PORT
Environment=JELLYFIN_URL=$JELLYFIN_URL
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable phantasos >/dev/null 2>&1
sudo systemctl restart phantasos
sleep 1

if systemctl is-active --quiet phantasos; then
  if [ -n "$MYTHSTEAD" ]; then
    echo "  ✓ Phantasos is running:  http://localhost:$PORT"   # the installer makes the account and libraries
  else
    echo
    echo "  Phantasos is running on http://localhost:$PORT"
    echo
    echo "  Next: finish Jellyfin's setup at http://localhost:8096"
    echo "    - create your account"
    echo "    - add a 'Movies' library -> $MEDIA_DIR/movies"
    echo "    - add a 'Shows' library  -> $MEDIA_DIR/shows"
    echo
    echo "  New films and episodes: drop them in $MEDIA_DIR/inbox with any name."
    echo "  Within 5 minutes they're renamed and filed into movies/ or shows/."
    echo
  fi
  [ -n "$MYTHSTEAD" ] && echo "PHANTASOS_PORT=$PORT" > "${MYTHSTEAD_RESULT:-/dev/null}"
  true
else
  echo "Phantasos didn't start. See what went wrong with:  journalctl -u phantasos -n 30"
  exit 1
fi

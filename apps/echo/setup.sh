#!/usr/bin/env bash
# Echo (voice control) for Olympus, Apollo and Phantasos.
#   - Vosk, the open-source speech recogniser (Apache 2.0), in its own Python environment
#   - Vosk's small English model (about 40 MB download, Apache 2.0)
#   - runs Echo as a background service that starts with the computer, on this PC only (127.0.0.1)
# Safe to run again: it keeps what's already there.
#
# Options (environment variables):
#   PORT_ECHO       port for Echo (default 8093, only reachable on this PC)
#   NAVIDROME_URL   the music server (default http://127.0.0.1:4533)
#   JELLYFIN_URL    the film server (default http://127.0.0.1:8096)
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
OPT=/opt/echo
PORT="${PORT_ECHO:-8093}"
NAVIDROME_URL="${NAVIDROME_URL:-http://127.0.0.1:4533}"
JELLYFIN_URL="${JELLYFIN_URL:-http://127.0.0.1:8096}"
MODEL_NAME=vosk-model-small-en-us-0.15
MODEL_URL="https://alphacephei.com/vosk/models/$MODEL_NAME.zip"

command -v systemctl >/dev/null || { echo "This needs systemd (Ubuntu, Debian, Mint…)."; exit 1; }
sudo mkdir -p "$OPT" && sudo chown "$USER:$USER" "$OPT"

# ---------- Python environment with Vosk ----------
if [ ! -x "$OPT/venv/bin/python" ] || ! "$OPT/venv/bin/python" -c "import vosk" 2>/dev/null; then
  echo "▸ Installing the speech recogniser (Vosk)"
  # Ubuntu and Mint leave out the part of Python that makes these environments: add it first
  if ! python3 -c "import ensurepip" 2>/dev/null; then
    PYV=$(python3 -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')
    sudo apt-get install -y -qq "python$PYV-venv" python3-venv >/dev/null 2>&1 \
      || { sudo apt-get update -qq >/dev/null 2>&1; sudo apt-get install -y -qq "python$PYV-venv" python3-venv >/dev/null 2>&1; } \
      || { echo "✗ Couldn't add python$PYV-venv. Run:  sudo apt install python$PYV-venv  then the update again."; exit 1; }
  fi
  rm -rf "$OPT/venv"
  python3 -m venv "$OPT/venv" || { echo "✗ Couldn't make Echo's Python environment."; exit 1; }
  "$OPT/venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1 || true
  "$OPT/venv/bin/pip" install -q "vosk==0.3.45" || { echo "✗ Couldn't install Vosk. Check the internet connection and run the setup again."; exit 1; }
fi

# ---------- the English model ----------
if [ ! -f "$OPT/model/am/final.mdl" ]; then
  echo "▸ Downloading the English speech model (about 40 MB)"
  command -v unzip >/dev/null || sudo apt-get install -y -qq unzip >/dev/null
  TMP=$(mktemp -d)
  if ! curl -fsSL --retry 3 -o "$TMP/model.zip" "$MODEL_URL"; then
    rm -rf "$TMP"; echo "✗ Couldn't download the speech model. Check the internet connection and run the setup again."; exit 1
  fi
  unzip -q "$TMP/model.zip" -d "$TMP"
  rm -rf "$OPT/model"; mv "$TMP/$MODEL_NAME" "$OPT/model"; rm -rf "$TMP"
fi

# ---------- Echo itself ----------
mkdir -p "$OPT/web"
cp "$DIR/server.py" "$OPT/server.py"; cp "$DIR/web/ui.js" "$OPT/web/ui.js"
sudo tee /etc/systemd/system/echo.service >/dev/null <<EOF
[Unit]
Description=Echo voice control for Olympus, Apollo and Phantasos
After=network-online.target navidrome.service jellyfin.service

[Service]
User=$USER
WorkingDirectory=$OPT
ExecStart=$OPT/venv/bin/python $OPT/server.py
EnvironmentFile=-$HOME/.mythstead/settings.env
Environment=PORT_ECHO=$PORT
Environment=ECHO_MODEL=$OPT/model
Environment=NAVIDROME_URL=$NAVIDROME_URL
Environment=JELLYFIN_URL=$JELLYFIN_URL
# your own words and the names of your screens are kept here (/var/lib/echo)
StateDirectory=echo
Restart=on-failure
RestartSec=3
# it only needs to listen, read its model and ask Navidrome and Jellyfin for your library's names
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable echo >/dev/null 2>&1
sudo systemctl restart echo
for _ in $(seq 1 20); do curl -fsS -m 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && break; sleep 1; done
if ! curl -fsS -m 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
  echo "✗ Echo didn't start. See why with:  journalctl -u echo -n 30 --no-pager"; exit 1
fi
echo "✓ Echo (voice control) is ready: press the microphone in Olympus, Apollo or Phantasos"

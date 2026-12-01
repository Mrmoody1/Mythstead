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
. "$(dirname "${BASH_SOURCE[0]}")/../../tools/look.sh"   # say, quiet, chatter: one tidy block per app under the installer

DIR="$(cd "$(dirname "$0")" && pwd)"
OPT=/opt/echo
PORT="${PORT_ECHO:-8093}"
VPORT="${PORT_ECHO_VOICE:-8094}"
KPORT="${PORT_ECHO_KOKORO:-8092}"
NAVIDROME_URL="${NAVIDROME_URL:-http://127.0.0.1:4533}"
JELLYFIN_URL="${JELLYFIN_URL:-http://127.0.0.1:8096}"
MODEL_NAME=vosk-model-small-en-us-0.15
MODEL_URL="https://alphacephei.com/vosk/models/$MODEL_NAME.zip"

command -v systemctl >/dev/null || { echo "This needs systemd (Ubuntu, Debian, Mint…)."; exit 1; }
sudo mkdir -p "$OPT" && sudo chown "$USER:$USER" "$OPT"

# ---------- Python environment with Vosk ----------
if [ ! -x "$OPT/venv/bin/python" ] || ! "$OPT/venv/bin/python" -c "import vosk" 2>/dev/null; then
  say "Installing the speech recogniser (Vosk)"
  # Ubuntu and Mint leave out the part of Python that makes these environments: add it first
  if ! python3 -c "import ensurepip" 2>/dev/null; then
    PYV=$(python3 -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')
    sudo apt-get install -y -qq "python$PYV-venv" python3-venv >/dev/null 2>&1 \
      || { sudo apt-get update -qq >/dev/null 2>&1; sudo apt-get install -y -qq "python$PYV-venv" python3-venv >/dev/null 2>&1; } \
      || { echo "  ✗ Couldn't add python$PYV-venv. Run:  sudo apt install python$PYV-venv  then the update again."; exit 1; }
  fi
  rm -rf "$OPT/venv"
  python3 -m venv "$OPT/venv" || { echo "  ✗ Couldn't make Echo's Python environment."; exit 1; }
  "$OPT/venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1 || true
  "$OPT/venv/bin/pip" install -q "vosk==0.3.45" || { echo "  ✗ Couldn't install Vosk. Check the internet connection and run the setup again."; exit 1; }
fi

# ---------- the English speech models ----------
# The larger model hears far better (more voices and accents, a real room); on a PC with 6 GB of memory or more it's
# the one used. The small one is always kept too: Echo goes back to it by itself if the larger one won't start.
RAM_GB=$(awk '/MemTotal/ {print int($2 / 1048576 + 0.5)}' /proc/meminfo 2>/dev/null || echo 4)
SIZE=${ECHO_MODEL_SIZE:-$([ "${RAM_GB:-4}" -ge 6 ] && echo large || echo small)}
get_model(){ # name folder description
  [ -f "$2/am/final.mdl" ] && return 0
  say "Downloading the $3"
  command -v unzip >/dev/null || sudo apt-get install -y -qq unzip >/dev/null
  local tmp; tmp=$(mktemp -d)
  if ! curl -fsSL --retry 3 -o "$tmp/model.zip" "https://alphacephei.com/vosk/models/$1.zip"; then rm -rf "$tmp"; return 1; fi
  unzip -q "$tmp/model.zip" -d "$tmp" || { rm -rf "$tmp"; return 1; }
  local got; got=$(dirname "$(find "$tmp" -path '*/am/final.mdl' | head -1)"); got=${got%/am}
  [ -n "$got" ] && [ -d "$got" ] || { rm -rf "$tmp"; return 1; }
  rm -rf "$2"; mv "$got" "$2"; rm -rf "$tmp"
}
# an earlier version kept the small model in $OPT/model itself
if [ -d "$OPT/model" ] && [ ! -L "$OPT/model" ]; then
  if [ -d "$OPT/model-small" ]; then rm -rf "$OPT/model"; else mv "$OPT/model" "$OPT/model-small"; fi
fi
get_model "$MODEL_NAME" "$OPT/model-small" "small English speech model (about 40 MB)" \
  || { echo "  ✗ Couldn't download the speech model. Check the internet connection and run the setup again."; exit 1; }
USE=small
if [ "$SIZE" = large ]; then
  if get_model vosk-model-en-us-0.22-lgraph "$OPT/model-large" "better English speech model (about 130 MB, once)"; then USE=large
  else echo "  (Couldn't download the better model just now, so the small one is used. The next update tries again.)"; fi
fi
ln -sfn "$OPT/model-$USE" "$OPT/model"

# ---------- Echo's main voice (Kokoro: natural-sounding, open, runs here) ----------
# Kokoro-82M's voices are Apache-2.0. It runs as its own small program (voice/kokoro_server.py, GPL-3.0, because
# the part that turns words into sounds, phonemizer + espeak-ng, is GPL); Echo talks to it over http on this PC.
KOKORO_OK=1
if [ ! -x "$OPT/kokoro-venv/bin/python" ] || ! "$OPT/kokoro-venv/bin/python" -c "import kokoro_onnx" 2>/dev/null; then
  say "Installing Echo's voice (Kokoro)"
  python3 -m venv "$OPT/kokoro-venv" && "$OPT/kokoro-venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1
  "$OPT/kokoro-venv/bin/pip" install -q "kokoro-onnx==0.6.1" || KOKORO_OK=0
fi
mkdir -p "$OPT/kokoro"
KREL=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
for f in kokoro-v1.0.int8.onnx voices-v1.0.bin; do
  [ $KOKORO_OK = 1 ] || break
  [ -s "$OPT/kokoro/$f" ] && continue
  say "Downloading Echo's voice ($f, about $([ "$f" = voices-v1.0.bin ] && echo 28 || echo 92) MB, once)"
  curl -fsSL --retry 3 -o "$OPT/kokoro/$f.part" "$KREL/$f" && mv "$OPT/kokoro/$f.part" "$OPT/kokoro/$f" \
    || { rm -f "$OPT/kokoro/$f.part"; echo "  (Couldn't download it just now. The next update tries again.)"; KOKORO_OK=0; }
done
mkdir -p "$OPT/voice"; cp "$DIR/voice/kokoro_server.py" "$OPT/voice/kokoro_server.py"
# its port: 8092 unless something else on this PC already has it, then the next free one
if [ $KOKORO_OK = 1 ]; then
  sudo systemctl stop echo-kokoro 2>/dev/null || true
  in_use(){ ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$1\$" || ! python3 -c 'import socket,sys; s=socket.socket(); s.bind(("0.0.0.0", int(sys.argv[1])))' "$1" 2>/dev/null; }   # also sees a port Windows holds (WSL)
  if in_use "$KPORT"; then
    for p in 18092 18192 18292 28092 28192; do
      in_use "$p" || { echo "  (Port $KPORT is taken by another program on this PC, so Echo's voice uses $p.)"; KPORT=$p; break; }
    done
  fi
fi
if [ $KOKORO_OK = 1 ]; then
  sudo tee /etc/systemd/system/echo-kokoro.service >/dev/null <<UNIT
[Unit]
Description=Echo's voice (Kokoro speech, on this PC only)
After=network-online.target

[Service]
User=$USER
WorkingDirectory=$OPT
ExecStart=$OPT/kokoro-venv/bin/python $OPT/voice/kokoro_server.py --model $OPT/kokoro/kokoro-v1.0.int8.onnx --voices $OPT/kokoro/voices-v1.0.bin --port $KPORT
Restart=on-failure
RestartSec=3
Nice=5
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT
  sudo systemctl daemon-reload
  sudo systemctl enable echo-kokoro >/dev/null 2>&1
  sudo systemctl restart echo-kokoro
fi

# ---------- Echo's other voices (Piper: your own voice, other languages) ----------
# Piper is its own program (GPL-3.0) in its own Python environment, running as its own service; Echo asks it to
# say things. The voices come from Piper's own voice library:
#   Cori: a calm British woman, trained on public-domain LibriVox readings (MIT)
#   Northern English Male: trained on Google's open British-accents recordings (CC BY-SA 4.0)
VOICE_OK=1
if [ ! -x "$OPT/voice-venv/bin/python" ] || ! "$OPT/voice-venv/bin/python" -c "import piper, flask" 2>/dev/null; then
  say "Installing Echo's voice (Piper)"
  python3 -m venv "$OPT/voice-venv" && "$OPT/voice-venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1
  "$OPT/voice-venv/bin/pip" install -q "piper-tts==1.8.0" "flask>=3,<4" || VOICE_OK=0
fi
CORI=$([ "$SIZE" = large ] && echo en_GB-cori-high || echo en_GB-cori-medium)
mkdir -p "$OPT/voices"
if [ $VOICE_OK = 1 ]; then
  for v in "$CORI" en_GB-northern_english_male-medium; do
    [ -f "$OPT/voices/$v.onnx" ] && continue
    say "Downloading the voice $v (about 60-110 MB, once)"
    "$OPT/voice-venv/bin/python" -m piper.download_voices --data-dir "$OPT/voices" "$v" >/dev/null 2>&1 \
      || echo "  (Couldn't download $v just now. The next update tries again.)"
  done
  [ -f "$OPT/voices/$CORI.onnx" ] || VOICE_OK=0
fi
if [ $VOICE_OK = 1 ]; then
  sudo tee /etc/systemd/system/echo-voice.service >/dev/null <<UNIT
[Unit]
Description=Echo's voice (Piper speech, on this PC only)
After=network-online.target

[Service]
User=$USER
WorkingDirectory=$OPT
ExecStart=$OPT/voice-venv/bin/python -m piper.http_server --host 127.0.0.1 --port $VPORT -m $OPT/voices/$CORI.onnx --data-dir $OPT/voices
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=true
ReadWritePaths=$OPT/voices

[Install]
WantedBy=multi-user.target
UNIT
  sudo systemctl daemon-reload
  sudo systemctl enable echo-voice >/dev/null 2>&1
  sudo systemctl restart echo-voice
else
  echo "  Echo's own voice isn't set up yet, so it uses your browser's voice for now. Run the update again later."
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
Environment=ECHO_VOICE_URL=http://127.0.0.1:$VPORT
Environment=ECHO_KOKORO_URL=http://127.0.0.1:$KPORT
Environment=ECHO_VOICES=$OPT/voices
# your own words and the names of your screens are kept here (/var/lib/echo)
StateDirectory=echo
Restart=on-failure
RestartSec=3
ReadWritePaths=$OPT/voices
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
up(){ for _ in $(seq 1 45); do curl -fsS -m 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && return 0; sleep 1; done; return 1; }
if ! up && [ "$USE" = large ]; then
  echo "  The better speech model didn't start here, so Echo is going back to the small one."
  ln -sfn "$OPT/model-small" "$OPT/model"; USE=small; sudo systemctl restart echo
  up || true
fi
if ! curl -fsS -m 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
  echo "  ✗ Echo didn't start. See why with:  journalctl -u echo -n 30 --no-pager"; exit 1
fi
[ "$USE" = large ] && echo "  Using the better English speech model."
if [ $KOKORO_OK = 1 ]; then
  for _ in $(seq 1 40); do curl -fsS -m 2 "http://127.0.0.1:$KPORT/info" >/dev/null 2>&1 && break; sleep 1; done
  curl -fsS -m 2 "http://127.0.0.1:$KPORT/info" >/dev/null 2>&1 && echo "  Echo's voice is ready (Daniel; change it in Settings › Voice)." \
    || echo "  Echo's main voice didn't start. See why with:  journalctl -u echo-kokoro -n 20 --no-pager"
fi
if [ $VOICE_OK = 1 ]; then
  for _ in $(seq 1 30); do curl -fsS -m 2 "http://127.0.0.1:$VPORT/info" >/dev/null 2>&1 && break; sleep 1; done
  curl -fsS -m 2 "http://127.0.0.1:$VPORT/info" >/dev/null 2>&1 && echo "  Echo's other voices are ready (More voices, your own voice)." \
    || echo "  Echo's voice didn't start, so it uses your browser's voice. See why with:  journalctl -u echo-voice -n 20 --no-pager"
fi
echo "  ✓ Echo (voice control) is ready: press the microphone in Olympus, Apollo or Phantasos"

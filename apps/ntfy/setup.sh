#!/usr/bin/env bash
# Phone alerts for Mythstead, using ntfy (https://ntfy.sh, Apache-2.0 / GPL-2.0).
# If an ntfy server already answers on this PC (for example the one that comes with Odysseus), reuse it.
# Otherwise run ntfy in Docker as "mythstead-ntfy", only on this PC, and put it on Tailscale https for the phone.
# Prints the result as NTFY_URL=… / NTFY_PHONE=… lines into $MYTHSTEAD_RESULT.
set -e
PORT=${PORT_NTFY:-8091}
TS=${TS_NTFY:-2443}
OUT=${MYTHSTEAD_RESULT:-/dev/stdout}

if curl -fsS -m 3 "http://127.0.0.1:$PORT/v1/health" 2>/dev/null | grep -q healthy; then
  echo "  Using the ntfy that's already running on port $PORT."
else
  # pick a free port if the default is taken by something that isn't ntfy
  busy(){ ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$1\$" || ! python3 -c 'import socket,sys; s=socket.socket(); s.bind(("0.0.0.0", int(sys.argv[1])))' "$1" 2>/dev/null; }   # also sees a port Windows holds (WSL)
  while busy "$PORT"; do PORT=$((PORT + 1)); done
  sudo install -d -m 755 /opt/mythstead-ntfy/cache
  sudo docker rm -f mythstead-ntfy >/dev/null 2>&1 || true
  sudo docker pull -q binwiederhier/ntfy >/dev/null 2>&1 || true   # quietly first: its progress lines came out jumbled
  sudo docker run -d --name mythstead-ntfy --restart unless-stopped \
    -p "127.0.0.1:$PORT:80" -v /opt/mythstead-ntfy/cache:/var/cache/ntfy \
    -e NTFY_BASE_URL="http://127.0.0.1:$PORT" -e NTFY_CACHE_FILE=/var/cache/ntfy/cache.db \
    binwiederhier/ntfy serve >/dev/null
  for _ in $(seq 1 20); do curl -fsS -m 2 "http://127.0.0.1:$PORT/v1/health" >/dev/null 2>&1 && break; sleep 1; done
  echo "  Started ntfy for phone alerts (port $PORT)."
fi

HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
PHONE=""
if [ -n "$HOST" ]; then
  timeout 30 sudo tailscale serve --bg --https=$TS $PORT >/dev/null 2>&1 || true
  PHONE="https://$HOST:$TS"
fi
{ echo "NTFY_URL=http://127.0.0.1:$PORT"; echo "NTFY_PHONE=$PHONE"; echo "PORT_NTFY=$PORT"; } >> "$OUT"

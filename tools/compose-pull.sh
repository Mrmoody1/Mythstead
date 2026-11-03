#!/usr/bin/env bash
# Downloads an app's Docker images before it starts, so a slow or stuck download never looks like a frozen setup:
# it says how much has come down every minute, and if nothing arrives for 4 minutes it starts the download again.
# Usage: compose-pull.sh <folder with the app's docker-compose.yml>
set -uo pipefail
DIR="$1"
rx(){ local s=0 f; for f in /sys/class/net/*/statistics/rx_bytes; do [[ $f == */lo/* ]] || s=$((s + $(cat "$f" 2>/dev/null || echo 0))); done; echo "$s"; }
for try in 1 2 3; do
  [ "$try" -gt 1 ] && echo "  The download stalled. Starting it again (try $try of 3)…"
  start=$(rx); last=$start; still=0
  (cd "$DIR" && sudo docker compose pull 2>&1 | grep --line-buffered -E ' (Pulling|Pulled)$|rror' ) &
  P=$!
  while kill -0 "$P" 2>/dev/null; do
    sleep 30
    kill -0 "$P" 2>/dev/null || break
    now=$(rx)
    if [ $((now - last)) -lt 200000 ]; then still=$((still + 30)); else still=0; fi
    last=$now
    [ $(( (now - start) / 1048576 )) -gt 0 ] && echo "  …$(( (now - start) / 1048576 )) MB downloaded so far"
    if [ "$still" -ge 240 ]; then
      sudo pkill -f 'compose pull' 2>/dev/null; sleep 2; kill "$P" 2>/dev/null; wait "$P" 2>/dev/null
      continue 2
    fi
  done
  wait "$P"
  # every image is here now (a pull that failed outright is caught when the app starts)
  exit 0
done
echo "  ⚠ The download kept stalling. Check the internet connection, then run the setup again: it carries on from here."
exit 1

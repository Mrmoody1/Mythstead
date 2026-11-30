#!/usr/bin/env bash
# Mythstead's own private connection to its Docker (Windows only).
#
# Docker Desktop's "WSL integration" takes over the usual /var/run/docker.sock inside a WSL system, and then every
# "docker" command talks to Docker Desktop instead of the Docker that runs Mythstead's apps: backups, app updates and
# checks stop working while the apps carry on. So Mythstead's Docker also listens on a socket only Mythstead knows
# about, and the docker command (for this user and for root) is pointed at it with a docker "context". Docker Desktop
# can then come and go as it likes.
#
#   sudo bash docker-own-socket.sh USER      (install.sh and update.sh run it; safe to run again)
set -u
U="${1:-${SUDO_USER:-}}"
grep -qi microsoft /proc/version 2>/dev/null || exit 0          # only Windows' WSL needs this
command -v dockerd >/dev/null || exit 0
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }

SOCK=/run/mythstead-docker/docker.sock
# Mythstead's Docker listens only on its private socket (systemd's docker.socket hands it over), and leaves the usual
# /run/docker.sock free: Docker Desktop's helper needs that one, and fails ("integration unexpectedly stopped") if taken.
DIR=/etc/systemd/system/docker.socket.d
DROP=$DIR/mythstead-socket.conf
WANT="# Made by Mythstead: its Docker uses a private socket, leaving /run/docker.sock to Docker Desktop if it's installed
[Socket]
ListenStream=
ListenStream=$SOCK"
OLD=/etc/systemd/system/docker.service.d/mythstead-socket.conf          # the first way of doing it (30 Nov builds)
if [ "$(cat "$DROP" 2>/dev/null)" != "$WANT" ] || [ -e "$OLD" ]; then
  rm -f "$OLD"; rmdir /etc/systemd/system/docker.service.d 2>/dev/null
  mkdir -p "$DIR" && printf '%s\n' "$WANT" > "$DROP"
  systemctl daemon-reload
  systemctl stop docker.service docker.socket
  systemctl start docker.socket docker.service
  echo "Mythstead's Docker now uses only its own connection ($SOCK)"
fi
systemctl is-active -q docker.service || systemctl start docker.service
for _ in $(seq 1 60); do [ -S "$SOCK" ] && sudo -u root -H docker -H "unix://$SOCK" info >/dev/null 2>&1 && break; sleep 1; done
[ -S "$SOCK" ] || { echo "Docker didn't start with its own connection"; exit 1; }

# point the docker command at it, for root (backups, timers) and for the person's user (Olympus, the apps)
ctx(){
  local who="$1"
  sudo -u "$who" -H docker context inspect mythstead >/dev/null 2>&1 \
    || sudo -u "$who" -H docker context create mythstead --description "Mythstead's own Docker" --docker "host=unix://$SOCK" >/dev/null
  [ "$(sudo -u "$who" -H docker context show 2>/dev/null)" = mythstead ] || sudo -u "$who" -H docker context use mythstead >/dev/null
}
# Docker Desktop also writes "credsStore": "desktop.exe" into ~/.docker/config.json; once Docker Desktop is closed or
# removed, every download of an app update then fails. Mythstead only downloads public images, so it needs no store.
nocreds(){
  local f; f="$(getent passwd "$1" | cut -d: -f6)/.docker/config.json"
  [ -f "$f" ] && grep -q 'desktop' "$f" && python3 - "$f" <<'PY'
import json, sys
f = sys.argv[1]
try:
    c = json.load(open(f))
except ValueError:
    sys.exit(0)
if "desktop" in str(c.get("credsStore", "")):
    c.pop("credsStore")
    json.dump(c, open(f, "w"), indent=1)
    print("removed Docker Desktop's credsStore from", f)
PY
  return 0
}
ctx root; nocreds root
[ -n "$U" ] && [ "$U" != root ] && id "$U" >/dev/null 2>&1 && { ctx "$U"; nocreds "$U"; }
exit 0

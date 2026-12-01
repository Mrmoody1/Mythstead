#!/usr/bin/env bash
# Move Mythstead from one PC to another (for example from your main PC to an always-on mini PC or Raspberry Pi).
#
#   On the OLD PC:   mythstead move pack
#       Saves the apps' data into ~/mythstead-move.tar and stops the apps, so nothing changes after this.
#   On the NEW PC (Mythstead already installed, same media folder):   mythstead move from you@old-pc
#       Copies your media and that pack across (over your home network or Tailscale), and loads it into the apps here.
#   Back on the OLD PC, once you're happy:   mythstead move finish
#       Keeps its apps off for good (even after a restart) and switches off its old Tailscale addresses.
#   Full guide, with setting up a mini PC first: docs/home-server.md
#
# What moves: all your media files; music and films (with play history and playlists); passwords; budget, bills and
# investments; letters and documents; your Drive's files; books and podcasts; smart home; Olympus's layout and stats.
# What doesn't (you redo it in a minute): photo library index (re-sync from the phone app), your Drive's share links,
# ad-blocking lists, Echo's voices (downloaded again), Trading 212 key.
# Your old PC is never changed apart from its apps being stopped. Nothing on the new PC's media is deleted.
set -uo pipefail
DEST="$HOME/mythstead"; SETTINGS="$HOME/.mythstead/settings.env"
set -a; . "$SETTINGS"; set +a
MEDIA="${MEDIA_DIR:-/srv/media}"; PACK="$HOME/mythstead-move.tar"
G=$'\033[38;2;127;185;138m'; Y=$'\033[38;2;224;178;95m'; RD=$'\033[38;2;224;106;95m'; B=$'\033[1m'; R=$'\033[0m'
say(){ printf '  %s… ' "$1"; }; ok(){ echo "${G}done${R}"; }; warn(){ echo "${Y}$*${R}"; }
die(){ echo; echo "${RD}✗ $*${R}"; exit 1; }
running(){ [ -n "$(sudo docker ps -q -f "name=^$1$" 2>/dev/null)" ]; }
here(){ printf '%s\n' "${Y}${B}▶ On this PC: $1 ($(hostname))${R}"; }       # every step says which PC it's on
home_ip(){ ip -4 route get 1.1.1.1 2>/dev/null | grep -oP 'src \K[0-9.]+' | head -1; }
ts_name(){ tailscale status --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null; }

# Folders that hold each app's own data (never media)
DATA_DIRS="/var/lib/navidrome /var/lib/jellyfin /etc/jellyfin /opt/cerberus/data
  /opt/clio/config /opt/clio/metadata /opt/hestia/config"
# Mythstead's own app data in ~/.mythstead (each PC keeps its own settings.env: ports, passwords, addresses)
USER_DATA="chrysos athena hermes hestia.json layout.json stats jellyfin-key lyra.json pcs.json"
STACKS="cerberus chrysos clio hestia hermes"
SERVICES="olympus apollo phantasos chrysos chrysos-sync athena hermes clio echo navidrome jellyfin"

stop_apps(){
  for s in $SERVICES; do sudo systemctl stop "$s" 2>/dev/null; done
  for d in $STACKS; do [ -f "/opt/$d/docker-compose.yml" ] && (cd "/opt/$d" && sudo docker compose stop >/dev/null 2>&1); done
}
start_apps(){
  for d in $STACKS; do [ -f "/opt/$d/docker-compose.yml" ] && (cd "/opt/$d" && sudo docker compose up -d >/dev/null 2>&1); done
  for s in navidrome jellyfin apollo phantasos chrysos chrysos-sync athena hermes clio echo olympus; do
    systemctl list-unit-files "$s.service" >/dev/null 2>&1 && sudo systemctl start "$s" 2>/dev/null; done
}
dump(){ # container user db file
  running "$1" || return 0
  sudo docker exec "$1" pg_dump -U "$2" -d "$3" --clean --if-exists > "$4.tmp" && mv "$4.tmp" "$4"
}

pack(){
  echo; here "the OLD one, the PC you're moving FROM"
  echo "${B}Packing this PC's Mythstead data to move it${R}"
  echo "  The apps stop now and stay stopped, so nothing changes after the copy. Your media isn't touched."
  read -rp "  Carry on? [Y/n] " a; [[ "${a:-Y}" =~ ^[Yy] ]] || exit 0
  sudo -v || exit 1
  W=$(mktemp -d); trap 'sudo rm -rf "$W"' EXIT
  say "Saving the databases"
  dump chrysos-postgres ghostfolio ghostfolio "$W/ghostfolio.sql" || warn "investments failed"
  sudo grep -E '^(ACCESS_TOKEN_SALT|JWT_SECRET_KEY)=' /opt/chrysos/.env > "$W/chrysos-keys.env" 2>/dev/null
  ok
  say "Stopping the apps"; stop_apps; ok
  say "Packing"
  cp "$SETTINGS" "$W/settings.env"
  local list=(); for d in $DATA_DIRS; do sudo test -d "$d" && list+=("$d"); done
  sudo tar -cpf "$W/data.tar" --exclude='*/transcodes' --exclude='*/cache' "${list[@]}" 2>/dev/null
  local mine=(); for f in $USER_DATA; do [ -e "$HOME/.mythstead/$f" ] && mine+=("$f"); done
  [ ${#mine[@]} -gt 0 ] && tar -cf "$W/mythstead.tar" -C "$HOME/.mythstead" "${mine[@]}"
  # your Drive's files (Nextcloud keeps them as its own user, so they travel in the pack, not with the media)
  if sudo test -d "$MEDIA/drive"; then
    local users=(); for u in $(sudo ls "$MEDIA/drive"); do sudo test -d "$MEDIA/drive/$u/files" && users+=("$u/files"); done
    [ ${#users[@]} -gt 0 ] && sudo tar -cpf "$W/drive.tar" -C "$MEDIA/drive" "${users[@]}"
  fi
  sudo tar -cf "$PACK" -C "$W" . && sudo chown "$(id -u):$(id -g)" "$PACK"; ok
  # the new PC copies from this one over SSH: make sure it can
  if ! systemctl is-active --quiet ssh && ! systemctl is-active --quiet sshd; then
    say "Letting the new PC copy from this one (SSH)"
    { sudo apt-get install -y -qq openssh-server >/dev/null 2>&1 && sudo systemctl enable --now ssh >/dev/null 2>&1; } && ok || warn "couldn't: run  sudo apt install openssh-server"
  fi
  local IP NET TS; IP=$(home_ip); TS=$(ts_name)
  if command -v ufw >/dev/null && sudo ufw status 2>/dev/null | grep -q "Status: active"; then
    NET=$(ip -4 -o addr show 2>/dev/null | grep -F " $IP/" | awk '{print $4}' | head -1)
    [ -n "$NET" ] && sudo ufw allow from "$(python3 -c "import ipaddress,sys;print(ipaddress.ip_interface(sys.argv[1]).network)" "$NET")" to any port 22 proto tcp >/dev/null 2>&1
    sudo ufw allow in on tailscale0 to any port 22 proto tcp >/dev/null 2>&1
  fi
  echo
  echo "${G}${B}Packed:${R} $PACK ($(du -h "$PACK" | cut -f1))"
  echo
  echo "  ${Y}${B}Next, on the NEW PC${R} (in a terminal logged in to it; its prompt shows its own name, not $(hostname)):"
  [ -n "$IP" ] && echo "     ${B}mythstead move from $(id -un)@$IP${R}        (at home: fastest)"
  [ -n "$TS" ] && echo "     ${B}mythstead move from $(id -un)@$TS${R}   (from anywhere, over Tailscale)"
  [ -z "$IP$TS" ] && echo "     ${B}mythstead move from $(id -un)@$(hostname)${R}"
  echo "  Keep this PC on until it's done. If the copy asks for a password, it's THIS PC's login."
  echo "  Changed your mind? Start the apps here again with:  mythstead move undo"
}

from(){
  local SRC="${1:-}"; [[ "$SRC" == *@* ]] || die "Say which PC to move from, like:  mythstead move from you@old-pc"
  command -v ssh >/dev/null || sudo apt-get install -y -qq openssh-client >/dev/null 2>&1
  echo; here "the NEW one, the PC you're moving TO"
  echo "${B}Moving Mythstead from $SRC to this PC${R}"
  # one connection, one password prompt
  local CM; CM=$(mktemp -u /tmp/mythstead-move.XXXX)
  local SSH=(ssh -o ControlMaster=auto -o ControlPath="$CM" -o ControlPersist=15m -o ConnectTimeout=10)
  "${SSH[@]}" "$SRC" true || die "Couldn't connect to $SRC. On the old PC: sudo apt install openssh-server, and check both PCs are on Tailscale."
  local HERE THERE; HERE=$(cat /etc/machine-id 2>/dev/null); THERE=$("${SSH[@]}" "$SRC" "cat /etc/machine-id" 2>/dev/null)
  if [ -n "$HERE" ] && [ "$HERE" = "$THERE" ]; then
    "${SSH[@]}" -O exit "$SRC" 2>/dev/null
    die "That's this PC ($(hostname)). Run this on the NEW PC, the one you're moving to, not on the old one.
  Your apps here weren't touched. If you packed them, start them again with:  mythstead move undo"
  fi
  local OLD_MEDIA; OLD_MEDIA=$("${SSH[@]}" "$SRC" "grep -oP '^MEDIA_DIR=\K.*' ~/.mythstead/settings.env" | tr -d '"')
  [ -n "$OLD_MEDIA" ] || die "Mythstead isn't installed for that user on $SRC."
  [ "$OLD_MEDIA" = "$MEDIA" ] || die "The old PC keeps media in $OLD_MEDIA but this one uses $MEDIA. They need to match: install here again and choose $OLD_MEDIA as the media folder."
  "${SSH[@]}" "$SRC" "test -s ~/mythstead-move.tar" || die "No pack on $SRC yet. On the old PC, run:  mythstead move pack"
  local OLD_APPS; OLD_APPS=$("${SSH[@]}" "$SRC" "grep -oP '^MYTHSTEAD_APPS=\K.*' ~/.mythstead/settings.env")
  local missing=(); IFS=, read -ra oa <<<"$OLD_APPS"
  local WORKSPACE_ELSEWHERE=0 OLD_TS
  OLD_TS=$("${SSH[@]}" "$SRC" "tailscale status --json 2>/dev/null" | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null)
  for a in "${oa[@]}"; do
    [ "$a" = odysseus ] && { WORKSPACE_ELSEWHERE=1; continue; }   # your own AI workspace: never moved, connected afterwards
    [[ ",$MYTHSTEAD_APPS," == *",$a,"* ]] || missing+=("$a")
  done
  if [ ${#missing[@]} -gt 0 ]; then
    warn "  These apps are on the old PC but not here: ${missing[*]}"
    echo "  Add them first (mythstead add <name>) or their data stays behind."
    read -rp "  Carry on anyway? [y/N] " a; [[ "$a" =~ ^[Yy] ]] || exit 0
  fi
  echo "  Your media is copied first (only what's missing here; nothing is deleted), then the apps' data."
  read -rp "  Carry on? [Y/n] " a; [[ "${a:-Y}" =~ ^[Yy] ]] || exit 0
  sudo -v || exit 1

  echo "  ${B}Copying media${R} (this can take hours for a big library; if it stops, run the same command again to carry on)"
  # drive/ travels in the pack; photos/ is the photo app's own store (its index doesn't move: the phone app re-syncs)
  rsync -a --partial --info=progress2 --exclude=/drive/ --exclude=/photos/ -e "${SSH[*]}" "$SRC:$MEDIA/" "$MEDIA/"
  rc=$?
  case $rc in
    0) ;;
    23|24) warn "  A few files couldn't be copied or had their dates set (listed above). Everything else is here." ;;
    *) die "The media copy stopped. Run the same command again to carry on." ;;
  esac
  W=$(mktemp -d); trap 'sudo rm -rf "$W"' EXIT
  say "Fetching the pack"; rsync -a -e "${SSH[*]}" "$SRC:mythstead-move.tar" "$W/" && tar -xf "$W/mythstead-move.tar" -C "$W" && ok || die "Couldn't fetch the pack."

  say "Stopping the apps here"; stop_apps; ok
  say "Loading music, films, passwords, books and smart home"
  for d in $DATA_DIRS; do
    tar -tf "$W/data.tar" "${d#/}" >/dev/null 2>&1 || continue
    sudo rm -rf "$d.before-move"; sudo test -d "$d" && sudo mv "$d" "$d.before-move"
    sudo tar -xpf "$W/data.tar" -C / "${d#/}"
  done; ok
  if [ -s "$W/mythstead.tar" ]; then
    say "Loading budget, letters, Drive app and Olympus settings"
    mkdir -p "$HOME/.mythstead"
    for f in $(tar -tf "$W/mythstead.tar" | cut -d/ -f1 | sort -u); do
      [ -e "$HOME/.mythstead/$f" ] && { rm -rf "$HOME/.mythstead/$f.before-move"; mv "$HOME/.mythstead/$f" "$HOME/.mythstead/$f.before-move"; }
    done
    tar -xf "$W/mythstead.tar" -C "$HOME/.mythstead" && ok || warn "didn't load (see support)"
  fi
  if [ -s "$W/drive.tar" ] && sudo test -d "$MEDIA/drive"; then
    say "Loading your Drive's files"
    sudo tar -xpf "$W/drive.tar" -C "$MEDIA/drive" && sudo chown -R 33:33 "$MEDIA/drive" && ok || warn "didn't load (see support)"
    DRIVE_SCAN=1
  fi
  # Investments: same login keys as before, then the database
  if [ -s "$W/ghostfolio.sql" ] && [ -f /opt/chrysos/.env ]; then
    say "Loading investments"
    while IFS= read -r line; do k=${line%%=*}; sudo sed -i "s|^$k=.*|$line|" /opt/chrysos/.env; done < "$W/chrysos-keys.env"
    (cd /opt/chrysos && sudo docker compose up -d postgres >/dev/null 2>&1); sleep 8
    sudo docker exec -i chrysos-postgres sh -c 'psql -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$W/ghostfolio.sql" >/dev/null 2>&1 && ok || warn "didn't load (see support)"
  fi
  # Jellyfin's "convert with the graphics card" setting came from the old PC: if this PC hasn't got that card, films
  # won't play on phones (every conversion fails). Switch it off here; it can be turned on again for this PC's card.
  local EX=/etc/jellyfin/encoding.xml HW
  HW=$(sudo grep -oP '<HardwareAccelerationType>\K[^<]*' "$EX" 2>/dev/null)
  case "$HW" in
    nvenc) command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1 || HW_OFF=1 ;;
    amf|qsv|vaapi) ls /dev/dri/renderD* >/dev/null 2>&1 || HW_OFF=1 ;;
  esac
  if [ "${HW_OFF:-0}" = 1 ]; then
    sudo sed -i 's#<HardwareAccelerationType>[^<]*</HardwareAccelerationType>#<HardwareAccelerationType>none</HardwareAccelerationType>#' "$EX"
    warn "  Films: the old PC converted them with its $HW graphics card, which this PC hasn't got, so that's off here (phones play them again)."
  fi
  say "Starting the apps"; start_apps; ok
  if [ "${DRIVE_SCAN:-0}" = 1 ]; then
    say "Letting your Drive find its files"
    for _ in $(seq 1 30); do sudo docker exec -u www-data hermes php occ status >/dev/null 2>&1 && break; sleep 3; done
    sudo docker exec -u www-data hermes php occ files:scan --all >/dev/null 2>&1 && ok || warn "run later:  sudo docker exec -u www-data hermes php occ files:scan --all"
  fi
  "${SSH[@]}" -O exit "$SRC" 2>/dev/null
  python3 - "$HOME/.mythstead/moved.json" "${OLD_TS:-}" "${SRC#*@}" "$MYTHSTEAD_APPS" <<'PY' 2>/dev/null
import json, sys, time
path, ts, host, apps = sys.argv[1:]
json.dump({"fromTs": ts, "fromHost": host, "at": time.time(), "apps": apps.split(","), "done": []}, open(path, "w"))
PY

  echo
  echo "${G}${B}Moved.${R} Open ${HOME_NAME:-Olympus} on this PC and check your music, films and passwords are there."
  echo "  ${B}Still to do (a minute each):${R}"
  [ "${WORKSPACE_ELSEWHERE:-0}" = 1 ] && echo "   - Odysseus stays on the old PC. Show it here:  mythstead add-workspace https://${OLD_TS:-OLD-PC-TAILSCALE-NAME}:10000"
  echo "   - Phones: the apps now live at this PC's addresses:  mythstead addresses"
  echo "     (Bitwarden, Jellyfin and the others: change the server address in each app)"
  [[ ",$MYTHSTEAD_APPS," == *",mnemosyne,"* ]] && echo "   - Photos: in the Immich app, sign in to the new address; it re-syncs your library"
  [[ ",$MYTHSTEAD_APPS," == *",hermes,"* ]] && echo "   - Drive: your files are here; sign in to the new Hermes address in the Nextcloud app (share links need making again)"
  [[ ",$MYTHSTEAD_APPS," == *",aegis,"* ]] && echo "   - Ad blocking: switch it to this PC with  mythstead aegis-switch"
  [[ ",$MYTHSTEAD_APPS," == *",chrysos,"* ]] && echo "   - Trading 212 sync: run  mythstead trading212  again"
  echo "   - On the OLD PC:  mythstead move finish   (keeps its apps off for good and frees its old addresses)"
  echo "  ${HOME_NAME:-Olympus} keeps this list for you: Settings › PCs › Finish moving."
  echo "  Each app's previous data here was kept as <folder>.before-move, in case you need it."
}

finish(){
  echo; here "the OLD one, the PC you moved FROM"
  echo "${B}Finishing the move on this PC${R}"
  echo "  Its apps stay off for good, even after a restart, and its old Tailscale addresses are switched off."
  echo "  Nothing is deleted: your files and the apps' data stay here until you run  mythstead uninstall."
  read -rp "  Carry on? [Y/n] " a; [[ "${a:-Y}" =~ ^[Yy] ]] || exit 0
  sudo -v || exit 1
  say "Stopping the apps for good"
  stop_apps
  for s in $SERVICES argus-health.timer iris-scan.timer talos-check.timer mythstead-backup.timer chrysos-sync.timer; do
    sudo systemctl disable "$s" >/dev/null 2>&1; done
  ok
  say "Switching off this PC's old addresses"
  local keep="${TS_ODYSSEUS:-10000}"                               # your AI workspace stays reachable if it runs here
  for p in $(tailscale serve status --json 2>/dev/null | python3 -c 'import json,sys; print(" ".join(k.rsplit(":",1)[1] for k in (json.load(sys.stdin).get("Web") or {})))' 2>/dev/null); do
    [ "$p" = "$keep" ] && continue
    sudo tailscale serve --https="$p" off >/dev/null 2>&1
  done
  ok
  echo
  echo "${G}${B}Done.${R} The new PC is your server now. In a week or so, if all's well, free the space here with:  mythstead uninstall"
  echo "  Need it back? Start the apps here again with:  mythstead move undo"
}

case "${1:-}" in
  finish) finish ;;
  pack) pack ;;
  from) from "${2:-}" ;;
  undo) sudo -v && { for s in $SERVICES argus-health.timer iris-scan.timer talos-check.timer mythstead-backup.timer chrysos-sync.timer; do
          systemctl list-unit-files "$s" 2>/dev/null | grep -q "$s" && sudo systemctl enable "$s" >/dev/null 2>&1; done; start_apps; } \
        && echo "✓ Apps started again on this PC. (If you'd run  mythstead move finish, reopen its addresses with  mythstead fix.)" ;;
  *) sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//' ;;
esac

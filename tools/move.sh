#!/usr/bin/env bash
# Move Mythstead from one PC to another (for example from your main PC to an always-on mini PC or Raspberry Pi).
#
#   On the OLD PC:   mythstead move pack
#       Saves the apps' data into ~/mythstead-move.tar and stops the apps, so nothing changes after this.
#   On the NEW PC (Mythstead already installed, same media folder):   mythstead move from you@old-pc
#       Copies your media and that pack across over Tailscale, and loads it into the apps here.
#
# What moves: music and films (with play history and playlists), passwords, budget, investments, books and podcasts,
# smart home, documents, and all your media files. What doesn't (you redo it in a minute):
# photo library index (re-sync from the phone app), your Drive's sharing settings, ad-blocking lists, Trading 212 key.
# Your old PC is never changed apart from its apps being stopped. Nothing on the new PC's media is deleted.
set -uo pipefail
DEST="$HOME/mythstead"; SETTINGS="$HOME/.mythstead/settings.env"
set -a; . "$SETTINGS"; set +a
MEDIA="${MEDIA_DIR:-/srv/media}"; PACK="$HOME/mythstead-move.tar"
G=$'\033[38;2;127;185;138m'; Y=$'\033[38;2;224;178;95m'; RD=$'\033[38;2;224;106;95m'; B=$'\033[1m'; R=$'\033[0m'
say(){ printf '  %s… ' "$1"; }; ok(){ echo "${G}done${R}"; }; warn(){ echo "${Y}$*${R}"; }
die(){ echo; echo "${RD}✗ $*${R}"; exit 1; }
running(){ [ -n "$(sudo docker ps -q -f "name=^$1$" 2>/dev/null)" ]; }

# Folders that hold each app's own data (never media)
DATA_DIRS="/var/lib/navidrome /var/lib/jellyfin /etc/jellyfin /opt/cerberus/data /opt/chrysos/actual
  /opt/clio/config /opt/clio/metadata /opt/hestia/config /opt/athena/data"
STACKS="cerberus chrysos clio hestia athena"

stop_apps(){
  for s in olympus apollo phantasos chrysos navidrome jellyfin; do sudo systemctl stop "$s" 2>/dev/null; done
  for d in $STACKS; do [ -f "/opt/$d/docker-compose.yml" ] && (cd "/opt/$d" && sudo docker compose stop >/dev/null 2>&1); done
}
start_apps(){
  for d in $STACKS; do [ -f "/opt/$d/docker-compose.yml" ] && (cd "/opt/$d" && sudo docker compose up -d >/dev/null 2>&1); done
  for s in navidrome jellyfin apollo phantasos chrysos olympus; do sudo systemctl start "$s" 2>/dev/null; done
}
dump(){ # container user db file
  running "$1" || return 0
  sudo docker exec "$1" pg_dump -U "$2" -d "$3" --clean --if-exists > "$4.tmp" && mv "$4.tmp" "$4"
}

pack(){
  echo; echo "${B}Packing this PC's Mythstead data to move it${R}"
  echo "  The apps stop now and stay stopped, so nothing changes after the copy. Your media isn't touched."
  read -rp "  Carry on? [Y/n] " a; [[ "${a:-Y}" =~ ^[Yy] ]] || exit 0
  sudo -v || exit 1
  W=$(mktemp -d); trap 'sudo rm -rf "$W"' EXIT
  say "Saving the databases"
  dump chrysos-postgres ghostfolio ghostfolio "$W/ghostfolio.sql" || warn "investments failed"
  dump athena-db paperless paperless "$W/athena.sql" || warn "documents failed"
  sudo grep -E '^(ACCESS_TOKEN_SALT|JWT_SECRET_KEY)=' /opt/chrysos/.env > "$W/chrysos-keys.env" 2>/dev/null
  ok
  say "Stopping the apps"; stop_apps; ok
  say "Packing"
  cp "$SETTINGS" "$W/settings.env"
  local list=(); for d in $DATA_DIRS; do sudo test -d "$d" && list+=("$d"); done
  sudo tar -cpf "$W/data.tar" --exclude='*/transcodes' --exclude='*/cache' "${list[@]}" 2>/dev/null
  sudo tar -cf "$PACK" -C "$W" . && sudo chown "$(id -u):$(id -g)" "$PACK"; ok
  echo
  echo "${G}${B}Packed:${R} $PACK ($(du -h "$PACK" | cut -f1))"
  echo "  Now, on the new PC, run:   ${B}mythstead move from $(id -un)@$(hostname)${R}"
  echo "  (This PC must stay on and connected to Tailscale. If the copy asks for a password, it's this PC's login.)"
  echo "  Changed your mind? Start the apps again with:  mythstead move undo"
}

from(){
  local SRC="${1:-}"; [[ "$SRC" == *@* ]] || die "Say which PC to move from, like:  mythstead move from you@old-pc"
  command -v ssh >/dev/null || sudo apt-get install -y -qq openssh-client >/dev/null
  echo; echo "${B}Moving Mythstead from $SRC to this PC${R}"
  # one connection, one password prompt
  local CM; CM=$(mktemp -u /tmp/mythstead-move.XXXX)
  local SSH=(ssh -o ControlMaster=auto -o ControlPath="$CM" -o ControlPersist=15m -o ConnectTimeout=10)
  "${SSH[@]}" "$SRC" true || die "Couldn't connect to $SRC. On the old PC: sudo apt install openssh-server, and check both PCs are on Tailscale."
  local OLD_MEDIA; OLD_MEDIA=$("${SSH[@]}" "$SRC" "grep -oP '^MEDIA_DIR=\K.*' ~/.mythstead/settings.env" | tr -d '"')
  [ -n "$OLD_MEDIA" ] || die "Mythstead isn't installed for that user on $SRC."
  [ "$OLD_MEDIA" = "$MEDIA" ] || die "The old PC keeps media in $OLD_MEDIA but this one uses $MEDIA. They need to match: install here again and choose $OLD_MEDIA as the media folder."
  "${SSH[@]}" "$SRC" "test -s ~/mythstead-move.tar" || die "No pack on $SRC yet. On the old PC, run:  mythstead move pack"
  local OLD_APPS; OLD_APPS=$("${SSH[@]}" "$SRC" "grep -oP '^MYTHSTEAD_APPS=\K.*' ~/.mythstead/settings.env")
  local missing=(); IFS=, read -ra oa <<<"$OLD_APPS"
  for a in "${oa[@]}"; do [[ ",$MYTHSTEAD_APPS," == *",$a,"* ]] || missing+=("$a"); done
  if [ ${#missing[@]} -gt 0 ]; then
    warn "  These apps are on the old PC but not here: ${missing[*]}"
    echo "  Add them first (mythstead add <name>) or their data stays behind."
    read -rp "  Carry on anyway? [y/N] " a; [[ "$a" =~ ^[Yy] ]] || exit 0
  fi
  echo "  Your media is copied first (only what's missing here; nothing is deleted), then the apps' data."
  read -rp "  Carry on? [Y/n] " a; [[ "${a:-Y}" =~ ^[Yy] ]] || exit 0
  sudo -v || exit 1

  echo "  ${B}Copying media${R} (this can take hours for a big library; if it stops, run the same command again to carry on)"
  rsync -a --partial --info=progress2 -e "${SSH[*]}" "$SRC:$MEDIA/" "$MEDIA/" || die "The media copy stopped. Run the same command again to carry on."
  W=$(mktemp -d); trap 'sudo rm -rf "$W"' EXIT
  say "Fetching the pack"; rsync -a -e "${SSH[*]}" "$SRC:mythstead-move.tar" "$W/" && tar -xf "$W/mythstead-move.tar" -C "$W" && ok || die "Couldn't fetch the pack."

  say "Stopping the apps here"; stop_apps; ok
  say "Loading music, films, passwords, budget, books and smart home"
  for d in $DATA_DIRS; do
    tar -tf "$W/data.tar" "${d#/}" >/dev/null 2>&1 || continue
    sudo rm -rf "$d.before-move"; sudo test -d "$d" && sudo mv "$d" "$d.before-move"
    sudo tar -xpf "$W/data.tar" -C / "${d#/}"
  done; ok
  # Investments: same login keys as before, then the database
  if [ -s "$W/ghostfolio.sql" ] && [ -f /opt/chrysos/.env ]; then
    say "Loading investments"
    while IFS= read -r line; do k=${line%%=*}; sudo sed -i "s|^$k=.*|$line|" /opt/chrysos/.env; done < "$W/chrysos-keys.env"
    (cd /opt/chrysos && sudo docker compose up -d postgres >/dev/null 2>&1); sleep 8
    sudo docker exec -i chrysos-postgres sh -c 'psql -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$W/ghostfolio.sql" >/dev/null 2>&1 && ok || warn "didn't load (see support)"
  fi
  if [ -s "$W/athena.sql" ] && [ -f /opt/athena/docker-compose.yml ]; then
    say "Loading documents"
    (cd /opt/athena && sudo docker compose up -d db >/dev/null 2>&1); sleep 8
    sudo docker exec -i athena-db psql -q -U paperless -d paperless < "$W/athena.sql" >/dev/null 2>&1 && ok || warn "didn't load (see support)"
  fi
  say "Starting the apps"; start_apps; ok
  "${SSH[@]}" -O exit "$SRC" 2>/dev/null

  echo
  echo "${G}${B}Moved.${R} Open ${HOME_NAME:-Olympus} on this PC and check your music, films and passwords are there."
  echo "  ${B}Still to do (a minute each):${R}"
  echo "   - Phones: the apps now live at this PC's addresses:  mythstead addresses"
  echo "     (Bitwarden, Jellyfin and the others: change the server address in each app)"
  [[ ",$MYTHSTEAD_APPS," == *",mnemosyne,"* ]] && echo "   - Photos: in the Immich app, sign in to the new address; it re-syncs your library"
  [[ ",$MYTHSTEAD_APPS," == *",hermes,"* ]] && echo "   - Drive: your files are here; sign in to the new Hermes address in the Nextcloud app"
  [[ ",$MYTHSTEAD_APPS," == *",aegis,"* ]] && echo "   - Ad blocking: switch it to this PC with  mythstead aegis-switch"
  [[ ",$MYTHSTEAD_APPS," == *",chrysos,"* ]] && echo "   - Trading 212 sync: run  mythstead trading212  again"
  echo "   - When you're happy, remove it from the old PC:  mythstead uninstall  (on the old PC)"
  echo "  Each app's previous data here was kept as <folder>.before-move, in case you need it."
}

case "${1:-}" in
  pack) pack ;;
  from) from "${2:-}" ;;
  undo) sudo -v && start_apps && echo "✓ Apps started again on this PC." ;;
  *) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//' ;;
esac

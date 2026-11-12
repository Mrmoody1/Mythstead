#!/usr/bin/env bash
# Home lab backups: restic to the HDD (everything) + Koofr (everything except films & shows).
# Called by the Mythstead installer (or run by hand:  bash ~/mythstead/backup/setup.sh).
# Reads ~/.mythstead/settings.env: BACKUP_DIR (a folder on another drive; empty = no local copy),
# NTFY_URL / NTFY_TOPIC for phone alerts, ODYSSEUS_DIR if Odysseus is installed.
# Safe to run again: it keeps your existing password, repos and Koofr login.
set -euo pipefail

if [ "$(id -u)" = 0 ]; then echo "Run this as yourself, without sudo."; exit 1; fi
[ "$(uname -m)" = x86_64 ] || { echo "This script expects a 64-bit Intel/AMD PC."; exit 1; }
ME_HOME="$HOME"
CONF=/etc/mythstead-backup
RESTIC_VER=0.17.3
say(){ printf '\n\033[38;2;224;128;95m▸ %s\033[0m\n' "$*"; }

[ -f "$HOME/.mythstead/settings.env" ] && . "$HOME/.mythstead/settings.env"
sudo -v

# ---------------------------------------------------------------- 1. tools
say "Installing restic $RESTIC_VER, rclone and rsync"
sudo apt-get update -qq
sudo apt-get install -y -qq rsync bzip2 curl python3 >/dev/null
if ! /usr/local/bin/restic version 2>/dev/null | grep -q "$RESTIC_VER"; then
  curl -fsSL "https://github.com/restic/restic/releases/download/v$RESTIC_VER/restic_${RESTIC_VER}_linux_amd64.bz2" \
    | bunzip2 | sudo tee /usr/local/bin/restic >/dev/null
  sudo chmod 755 /usr/local/bin/restic
fi
if ! command -v rclone >/dev/null; then
  TMPD=$(mktemp -d)
  curl -fsSL -o "$TMPD/rclone.deb" https://downloads.rclone.org/rclone-current-linux-amd64.deb
  sudo dpkg -i "$TMPD/rclone.deb" >/dev/null
  rm -rf "$TMPD"
fi
/usr/local/bin/restic version; rclone version 2>/dev/null | head -1 || true

# ---------------------------------------------------------------- 2. config + password
say "Creating settings in $CONF"
sudo install -d -m 700 "$CONF"
sudo install -d -m 755 /var/lib/mythstead-backup
if ! sudo test -s "$CONF/restic-pass"; then
  python3 -c "import secrets;a='ABCDEFGHJKLMNPQRSTUVWXYZ23456789';s=''.join(secrets.choice(a) for _ in range(25));print('-'.join(s[i:i+5] for i in range(0,25,5)))" \
    | sudo tee "$CONF/restic-pass" >/dev/null
fi
sudo chmod 600 "$CONF/restic-pass"
NEW_PASS=1; sudo test -f "$CONF/.password-shown" && NEW_PASS=0
KOOFR_ENABLED=0
sudo test -f "$CONF/env" && KOOFR_ENABLED=$(sudo sh -c ". $CONF/env; echo \${KOOFR_ENABLED:-0}")
write_env(){
sudo tee "$CONF/env" >/dev/null <<EOF
HOME_DIR=$ME_HOME
HDD_MOUNT=${BACKUP_DIR:-}
HDD_REPO=${BACKUP_DIR:+$BACKUP_DIR/mythstead-restic}
KOOFR_REPO=rclone:koofr:mythstead-backup
KOOFR_ENABLED=$KOOFR_ENABLED
NTFY_URL=${NTFY_URL:-http://127.0.0.1:8091}/${NTFY_TOPIC:-mythstead}
ODYSSEUS_DIR=${ODYSSEUS_DIR:-}
MEDIA_DIR=${MEDIA_DIR:-/srv/media}
EOF
sudo chmod 600 "$CONF/env"
}
write_env

# ---------------------------------------------------------------- 3. the backup command
say "Installing the mythstead-backup command"
sudo tee /usr/local/bin/mythstead-backup >/dev/null <<'RUNNER'
#!/usr/bin/env bash
# mythstead-backup            run a backup now (HDD + Koofr)
# mythstead-backup list       show snapshots
# mythstead-backup test       restore a few files from each place and compare them
# mythstead-backup check      verify the backups aren't damaged
# mythstead-backup restore <hdd|koofr> <path> [snapshot]   restore a folder to /tmp/restore
set -uo pipefail
[ "$(id -u)" = 0 ] || exec sudo "$0" "$@"
CONF=/etc/mythstead-backup
. "$CONF/env"
export RESTIC_PASSWORD_FILE="$CONF/restic-pass" RCLONE_CONFIG="$CONF/rclone.conf"
export RESTIC_CACHE_DIR=/var/cache/restic
STATE=/var/lib/mythstead-backup
SNAP="$STATE/snap"
R=/usr/local/bin/restic
mkdir -p "$STATE" "$SNAP"

notify(){ # title priority tags message
  curl -fsS -m 10 -H "Title: $1" -H "Priority: $2" -H "Tags: $3" -d "$4" "$NTFY_URL" >/dev/null 2>&1 || true; }
# The local copy only counts when its folder really is on another drive (mounted), never on the system disk.
hdd_ok(){ [ -n "$HDD_MOUNT" ] && [ -d "$HDD_MOUNT" ] && [ -w "$HDD_MOUNT" ] && \
  { mountpoint -q "$HDD_MOUNT" || [ "$(stat -c %d "$HDD_MOUNT")" != "$(stat -c %d /)" ]; }; }
repos(){ # name repo pairs that are available
  hdd_ok && echo "hdd $HDD_REPO"
  [ "$KOOFR_ENABLED" = 1 ] && echo "koofr $KOOFR_REPO"; }

# Live databases are copied to $SNAP with the apps briefly stopped (a few seconds),
# then everything is backed up from there, so the apps are back up straight away.
stage(){
  local stopped=() dstopped=() rc=0
  # Chrysos investments (Ghostfolio): a proper database dump, taken while it runs.
  if [ -n "$(docker ps -q -f name=^chrysos-postgres$ 2>/dev/null)" ]; then
    mkdir -p "$SNAP/chrysos"
    docker exec chrysos-postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' > "$SNAP/chrysos/ghostfolio.sql.tmp" \
      && mv "$SNAP/chrysos/ghostfolio.sql.tmp" "$SNAP/chrysos/ghostfolio.sql" || rc=1
    cp -a /opt/chrysos/.env /opt/chrysos/docker-compose.yml "$SNAP/chrysos/" 2>/dev/null || true
  fi
  for s in navidrome jellyfin vaultwarden; do
    systemctl is-active -q "$s" 2>/dev/null && systemctl stop "$s" && stopped+=("$s")
  done
  for c in odysseus-chromadb-1 odysseus-odysseus-1 cerberus chrysos-actual; do
    [ -n "$(docker ps -q -f "name=^${c}$" 2>/dev/null)" ] && docker stop -t 20 "$c" >/dev/null && dstopped+=("$c")
  done
  for d in /var/lib/navidrome /var/lib/jellyfin /var/lib/docker/volumes/odysseus_chromadb-data /opt/cerberus/data /opt/chrysos/actual; do
    [ -d "$d" ] || continue
    mkdir -p "$SNAP$d"
    rsync -a --delete --exclude transcodes --exclude cache "$d/" "$SNAP$d/" || rc=1
  done
  # Odysseus: chats, settings, memory, skills. Leaves out tools/caches that reinstall themselves.
  if [ -n "$ODYSSEUS_DIR" ] && [ -d "$ODYSSEUS_DIR/data" ]; then
    mkdir -p "$SNAP/odysseus-data"
    rsync -a --delete --exclude /local --exclude /fastembed_cache --exclude /huggingface \
      --exclude /cache --exclude /logs --exclude /tts_cache "$ODYSSEUS_DIR/data/" "$SNAP/odysseus-data/" || rc=1
  fi
  for s in "${stopped[@]}"; do systemctl start "$s"; done
  for c in "${dstopped[@]}"; do docker start "$c" >/dev/null; done
  return $rc
}

paths(){
  for p in "${MEDIA_DIR:-/srv/media}" "$SNAP" /etc/jellyfin /etc/navidrome ${ODYSSEUS_DIR:+"$ODYSSEUS_DIR"} \
           "$HOME_DIR/mythstead" "$HOME_DIR/.mythstead" \
           /etc/systemd/system/apollo.service /etc/systemd/system/phantasos.service \
           /etc/systemd/system/olympus.service /etc/fstab \
           /opt/mnemosyne/.env /opt/mnemosyne/docker-compose.yml \
           /opt/clio/config /opt/clio/metadata /opt/clio/docker-compose.yml \
           /opt/AdGuardHome/AdGuardHome.yaml \
           /opt/athena/backup /opt/athena/data /opt/athena/.env /opt/athena/paperless.env /opt/athena/docker-compose.yml \
           /opt/hermes/backup /opt/hermes/html/config /opt/hermes/.env /opt/hermes/docker-compose.yml \
           /opt/hestia/config /opt/hestia/docker-compose.yml; do
    [ -e "$p" ] && echo "$p"
  done; }
excludes(){
  if [ -n "$ODYSSEUS_DIR" ]; then echo "--exclude=$ODYSSEUS_DIR/data"; echo "--exclude=$ODYSSEUS_DIR/logs"; fi
  echo "--exclude=**/transcodes"
  M="${MEDIA_DIR:-/srv/media}"
  echo "--exclude=$M/photos/thumbs"; echo "--exclude=$M/photos/encoded-video"   # Mnemosyne remakes these itself
  echo "--exclude=/opt/clio/metadata/cache"; echo "--exclude=/opt/clio/metadata/logs"   # Clio remakes these
  echo "--exclude=/opt/athena/data/log"
  echo "--exclude=$M/documents/.athena/pages"; echo "--exclude=$M/documents/.athena/work"   # Athena remakes these
  echo "--exclude=$M/documents/.athena/athena.db*"   # the nightly copy (athena-backup.db) is the one to keep
  echo "--exclude=$M/drive/appdata_*/preview"   # Hermes remakes its previews
  echo "--exclude=$HOME_DIR/.mythstead/hermes"  # Hermes's sign-ins: they're made again when you sign in
  echo "--exclude=/opt/hestia/config/home-assistant_v2.db*"; echo "--exclude=/opt/hestia/config/*.log*"
  echo "--exclude=$M/.cleared"                  # cleared-out films: on their way to being deleted
  if [ "$1" = koofr ]; then for x in movies shows inbox books/audiobooks books/podcasts; do echo "--exclude=$M/$x"; done; fi; }

human(){ numfmt --to=iec --suffix=B "${1:-0}" 2>/dev/null || echo "${1}B"; }

backup(){
  # After a boot (missed 3am run) give the apps a moment to start.
  [ "$(cut -d. -f1 /proc/uptime)" -lt 180 ] && sleep 120
  local start; start=$(date -Is)
  local lines=() fail=0 status="{"
  if ! stage; then lines+=("⚠ copying the app databases had a problem"); fail=1; fi
  mapfile -t P < <(paths)
  if [ -n "$HDD_MOUNT" ] && ! hdd_ok; then lines+=("✗ HDD: backup drive not plugged in / not mounted at $HDD_MOUNT"); fail=1
    status+="\"hdd\":{\"ok\":false,\"error\":\"not mounted\"},"
  fi
  while read -r name repo; do
    mapfile -t X < <(excludes "$name")
    local out; out=$("$R" -r "$repo" backup --host mythstead --tag nightly --json --quiet "${X[@]}" "${P[@]}" 2>&1 | tail -n 5)
    local summary; summary=$(echo "$out" | grep '"message_type":"summary"' | tail -n1)
    if [ -n "$summary" ]; then
      local added; added=$(echo "$summary" | python3 -c 'import json,sys;print(json.load(sys.stdin).get("data_added",0))')
      "$R" -r "$repo" forget --host mythstead --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --prune --quiet >/dev/null 2>&1 \
        || lines+=("⚠ $name: tidying old backups failed")
      local count; count=$("$R" -r "$repo" snapshots --json 2>/dev/null | python3 -c 'import json,sys;print(len(json.load(sys.stdin)))' 2>/dev/null || echo 0)
      local total; total=$("$R" -r "$repo" stats --mode raw-data --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("total_size",0))' 2>/dev/null || echo 0)
      lines+=("✓ ${name^^}: +$(human "$added"), $count backups, $(human "$total") used")
      status+="\"$name\":{\"ok\":true,\"added\":$added,\"snapshots\":$count,\"size\":$total},"
    else
      fail=1; local err; err=$(echo "$out" | tail -n1 | tr -d '"\\' | cut -c1-200)
      lines+=("✗ ${name^^}: $err")
      status+="\"$name\":{\"ok\":false,\"error\":\"$err\"},"
    fi
  done < <(repos)
  if [ -z "$(repos)" ]; then
    fail=1; lines+=("✗ Nothing was backed up: there's no backup drive and Koofr isn't set up. Run: mythstead backup-setup")
    status+="\"nowhere\":true,"
  fi
  local free=0; hdd_ok && free=$(df -B1 --output=avail "$HDD_MOUNT" | tail -1 | tr -d ' ')
  status+="\"hdd_free\":$free,\"started\":\"$start\",\"finished\":\"$(date -Is)\",\"ok\":$([ $fail = 0 ] && echo true || echo false)}"
  echo "$status" > "$STATE/status.json"; chmod 644 "$STATE/status.json"
  local msg; msg=$(printf '%s\n' "${lines[@]}")
  echo "$msg"
  if [ $fail = 0 ]; then notify "Backup done" low "white_check_mark,floppy_disk" "$msg"
  else notify "Backup problem" high "warning,floppy_disk" "$msg"; fi
  # Monthly: verify a sample of the stored data.
  [ "$(date +%d)" = 01 ] && check quiet
  return $fail
}

check(){
  local bad=0
  while read -r name repo; do
    echo "Checking $name…"
    "$R" -r "$repo" check --read-data-subset=10% >/tmp/hb-check.log 2>&1 || { bad=1; notify "Backup check failed" high warning "$name: $(tail -n2 /tmp/hb-check.log)"; }
    [ "${1:-}" = quiet ] || tail -n2 /tmp/hb-check.log
  done < <(repos)
  [ $bad = 0 ] && [ "${1:-}" != quiet ] && echo "All good."
  return $bad
}

# ---- for Olympus's Restore sheet: browse and restore, limited to your media and home folders ----
allowed(){ local p; p=$(realpath -m -- "$1"); M="${MEDIA_DIR:-/srv/media}"; case "$p" in "$M"|"$M"/*|"$HOME_DIR"|"$HOME_DIR"/*) return 0 ;; *) return 1 ;; esac; }
repo_of(){ case "$1" in hdd) echo "$HDD_REPO" ;; koofr) [ "$KOOFR_ENABLED" = 1 ] && echo "$KOOFR_REPO" ;; esac; }
valid_snap(){ [[ "$1" =~ ^[0-9a-f]{8,64}$ || "$1" = latest ]]; }

testrestore(){
  local bad=0
  while read -r name repo; do
    local t; t=$(mktemp -d)
    local f="$HOME_DIR/.mythstead/settings.env"
    "$R" -r "$repo" restore latest --host mythstead --target "$t" --include "$f" --quiet
    if cmp -s "$f" "$t$f"; then
      echo "✓ ${name^^}: restored your Mythstead settings and they match"
    else echo "✗ ${name^^}: restore test failed"; bad=1; fi
    rm -rf "$t"
  done < <(repos)
  return $bad
}

case "${1:-backup}" in
  backup|now) backup ;;
  list) while read -r name repo; do echo "== ${name^^} =="; "$R" -r "$repo" snapshots --compact; done < <(repos) ;;
  check) check ;;
  test) testrestore ;;
  restore)
    name=${2:?hdd or koofr}; what=${3:?path to restore, e.g. /srv/media/music}; snap=${4:-latest}
    repo=$HDD_REPO; [ "$name" = koofr ] && repo=$KOOFR_REPO
    mkdir -p /tmp/restore
    "$R" -r "$repo" restore "$snap" --host mythstead --target /tmp/restore --include "$what"
    chown -R "$(stat -c %U "$HOME_DIR")": /tmp/restore
    echo "Restored into /tmp/restore$what — copy back what you need." ;;
  snapshots-json)
    while read -r name repo; do
      printf '{"place":"%s","snapshots":%s}\n' "$name" "$("$R" -r "$repo" snapshots --json --host mythstead 2>/dev/null || echo '[]')"
    done < <(repos) | python3 -c 'import sys,json; print(json.dumps([json.loads(l) for l in sys.stdin if l.strip()]))' ;;
  ls-json)
    repo=$(repo_of "${2:-}"); snap=${3:-}; what=$(realpath -m -- "${4:-/}")
    [ -n "$repo" ] && valid_snap "$snap" && allowed "$what" || { echo '{"error":"not allowed"}'; exit 2; }
    "$R" -r "$repo" ls --json "$snap" "$what" ;;
  restore-to)
    repo=$(repo_of "${2:-}"); snap=${3:-}; what=$(realpath -m -- "${4:-/}")
    [ -n "$repo" ] && valid_snap "$snap" && allowed "$what" || { echo '{"error":"not allowed"}'; exit 2; }
    me=$(stat -c %U "$HOME_DIR"); dest="$HOME_DIR/Restored/$(date +%Y-%m-%d)"
    tmp=$(mktemp -d /var/tmp/mythstead-restore.XXXXXX)
    if ! "$R" -r "$repo" restore "$snap" --host mythstead --target "$tmp" --include "$what" >/dev/null 2>&1 || [ ! -e "$tmp$what" ]; then
      rm -rf "$tmp"; echo '{"error":"restore failed"}'; exit 1
    fi
    mkdir -p "$dest"; name=$(basename "$what"); out="$dest/$name"; n=2
    while [ -e "$out" ]; do out="$dest/$name ($n)"; n=$((n + 1)); done     # never overwrite
    mv "$tmp$what" "$out"; rm -rf "$tmp"
    chown -R "$me": "$HOME_DIR/Restored"
    python3 -c 'import json,sys; print(json.dumps({"to": sys.argv[1]}))' "$out" ;;
  *) sed -n '2,7p' "$0" ;;
esac
RUNNER
sudo chmod 755 /usr/local/bin/mythstead-backup
# Olympus's Restore sheet may browse and restore (into ~/Restored, never overwriting) without a password
RUN=/usr/local/bin/mythstead-backup
echo "$USER ALL=(root) NOPASSWD: $RUN snapshots-json, $RUN ls-json *, $RUN restore-to *" | sudo tee /tmp/mythstead-restore.sudoers >/dev/null
sudo visudo -cf /tmp/mythstead-restore.sudoers >/dev/null && sudo install -m 440 /tmp/mythstead-restore.sudoers /etc/sudoers.d/mythstead-restore
sudo rm -f /tmp/mythstead-restore.sudoers

# ---------------------------------------------------------------- 4. HDD repository
say "Setting up the HDD backup"
if [ -z "${BACKUP_DIR:-}" ]; then
  echo "No backup drive chosen, so there's no local copy (Koofr only)."
elif [ -d "$BACKUP_DIR" ] && { mountpoint -q "$BACKUP_DIR" || [ "$(stat -c %d "$BACKUP_DIR")" != "$(stat -c %d /)" ]; }; then
  if ! sudo test -f "$BACKUP_DIR/mythstead-restic/config"; then
    sudo RESTIC_PASSWORD_FILE="$CONF/restic-pass" /usr/local/bin/restic -r "$BACKUP_DIR/mythstead-restic" init
  else echo "Already set up."; fi
else
  echo "⚠ $BACKUP_DIR isn't on a separate drive (or isn't plugged in). Plug it in and run this again."; exit 1
fi

# ---------------------------------------------------------------- 5. Koofr
say "Koofr (offsite copy)"
if [ "$KOOFR_ENABLED" = 1 ]; then
  echo "Already set up."
else
  echo "Koofr is free cloud storage (10 GB) in the EU, used for an offsite copy of your backups."
  echo "  1. Make a free account at https://koofr.eu"
  echo "  2. In Koofr: Preferences → Password → App passwords → generate one called mythstead-backup"
  echo "  You can also do this later with:  mythstead backup-setup"
  if [ -n "${MYTHSTEAD_GUIDED:-}" ]; then [ -n "${MS_KOOFR_EMAIL:-}" ] && yn=y || yn=n
  else read -rp "Set up Koofr now? [y/N] " yn </dev/tty; fi
  if [[ "$yn" =~ ^[Yy] ]]; then
    if [ -n "${MYTHSTEAD_GUIDED:-}" ]; then KEMAIL=$MS_KOOFR_EMAIL; KPASS=${MS_KOOFR_PASS:-}
    else
    printf '  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "Your Koofr email and password (your account's, not the app password)."
  read -rp "Koofr email: " KEMAIL </dev/tty
    read -rsp "Koofr app password (hidden as you type): " KPASS </dev/tty; echo
    fi
    sudo RCLONE_CONFIG="$CONF/rclone.conf" rclone config create koofr koofr \
      provider=koofr user="$KEMAIL" password="$KPASS" --obscure >/dev/null
    unset KPASS
    sudo chmod 600 "$CONF/rclone.conf"
    if sudo RCLONE_CONFIG="$CONF/rclone.conf" rclone lsd koofr: >/dev/null 2>&1; then
      echo "✓ Logged in to Koofr"
      if ! sudo RCLONE_CONFIG="$CONF/rclone.conf" rclone lsf koofr:mythstead-backup/config >/dev/null 2>&1; then
        sudo RCLONE_CONFIG="$CONF/rclone.conf" RESTIC_PASSWORD_FILE="$CONF/restic-pass" \
          /usr/local/bin/restic -r rclone:koofr:mythstead-backup init
      fi
      KOOFR_ENABLED=1; write_env
    else
      echo "✗ Koofr login failed — check the email / app password, then run this script again. rclone said:"
      sudo RCLONE_CONFIG="$CONF/rclone.conf" rclone lsd koofr: 2>&1 | tail -n 3 || true
      sudo rm -f "$CONF/rclone.conf"
    fi
  else
    echo "Skipped. Add it any time with:  mythstead backup-setup"
  fi
fi

# ---------------------------------------------------------------- 6. nightly timer
say "Scheduling it for 3am every night (or at the next start-up if the PC was off)"
sudo tee /etc/systemd/system/mythstead-backup.service >/dev/null <<'EOF'
[Unit]
Description=Home lab backup (restic → HDD + Koofr)
After=network-online.target docker.service mnt-backup.mount
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/bin/mythstead-backup backup
Nice=10
IOSchedulingClass=idle
EOF
sudo tee /etc/systemd/system/mythstead-backup.timer >/dev/null <<'EOF'
[Unit]
Description=Nightly home lab backup

[Timer]
OnCalendar=*-*-* 03:00
Persistent=true
RandomizedDelaySec=10m

[Install]
WantedBy=timers.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now mythstead-backup.timer >/dev/null
systemctl list-timers mythstead-backup.timer --no-pager 2>/dev/null | head -2 || true

# ---------------------------------------------------------------- 7. first run + test
if [ -z "${BACKUP_DIR:-}" ] && [ "$KOOFR_ENABLED" != 1 ]; then
  echo "  ⚠ No backup drive or Koofr yet, so nothing is backed up. Add one any time:  mythstead backup-setup"
else
say "Running the first backup now"
sudo /usr/local/bin/mythstead-backup backup || true
fi
if [ -n "$(sudo /usr/local/bin/mythstead-backup list 2>/dev/null)" ]; then
  say "Test restore"
  sudo /usr/local/bin/mythstead-backup test || true
fi

if [ $NEW_PASS = 1 ] && [ -n "${MYTHSTEAD_GUIDED:-}" ] && [ -n "${MYTHSTEAD_KIT:-}" ]; then
  ( umask 077; printf '%s\t%s\n' "Backup password (needed to restore if this PC dies)" "$(sudo cat "$CONF/restic-pass")" >> "$MYTHSTEAD_KIT" )
  sudo touch "$CONF/.password-shown"
elif [ $NEW_PASS = 1 ]; then
  printf '\n  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "Your backup password. It's on this PC too, but if the PC dies, you need it:"
  printf '     \033[1;33m┌───────────────────────────────┐\n     │  %-27s  │\n     └───────────────────────────────┘\033[0m\n' "$(sudo cat "$CONF/restic-pass")"
  echo "     Write it with your Koofr login. Never send it to anyone, and never type it into a website or chat."
  echo "     Show it again later with:  sudo cat $CONF/restic-pass"
  sudo touch "$CONF/.password-shown"
  echo
  read -rp "     Press Enter once it's written down. " _ </dev/tty || true
fi
say "Done. Handy commands: mythstead backup | mythstead backup list | mythstead backup test | mythstead backup-setup"

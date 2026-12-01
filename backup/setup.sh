#!/usr/bin/env bash
# Kronos: nightly, encrypted backups (restic) to your backup places: USB drives, hard drives and clouds.
# Drives get everything; clouds get everything except films, shows and audiobooks (too big for most plans).
# Called by the Mythstead installer (or run by hand:  mythstead backup-setup). Places are added and managed
# in Olympus › Settings › Backups; this script can add the first drive and a first cloud (Koofr) too.
# Reads ~/.mythstead/settings.env: BACKUP_DIR (a folder on another drive; empty = none),
# NTFY_URL / NTFY_TOPIC for phone alerts, ODYSSEUS_DIR if Odysseus is installed.
# Safe to run again: it keeps your password, your backup places and their sign-ins.
set -euo pipefail

if [ "$(id -u)" = 0 ]; then echo "Run this as yourself, without sudo."; exit 1; fi
[ "$(uname -m)" = x86_64 ] || { echo "This script expects a 64-bit Intel/AMD PC."; exit 1; }
ME_HOME="$HOME"
CONF=/etc/mythstead-backup
RESTIC_VER=0.17.3
. "$(dirname "${BASH_SOURCE[0]}")/../tools/look.sh"   # say, quiet, chatter: one tidy block under the installer

[ -f "$HOME/.mythstead/settings.env" ] && . "$HOME/.mythstead/settings.env"
sudo -v

# ---------------------------------------------------------------- 1. tools
say "Installing restic $RESTIC_VER, rclone and rsync"
# (quiet: on Ubuntu Server, apt's restart check prints its report on the screen otherwise)
quiet sudo apt-get update -qq
quiet sudo apt-get install -y -qq rsync bzip2 curl python3
if ! /usr/local/bin/restic version 2>/dev/null | grep -q "$RESTIC_VER"; then
  curl -fsSL "https://github.com/restic/restic/releases/download/v$RESTIC_VER/restic_${RESTIC_VER}_linux_amd64.bz2" \
    | bunzip2 | sudo tee /usr/local/bin/restic >/dev/null
  sudo chmod 755 /usr/local/bin/restic
fi
if ! command -v rclone >/dev/null; then
  TMPD=$(mktemp -d)
  curl -fsSL -o "$TMPD/rclone.deb" https://downloads.rclone.org/rclone-current-linux-amd64.deb
  quiet sudo dpkg -i "$TMPD/rclone.deb"
  rm -rf "$TMPD"
fi
{ /usr/local/bin/restic version; rclone version 2>/dev/null | head -1; } | chatter || true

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
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sudo install -m 755 "$HERE/mythstead-backup" /usr/local/bin/mythstead-backup
# Olympus may browse and restore (into ~/Restored, never overwriting) and manage backup places, without a password
RUN=/usr/local/bin/mythstead-backup
echo "$USER ALL=(root) NOPASSWD: $RUN snapshots-json, $RUN ls-json *, $RUN restore-to *, $RUN places-json, $RUN drives-json, $RUN add-drive *, $RUN add-cloud *, $RUN remove-place *, $RUN run-now" \
  | sudo tee /tmp/mythstead-restore.sudoers >/dev/null
sudo visudo -cf /tmp/mythstead-restore.sudoers >/dev/null && sudo install -m 440 /tmp/mythstead-restore.sudoers /etc/sudoers.d/mythstead-restore
sudo rm -f /tmp/mythstead-restore.sudoers

# A backup place in /etc/mythstead-backup/places.json (added, or updated if it's there already)
ensure_place(){ # id kind name repo mount provider remote
  sudo python3 - "$CONF/places.json" "$@" <<'PY'
import json, os, subprocess, sys, time
path, pid, kind, name, repo, mount, provider, remote = sys.argv[1:9]
try:
    ps = json.load(open(path))
except (OSError, ValueError):
    ps = []
usb = False
if kind == "drive" and mount:
    try:   # is the drive a USB one? (so an unplugged one is only a gentle reminder)
        src = subprocess.run(["findmnt", "-no", "SOURCE", "--target", mount], capture_output=True, text=True).stdout.strip()
        disk = subprocess.run(["lsblk", "-no", "PKNAME", src], capture_output=True, text=True).stdout.strip().splitlines()[0]
        info = subprocess.run(["lsblk", "-dno", "TRAN,RM,HOTPLUG", "/dev/" + disk], capture_output=True, text=True).stdout.split()
        usb = bool(info) and (info[0] == "usb" or "1" in info[1:])
    except Exception:
        pass
old = next((p for p in ps if p.get("id") == pid), {})
new = {**old, "id": pid, "kind": kind, "name": old.get("name") or name, "repo": repo, "usb": usb if kind == "drive" else False,
       "added": old.get("added") or time.strftime("%Y-%m-%dT%H:%M:%S")}
if kind == "drive": new["mount"] = mount
else: new.update({"provider": provider, "remote": remote})
ps = [p for p in ps if p.get("id") != pid] + [new]
with open(path + ".tmp", "w") as f:
    json.dump(ps, f, indent=1)
os.chmod(path + ".tmp", 0o600)
os.replace(path + ".tmp", path)
PY
}
has_cloud(){ sudo python3 -c 'import json,sys;sys.exit(0 if any(p.get("kind")=="cloud" for p in json.load(open(sys.argv[1]))) else 1)' "$CONF/places.json" 2>/dev/null; }
has_place(){ sudo python3 -c 'import json,sys;sys.exit(0 if any(p.get("id")==sys.argv[2] for p in json.load(open(sys.argv[1]))) else 1)' "$CONF/places.json" "$1" 2>/dev/null; }
sudo test -f "$CONF/places.json" || echo '[]' | sudo tee "$CONF/places.json" >/dev/null
sudo chmod 600 "$CONF/places.json"
# from older versions: the one backup drive and Koofr become backup places
if [ -n "${BACKUP_DIR:-}" ] && sudo test -f "$BACKUP_DIR/mythstead-restic/config" && ! has_place hdd; then
  ensure_place hdd drive "Backup drive" "$BACKUP_DIR/mythstead-restic" "$BACKUP_DIR" "" ""
fi
if [ "$KOOFR_ENABLED" = 1 ] && ! has_place koofr; then
  ensure_place koofr cloud "Koofr" "rclone:koofr:mythstead-backup" "" koofr koofr
fi

# An update only needs the new command and the places list: no questions, no first backup
if [ "${1:-}" = --refresh ]; then
  if by_installer; then echo "  ✓ Up to date (your backup places, password and sign-ins are unchanged)"
  else say "Backups updated (your places, password and sign-ins are unchanged)"; fi
  exit 0
fi

# ---------------------------------------------------------------- 4. a backup drive (if one was chosen)
say "Backup drive"
if [ -z "${BACKUP_DIR:-}" ]; then
  echo "  No backup drive chosen here. Add a USB drive or hard drive any time in Olympus › Settings › Backups."
elif [ -d "$BACKUP_DIR" ] && { mountpoint -q "$BACKUP_DIR" || [ "$(stat -c %d "$BACKUP_DIR")" != "$(stat -c %d /)" ]; }; then
  if ! sudo test -f "$BACKUP_DIR/mythstead-restic/config"; then
    sudo mkdir -p "$BACKUP_DIR"
    sudo RESTIC_PASSWORD_FILE="$CONF/restic-pass" /usr/local/bin/restic -r "$BACKUP_DIR/mythstead-restic" init
  else echo "Already set up."; fi
  ensure_place hdd drive "Backup drive" "$BACKUP_DIR/mythstead-restic" "$BACKUP_DIR" "" ""
else
  echo "  ⚠ $BACKUP_DIR isn't on a separate drive (or isn't plugged in). Plug it in and run this again,"
  echo "  or add a drive later in Olympus › Settings › Backups."
fi

# ---------------------------------------------------------------- 5. a cloud copy (optional)
say "A cloud copy (optional)"
if has_cloud; then
  echo "  Already has a cloud. Add or change clouds in Olympus › Settings › Backups."
else
  echo "  A copy in a cloud keeps your backups safe if something happens to the house. Any cloud works: add it"
  echo "  in Olympus › Settings › Backups. Koofr is a good free choice (10 GB, in the EU), and can be set up here:"
  echo "  1. Make a free account at https://koofr.eu"
  echo "  2. In Koofr: Preferences → Password → App passwords → generate one called mythstead-backup"
  if [ -n "${MYTHSTEAD_GUIDED:-}" ]; then [ -n "${MS_KOOFR_EMAIL:-}" ] && yn=y || yn=n
  else read -rp "  Set up Koofr now? [y/N] " yn </dev/tty; fi
  if [[ "$yn" =~ ^[Yy] ]]; then
    if [ -n "${MYTHSTEAD_GUIDED:-}" ]; then KEMAIL=$MS_KOOFR_EMAIL; KPASS=${MS_KOOFR_PASS:-}
    else
      printf '  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "Your Koofr email and password (your account's, not the app password)."
      read -rp "  Koofr email: " KEMAIL </dev/tty
      read -rsp "  Koofr app password (hidden as you type): " KPASS </dev/tty; echo
    fi
    out=$(printf '%s\n' "$KPASS" | sudo /usr/local/bin/mythstead-backup add-cloud koofr "$KEMAIL")
    unset KPASS
    if echo "$out" | grep -q '"ok": *true'; then echo "  ✓ Koofr added"
    else echo "  ✗ $(echo "$out" | python3 -c 'import json,sys;print(json.load(sys.stdin).get("error","Koofr could not be added"))' 2>/dev/null)"
      echo "  Try again in Olympus › Settings › Backups."; fi
  else
    echo "  Skipped. Add a cloud any time in Olympus › Settings › Backups."
  fi
fi

# ---------------------------------------------------------------- 6. nightly timer
say "Scheduling it for 3am every night (or at the next start-up if the PC was off)"
sudo tee /etc/systemd/system/mythstead-backup.service >/dev/null <<'EOF'
[Unit]
Description=Mythstead backup (restic, to every backup place)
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
sudo systemctl enable --now mythstead-backup.timer >/dev/null 2>&1 || echo "  ⚠ The nightly timer didn't switch on. Try:  sudo systemctl enable --now mythstead-backup.timer"
systemctl list-timers mythstead-backup.timer --no-pager 2>/dev/null | head -2 | chatter || true

# ---------------------------------------------------------------- 7. first run + test
if [ "$(sudo python3 -c 'import json;print(len(json.load(open("/etc/mythstead-backup/places.json"))))')" = 0 ]; then
  echo "  ⚠ No backup place yet, so nothing is backed up. Add a USB drive, hard drive or cloud in Olympus › Settings › Backups."
else
say "Running the first backup now"
sudo /usr/local/bin/mythstead-backup backup || true
fi
if sudo /usr/local/bin/mythstead-backup list 2>/dev/null | grep -qE '^[0-9a-f]{8} '; then   # a real snapshot, not a message
  say "Test restore"
  sudo /usr/local/bin/mythstead-backup test || true
fi

if [ $NEW_PASS = 1 ] && [ -n "${MYTHSTEAD_GUIDED:-}" ] && [ -n "${MYTHSTEAD_KIT:-}" ]; then
  ( umask 077; printf '%s\t%s\n' "Backup password (needed to restore if this PC dies)" "$(sudo cat "$CONF/restic-pass")" >> "$MYTHSTEAD_KIT" )
  sudo touch "$CONF/.password-shown"
elif [ $NEW_PASS = 1 ]; then
  # straight to the screen: the installer copies everything else into its log, and the password must never be in there
  OUTDEV=/dev/stdout; { : >/dev/tty; } 2>/dev/null && OUTDEV=/dev/tty
  {
  printf '\n  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "Your backup password. It's on this PC too, but if the PC dies, you need it:"
  PW=$(sudo cat "$CONF/restic-pass"); LINE=$(printf '─%.0s' $(seq 1 $(( ${#PW} + 4 ))))
  printf '     \033[1;33m┌%s┐\n     │  %s  │\n     └%s┘\033[0m\n' "$LINE" "$PW" "$LINE"; unset PW
  echo "     Keep it with your cloud login, if you use one. Never send it to anyone, and never type it into a website or chat."
  echo "     Show it again later with:  sudo cat $CONF/restic-pass"
  } >"$OUTDEV"
  sudo touch "$CONF/.password-shown"
  echo
  read -rp "     Press Enter once it's written down. " _ </dev/tty || true
fi
by_installer || say "Done. Manage backup places in Olympus › Settings › Backups. Handy commands: mythstead backup | mythstead backup places | mythstead backup test"

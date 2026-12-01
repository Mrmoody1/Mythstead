#!/usr/bin/env bash
# ┌──────────────────────────────────────────────────────────────┐
# │  Mythstead installer: your own Olympus at home                 │
# │  Run from the unzipped download, as yourself (not sudo):     │
# │      bash install.sh                                         │
# │  Safe to run again: it keeps your settings and data.         │
# └──────────────────────────────────────────────────────────────┘
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
. "$SRC/mythstead.conf"
DEST="$HOME/mythstead"                 # where Mythstead lives once installed
SDIR="$HOME/.mythstead"; SETTINGS="$SDIR/settings.env"
LOG="$SDIR/install.log"
TTY="${MYTHSTEAD_TTY:-/dev/tty}"      # where answers come from (a file, for automated tests)
# Guided mode: the setup page (Windows, or a browser on Linux) answers the questions through a private file,
# and reads progress from lines starting with ## on the output. Nothing is asked in a terminal.
GUIDED="${MYTHSTEAD_GUIDED:-}"
KIT="$SDIR/kit-pending.txt"                       # secrets to show once on the setup page's emergency kit, then deleted
if [ -n "$GUIDED" ]; then
  [ -f "${MYTHSTEAD_ANSWERS:-}" ] || { echo "##ERROR No answers file"; exit 1; }
  set -a; . "$MYTHSTEAD_ANSWERS"; set +a; rm -f "$MYTHSTEAD_ANSWERS"
  TTY=/dev/null
fi
event(){ [ -n "$GUIDED" ] && printf '##%s\n' "$*"; return 0; }
kit_add(){ # label value: only in guided mode; the page shows it once and deletes the file
  [ -n "$GUIDED" ] || return 0
  ( umask 077; printf '%s\t%s\n' "$1" "$2" >> "$KIT" ); }

# ---------- look ----------
C=$'\033[38;2;224;128;95m'; B=$'\033[1m'; D=$'\033[2m'; R=$'\033[0m'
say(){ printf '\n%s▸ %s%s\n' "$C" "$*" "$R"; [ -n "${GUIDED:-}" ] && printf '##STEP %s\n' "$*"; return 0; }
Y=$'\033[1;33m'; WDL=$'\033[30;43m'   # yellow = goes on your emergency kit
# the four parts of setup, so it's clear how far along it is
PARTS=4
part(){ # number title what-happens
  local line; line=$(printf '━%.0s' $(seq 1 $(( 52 - ${#2} ))))
  printf '\n\n  %s━━ Part %s of %s · %s %s%s\n' "$C$B" "$1" "$PARTS" "$2" "$line" "$R"
  [ -n "${3:-}" ] && printf '  %s%s%s\n' "$D" "$3" "$R"
  return 0
}
wd(){ printf '\n  %s ✎ WRITE THIS DOWN %s %s%s%s\n' "$WDL" "$R" "$Y" "$*" "$R"; }
wdbox(){ local w=$(( ${#1} + 4 )); printf '     %s┌%s┐\n     │  %s  │\n     └%s┘%s\n' "$Y" "$(printf '─%.0s' $(seq 1 $w))" "$1" "$(printf '─%.0s' $(seq 1 $w))" "$R"; }
ok(){ printf '  %s✓%s %s\n' "$C" "$R" "$*"; }
warn(){ printf '  ⚠ %s\n' "$*"; }
die(){ printf '\n  ✗ %s\n\n' "$*"; exit 1; }
# anything that stops the installer without its own message still says where, so it can be fixed
trap 'rc=$?; printf "\n  ✗ Setup stopped unexpectedly (step at line %s, code %s). Details: %s\n    To send us a report:  python3 %s/tools/report.py   (see REPORTING-A-PROBLEM.md)\n\n" "$LINENO" "$rc" "$LOG" "$SRC"' ERR
flush(){ while read -r -t 0.05 -n 256 _ <&3 2>/dev/null; do :; done; }   # forget keys pressed while it was busy
ask_yn(){ # question default(Y/N)
  local a; flush; read -rp "  $1 [$( [ "$2" = Y ] && echo Y/n || echo y/N )] " a <&3; a=${a:-$2}; [[ "$a" =~ ^[Yy] ]]; }
ask(){ local a; flush; read -rp "  $1 [$2] " a <&3; echo "${a:-$2}"; }
# ask_path question default allow_empty(0/1): keeps asking until it gets a full folder path
ask_path(){
  local q=$1 def=$2 empty=${3:-0} a hint
  [[ "$def" == /* || ( -z "$def" && $empty = 1 ) ]] || def=$4
  if [ -n "$def" ]; then hint="press Enter for $def"; else hint="press Enter to skip"; fi
  while :; do
    flush; read -rp "  $q ($hint): " a <&3
    [[ "${a,,}" =~ ^(y|yes)$ ]] && a=""          # "y" means: yes, the suggested one
    a=${a:-$def}; a=${a/#\~/$HOME}; a=${a%/}
    if [ -z "$a" ] && [ "$empty" = 1 ]; then echo ""; return; fi
    if [[ "$a" == /* ]]; then echo "$a"; return; fi
    echo "  That needs to be a folder path starting with / (for example /srv/media), not \"$a\"." >&2
  done
}
port_used(){ ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$1\$" || ! python3 -c 'import socket,sys; s=socket.socket(); s.bind(("0.0.0.0", int(sys.argv[1])))' "$1" 2>/dev/null; }   # also sees a port Windows holds (WSL)
free_port(){ local p=$1; while port_used "$p"; do p=$((p + 1)); done; echo "$p"; }
setting(){ # name default: existing value from settings.env, else default
  local v; v=$(grep -E "^$1=" "$SETTINGS" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d '"') || true; echo "${v:-$2}"; }

exec 3<"$TTY"
[ -n "$GUIDED" ] || clear || true
cat <<EOF

  ${C}${B}${PRODUCT_NAME}${R}  ${D}${PRODUCT_TAGLINE} · v${MYTHSTEAD_VERSION}${R}

  This sets up your own music, films, money and password apps on this PC,
  with ${HOME_NAME} as the home screen, reachable from your phone anywhere.

  It installs free open-source apps from their official sources
  (Navidrome, Jellyfin, Vaultwarden, Ghostfolio, ntfy, Tailscale, Docker)
  and changes some system settings. Read CREDITS.md and LICENSE.txt first.

EOF
[ -n "$GUIDED" ] || ask_yn "Carry on?" Y || exit 0

# ---------- 1. checks ----------
if [ -f "$SRC/UPDATE_ONLY" ] && [ ! -f "$SETTINGS" ]; then
  die "This is an update for a Mythstead that's already installed, and there isn't one on this PC yet.
    To install Mythstead for the first time, use the full download from the Shop: ${SUPPORT_URL:-your Patreon}"
fi
part 1 "Getting this PC ready" "Checks this PC, then adds Docker and Tailscale. A few minutes."
say "Checking this PC"
[ "$(id -u)" != 0 ] || die "Run this as yourself, not with sudo. It will ask for your password when it needs it."
OS_IDS=$(. /etc/os-release; echo " ${ID:-} ${ID_LIKE:-} "); OS_NAME=$(. /etc/os-release; echo "${PRETTY_NAME:-unknown}")
[[ "$OS_IDS" =~ (ubuntu|debian) ]] || die "Mythstead needs Ubuntu, Linux Mint or Debian (this is $OS_NAME)."
ARCH=$(dpkg --print-architecture); [[ "$ARCH" =~ ^(amd64|arm64)$ ]] || die "Mythstead needs a 64-bit PC (this is $ARCH)."
command -v systemctl >/dev/null || die "Mythstead needs systemd."
FREE_GB=$(df -BG --output=avail "$HOME" | tail -1 | tr -dc 0-9); [ "${FREE_GB:-0}" -ge 10 ] || die "Needs at least 10 GB free (you have ${FREE_GB} GB)."
RAM_GB=$(awk '/MemTotal/ {printf "%d", $2/1024/1024 + 0.5}' /proc/meminfo); CORES=$(nproc 2>/dev/null || echo 1)
ok "$OS_NAME, ${ARCH}, ${FREE_GB} GB free, ${RAM_GB} GB memory, ${CORES} processor cores"
[ "${RAM_GB:-0}" -ge 3 ] || die "Mythstead needs at least 4 GB of memory (this PC has ${RAM_GB} GB)."
[ "${RAM_GB:-0}" -ge 4 ] || warn "This PC has ${RAM_GB} GB of memory: pick a few apps, not all of them (8 GB is comfortable)."
[ "${CORES:-1}" -ge 2 ] || warn "Only one processor core: films may stutter when they need converting for a phone."
# On Windows, Mythstead runs inside WSL; the real PC's health comes from Windows (health.ps1 in %ProgramData%\Mythstead)
IS_WSL=0; WIN_HEALTH=""
if grep -qi microsoft /proc/sys/kernel/osrelease 2>/dev/null; then
  IS_WSL=1
  PD=$(/mnt/c/Windows/System32/cmd.exe /c "echo %ProgramData%" 2>/dev/null | tr -d '\r' || true)
  if [[ "$PD" =~ ^[A-Za-z]:\\ ]]; then DL=${PD:0:1}; WIN_HEALTH="/mnt/${DL,,}${PD:2}"; else WIN_HEALTH="/mnt/c/ProgramData"; fi
  WIN_HEALTH="${WIN_HEALTH//\\//}/Mythstead/health"
  ok "Windows (WSL): this PC's health is read from Windows"
fi
if ! id -nG | grep -qwE 'sudo|wheel|admin' && ! sudo -n true 2>/dev/null; then
  die "Your account isn't allowed to install software yet (common on Debian when a root password was set).
    Fix it once, then run this again:
      1. Run:  su -        and type the ROOT password (the one you chose for 'root' while installing)
      2. Run:  usermod -aG sudo $USER
      3. Run:  exit        then log out of the desktop and back in (or restart)"
fi
if [ -n "$GUIDED" ]; then sudo -n true 2>/dev/null || die "Setup can't install software on this PC (no sudo)."
else sudo -v || die "Mythstead needs your password for installing."; fi
mkdir -p "$SDIR"; touch "$LOG"; chmod 700 "$SDIR"; rm -f "$KIT"

say "Installing the basics (curl, python3, rsync, qrencode)"
# Ubuntu's servers are sometimes mid-update ("Mirror sync in progress"): try again, then carry on with what's there
if ! sudo apt-get update -qq >>"$LOG" 2>&1; then
  echo "  Ubuntu's download servers are busy; trying again in 20 seconds…"; sleep 20
  sudo apt-get update -qq >>"$LOG" 2>&1 || echo "  Still busy, so using the package list this PC already has."
fi
sudo apt-get install -y -qq curl ca-certificates python3 rsync qrencode iproute2 unzip >>"$LOG" 2>&1 || die "apt couldn't install the basics. See $LOG"
# a server: always on, no screen (not Windows' own Linux, which has no desktop either but runs on a desktop PC)
is_server(){ [ "$(systemctl get-default 2>/dev/null)" = multi-user.target ] && ! grep -qi microsoft /proc/version 2>/dev/null; }
# a server with no desktop (a mini PC, say) is meant to be on all the time: it must never go to sleep
if is_server && [ "$(systemctl is-enabled suspend.target 2>/dev/null)" != masked ]; then
  sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target >>"$LOG" 2>&1 || true
fi
ok "Done"

# (dockerd, not just docker: Docker Desktop can put its own docker command here, without the Docker that runs the apps)
if ! command -v dockerd >/dev/null || ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  say "Installing Docker (runs the password and money apps)"
  sudo apt-get install -y -qq docker.io docker-compose-v2 >>"$LOG" 2>&1 \
    || sudo apt-get install -y -qq docker.io docker-compose-plugin >>"$LOG" 2>&1 \
    || { sudo apt-get install -y -qq docker.io docker-compose >>"$LOG" 2>&1 && docker compose version >/dev/null 2>&1; } \
    || { echo "  Using Docker's own installer instead (Debian and Raspberry Pi OS)…"; curl -fsSL https://get.docker.com | sudo sh >>"$LOG" 2>&1; } \
    || die "Couldn't install Docker. See $LOG"
  sudo systemctl enable --now docker >>"$LOG" 2>&1
fi
# Docker for you without sudo (from your next login); the setups themselves use sudo for Docker, so they don't wait for it
ME=$(id -un)
getent group docker | grep -qE "[:,]$ME(,|$)" || sudo usermod -aG docker "$ME"
dockersh(){ bash -c "$1"; }                                       # (was "sg docker", which could wait on a hidden password)
# Windows: Mythstead's Docker gets its own private connection, so Docker Desktop (if it's ever installed) can't take it over
if [ "$IS_WSL" = 1 ]; then
  sudo bash "$SRC/tools/docker-own-socket.sh" "$ME" >>"$LOG" 2>&1 || die "Couldn't give Docker its own connection. See $LOG"
fi
# if the docker command still reaches Docker Desktop, say so rather than set the apps up in the wrong Docker
if [ "$IS_WSL" = 1 ] && DD=$(bash "$SRC/tools/docker-desktop-check.sh"); then
  echo "Docker Desktop found: $DD" >>"$LOG"
  die "Docker Desktop has taken over Mythstead's Docker (its WSL integration is on for Mythstead), and Mythstead needs its own.
    In Docker Desktop: Settings › Resources › WSL integration, switch off Mythstead (and ‘Enable integration with my default WSL distro’ if it's on), click Apply, then run Mythstead Setup again.
    (If Docker Desktop says the integration with 'Mythstead' unexpectedly stopped, choose Skip WSL distro integration.)"
fi
ok "Docker $(docker --version 2>/dev/null | grep -oP '[0-9.]+' | head -1)"

if ! command -v tailscale >/dev/null; then
  say "Installing Tailscale (lets your phone reach this PC from anywhere, free)"
  curl -fsSL https://tailscale.com/install.sh | sh >>"$LOG" 2>&1 || die "Tailscale didn't install. See $LOG"
fi
if ! tailscale status >/dev/null 2>&1; then
  say "Sign in to Tailscale"
  if [ -n "$GUIDED" ]; then
    # the page shows the sign-in link as a button, then this carries on by itself once you've signed in
    rm -f "$SDIR/ts-up.log"; (sudo tailscale up > "$SDIR/ts-up.log" 2>&1 &)
    URL=""; for _ in $(seq 1 60); do URL=$(grep -oE 'https://login\.tailscale\.com/[^ ]+' "$SDIR/ts-up.log" 2>/dev/null | head -1 || true); [ -n "$URL" ] && break; sleep 1; done
    [ -n "$URL" ] || die "Tailscale didn't give a sign-in link. See $LOG"
    event "TAILSCALE_LOGIN $URL"
    for _ in $(seq 1 900); do tailscale status >/dev/null 2>&1 && break; sleep 2; done
    tailscale status >/dev/null 2>&1 || die "Tailscale sign-in wasn't finished within 30 minutes. Run the setup again to carry on."
    event "TAILSCALE_OK"
  else
    echo "  A link will appear. Open it, sign in (free account), then come back here."
    sudo tailscale up
  fi
fi
TS_HOST=$(tailscale status --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
ok "Tailscale: $TS_HOST"
# Phone addresses need Tailscale's HTTPS certificates, which are off on a new Tailscale account
https_on(){ tailscale status --json 2>/dev/null | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("CertDomains") else 1)'; }
if ! https_on && [ -n "$GUIDED" ]; then
  say "One switch in Tailscale, so your phone gets secure (https) addresses"
  event "HTTPS_NEEDED"
  rm -f "$SDIR/skip-https"
  for _ in $(seq 1 300); do https_on && break; [ -f "$SDIR/skip-https" ] && break; sleep 2; done
  rm -f "$SDIR/skip-https"
  https_on && { ok "HTTPS is on"; event "HTTPS_OK"; } || warn "HTTPS is still off. Phone addresses can be fixed later from Olympus (it shows a Fix it box)."
elif ! https_on; then
  say "One switch in Tailscale, so your phone gets secure (https) addresses"
  echo "  1. Open https://login.tailscale.com/admin/dns"
  echo "  2. Make sure MagicDNS is on, then at the bottom, under HTTPS Certificates, click Enable."
  for _ in 1 2 3; do
    flush; read -rp "  Press Enter when that's done " _ <&3 || true
    for _ in $(seq 1 30); do https_on && break; sleep 2; done
    https_on && break
    echo "  Not on yet (it can take a few seconds). Check the page, then press Enter again."
  done
  https_on && ok "HTTPS is on" || warn "HTTPS still looks off. Mythstead works on this PC; phone addresses start working once it's on (then run: bash install.sh again)."
fi

# ---------- 2. questions ----------
BEFORE_APPS=$(setting MYTHSTEAD_APPS "")     # what was here before this run (empty on a first install)
REMOVED_APPS=$(setting MYTHSTEAD_REMOVED_APPS "")   # what "mythstead uninstall" took away (their data was kept)
was_removed(){ [[ ",$REMOVED_APPS," == *",$1,"* ]]; }
part 2 "Your choices" "Which apps, where your files go, and your account. Nothing is installed until you've answered."
WANT=(); EXTRA=()
if [ -n "$GUIDED" ]; then
  IFS=, read -ra WANT <<<"${MS_APPS:-}"; IFS=, read -ra EXTRA <<<"${MS_EXTRAS:-}"
  DO_BACKUP=${MS_BACKUP:-1}
  DO_ECHO=${MS_ECHO:-1}; DO_INVEST=${MS_INVEST:-1}
  had(){ [[ ",$(setting MYTHSTEAD_APPS ""),"  == *",$1,"* ]]; }
  EXTRA=($(for a in "${EXTRA[@]}"; do had "$a" || echo "$a"; done))
else
say "Which apps do you want? (Y = yes, N = no. You can add any of them later with: mythstead add)"
had(){ [[ ",$(setting MYTHSTEAD_APPS ""),"  == *",$1,"* ]]; }
echo "  ${D}The main apps:${R}"
ask_yn "${MUSIC_NAME}: your music home, for every song you own (with Echo voice control)" Y && WANT+=(apollo)
ask_yn "${FILMS_NAME}: your movie home, for your films and shows (with Echo voice control)" Y && WANT+=(phantasos)
ask_yn "${PASSWORDS_NAME}: password manager (works with the Bitwarden apps)" Y && WANT+=(cerberus)
ask_yn "${MONEY_NAME}: your budget: spending, bills and bank statements" Y && WANT+=(chrysos)
BIG=$([ "${RAM_GB:-0}" -ge 8 ] && echo Y || echo N)
DO_INVEST=0
if [[ " ${WANT[*]} " =~ " chrysos " ]]; then
  if sudo test -f /opt/chrysos/docker-compose.yml; then DO_INVEST=1
  else ask_yn "  …and investments too? (ISAs and shares, synced from Trading 212; about 700 MB of memory)" "$BIG" && DO_INVEST=1; fi
fi
DO_ECHO=0
if [[ " ${WANT[*]} " =~ (apollo|phantasos) ]]; then
  if systemctl cat echo.service >/dev/null 2>&1; then DO_ECHO=1
  else ask_yn "Echo: voice control for music and films (\"play some Oasis\"; about 1 GB of memory)" "$BIG" && DO_ECHO=1; fi
fi
echo "  ${D}Extras:${R}"
extra(){ # key, question, heavy(0/1)
  if had "$1"; then ok "$2 (installed)"; return 0; fi
  local q=$2 def=N
  was_removed "$1" && { q="$q (you had it before: its data is kept)"; def=Y; }
  if [ "$3" = 1 ] && [ "${RAM_GB:-0}" -lt 8 ]; then q="$q (needs 8 GB of memory; this PC has ${RAM_GB} GB)"; fi
  if ask_yn "$q" "$def"; then EXTRA+=("$1"); fi
  return 0
}
extra mnemosyne "Mnemosyne: your photo home: your phone's photos backed up to this PC" 1
extra clio      "Clio: audiobooks, e-books and podcasts, with a reader and sleep timer" 0
extra aegis     "Aegis: blocks ads and trackers on your phone, wherever you are" 0
extra athena    "Athena: letters, bills and scans, searchable by any word" 0
extra hermes    "Hermes: your file home: your own Drive, synced to your phone and computers" 1
extra hestia    "Hestia: smart home: lights, plugs and heating in one place" 0
echo "  ${D}Keeping it safe:${R}"
DO_BACKUP=0; ask_yn "Nightly encrypted backups (to a USB drive, a hard drive and/or a cloud)" Y && DO_BACKUP=1
fi
[ ${#WANT[@]} -gt 0 ] || [ ${#EXTRA[@]} -gt 0 ] || die "Nothing chosen. Run again and pick at least one app."
# about how much memory the chosen apps use (MB, typical when in use), next to what this PC has
mem_of(){ case "$1" in apollo) echo 200;; phantasos) echo 600;; cerberus) echo 60;; chrysos) echo 80;; invest) echo 700;; echo) echo 1000;;
  mnemosyne) echo 2500;; clio) echo 250;; aegis) echo 60;; athena) echo 150;; hermes) echo 900;; hestia) echo 500;; *) echo 0;; esac; }
NEED_MB=400   # Olympus, Iris, Talos, phone alerts, backups
for a in "${WANT[*]}" "${EXTRA[*]}"; do for x in $a; do NEED_MB=$((NEED_MB + $(mem_of "$x"))); done; done
for a in $(had mnemosyne && echo mnemosyne) $(had clio && echo clio) $(had aegis && echo aegis) $(had athena && echo athena) $(had hermes && echo hermes) $(had hestia && echo hestia); do
  [[ " ${EXTRA[*]} " == *" $a "* ]] || NEED_MB=$((NEED_MB + $(mem_of "$a")))
done
[ "${DO_INVEST:-0}" = 1 ] && NEED_MB=$((NEED_MB + 700)); [ "${DO_ECHO:-0}" = 1 ] && NEED_MB=$((NEED_MB + 1000))
NEED_GB=$(( (NEED_MB + 1500 + 1023) / 1024 ))     # plus the system itself
if [ "${RAM_GB:-0}" -gt 0 ]; then
  if [ "$NEED_GB" -gt "$RAM_GB" ]; then warn "These apps need about ${NEED_GB} GB of memory; this PC has ${RAM_GB} GB. They'll run, but slowly. Fewer apps, or more memory, is better."
  else ok "These apps use about ${NEED_GB} GB of memory (this PC has ${RAM_GB} GB)"; fi
fi
if [[ ! " ${WANT[*]} " =~ (apollo|phantasos) ]]; then
  warn "${HOME_NAME} signs in with your music or films account, so it's skipped without ${MUSIC_NAME} or ${FILMS_NAME}."
fi

MEDIA_DIR=$(setting MEDIA_DIR /srv/media)
if [[ " ${WANT[*]} ${EXTRA[*]} " =~ (apollo|phantasos|mnemosyne|clio|athena|hermes) ]]; then
  if [ -n "$GUIDED" ]; then MEDIA_DIR=${MS_MEDIA:-$MEDIA_DIR}
  else MEDIA_DIR=$(ask_path "Folder for your music, films and other files" "$MEDIA_DIR" 0 /srv/media); fi
fi

# ---------- one account for everything ----------
# Music, films, budget and the extras all get the same username and password, made for you below.
ACCOUNT_USER=$(setting ACCOUNT_USER "")
NEED_ACCOUNT=0
[ -z "$ACCOUNT_USER" ] && [[ " ${WANT[*]} " =~ (apollo|phantasos|chrysos) ]] && NEED_ACCOUNT=1
for a in clio hermes; do [[ " ${EXTRA[*]} " =~ " $a " ]] && ! was_removed "$a" && NEED_ACCOUNT=1; done   # kept ones have theirs
if [ $NEED_ACCOUNT = 1 ] && [ -n "$GUIDED" ]; then
  MYTHSTEAD_USER=${MS_USER:-}; MYTHSTEAD_PASS=${MS_PASS:-}
  if [ -n "$ACCOUNT_USER" ] && [ -z "$MYTHSTEAD_PASS" ]; then
    # run again with the account already made: the page doesn't ask for it, and the apps already have it
    MYTHSTEAD_USER=$ACCOUNT_USER
  else
    [ -n "$MYTHSTEAD_USER" ] && [ ${#MYTHSTEAD_PASS} -ge 8 ] || die "The account needs a username and a password of at least 8 characters."
  fi
  ACCOUNT_USER=$MYTHSTEAD_USER
elif [ $NEED_ACCOUNT = 1 ]; then
  say "Your account"
  if [ -n "$ACCOUNT_USER" ]; then
    echo "  The new apps use your ${PRODUCT_NAME} account ($ACCOUNT_USER). Type its password, so they can be set up with it."
    MYTHSTEAD_USER=$ACCOUNT_USER
  else
    echo "  One username and password for your music, films, budget and the extras, and for signing in to"
    echo "  ${HOME_NAME}. (Your password manager, ${PASSWORDS_NAME}, gets its own master password later. Make that one different.)"
    wd "The username and password you choose now: your Mythstead account."
    MYTHSTEAD_USER=$(ask "Username" "${USER:-$(id -un)}")
  fi
  while :; do
    flush; read -rsp "  Password (at least 8 characters, hidden): " MYTHSTEAD_PASS <&3; echo
    flush; read -rsp "  Same password again: " P2 <&3; echo
    [ "$MYTHSTEAD_PASS" = "$P2" ] && [ ${#MYTHSTEAD_PASS} -ge 8 ] && break
    echo "  They didn't match, or it was shorter than 8 characters. Try again."
  done
  unset P2; ACCOUNT_USER=$MYTHSTEAD_USER
fi
# first-accounts USERNAME/PASSWORD go to the helper through the environment only, never to disk
acct(){
  [ -n "${MYTHSTEAD_PASS:-}" ] || return 0
  local out rc
  out=$(MYTHSTEAD_USER="$MYTHSTEAD_USER" MYTHSTEAD_PASS="$MYTHSTEAD_PASS" python3 "$DEST/tools/first-accounts.py" "$@" 2>&1) && rc=0 || rc=$?
  echo "first-accounts $1: $out (rc $rc)" >>"$LOG"
  if [ $rc = 0 ] || [ $rc = 3 ]; then ok "$out"; return 0; fi
  warn "$out"
  case $1 in   # so nobody is left without a way in
    navidrome) echo "    Make it yourself: open http://localhost:${PORT_NAVIDROME:-4533} and create the account there (same username and password)." ;;
    jellyfin)  echo "    Make it yourself: open http://localhost:${PORT_JELLYFIN:-8096}, create the account, and add a Movies library ($MEDIA_DIR/movies) and a Shows library ($MEDIA_DIR/shows)." ;;
  esac
  return 0
}

ODYSSEUS_URL=$(setting ODYSSEUS_URL "$ODYSSEUS_URL_DEFAULT"); ODYSSEUS_DIR=$(setting ODYSSEUS_DIR "")
HAVE_ODYSSEUS=0
if curl -fs -m 3 -o /dev/null "$ODYSSEUS_URL" 2>/dev/null; then
  HAVE_ODYSSEUS=1
  [ -n "$ODYSSEUS_DIR" ] || ODYSSEUS_DIR=$(docker inspect odysseus-odysseus-1 --format '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}' 2>/dev/null || true)
  ok "Found Odysseus at $ODYSSEUS_URL. ${HOME_NAME} will link to it."
elif [[ ",$(setting MYTHSTEAD_APPS ""),"  == *",odysseus,"* ]]; then
  HAVE_ODYSSEUS=1   # added before with  mythstead add-workspace; keep it even if it's off right now
  warn "Your AI workspace at $ODYSSEUS_URL isn't answering right now. ${HOME_NAME} keeps its tile."
fi

BACKUP_DIR=$(setting BACKUP_DIR "")
if [ $DO_BACKUP = 1 ] && [ -n "$GUIDED" ]; then
  BACKUP_DIR=${MS_BACKUP_DIR:-$BACKUP_DIR}
elif [ $DO_BACKUP = 1 ]; then
  echo
  echo "  Backups can go to a folder on a second drive (internal or USB). Drives I can see:"
  DRIVES=$(lsblk -rno MOUNTPOINT,SIZE,LABEL 2>/dev/null | awk '$1 ~ /^\/(media|mnt|run\/media)/ {printf "     %s  (%s %s)\n", $1, $2, $3}' || true)
  echo "${DRIVES:-     (none found. A drive shows here once it is formatted and opened in the Files app. Or skip this and add one later in ${HOME_NAME} › Settings › Backups.)}"
  BACKUP_DIR=$(ask_path "Folder for backups, or leave empty for cloud only" "$BACKUP_DIR" 1 "")
fi

# ---------- 3. settings ----------
say "Saving settings"
# each app gets its own port: the one it already has, else the first free one that no other app has been given
TAKEN=" "
pick(){ # VAR SETTING DEFAULT
  local v; v=$(setting "$2" "")
  if [ -z "$v" ] || [[ "$TAKEN" == *" $v "* ]]; then
    v=$3; while port_used "$v" || [[ "$TAKEN" == *" $v "* ]]; do v=$((v + 1)); done
  fi
  TAKEN="$TAKEN$v "; printf -v "$1" '%s' "$v"
}
pick P_OLY PORT_OLYMPUS "$PORT_OLYMPUS"
pick P_APO PORT_APOLLO "$PORT_APOLLO"
pick P_PHA PORT_PHANTASOS "$PORT_PHANTASOS"
pick P_CER PORT_CERBERUS "$PORT_CERBERUS"
pick P_BUD PORT_BUDGET "$PORT_BUDGET"
pick P_INV PORT_INVESTMENTS "$PORT_INVESTMENTS"
pick P_ECHO PORT_ECHO "$PORT_ECHO"
TOPIC=$(setting NTFY_TOPIC "mythstead-$(head -c 6 /dev/urandom | od -An -tx1 | tr -d ' \n')")   # private: only you know it
APPS_LIST=$(IFS=,; echo "${WANT[*]}")$( [ $HAVE_ODYSSEUS = 1 ] && echo ",odysseus" || true )
# keep the extra apps added later with  mythstead add  (photos, books, …)
for x in mnemosyne:/opt/mnemosyne clio:/opt/clio aegis:/opt/AdGuardHome athena:/opt/athena hermes:/opt/hermes hestia:/opt/hestia; do
  a=${x%%:*}
  { [[ ",$(setting MYTHSTEAD_APPS ""),"  == *",$a,"* ]] || { [ -d "${x#*:}" ] && ! was_removed "$a"; }; } && [[ ",$APPS_LIST," != *",$a,"* ]] && APPS_LIST="$APPS_LIST,$a"
done

write_settings(){
local old; old=$(cat "$SETTINGS" 2>/dev/null || true)
cat > "$SETTINGS" <<EOF
# Mythstead settings, written by the installer. Safe to read; change with care, then:
#   sudo systemctl restart olympus
MYTHSTEAD_VERSION=$MYTHSTEAD_VERSION
PRODUCT_NAME="$PRODUCT_NAME"
SUPPORT_EMAIL=$SUPPORT_EMAIL
SUPPORT_URL=$SUPPORT_URL
LATEST_URL=$LATEST_URL
MYTHSTEAD_APPS=$APPS_LIST
MYTHSTEAD_REMOVED_APPS=
ACCOUNT_USER=$ACCOUNT_USER
MEDIA_DIR=$MEDIA_DIR
OLYMPUS_PORT=$P_OLY
PORT_OLYMPUS=$P_OLY
PORT_APOLLO=$P_APO
PORT_PHANTASOS=$P_PHA
PORT_CERBERUS=$P_CER
PORT_BUDGET=$P_BUD
PORT_INVESTMENTS=$P_INV
PORT_ECHO=$P_ECHO
PORT_NTFY=${PORT_NTFY_FINAL:-$(setting PORT_NTFY $PORT_NTFY)}
APOLLO_URL=http://127.0.0.1:$P_APO
PHANTASOS_URL=http://127.0.0.1:$P_PHA
CERBERUS_URL=http://127.0.0.1:$P_CER
BUDGET_URL=http://127.0.0.1:$P_BUD
INVESTMENTS_URL=http://127.0.0.1:$P_INV
NAVIDROME_URL=http://127.0.0.1:$PORT_NAVIDROME
JELLYFIN_URL=http://127.0.0.1:$PORT_JELLYFIN
ODYSSEUS_URL=$ODYSSEUS_URL
ODYSSEUS_DIR=$ODYSSEUS_DIR
ODYSSEUS_INFO=$ODYSSEUS_INFO
TS_HOST=$TS_HOST
TS_OLYMPUS=$TS_OLYMPUS
TS_APOLLO=$TS_APOLLO
TS_PHANTASOS=$TS_PHANTASOS
TS_CERBERUS=$TS_CERBERUS
TS_BUDGET=$TS_BUDGET
TS_INVESTMENTS=$TS_INVESTMENTS
TS_ODYSSEUS=$TS_ODYSSEUS
TS_NTFY=$TS_NTFY
NTFY_URL=${NTFY_URL_FINAL:-$(setting NTFY_URL http://127.0.0.1:$PORT_NTFY)}
NTFY_TOPIC=$TOPIC
NTFY_PHONE=${NTFY_PHONE_FINAL:-$(setting NTFY_PHONE "")}
BACKUP_DIR=$BACKUP_DIR
BACKUP_STATUS=/var/lib/mythstead-backup/status.json
CHRYSOS_CONF=$DEST/apps/olympus/chrysos.json
$( [ "$IS_WSL" = 1 ] && printf 'WIN_HEALTH=%s\nARGUS_DRIVES=%s/drives.json\nTALOS_REPORT=%s/talos.json\n' "$WIN_HEALTH" "$WIN_HEALTH" "$WIN_HEALTH" )
EOF
# keep what the apps saved themselves (Hermes's and Clio's ports, Chrysos's choices, …)
printf '%s\n' "$old" | python3 -c '
import re, sys
new = open(sys.argv[1]).read()
have = set(re.findall(r"^([A-Z_][A-Z0-9_]*)=", new, re.M))
extra = [l for l in sys.stdin.read().splitlines() if re.match(r"^[A-Z_][A-Z0-9_]*=", l) and l.split("=", 1)[0] not in have]
if extra:
    open(sys.argv[1], "a").write("\n".join(extra) + "\n")' "$SETTINGS"
chmod 600 "$SETTINGS"
}
write_settings
ok "$SETTINGS"

say "Copying ${PRODUCT_NAME} to $DEST"
if [ "$SRC" != "$DEST" ]; then
  mkdir -p "$DEST"
  rsync -a --delete --exclude 'apps/olympus/chrysos.json' --exclude '__pycache__' "$SRC/" "$DEST/"
fi
find "$DEST" -name '*.sh' -exec chmod +x {} +
ok "Done"

export MYTHSTEAD=1 MEDIA_DIR MYTHSTEAD_SETTINGS="$SETTINGS" MYTHSTEAD_LOG="$LOG"
set -a; . "$SETTINGS"; set +a
RESULT=$(mktemp)
run_app(){ # name, script
  say "Setting up $1"
  : > "$RESULT"
  MYTHSTEAD_RESULT="$RESULT" bash "$2" 2>&1 | tee -a "$LOG" || die "$1 didn't finish. See $LOG"
}

part 3 "Setting up your apps" "The long part: about 15-30 minutes, mostly downloading. A few apps ask a question on the way."
# ---------- 4. phone alerts ----------
say "Setting up phone alerts"
MYTHSTEAD_RESULT="$RESULT" bash "$DEST/apps/ntfy/setup.sh" 2>&1 | tee -a "$LOG"
NTFY_URL_FINAL=$(grep -oP '^NTFY_URL=\K.*' "$RESULT" || true); NTFY_PHONE_FINAL=$(grep -oP '^NTFY_PHONE=\K.*' "$RESULT" || true)
PORT_NTFY_FINAL=$(grep -oP '^PORT_NTFY=\K.*' "$RESULT" || true)
write_settings; set -a; . "$SETTINGS"; set +a

# ---------- 5. the apps ----------
if [[ " ${WANT[*]} " =~ " apollo " ]]; then
  APOLLO_PORT=$P_APO run_app "$MUSIC_NAME (music)" "$DEST/apps/apollo/setup.sh"
  acct navidrome "http://127.0.0.1:$PORT_NAVIDROME" || true
fi
if [[ " ${WANT[*]} " =~ " phantasos " ]]; then
  PHANTASOS_PORT=$P_PHA run_app "$FILMS_NAME (films)" "$DEST/apps/phantasos/setup.sh"
  acct jellyfin "http://127.0.0.1:$PORT_JELLYFIN" "$MEDIA_DIR" "$SDIR/jellyfin-key" || true
fi
if [[ " ${WANT[*]} " =~ " cerberus " ]]; then
  say "Setting up $PASSWORDS_NAME (passwords)"
  dockersh "bash '$DEST/apps/cerberus/setup.sh'" 2>&1 | tee -a "$LOG" || warn "$PASSWORDS_NAME didn't finish. See $LOG"
fi
if [[ " ${WANT[*]} " =~ " chrysos " ]]; then
  NEW_CHRYSOS=1; sudo test -d /opt/chrysos && NEW_CHRYSOS=0
  say "Setting up $MONEY_NAME (money)"
  AUTO=""; [ $NEW_CHRYSOS = 1 ] && [ -n "${MYTHSTEAD_PASS:-}" ] && AUTO=1
  MYTHSTEAD_AUTO=$AUTO CHRYSOS_NEW=$NEW_CHRYSOS CHRYSOS_INVESTMENTS=$DO_INVEST dockersh "bash '$DEST/apps/chrysos/setup.sh'" 2>&1 | tee -a "$LOG" || warn "$MONEY_NAME didn't finish. See $LOG"
  set -a; . "$SETTINGS"; set +a
  if [ $NEW_CHRYSOS = 1 ] && [ "$DO_INVEST" = 1 ]; then
    # Investments (Ghostfolio) logs in with a security token instead of a password: make it and show it once
    TOK=$(MYTHSTEAD_USER=x MYTHSTEAD_PASS=x python3 "$DEST/tools/first-accounts.py" ghostfolio "http://127.0.0.1:$P_INV" 2>&1 || true)
    if grep -q '^TOKEN ' <<<"$TOK"; then
      T1=$(grep -oP '^TOKEN \K.*' <<<"$TOK")
      if [ -n "$GUIDED" ]; then kit_add "${MONEY_NAME} Investments security token (how you sign in there)" "$T1"; T1=""; fi
    fi
    if [ -n "${T1:-}" ]; then
      wd "Your ${MONEY_NAME} Investments security token. It's how you sign in there, and it can't be shown again:"
      # long tokens are easier to copy in short groups, one line at a time
      printf '     %s' "$Y"; for ((i=0; i<${#T1}; i+=32)); do printf '%s\n     ' "$(sed 's/.\{8\}/& /g' <<<"${T1:i:32}")"; done; printf '%s\n' "$R"
      echo "     (The spaces are only there to make it easier to read: don't type them.)"
      unset T1
      flush; read -rp "     Press Enter once it's written down. " _ <&3 || true
      grep -v '^TOKEN ' <<<"$TOK" | sed 's/^/  /' || true
    elif ! grep -q '^TOKEN ' <<<"$TOK"; then
      warn "Investments: $TOK"
    fi
    unset TOK
  fi
fi
if [[ " ${WANT[*]} " =~ (apollo|phantasos) ]]; then
  run_app "$HOME_NAME (home screen)" "$DEST/apps/olympus/setup.sh"
fi
if [ "${DO_ECHO:-0}" = 1 ] && [[ " ${WANT[*]} " =~ " apollo " || " ${WANT[*]} " =~ " phantasos " ]]; then
  # voice control is a nice-to-have: if it can't be set up now, everything else carries on
  say "Setting up Echo (voice control for Olympus, Apollo and Phantasos)"
  PORT_ECHO=$P_ECHO PORT_ECHO_VOICE=${PORT_ECHO_VOICE:-8094} PORT_ECHO_KOKORO=${PORT_ECHO_KOKORO:-8092} NAVIDROME_URL=http://127.0.0.1:$PORT_NAVIDROME JELLYFIN_URL=http://127.0.0.1:$PORT_JELLYFIN bash "$DEST/apps/echo/setup.sh" 2>&1 | tee -a "$LOG" \
    || warn "Voice control didn't finish setting up. Run the setup again to carry on; everything else works without it."
fi

# ---------- 6. phone addresses ----------
say "Making the apps reachable on your phone (Tailscale https)"
serve(){ timeout 30 sudo tailscale serve --bg --https="$1" "$2" >>"$LOG" 2>&1 && ok "https://$TS_HOST$( [ "$1" = 443 ] || echo ":$1")" || warn "Couldn't set up https on port $1. Is HTTPS turned on in your Tailscale admin page (DNS → HTTPS Certificates)?"; }
[[ " ${WANT[*]} " =~ " apollo " ]]    && serve "$TS_APOLLO" "$P_APO"
[[ " ${WANT[*]} " =~ " phantasos " ]] && serve "$TS_PHANTASOS" "$P_PHA"
[[ " ${WANT[*]} " =~ (apollo|phantasos) ]] && serve "$TS_OLYMPUS" "$P_OLY"
[ $HAVE_ODYSSEUS = 1 ] && serve "$TS_ODYSSEUS" "$(echo "$ODYSSEUS_URL" | grep -oE '[0-9]+$')"

# ---------- 7. backups ----------
export MYTHSTEAD_GUIDED="$GUIDED" MYTHSTEAD_KIT="$KIT" MS_KOOFR_EMAIL="${MS_KOOFR_EMAIL:-}" MS_KOOFR_PASS="${MS_KOOFR_PASS:-}" MS_DRIVE_PASS="${MS_DRIVE_PASS:-}"
if [ $DO_BACKUP = 1 ]; then
  say "Setting up nightly backups"
  dockersh "bash '$DEST/backup/setup.sh'" 2>&1 | tee -a "$LOG" || warn "Backups didn't finish. Run again later:  bash $DEST/backup/setup.sh"
fi

# ---------- 8. the mythstead command ----------
say "Setting up the PC health, network and security checks (Argus, Iris and Talos)"
sudo install -m 755 "$DEST/tools/mythstead" /usr/local/bin/mythstead

# ---------- 8c. Argus: drive health (each drive's own SMART report, every 30 minutes) ----------
# (on Windows, Windows reads the drives instead: see WIN_HEALTH)
if [ "$IS_WSL" = 0 ]; then
sudo apt-get install -y -qq smartmontools >>"$LOG" 2>&1 || true
sudo install -m 755 "$DEST/tools/argus-health.sh" /usr/local/bin/argus-health
sudo tee /etc/systemd/system/argus-health.service >/dev/null <<'UNIT'
[Unit]
Description=Argus: read each drive's health report for Olympus
[Service]
Type=oneshot
ExecStart=/usr/local/bin/argus-health
UNIT
sudo tee /etc/systemd/system/argus-health.timer >/dev/null <<'UNIT'
[Unit]
Description=Check drive health every 30 minutes
[Timer]
OnBootSec=2min
OnUnitActiveSec=30min
[Install]
WantedBy=timers.target
UNIT
sudo systemctl daemon-reload && sudo systemctl enable --now argus-health.timer >>"$LOG" 2>&1 && sudo systemctl start argus-health.service >>"$LOG" 2>&1 || true
fi

# ---------- Iris: checks your home network every 5 minutes ----------
sudo apt-get install -y -qq arp-scan iputils-tracepath iputils-ping iw avahi-utils >>"$LOG" 2>&1 || sudo apt-get install -y -qq arp-scan iputils-ping iw >>"$LOG" 2>&1 || true
sudo install -m 755 "$DEST/tools/iris-scan.py" /usr/local/bin/iris-scan
sudo tee /etc/systemd/system/iris-scan.service >/dev/null <<'UNIT'
[Unit]
Description=Iris: check the home network (router, provider, internet, devices)
After=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /usr/local/bin/iris-scan IRIS_EXTRA
UNIT
if [ "$IS_WSL" = 1 ]; then sudo sed -i "s|IRIS_EXTRA|--windows $WIN_HEALTH/network.json|" /etc/systemd/system/iris-scan.service
else sudo sed -i "s| IRIS_EXTRA||" /etc/systemd/system/iris-scan.service; fi
sudo tee /etc/systemd/system/iris-scan.timer >/dev/null <<'UNIT'
[Unit]
Description=Check the home network every 5 minutes
[Timer]
OnBootSec=1min
OnUnitActiveSec=5min
[Install]
WantedBy=timers.target
UNIT
sudo systemctl daemon-reload && sudo systemctl enable --now iris-scan.timer >>"$LOG" 2>&1
sudo systemctl start iris-scan.service >>"$LOG" 2>&1 || true

# ---------- 8f. phone addresses can be fixed from Olympus (a "Fix it" button) and with: mythstead fix ----------
sudo install -m 755 "$DEST/tools/mythstead-serve.sh" /usr/local/bin/mythstead-serve
echo "$USER ALL=(root) NOPASSWD: /usr/local/bin/mythstead-serve status, /usr/local/bin/mythstead-serve add *" | sudo tee /tmp/mythstead-serve.sudoers >/dev/null
sudo visudo -cf /tmp/mythstead-serve.sudoers >/dev/null && sudo install -m 440 /tmp/mythstead-serve.sudoers /etc/sudoers.d/mythstead-serve
sudo rm -f /tmp/mythstead-serve.sudoers

# ---------- 8d. Performance: power mode and clean-up from Olympus ----------
dpkg-query -W -f='${Status}' tlp 2>/dev/null | grep -q 'install ok installed' || sudo apt-get install -y -qq power-profiles-daemon >>"$LOG" 2>&1 || true   # not if TLP runs power here: they'd clash
sudo install -m 755 "$DEST/tools/mythstead-perf.sh" /usr/local/bin/mythstead-perf
PERF=/usr/local/bin/mythstead-perf
echo "$USER ALL=(root) NOPASSWD: $PERF power-set *, $PERF cleanup-preview, $PERF cleanup" | sudo tee /tmp/mythstead-perf.sudoers >/dev/null
sudo visudo -cf /tmp/mythstead-perf.sudoers >/dev/null && sudo install -m 440 /tmp/mythstead-perf.sudoers /etc/sudoers.d/mythstead-perf
sudo rm -f /tmp/mythstead-perf.sudoers

# ---------- Talos (security check every 6 hours) and Iris's "which apps use the network" ----------
# (on Windows, Windows runs the security check-up instead: see WIN_HEALTH)
if [ "$IS_WSL" = 0 ]; then
sudo apt-get install -y -qq nethogs >>"$LOG" 2>&1 || true
sudo install -m 755 "$DEST/tools/talos-check.py" /usr/local/bin/talos-check
sudo install -m 755 "$DEST/tools/iris-scan.py" /usr/local/bin/iris-scan
echo "$USER ALL=(root) NOPASSWD: /usr/local/bin/talos-check, /usr/local/bin/iris-scan apps" | sudo tee /tmp/xtalos.sudoers >/dev/null
sudo visudo -cf /tmp/xtalos.sudoers >/dev/null && sudo install -m 440 /tmp/xtalos.sudoers /etc/sudoers.d/mythstead-talos
sudo rm -f /tmp/xtalos.sudoers
sudo tee /etc/systemd/system/talos-check.service >/dev/null <<'UNIT'
[Unit]
Description=Talos: security check-up for Olympus (only looks, never changes anything)
After=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /usr/local/bin/talos-check
UNIT
sudo tee /etc/systemd/system/talos-check.timer >/dev/null <<'UNIT'
[Unit]
Description=Security check-up every 6 hours
[Timer]
OnBootSec=5min
OnUnitActiveSec=6h
Persistent=true
[Install]
WantedBy=timers.target
UNIT
sudo systemctl daemon-reload && sudo systemctl enable --now talos-check.timer >>"$LOG" 2>&1
sudo systemctl start talos-check.service >>"$LOG" 2>&1 || true
fi

ok "Done: they show in ${HOME_NAME}"

# ---------- 8a. the extras you picked ----------
FAILED_EXTRAS=()
for a in "${EXTRA[@]}"; do
  case $a in mnemosyne) say "Setting up Mnemosyne (photos)" ;; clio) say "Setting up Clio (books)" ;; aegis) say "Setting up Aegis (ad blocking)" ;;
             athena) say "Setting up Athena (documents)" ;; hermes) say "Setting up Hermes (your Drive)" ;; hestia) say "Setting up Hestia (smart home)" ;; esac
  MYTHSTEAD_USER="${MYTHSTEAD_USER:-}" MYTHSTEAD_PASS="${MYTHSTEAD_PASS:-}" /usr/local/bin/mythstead add "$a" 2>&1 | tee -a "$LOG" \
    || { FAILED_EXTRAS+=("$a"); [ -z "$GUIDED" ] || warn "$a didn't finish. Run the setup again and tick it to carry on."; }
done
_p=${MYTHSTEAD_PASS:-}; HERMES_OWN_PASS=0; [ ${#_p} -ge 10 ] || HERMES_OWN_PASS=1; unset _p   # Hermes needs 10+ characters, else it got its own
unset MYTHSTEAD_PASS
set -a; . "$SETTINGS"; set +a          # the extras may have added settings (Clio's port, say)
# Installed extras whose setup has changed since: set them up again (keeps their data)
if had hermes && sudo grep -q OVERWRITEHOST /opt/hermes/docker-compose.yml 2>/dev/null; then
  say "Updating Hermes, so it opens on this PC as well as on your phone"
  bash "$DEST/apps/hermes/setup.sh" 2>&1 | tee -a "$LOG" || warn "Hermes didn't finish updating. Run the setup again to carry on."
fi

# ---------- 8b. app updates: downloaded each night, applied from Olympus › Settings › Apps ----------
part 4 "Finishing off" "App updates, phone addresses and a last check."
say "Setting up app updates"
sed "s/^ME=@ME@;/ME=$USER;/" "$DEST/tools/mythstead-update.sh" | sudo tee /usr/local/bin/mythstead-update >/dev/null
sudo chmod 755 /usr/local/bin/mythstead-update
UPD=/usr/local/bin/mythstead-update
echo "$USER ALL=(root) NOPASSWD: $UPD check, $UPD apply *" | sudo tee /tmp/mythstead-update.sudoers >/dev/null
sudo visudo -cf /tmp/mythstead-update.sudoers >/dev/null && sudo install -m 440 /tmp/mythstead-update.sudoers /etc/sudoers.d/mythstead-update
sudo rm -f /tmp/mythstead-update.sudoers
sudo tee /etc/systemd/system/mythstead-update.service >/dev/null <<UNIT
[Unit]
Description=Mythstead: download new versions of the apps, ready to update
After=network-online.target
[Service]
Type=oneshot
ExecStart=$UPD fetch
UNIT
sudo tee /etc/systemd/system/mythstead-update.timer >/dev/null <<'UNIT'
[Unit]
Description=Check for app updates at 4:30 every night (after the backup)
[Timer]
OnCalendar=*-*-* 04:30
Persistent=true
[Install]
WantedBy=timers.target
UNIT
sudo systemctl daemon-reload && sudo systemctl enable --now mythstead-update.timer >>"$LOG" 2>&1
sudo "$UPD" check >>"$LOG" 2>&1 && ok "Checks every night; update from ${HOME_NAME} › Settings › Apps" || warn "Couldn't check for updates yet (it tries again tonight)."

# ---------- 8e. phone addresses, second try ----------
# Tailscale's https can take a few minutes to switch on, so anything that wasn't ready earlier gets another go.
serving(){ tailscale serve status --json 2>/dev/null | python3 -c 'import json,sys; d=json.load(sys.stdin) or {}; print(" ".join(str(k) for k in (d.get("TCP") or {})))' 2>/dev/null; }
retry_serve(){ # https_port local_port
  [[ " $(serving) " == *" $1 "* ]] && return 0
  timeout 30 sudo tailscale serve --bg --https="$1" "$2" >>"$LOG" 2>&1; }
missing=()
for pair in ${P_OLY:+$TS_OLYMPUS:$P_OLY} ${P_APO:+$TS_APOLLO:$P_APO} ${P_PHA:+$TS_PHANTASOS:$P_PHA} ${P_CER:+$TS_CERBERUS:$P_CER} \
            ${P_BUD:+$TS_BUDGET:$P_BUD} ${P_INV:+$TS_INVESTMENTS:$P_INV} 6443:2283 4443:13378 ${TS_CLIO:-4444}:${PORT_CLIO:-8098} 4553:3080 8843:8010 7843:8081 ${TS_HERMES:-7844}:${PORT_HERMES:-8099} 9123:8123; do
  hp=${pair%%:*}; lp=${pair##*:}
  curl -s -m 2 -o /dev/null "http://127.0.0.1:$lp/" || continue          # that app isn't installed here
  retry_serve "$hp" "$lp" || missing+=("$hp")
done
if [ ${#missing[@]} -gt 0 ]; then
  say "Phone addresses"
  warn "Not set up yet for ${#missing[@]} app(s). Turn on HTTPS Certificates in the Tailscale admin page (DNS), wait a minute, then run:  bash install.sh  again."
fi

# ---------- 9. welcome: saved in WELCOME.txt, shown at the end (headings are the lines that don't start with a space) ----------
U(){ echo "https://$TS_HOST$( [ "$1" = 443 ] || echo ":$1")"; }
has(){ [[ " ${WANT[*]} " =~ " $1 " ]]; }
new_extra(){ [[ " ${EXTRA[*]} " =~ " $1 " ]]; }
NOW_APPS=$(grep -oP '^MYTHSTEAD_APPS=\K.*' "$SETTINGS" || true)
now_has(){ [[ ",$NOW_APPS," == *",$1,"* ]]; }
HAS_OLY=0; { has apollo || has phantasos; } && HAS_OLY=1
PLACES_NOW=""; [ "$DO_BACKUP" = 1 ] && PLACES_NOW=$(sudo /usr/local/bin/mythstead-backup places 2>/dev/null || true)
NO_PLACE=0; [ "$DO_BACKUP" = 1 ] && ! grep -qE "drive|cloud" <<<"$PLACES_NOW" && NO_PLACE=1
CERB_OPEN=0; has cerberus && ! sudo grep -q 'SIGNUPS_ALLOWED: "false"' /opt/cerberus/docker-compose.yml 2>/dev/null && CERB_OPEN=1
{
  echo "${PRODUCT_NAME} ${MYTHSTEAD_VERSION}: ${PRODUCT_TAGLINE}"
  echo "Installed $(date '+%d %b %Y')."
  echo
  printf '%-24s %-24s %s\n' "Your apps" "On this PC" "On your phone (Tailscale on)"
  W(){ printf '  %-22s %-24s %s\n' "$1" "$2" "$3"; }
  [ $HAS_OLY = 1 ] && W "${HOME_NAME} (start here)" "http://localhost:$P_OLY" "$(U "$TS_OLYMPUS")"
  has apollo    && W "${MUSIC_NAME} (music)" "http://localhost:$P_APO" "$(U "$TS_APOLLO")"
  has phantasos && W "${FILMS_NAME} (films)" "http://localhost:$P_PHA" "$(U "$TS_PHANTASOS")"
  has cerberus  && W "${PASSWORDS_NAME} (passwords)" "http://localhost:$P_CER" "$(U "$TS_CERBERUS")"
  has chrysos   && W "${MONEY_NAME} budget" "http://localhost:$P_BUD" "$(U "$TS_BUDGET")" && { [ "${CHRYSOS_INVESTMENTS:-1}" = 0 ] || W "${MONEY_NAME} investments" "http://localhost:$P_INV" "$(U "$TS_INVESTMENTS")"; }
  for x in "mnemosyne|Mnemosyne (photos)|2283|6443" "clio|Clio (books)|${PORT_CLIO:-8098}|${TS_CLIO:-4444}" "aegis|Aegis (ad blocking)|3080|4553" \
           "athena|Athena (documents)|8010|8843" "hermes|Hermes (your Drive)|${PORT_HERMES:-8099}|${TS_HERMES:-7844}" "hestia|Hestia (smart home)|8123|9123"; do
    IFS='|' read -r k n lp tp <<<"$x"
    now_has "$k" && W "$n" "http://localhost:$lp" "$(U "$tp")"
  done

  echo
  echo "On your phone"
  SN=0; step(){ SN=$((SN + 1)); echo "  $SN. $*"; }
  step "Install the Tailscale app and sign in with the same Tailscale account as this PC."
  if [ $HAS_OLY = 1 ]; then step "Open $(U "$TS_OLYMPUS") (or scan the code at the end of setup), then add it to your home screen."
  else step "Open the apps' phone addresses above, and add them to your home screen."; fi
  now_has aegis && step "Android: Settings › Network & internet › Private DNS › Off (or Automatic), or Aegis can't block ads."
  [ -n "${NTFY_PHONE:-}" ] && step "Phone alerts (optional): the ntfy app, server ${NTFY_PHONE}, topic ${NTFY_TOPIC}"

  echo
  echo "Next steps"
  SN=0
  for a in "${FAILED_EXTRAS[@]}"; do step "Finish setting up ${a^} (it stopped part-way):  mythstead add $a   (it carries on where it stopped)"; done
  [ $HAS_OLY = 1 ] && step "Open ${HOME_NAME} and sign in${ACCOUNT_USER:+ as $ACCOUNT_USER}. Its Getting started card walks you through the rest."
  [ $NO_PLACE = 1 ] && step "Add a backup place (a USB drive, a second drive or a cloud) in ${HOME_NAME} › Settings › Backups. Nothing is backed up until you do."
  [ $CERB_OPEN = 1 ] && step "Passwords: open ${PASSWORDS_NAME} and create your account, with its own master password. Then run:  mythstead cerberus-lock"
  new_extra mnemosyne && ! was_removed mnemosyne && step "Photos: open Mnemosyne and create your account (the first one is the admin). On your phone: the Immich app, server $(U 6443)"
  new_extra hestia && ! was_removed hestia && step "Smart home: open Hestia and follow its welcome steps. Then run:  mythstead hestia-connect"
  new_extra hermes && ! was_removed hermes && step "Your Drive on your other devices: the Nextcloud app (phone) or Nextcloud desktop app, server $(U "${TS_NEXTCLOUD:-7843}")"
  [ -z "$BEFORE_APPS$REMOVED_APPS" ] && { has apollo || has phantasos; } && \
    step "Add your music and films: drop them in $MEDIA_DIR/inbox, or on the drop box in ${HOME_NAME}. They're named and filed for you."
  is_server && step "Show your main PC in ${HOME_NAME} too: Settings › PCs › + Add a PC  (or: mythstead add-pc)"
  step "Fill in your emergency kit (the list at the end of setup, and docs/emergency-kit.md). Keep it away from this PC."

  if [ "$DO_BACKUP" = 1 ]; then
    echo
    echo "Backups, every night at 3am"
    if [ $NO_PLACE = 1 ]; then echo "  None yet."; else echo "$PLACES_NOW"; fi
  fi
  echo
  echo "Help"
  echo "  mythstead help, mythstead selftest, and docs/troubleshooting.md"
  [ -n "${SUPPORT_EMAIL:-}${SUPPORT_URL:-}" ] && echo "  Still stuck? ${SUPPORT_EMAIL:+Email $SUPPORT_EMAIL}${SUPPORT_EMAIL:+${SUPPORT_URL:+, or }}${SUPPORT_URL:+message us on $SUPPORT_URL}"
  echo "  More apps any time:  mythstead add"
} > "$DEST/WELCOME.txt"

# a self-test a minute after setup (in the background), so support has ~/.mythstead/selftest-latest.txt straight away
nohup bash -c "sleep 60; python3 '$DEST/tools/selftest.py' >/dev/null 2>&1" >/dev/null 2>&1 &
if [ -n "$GUIDED" ]; then
  [ -n "$ACCOUNT_USER" ] && kit_add "Your ${PRODUCT_NAME} account" "username $ACCOUNT_USER (and the password you chose)"
  event "DONE $(U "$TS_OLYMPUS") http://localhost:$P_OLY"
  exit 0
fi
BAR=$(printf '━%.0s' $(seq 1 72))
printf '\n\n  %s%s%s\n   %s✓ %s %s is ready%s\n  %s%s%s\n\n' "$C$B" "$BAR" "$R" "$C$B" "$PRODUCT_NAME" "$MYTHSTEAD_VERSION" "$R" "$C$B" "$BAR" "$R"
tail -n +4 "$DEST/WELCOME.txt" | while IFS= read -r l; do
  if [ -n "$l" ] && [ "${l:0:1}" != " " ]; then printf '  %s%s%s\n' "$B" "$l" "$R"; else printf '  %s\n' "$l"; fi
done
if [ $HAS_OLY = 1 ]; then
  echo; echo "  ${B}Scan to open ${HOME_NAME} on your phone${R} (Tailscale on):"
  qrencode -t ANSIUTF8 -m 2 "$(U "$TS_OLYMPUS")" | sed 's/^/  /' || true
fi
echo; echo "  ${D}All of this is saved in $DEST/WELCOME.txt. See it again any time:  mythstead welcome${R}"

# ---------- a server: show the PC you sit at in Olympus too (one line to paste on it) ----------
if is_server && [ -t 0 ] && [ -x "$DEST/tools/mythstead" ]; then
  mapfile -t PEERS < <(tailscale status --json 2>/dev/null | python3 -c '
import json, sys
for p in (json.load(sys.stdin).get("Peer") or {}).values():
    if (p.get("OS") or "").lower() not in ("ios", "android", "tvos") and p.get("HostName"):
        print(p["HostName"] + "\t" + (p.get("OS") or "") + "\t" + ("on" if p.get("Online") else "off"))' 2>/dev/null)
  echo
  echo "  ${B}Your main PC in ${HOME_NAME}${R}: see how it's doing (CPU, temperatures, drives, power mode) next to this server."
  if [ ${#PEERS[@]} -gt 0 ]; then
    i=1; for p in "${PEERS[@]}"; do IFS=$'\t' read -r h o on <<<"$p"; printf '    %d. %s  (%s, %s)\n' "$i" "$h" "$o" "$on"; i=$((i+1)); done
    read -rp "  Which one is your main PC? Its number, or Enter to skip (add it later in Settings › PCs): " n
    if [[ "$n" =~ ^[0-9]+$ ]] && [ "$n" -ge 1 ] && [ "$n" -le ${#PEERS[@]} ]; then
      bash "$DEST/tools/mythstead" add-pc "$(cut -f1 <<<"${PEERS[$((n-1))]}")" || true
    fi
  else
    echo "    Install Tailscale on your main PC and sign in with the same account, then: Settings › PCs › + Add a PC."
  fi
fi

# ---------- 10. the emergency kit: what to copy onto paper ----------
CLOUD_ON=$(sudo python3 -c 'import json;print(1 if any(p.get("kind")=="cloud" for p in json.load(open("/etc/mythstead-backup/places.json"))) else 0)' 2>/dev/null || echo 0)
printf '\n  %s ✎ YOUR EMERGENCY KIT %s %sCopy these onto paper, in pen. No printer needed: a notebook or any sheet will do.%s\n' "$WDL" "$R" "$Y" "$R"
kit(){ printf '     %s☐ %s%s\n' "$Y" "$1" "$R"; }
[ -n "$ACCOUNT_USER" ]               && kit "Your Mythstead account: username $ACCOUNT_USER, and its password"
[[ " ${WANT[*]} " =~ " chrysos " ]] && [ "${DO_INVEST:-1}" = 1 ] && kit "${MONEY_NAME} Investments security token"
[[ " ${WANT[*]} " =~ " cerberus " ]] && kit "${PASSWORDS_NAME} master password (when you make your vault)"
[ "$DO_BACKUP" = 1 ]                 && kit "Backup password"
[ "$CLOUD_ON" = 1 ]                  && kit "Your cloud's login (the email and password of the cloud your backups go to)"
new_extra mnemosyne                  && kit "Mnemosyne email and password$(was_removed mnemosyne || echo ' (when you make your account)')"
new_extra hestia                     && kit "Hestia username and password$(was_removed hestia || echo ' (when you make your account)')"
new_extra aegis                      && kit "Aegis admin username and password"
new_extra hermes && [ "$HERMES_OWN_PASS" = 1 ] && kit "Hermes (your Drive) username and password"
kit "This PC's login password"
echo "     Keep it somewhere safe, away from the PC. Not as a photo on your phone or a file on this PC."
echo "     The full kit, with what to do if the PC dies:  $DEST/docs/emergency-kit.md"
groups | grep -qw docker || echo "  Note: log out and back in once, so 'docker' works without sudo."
echo

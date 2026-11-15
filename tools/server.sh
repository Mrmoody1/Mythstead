#!/usr/bin/env bash
# Mythstead on a home server (a mini PC that's on all the time). The full guide: docs/home-server.md
#
#   ON YOUR MAIN PC, to put Mythstead on the server:   bash tools/server.sh send you@server-address [the zip]
#       (from the unzipped Mythstead download; or  mythstead server send …  if Mythstead is on your main PC)
#       Copies the download across, gets the server ready to run all day (updates, never sleeping, automatic
#       security updates, SSH) and starts the installer there, all in one go.
#
#   ON THE SERVER:   bash tools/server.sh prepare    (the "ready to run all day" part on its own)
#   ON THE SERVER, any time:   mythstead server check    (ready to run all day? and how to fix what isn't)
#       Is it ready to run all day? Each thing it checks, and how to fix what isn't.
set -uo pipefail
G=$'\033[38;2;127;185;138m'; Y=$'\033[38;2;224;178;95m'; RD=$'\033[38;2;224;106;95m'; B=$'\033[1m'; R=$'\033[0m'
die(){ echo "${RD}✗ $*${R}"; exit 1; }
here(){ printf '%s\n' "${Y}${B}▶ On this PC: $1 ($(hostname))${R}"; }
say(){ printf '  %s… ' "$1"; }; ok(){ echo "${G}done${R}"; }
HERE="$(cd "$(dirname "$0")" && pwd)"

desktop(){ [ "$(systemctl get-default 2>/dev/null)" = graphical.target ] || [ -n "${XDG_CURRENT_DESKTOP:-}" ]; }

key_expiry(){ # when Tailscale will sign this PC out ("" = never, "?" = Tailscale isn't running)
  tailscale status --json 2>/dev/null | python3 -c '
import json, sys
try: s = json.load(sys.stdin)["Self"]
except Exception: print("?"); sys.exit()
print((s.get("KeyExpiry") or "")[:10])' 2>/dev/null || echo "?"
}

reminders(){
  echo
  echo "  ${B}Two settings only you can change:${R}"
  echo "   1. ${B}Switch back on after a power cut.${R} Restart with a keyboard and screen plugged in, and open the BIOS"
  echo "      (tap Del, or F2 on some makes). Look for one of these and set it to on / S0 / Power On:"
  echo "        Beelink and most mini PCs (AMI):  Chipset › PCH-IO Configuration › State After G3 = S0 State"
  echo "        Others:  'Restore on AC Power Loss', 'AC Power Recovery' or 'After Power Failure' = Power On"
  echo "      Save with F4 (or F10). Without this, a power cut leaves the server off until someone presses its button."
  echo "   2. ${B}Stop Tailscale signing the server out.${R} Every ~6 months Tailscale signs each device out unless told not to,"
  echo "      and every address would stop working. After installing Mythstead (it sets up Tailscale), open"
  echo "      https://login.tailscale.com/admin/machines, click the … next to $(hostname), and choose Disable key expiry."
  echo "      Olympus reminds you while it's still on."
}

prepare(){
  local FROM_SEND="${1:-}"
  echo; here "the SERVER"
  echo "${B}Getting this PC ready to run all day${R}"
  grep -qiE '^ID=(ubuntu|debian)' /etc/os-release 2>/dev/null || die "Mythstead runs on Ubuntu (24.04 LTS is what it's tested on) or Debian."
  if desktop && [ -z "$FROM_SEND" ]; then
    echo "  ${Y}This PC has a desktop. This is meant for a server that's always on: it stops the PC ever sleeping.${R}"
    read -rp "  Carry on anyway? [y/N] " a; [[ "$a" =~ ^[Yy] ]] || exit 0
  fi
  sudo -v || exit 1
  say "Installing updates (a few minutes)"
  { sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get full-upgrade -y -qq; } >/dev/null 2>&1 && ok || echo "${Y}some didn't install; run  sudo apt full-upgrade  later${R}"
  say "Adding what Mythstead needs to arrive (unzip, SSH, automatic updates)"
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq unzip curl openssh-server unattended-upgrades >/dev/null 2>&1 && ok || echo "${Y}couldn't install all of them${R}"
  say "Turning on automatic security updates"
  printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' | sudo tee /etc/apt/apt.conf.d/20auto-upgrades >/dev/null && ok
  say "Turning on SSH (so you can work on it from your main PC)"
  sudo systemctl enable --now ssh >/dev/null 2>&1 && ok || echo "${Y}couldn't${R}"
  say "Stopping it ever going to sleep"
  sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target >/dev/null 2>&1 && ok
  # a laptop used as a server: closing the lid shouldn't put it to sleep either
  if [ -d /proc/acpi/button/lid ] || ls /sys/class/power_supply/BAT* >/dev/null 2>&1; then
    sudo mkdir -p /etc/systemd/logind.conf.d
    printf '[Login]\nHandleLidSwitch=ignore\nHandleLidSwitchExternalPower=ignore\n' | sudo tee /etc/systemd/logind.conf.d/mythstead.conf >/dev/null
  fi
  local IP; IP=$(ip -4 route get 1.1.1.1 2>/dev/null | grep -oP 'src \K[0-9.]+' | head -1)
  reminders
  [ -n "$FROM_SEND" ] && return 0
  echo
  echo "${G}${B}Ready.${R} Next, ${B}on your MAIN PC${R}, send Mythstead here and install it:"
  echo "     ${B}bash tools/server.sh send $(id -un)@${IP:-$(hostname)}${R}   (from the unzipped Mythstead download)"
}

send(){
  local TO="${1:-}" ZIP="${2:-}"
  [[ "$TO" == *@* ]] || die "Say where to send it, like:  bash tools/server.sh send you@192.168.0.100   (the server's login and address)"
  echo; here "your MAIN PC, sending to the server"
  if [ -z "$ZIP" ]; then   # the newest full Mythstead download in Downloads (not an update or the Windows one)
    ZIP=$(ls -t "$HOME"/Downloads/mythstead-[0-9]*.zip 2>/dev/null | head -1)
  fi
  [ -f "$ZIP" ] || die "Couldn't find the Mythstead download. Give it:  bash tools/server.sh send $TO ~/Downloads/mythstead-x.y.z.zip"
  [[ "$(basename "$ZIP")" == mythstead-update-* ]] && die "That's an update. Send the full download (mythstead-x.y.z.zip) to install."
  local NAME; NAME=$(basename "$ZIP" .zip)
  local CM; CM=$(mktemp -u /tmp/mythstead-send.XXXX)
  local SSH=(ssh -o ControlMaster=auto -o ControlPath="$CM" -o ControlPersist=10m -o ConnectTimeout=10)
  echo "  Connecting to $TO (its password is the server's login, the one you made when installing Ubuntu)…"
  "${SSH[@]}" "$TO" true || die "Couldn't connect to $TO. Is the server on, and is the address right? (On the server: ip -4 addr)"
  say "Copying $(basename "$ZIP")"
  scp -q -o ControlPath="$CM" "$ZIP" "$TO:~/" && ok || die "The copy didn't work."
  say "Unzipping it there"
  # unzip is on Ubuntu Server already; Python's own unzipper if it isn't
  "${SSH[@]}" "$TO" "rm -rf ~/$NAME && { unzip -q -o ~/$NAME.zip -d ~ 2>/dev/null || python3 -m zipfile -e ~/$NAME.zip ~; } && rm -f ~/$NAME.zip && test -f ~/$NAME/install.sh" && ok || die "Couldn't unzip it on the server."
  echo
  echo "  ${B}Getting the server ready to run all day${R} (it asks for the server's password once):"
  "${SSH[@]}" -t "$TO" "cd ~/$NAME && bash tools/server.sh prepare --from-send" || echo "${Y}  Some of that didn't finish; the installer carries on, and  mythstead server check  shows what's left.${R}"
  echo
  echo "  ${B}Starting the installer on the server.${R} Its questions appear here; answer them as usual."
  echo "  ${Y}Media folder: use the same one as your main PC${R} ($( grep -oP '^MEDIA_DIR=\K.*' "$HOME/.mythstead/settings.env" 2>/dev/null || echo /srv/media )), so moving your library across later just works."
  echo
  "${SSH[@]}" -t "$TO" "cd ~/$NAME && bash install.sh"
  local rc=$?
  "${SSH[@]}" -O exit "$TO" 2>/dev/null
  [ $rc = 0 ] && { echo; echo "${G}${B}Installed on the server.${R} To bring your music, films and the rest across: docs/home-server.md, part 3 (mythstead move)."; } \
              || echo "${Y}The installer stopped. Log in to the server and run it again: ssh $TO, then  cd ~/$NAME && bash install.sh${R}"
}

check(){
  echo; here "the SERVER"
  echo "${B}Is this PC ready to run all day?${R}"
  local n=0
  yes_no(){ if eval "$2"; then echo "  ${G}✓${R} $1"; else echo "  ${Y}○${R} $1  ${Y}→ $3${R}"; n=$((n+1)); fi; }
  yes_no "Never goes to sleep" "[ \"\$(systemctl is-enabled suspend.target 2>/dev/null)\" = masked ]" "mythstead server prepare"
  yes_no "Installs security updates by itself" "grep -qs 'Unattended-Upgrade \"1\"' /etc/apt/apt.conf.d/20auto-upgrades" "mythstead server prepare"
  yes_no "You can log in from your main PC (SSH)" "systemctl is-active --quiet ssh || systemctl is-active --quiet sshd" "sudo apt install openssh-server"
  local exp; exp=$(key_expiry)
  yes_no "Tailscale is on" "[ \"$exp\" != '?' ]" "install Mythstead (it sets Tailscale up), or: sudo tailscale up"
  [ "$exp" != "?" ] && yes_no "Tailscale won't sign it out (key expiry off)" "[ -z \"$exp\" ]" "login.tailscale.com/admin/machines › … next to $(hostname) › Disable key expiry (now ends $exp)"
  yes_no "The firewall is on" "sudo -n ufw status 2>/dev/null | grep -q 'Status: active'" "Olympus › Talos shows the right command for this PC"
  echo "  ${Y}?${R} Switches back on after a power cut: only the BIOS knows (see below)"
  reminders
  echo
  [ $n = 0 ] && echo "${G}${B}All set.${R}" || echo "${Y}$n thing$([ $n = 1 ] || echo s) to do.${R}"
}

case "${1:-}" in
  prepare) prepare "${2:-}" ;;
  send) send "${2:-}" "${3:-}" ;;
  check) check ;;
  *) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//' ;;
esac

#!/usr/bin/env bash
# Removes Mythstead from this PC.
#
#   mythstead uninstall                 remove the programs; keep your data so a reinstall picks it up
#   mythstead uninstall --everything    also delete the apps' own data (passwords, budgets, photos library…)
#
# Never touched, either way: your media folder (music, films, books, photos, Drive files), your backups
# (on your drives and clouds), Docker and Tailscale themselves.
set -uo pipefail
DEST="$HOME/mythstead"; SDIR="$HOME/.mythstead"; SETTINGS="$SDIR/settings.env"
EVERYTHING=0; [ "${1:-}" = "--everything" ] && EVERYTHING=1
Y=$'\033[38;2;224;178;95m'; G=$'\033[38;2;127;185;138m'; RD=$'\033[38;2;224;106;95m'; B=$'\033[1m'; R=$'\033[0m'
[ -f "$SETTINGS" ] && { set -a; . "$SETTINGS"; set +a; }
MEDIA="${MEDIA_DIR:-/srv/media}"

echo
echo "${B}Remove Mythstead from this PC${R}"
echo
echo "  ${RD}Removed:${R} Olympus and every Mythstead app, their background jobs, phone addresses and alerts."
if [ $EVERYTHING = 1 ]; then
  echo "  ${RD}Deleted:${R} the apps' own data: password vault, budgets, investments, photo library index,"
  echo "           documents index, smart home setup, and Mythstead's settings."
else
  echo "  ${G}Kept:${R}    the apps' own data (passwords, budgets…) in /opt and ~/.mythstead, so installing"
  echo "           again brings everything back. To delete those too:  mythstead uninstall --everything"
fi
echo "  ${G}Never touched:${R} your media in $MEDIA, your backups, Docker and Tailscale."
echo
[ $EVERYTHING = 1 ] && echo "  ${Y}${B}Your passwords are deleted for good unless they're in a backup or exported.${R}" && echo
read -rp "  Type ${B}remove${R} to carry on: " a
[ "$a" = remove ] || { echo "  Nothing changed."; exit 0; }
if [ $EVERYTHING = 1 ]; then
  read -rp "  Last check. Type ${B}delete my data${R}: " a
  [ "$a" = "delete my data" ] || { echo "  Nothing changed."; exit 0; }
fi
sudo -v || exit 1
step(){ printf '  %s… ' "$1"; }
done_(){ echo "${G}done${R}"; }

# 1. Aegis first: if it's the DNS for your Tailscale devices, hand that back, or phones lose the internet.
if [ -x /usr/local/bin/aegis-switch ]; then
  step "Giving your phones their normal DNS back"
  sudo /usr/local/bin/aegis-switch off >/dev/null 2>&1 && done_ || echo "${Y}couldn't reach Tailscale${R}"
elif [ -d /opt/AdGuardHome ]; then
  echo "  ${Y}${B}Important:${R} if you added this PC as a DNS server in Tailscale (admin page › DNS), remove it there"
  echo "  now, or phones on Tailscale won't load websites once Aegis is gone."
fi

# 2. Background jobs and services
step "Stopping Mythstead's services"
UNITS="olympus apollo phantasos clio athena hermes chrysos echo echo-voice echo-kokoro apollo-tidy.timer phantasos-tidy.timer clio-tidy.timer athena-dump.timer hermes-dump.timer
  argus-health.timer iris-scan.timer talos-check.timer mythstead-update.timer mythstead-backup.timer chrysos-sync.timer
  aegis-switch aegis-switch-check.timer mythstead-pc-report mythstead-pc-drives.timer"
for u in $UNITS; do sudo systemctl disable --now "$u" >/dev/null 2>&1; done
for u in $UNITS; do
  base=${u%.timer}
  sudo rm -f "/etc/systemd/system/$base.service" "/etc/systemd/system/$base.timer"
done
sudo rm -f /usr/lib/systemd/system-sleep/aegis-switch
sudo rm -rf /opt/mythstead-pc-report /etc/mythstead-pc-report   # the PC report helper (Settings › PCs), if this PC has it
sudo rm -rf /opt/echo /var/lib/echo   # voice control: the program, its speech model, your own words and screen names
sudo systemctl daemon-reload; done_

# 3. Docker apps
step "Removing the apps that run in Docker"
for d in cerberus chrysos clio mnemosyne athena hermes hestia; do
  [ -f "/opt/$d/docker-compose.yml" ] || continue
  (cd "/opt/$d" && sudo docker compose down --remove-orphans $( [ $EVERYTHING = 1 ] && echo -v ) >/dev/null 2>&1)
done
sudo docker rm -f mythstead-ntfy >/dev/null 2>&1; done_

# 4. Native apps: Navidrome, Jellyfin, AdGuard Home
step "Removing Navidrome, Jellyfin and AdGuard Home"
# stop them first: removing a package takes away its service file but can leave the program running
sudo systemctl disable --now navidrome jellyfin >/dev/null 2>&1
# only the packages that are really here: apt removes nothing at all if one name in the list doesn't exist
pkg_installed(){ dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q 'install ok installed'; }
PKGS=""; for p in navidrome jellyfin jellyfin-server jellyfin-web; do pkg_installed "$p" && PKGS="$PKGS $p"; done
[ -n "$PKGS" ] && sudo apt-get $( [ $EVERYTHING = 1 ] && echo purge || echo remove ) -y -qq $PKGS >/dev/null 2>&1
[ -x /opt/AdGuardHome/AdGuardHome ] && sudo /opt/AdGuardHome/AdGuardHome -s uninstall >/dev/null 2>&1
sudo rm -rf /etc/systemd/system/AdGuardHome.service.d; sudo systemctl daemon-reload; sudo systemctl reset-failed >/dev/null 2>&1
if command -v ufw >/dev/null; then   # Aegis's firewall openings for your Tailscale devices
  for proto in udp tcp; do sudo ufw delete allow in on tailscale0 to any port 53 proto $proto >/dev/null 2>&1; done
fi
done_

# 5. Phone addresses (only Mythstead's own; anything else you serve over Tailscale is left alone)
step "Removing the phone addresses"
for p in ${TS_OLYMPUS:-} ${TS_APOLLO:-} ${TS_CLIO:-} ${TS_PHANTASOS:-} ${TS_CERBERUS:-} ${TS_BUDGET:-} ${TS_INVESTMENTS:-} ${TS_NTFY:-} \
         ${TS_ODYSSEUS:-} ${TS_HERMES:-7844} ${TS_NEXTCLOUD:-7843} ${TS_ATHENA:-8843} 6443 4443 4553 9123; do
  [ -n "$p" ] && timeout 15 sudo tailscale serve --https="$p" off >/dev/null 2>&1
done; done_

# 6. Commands and permissions
step "Removing Mythstead's commands"
sudo rm -f /usr/local/bin/{mythstead,mythstead-serve,mythstead-perf,mythstead-update,argus-health,iris-scan,talos-check,aegis-switch,chrysos-sync}
sudo rm -f /etc/sudoers.d/{mythstead-serve,mythstead-perf,mythstead-update,mythstead-talos,mythstead-restore,91-mythstead-pc}
done_
echo "  ${G}Kept${R} your backups and the tool that reads them. See what's there:  sudo mythstead-backup list"

# 7. Data (only with --everything)
if [ $EVERYTHING = 1 ]; then
  step "Deleting the apps' own data"
  sudo rm -rf /opt/cerberus /opt/chrysos /opt/clio /opt/mnemosyne /opt/athena /opt/hermes /opt/hestia /opt/AdGuardHome \
              /etc/aegis-switch /etc/chrysos-sync /var/lib/argus /var/lib/iris /var/lib/talos /var/lib/navidrome
  rm -rf "$SDIR"; done_
fi

# 8. Your settings stay, so installing again finds your account, ports and choices. But no app counts as installed
#    any more: the installer asks about each one again (a "yes" brings back its kept data), instead of skipping it.
if [ $EVERYTHING = 0 ] && [ -f "$SETTINGS" ]; then
  WAS=$(grep -oP '^MYTHSTEAD_APPS=\K.*' "$SETTINGS" | tail -1 | tr -d '"')
  KEEP=$([[ ",$WAS," == *",odysseus,"* ]] && echo odysseus)   # a link to your AI workspace, not an app removed here
  sed -i '/^MYTHSTEAD_REMOVED_APPS=/d; s/^MYTHSTEAD_APPS=.*/MYTHSTEAD_APPS='"$KEEP"'/' "$SETTINGS"
  echo "MYTHSTEAD_REMOVED_APPS=$WAS" >> "$SETTINGS"
fi

# 9. The program folder last (this script lives in it)
rm -rf "$DEST"
echo
echo "${G}${B}Mythstead is removed.${R} Your media is still in $MEDIA."
[ $EVERYTHING = 0 ] && echo "Your app data is kept. Run the installer again any time to bring it all back."
echo "Docker and Tailscale are still installed. To remove them too:  sudo apt remove docker.io tailscale"
echo "Done with this PC for good? Remove it from Tailscale too (https://login.tailscale.com/admin/machines), or a"
echo "reinstall gets a new name with -1 on the end."

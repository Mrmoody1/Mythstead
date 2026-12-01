#!/usr/bin/env bash
# Aegis: blocks ads and trackers on your devices (AdGuard Home), wherever they are, through Tailscale.
# It answers only on this PC's Tailscale address, so it never changes how this PC itself gets online.
#   mythstead add aegis          install, or check it's all set up
#   mythstead aegis-switch   let this PC switch Aegis on and off for your devices by itself
#                                (on when it's running; off when the PC shuts down, sleeps or goes to Windows)
set -euo pipefail
# Mythstead: use the media folder chosen when Mythstead was installed
MEDIA_DIR="${MEDIA_DIR:-$(grep -oP '^MEDIA_DIR=\K.*' "$HOME/.mythstead/settings.env" 2>/dev/null | tr -d '"' || true)}"; MEDIA_DIR="${MEDIA_DIR:-$MEDIA_DIR}"
DIR=/opt/AdGuardHome
WEB_PORT=3080   # its admin page, on this PC only
TS_PORT=4553    # the admin page over Tailscale (https)
CONF="$HOME/.mythstead/aegis.json"
. "$(dirname "${BASH_SOURCE[0]}")/../../tools/look.sh"   # say, quiet, chatter: one tidy block per app under the installer
wd(){ printf '\n  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "$*"; }   # yellow = goes on your emergency kit
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
TSIP=$(tailscale ip -4 2>/dev/null | head -1 || true)
HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
[ -n "$TSIP" ] && [ -n "$HOST" ] || { echo "Couldn't get this PC's Tailscale address. Is Tailscale running? (tailscale status)"; exit 1; }

sudo -v

switch_on(){
  say "Automatic on/off for your devices"
  echo "  So your phone never loses the internet when this PC is off, this PC adds itself as your"
  echo "  devices' DNS while Aegis is running, and takes itself off before it shuts down or sleeps."
  if [ "${REUSE_KEY:-0}" != 1 ]; then
  echo "  It needs a Tailscale key that can change DNS settings and nothing else:"
  echo
  echo "  1. Open https://login.tailscale.com/admin/settings/trust-credentials"
  echo "     (or Settings → Trust credentials / OAuth clients in the Tailscale admin page)"
  echo "  2. Credential → OAuth. Under scopes, give DNS: Write, nothing else. Description: aegis-switch"
  echo "  3. Generate. It shows a Client ID and a Client secret (shown once)."
  echo
  fi
  HERE="$(cd "$(dirname "$0")" && pwd)"
  sudo install -m 755 "$HERE/aegis-switch" /usr/local/bin/aegis-switch
  if [ "${REUSE_KEY:-0}" = 1 ]; then
    echo "  Using the Tailscale key you gave it before."
  else
    read -rp "  Client ID: " CID </dev/tty
    read -rsp "  Client secret (hidden, paste it): " CSEC </dev/tty; echo
    [ -n "$CID" ] && [ -n "$CSEC" ] || { echo "  Nothing entered, nothing changed."; return 1; }
    sudo install -d -m 700 /etc/aegis-switch
    CID="$CID" CSEC="$CSEC" sudo --preserve-env=CID,CSEC sh -c 'umask 077; python3 -c "import json,os; json.dump({\"client_id\": os.environ[\"CID\"], \"client_secret\": os.environ[\"CSEC\"]}, open(\"/etc/aegis-switch/oauth.json\", \"w\"))"'
    unset CSEC
  fi
  if ! OUT=$(sudo aegis-switch status 2>&1) || ! grep -q '"listed"' <<<"$OUT"; then
    echo "  ✗ Tailscale didn't accept it: $OUT"
    echo "  Check the scope is DNS: Write, copy both again, and rerun:  mythstead aegis-switch"
    sudo rm -f /etc/aegis-switch/oauth.json; return 1
  fi
  sudo tee /etc/systemd/system/aegis-switch.service >/dev/null <<'UNIT'
[Unit]
Description=Aegis: on for your Tailscale devices while this PC is running, off before it shuts down
After=network-online.target tailscaled.service AdGuardHome.service
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/bin/aegis-switch on
ExecStop=/usr/local/bin/aegis-switch off
TimeoutStartSec=120

[Install]
WantedBy=multi-user.target
UNIT
  sudo tee /etc/systemd/system/aegis-switch-check.service >/dev/null <<'UNIT'
[Unit]
Description=Aegis: switch off for your devices if it stops answering, back on when it's back
After=network-online.target tailscaled.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/aegis-switch check
UNIT
  sudo tee /etc/systemd/system/aegis-switch-check.timer >/dev/null <<'UNIT'
[Unit]
Description=Check Aegis is answering every 2 minutes

[Timer]
OnBootSec=3min
OnUnitActiveSec=2min

[Install]
WantedBy=timers.target
UNIT
  # Sleep: off just before, back on after waking
  sudo tee /usr/lib/systemd/system-sleep/aegis-switch >/dev/null <<'HOOK'
#!/bin/sh
case "$1" in
  pre)  /usr/local/bin/aegis-switch off ;;
  post) systemd-run --no-block --collect /usr/local/bin/aegis-switch on ;;
esac
HOOK
  sudo chmod 755 /usr/lib/systemd/system-sleep/aegis-switch
  sudo systemctl daemon-reload
  sudo systemctl enable aegis-switch.service aegis-switch-check.timer >/dev/null 2>&1
  sudo systemctl restart aegis-switch.service && sudo systemctl start aegis-switch-check.timer
  echo "  ✓ $(sudo aegis-switch status | python3 -c 'import json,sys; d=json.load(sys.stdin); print("Aegis is on for your devices" if d["listed"] else "Aegis is off for your devices (it isn'"'"'t answering)")')"
  echo
  echo "  Last step, in the same Tailscale admin page: open DNS and switch on 'Override DNS servers'"
  echo "  (if it's already on, leave it)."
  read -rp "  Press Enter when that's done " _ </dev/tty || true
  echo "  ✓ All set. Your phone uses Aegis while this PC is on, and normal internet when it's off."
  echo "  (A power cut or crash can't warn Tailscale first: then it switches over within 2 minutes of"
  echo "   the PC coming back, and until then turn off 'Use Tailscale DNS' in the phone's Tailscale app.)"
}
[ "${1:-}" = switch ] && { switch_on; exit $?; }
# already switching itself on and off: keep its tool up to date (updates run this setup again)
if [ -f /usr/local/bin/aegis-switch ]; then
  sudo install -m 755 "$(cd "$(dirname "$0")" && pwd)/aegis-switch" /usr/local/bin/aegis-switch
  systemctl is-failed -q aegis-switch.service && sudo systemctl restart aegis-switch.service || true
fi
# Whole home: also answer on this PC's home-network address, so the router can hand Aegis to every device
# (smart TVs, consoles, guests) without Tailscale. Best on a PC that's always on.
aegis_home(){
  local Y=$'\033[38;2;224;178;95m' B=$'\033[1m' R=$'\033[0m' YAML="$DIR/AdGuardHome.yaml"
  sudo test -f "$YAML" || { echo "Aegis isn't installed yet. Run:  mythstead add aegis"; return 1; }
  local LAN; LAN=$(ip -4 route get 1.1.1.1 2>/dev/null | grep -oP 'src \K[0-9.]+')
  [ -n "$LAN" ] || { echo "Couldn't find this PC's home-network address."; return 1; }
  local NET; NET=$(ip -4 -o addr show | awk -v ip="$LAN" '$4 ~ "^"ip"/" {print $4}' | head -1)
  if [ "${1:-on}" = off ]; then
    sudo python3 - "$YAML" "$LAN" <<'PY'
import sys
p, ip = sys.argv[1:]; lines = open(p).read().split("\n")
open(p, "w").write("\n".join(l for l in lines if l.strip() != f"- {ip}"))
PY
    sudo ufw status 2>/dev/null | grep -q "Status: active" && { sudo ufw delete allow from "$NET" to any port 53 proto udp >/dev/null 2>&1; sudo ufw delete allow from "$NET" to any port 53 proto tcp >/dev/null 2>&1; }
    sudo systemctl restart AdGuardHome
    echo "  ✓ Aegis no longer answers on your home network ($LAN)."
    echo "  ${B}Set your router's DNS back to automatic${R} (or to your internet provider's), or home devices lose the internet."
    return 0
  fi
  echo
  echo "${B}Aegis for the whole home${R}"
  echo "  Every device on your home network can use Aegis, including smart TVs, consoles and guests' phones,"
  echo "  once you set your router to hand it out."
  echo "  ${Y}${B}Only do this on a PC that's always on.${R} If it's off, devices at home can't load websites until"
  echo "  you set the router back. (Phones on Tailscale are looked after separately, as now.)"
  read -rp "  Carry on? [y/N] " a </dev/tty; [[ "$a" =~ ^[Yy] ]] || return 0
  sudo python3 - "$YAML" "$LAN" <<'PY'
import sys
p, ip = sys.argv[1:]; lines = open(p).read().split("\n")
if not any(l.strip() == f"- {ip}" for l in lines):
    in_dns = False
    for i, l in enumerate(lines):
        if l.startswith("dns:"): in_dns = True; continue
        if in_dns and l and not l.startswith(" "): break
        if in_dns and l.strip() == "bind_hosts:":
            ind = lines[i + 1][:len(lines[i + 1]) - len(lines[i + 1].lstrip())] or "    "
            lines.insert(i + 1, f"{ind}- {ip}"); break
    else:
        sys.exit("bind_hosts not found")
open(p, "w").write("\n".join(lines))
PY
  [ $? = 0 ] || { echo "  ✗ Couldn't update Aegis's settings."; return 1; }
  if sudo ufw status 2>/dev/null | grep -q "Status: active"; then
    sudo ufw allow from "$NET" to any port 53 proto udp comment 'Aegis DNS for the home network' >/dev/null
    sudo ufw allow from "$NET" to any port 53 proto tcp comment 'Aegis DNS for the home network' >/dev/null
  fi
  sudo systemctl restart AdGuardHome; sleep 3
  if python3 - "$LAN" <<'PY'
import socket, sys
pkt = b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x07example\x03com\x00\x00\x01\x00\x01"
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(5); s.sendto(pkt, (sys.argv[1], 53)); s.recv(512)
PY
  then echo "  ✓ Aegis now answers on your home network at ${B}$LAN${R}"
  else echo "  ✗ Aegis isn't answering on $LAN yet. Try:  sudo systemctl restart AdGuardHome"; return 1; fi
  echo
  echo "${B}Two settings in your router${R} (usually at http://$(ip -4 route | awk '/default/ {print $3; exit}'), login on its sticker):"
  echo "  1. Give this PC a fixed address: find 'DHCP reservation' or 'Address reservation' and reserve $LAN for it."
  echo "  2. Set the DNS server it hands out (often under LAN or DHCP settings) to $LAN, with no second DNS server."
  echo "     A second server would let adverts through."
  echo "  Devices pick it up the next time they reconnect to Wi-Fi (or restart them)."
  echo "  To undo:  mythstead aegis-home off"
}
[ "${1:-}" = home ] && { aegis_home "${2:-on}"; exit $?; }
if [ ! -x "$DIR/AdGuardHome" ]; then
  say "Installing AdGuard Home from its official source"
  if [ -n "${MYTHSTEAD:-}" ]; then   # from the installer: its long list of addresses goes to the install log (shown if it fails)
    out=$(set -o pipefail; curl -fsSL https://raw.githubusercontent.com/AdguardTeam/AdGuardHome/master/scripts/install.sh | sudo sh -s -- 2>&1) && rc=0 || rc=$?
    printf '%s\n' "$out" >>"${MYTHSTEAD_LOG:-/dev/null}"
    [ $rc = 0 ] || { printf '%s\n' "$out" | tail -n 15; exit 1; }
  else
    curl -fsSL https://raw.githubusercontent.com/AdguardTeam/AdGuardHome/master/scripts/install.sh | sudo sh -s -- -v
  fi
fi
# the program and your settings are here but not its service ("mythstead uninstall" keeps them): put the service back
if ! systemctl cat AdGuardHome.service >/dev/null 2>&1; then
  say "Putting AdGuard Home's service back (your Aegis settings are kept)"
  quiet sudo "$DIR/AdGuardHome" -s install || { echo "  ✗ Couldn't put AdGuard Home's service back. See:  $DIR/AdGuardHome -s status"; exit 1; }
fi

# Start after Tailscale, and keep trying if its address isn't there yet (for example just after start-up)
sudo mkdir -p /etc/systemd/system/AdGuardHome.service.d
sudo tee /etc/systemd/system/AdGuardHome.service.d/aegis.conf >/dev/null <<'EOF'
[Unit]
After=tailscaled.service network-online.target
Wants=tailscaled.service network-online.target
[Service]
Restart=always
RestartSec=10
EOF
sudo systemctl daemon-reload

if curl -fsS -m 3 -o /dev/null "http://127.0.0.1:3000/control/install/get_addresses" 2>/dev/null; then
  say "Setting up Aegis"
  echo "  Choose a username and password for Aegis's admin page."
  wd "Your Aegis admin username and password."
  if [ -n "${MYTHSTEAD_GUIDED:-}" ] && [ -n "${MYTHSTEAD_USER:-}" ] && [ ${#MYTHSTEAD_PASS} -ge 8 ]; then
    AUSER=$MYTHSTEAD_USER; P1=$MYTHSTEAD_PASS; P2=$P1; PWSET=1; echo "  Using your ${PRODUCT_NAME:-Mythstead} account for Aegis's admin page."
  else read -rp "  Username [$USER]: " AUSER </dev/tty; AUSER=${AUSER:-$USER}; fi
  while [ -z "${PWSET:-}" ]; do
    read -rsp "  Password (at least 8 characters, hidden): " P1 </dev/tty; echo
    read -rsp "  Same password again: " P2 </dev/tty; echo
    [ "$P1" = "$P2" ] && [ ${#P1} -ge 8 ] && break
    echo "  They didn't match, or it was shorter than 8 characters. Try again."
  done
  export AEGIS_USER="$AUSER" AEGIS_PW="$P1"      # passed in the environment, never on a command line
  BODY=$(python3 -c 'import json,os,sys; print(json.dumps({"web":{"ip":"127.0.0.1","port":int(sys.argv[1]),"status":"","can_autofix":False},"dns":{"ip":sys.argv[2],"port":53,"status":"","can_autofix":False},"username":os.environ["AEGIS_USER"],"password":os.environ["AEGIS_PW"]}))' "$WEB_PORT" "$TSIP")
  CODE=$(curl -s -o /tmp/aegis-setup.out -w '%{http_code}' -X POST http://127.0.0.1:3000/control/install/configure -H 'Content-Type: application/json' --data-binary @- <<<"$BODY")
  [ "$CODE" = 200 ] || { echo "  ✗ Setup didn't work: $(cat /tmp/aegis-setup.out)"; rm -f /tmp/aegis-setup.out; exit 1; }
  rm -f /tmp/aegis-setup.out
  # So Olympus can show what's blocked and pause it (only readable by you)
  mkdir -p "$(dirname "$CONF")"
  ( umask 077; python3 -c 'import json,os,sys; json.dump({"url":"http://127.0.0.1:"+sys.argv[1],"user":os.environ["AEGIS_USER"],"password":os.environ["AEGIS_PW"]}, open(sys.argv[2],"w"))' "$WEB_PORT" "$CONF" )
  unset P1 P2 BODY AEGIS_PW
  sleep 3
else
  echo "  Aegis is already set up."
fi

sudo systemctl restart AdGuardHome
printf '  Waiting for Aegis'
for _ in $(seq 1 30); do curl -fsS -m 2 -o /dev/null "http://127.0.0.1:$WEB_PORT/" 2>/dev/null && { echo " ✓"; break; }; printf '.'; sleep 2; done

say "Making the admin page reachable on your phone (https, port $TS_PORT)"
timeout 30 sudo tailscale serve --bg --https=$TS_PORT $WEB_PORT >/dev/null 2>&1 && echo "  ✓ https://$HOST:$TS_PORT" || echo "  ⚠ No phone (https) address yet: turn on HTTPS Certificates in the Tailscale admin page (DNS), then run: bash install.sh again"

# If this PC's firewall (ufw) is on, let your Tailscale devices reach it (otherwise phones can't look anything up)
if sudo ufw status 2>/dev/null | grep -q "Status: active"; then
  sudo ufw allow in on tailscale0 to any port 53 proto udp comment 'Aegis DNS over Tailscale' >/dev/null
  sudo ufw allow in on tailscale0 to any port 53 proto tcp comment 'Aegis DNS over Tailscale' >/dev/null
  echo "  ✓ Firewall: your Tailscale devices can use it"
fi

say "Checking it answers"
python3 - "$TSIP" <<'PY' && echo "  ✓ Aegis is answering on $TSIP" || echo "  ⚠ No answer from Aegis yet. Give it a minute, then run this again."
import socket, struct, sys
pkt = struct.pack(">HHHHHH", 7, 0x0100, 1, 0, 0, 0) + b"\x07example\x03com\x00" + struct.pack(">HH", 1, 1)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(5); s.sendto(pkt, (sys.argv[1], 53))
data = s.recv(512); sys.exit(0 if (data[3] & 15) == 0 else 1)
PY

HERE="$(cd "$(dirname "$0")" && pwd)"
say "The recommended settings"
if [ -f "$CONF" ]; then
  python3 "$HERE/defaults.py" apply || echo "  ⚠ Not all of them yet. They're tried again at the next update, or connect Aegis in Olympus."
else
  echo "  Open Olympus → Aegis → Your devices & setup, and sign in with Aegis's admin username and password."
  echo "  Olympus then switches them on (encrypted lookups, ad/tracker/scam lists updated daily)."
fi

say "Switch it on for your devices"
if [ -f /etc/systemd/system/aegis-switch.service ]; then
  echo "  ✓ Already on: your devices use Aegis whenever this PC is on."
elif sudo test -s /etc/aegis-switch/oauth.json; then   # switched on before an uninstall, which kept its key
  REUSE_KEY=1 switch_on || echo "  Not switched on. Try again any time:  mythstead aegis-switch"
else
  echo "  Aegis is installed but your devices don't use it yet, so nothing has changed for them."
  echo "  Is this PC on all the time (a home server)?"
  echo "    y = yes, it's always on: one setting in Tailscale, done once"
  echo "    n = no, it gets switched off: it switches your devices over by itself (needs a Tailscale key, 2 minutes)"
  if [ -n "${MYTHSTEAD_GUIDED:-}" ]; then on=s; else read -rp "  Always on? [y/n, or Enter to skip for now] " on </dev/tty || on=s; fi
  case "${on:-s}" in
    [Yy]*)
      echo
      echo "  1. Open https://login.tailscale.com/admin/dns"
      echo "  2. Nameservers → Add nameserver → Custom → enter  $TSIP  → Save"
      echo "  3. Switch on 'Override DNS servers'"
      echo "  Every device on your Tailscale then uses Aegis, at home and out."
      echo "  (If this PC is ever off, they can't load websites until it's back. If that might happen, run:"
      echo "   mythstead aegis-switch)"
      read -rp "  Press Enter when that's done " _ </dev/tty || true ;;
    [Nn]*) switch_on || echo "  Not switched on. Try again any time:  mythstead aegis-switch" ;;
    *) echo "  Skipped. Olympus shows both ways under Aegis → Your devices & setup." ;;
  esac
fi
# From the installer these last steps are in its closing to-do list and emergency kit instead
if ! by_installer; then
echo
echo "  On an Android phone: Settings → Network & internet → Private DNS → Off (or Automatic),"
echo "  otherwise the phone skips Aegis."
echo "  Note: YouTube's own ads come from the same servers as the videos, so no DNS blocker can stop"
echo "  them. For YouTube in Firefox, add the uBlock Origin add-on."
echo
echo "  Something won't load? Pause Aegis from Olympus for 10 minutes, or open the admin page:"
echo "     https://$HOST:$TS_PORT   (or http://localhost:$WEB_PORT on this PC)"
echo "  To turn it off completely:  sudo systemctl disable --now aegis-switch aegis-switch-check.timer && sudo aegis-switch off"
fi

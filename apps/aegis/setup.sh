#!/usr/bin/env bash
# Aegis: blocks ads and trackers on your devices (AdGuard Home), wherever they are, through Tailscale.
# It answers only on this PC's Tailscale address, so it never changes how this PC itself gets online.
#   mytheon add aegis          install, or check it's all set up
set -euo pipefail
# Mytheon: use the media folder chosen when Mytheon was installed
MEDIA_DIR="${MEDIA_DIR:-$(grep -oP '^MEDIA_DIR=\K.*' "$HOME/.mytheon/settings.env" 2>/dev/null | tr -d '"' || true)}"; MEDIA_DIR="${MEDIA_DIR:-$MEDIA_DIR}"
DIR=/opt/AdGuardHome
WEB_PORT=3080   # its admin page, on this PC only
TS_PORT=4553    # the admin page over Tailscale (https)
CONF="$HOME/.mytheon/aegis.json"
say(){ printf '\n\033[38;2;224;128;95m▸ %s\033[0m\n' "$*"; }
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
TSIP=$(tailscale ip -4 2>/dev/null | head -1 || true)
HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
[ -n "$TSIP" ] && [ -n "$HOST" ] || { echo "Couldn't get this PC's Tailscale address. Is Tailscale running? (tailscale status)"; exit 1; }

sudo -v
if [ ! -x "$DIR/AdGuardHome" ]; then
  say "Installing AdGuard Home from its official source"
  curl -fsSL https://raw.githubusercontent.com/AdguardTeam/AdGuardHome/master/scripts/install.sh | sudo sh -s -- -v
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
  echo "Choose a username and password for Aegis's admin page. Put them on your emergency kit."
  read -rp "Username [$USER]: " AUSER </dev/tty; AUSER=${AUSER:-$USER}
  while :; do
    read -rsp "Password (at least 8 characters, hidden): " P1 </dev/tty; echo
    read -rsp "Same password again: " P2 </dev/tty; echo
    [ "$P1" = "$P2" ] && [ ${#P1} -ge 8 ] && break
    echo "They didn't match, or it was shorter than 8 characters. Try again."
  done
  export AEGIS_USER="$AUSER" AEGIS_PW="$P1"      # passed in the environment, never on a command line
  BODY=$(python3 -c 'import json,os,sys; print(json.dumps({"web":{"ip":"127.0.0.1","port":int(sys.argv[1]),"status":"","can_autofix":False},"dns":{"ip":sys.argv[2],"port":53,"status":"","can_autofix":False},"username":os.environ["AEGIS_USER"],"password":os.environ["AEGIS_PW"]}))' "$WEB_PORT" "$TSIP")
  CODE=$(curl -s -o /tmp/aegis-setup.out -w '%{http_code}' -X POST http://127.0.0.1:3000/control/install/configure -H 'Content-Type: application/json' --data-binary @- <<<"$BODY")
  [ "$CODE" = 200 ] || { echo "✗ Setup didn't work: $(cat /tmp/aegis-setup.out)"; rm -f /tmp/aegis-setup.out; exit 1; }
  rm -f /tmp/aegis-setup.out
  # So Olympus can show what's blocked and pause it (only readable by you)
  mkdir -p "$(dirname "$CONF")"
  ( umask 077; python3 -c 'import json,os,sys; json.dump({"url":"http://127.0.0.1:"+sys.argv[1],"user":os.environ["AEGIS_USER"],"password":os.environ["AEGIS_PW"]}, open(sys.argv[2],"w"))' "$WEB_PORT" "$CONF" )
  unset P1 P2 BODY AEGIS_PW
  sleep 3
else
  echo "Aegis is already set up."
fi

sudo systemctl restart AdGuardHome
printf 'Waiting for Aegis'
for _ in $(seq 1 30); do curl -fsS -m 2 -o /dev/null "http://127.0.0.1:$WEB_PORT/" 2>/dev/null && { echo " ✓"; break; }; printf '.'; sleep 2; done

say "Making the admin page reachable on your phone (https, port $TS_PORT)"
sudo tailscale serve --bg --https=$TS_PORT $WEB_PORT >/dev/null && echo "✓ https://$HOST:$TS_PORT"

# If this PC's firewall (ufw) is on, let your Tailscale devices reach it (otherwise phones can't look anything up)
if sudo ufw status 2>/dev/null | grep -q "Status: active"; then
  sudo ufw allow in on tailscale0 to any port 53 proto udp comment 'Aegis DNS over Tailscale' >/dev/null
  sudo ufw allow in on tailscale0 to any port 53 proto tcp comment 'Aegis DNS over Tailscale' >/dev/null
  echo "✓ Firewall: your Tailscale devices can use it"
fi

say "Checking it answers"
python3 - "$TSIP" <<'PY' && echo "✓ Aegis is answering on $TSIP" || echo "⚠ No answer from Aegis yet. Give it a minute, then run this again."
import socket, struct, sys
pkt = struct.pack(">HHHHHH", 7, 0x0100, 1, 0, 0, 0) + b"\x07example\x03com\x00" + struct.pack(">HH", 1, 1)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(5); s.sendto(pkt, (sys.argv[1], 53))
data = s.recv(512); sys.exit(0 if (data[3] & 15) == 0 else 1)
PY

say "Done. Two settings to switch it on for your devices:"
echo
echo "  1. Tailscale admin page (login.tailscale.com/admin/dns):"
echo "       Nameservers → Add nameserver → Custom → $TSIP → Save"
echo "       then switch on 'Override DNS servers'."
echo "     From then on, every device with Tailscale on gets ads and trackers blocked, anywhere."
echo "  2. On your Android phone: Settings → Network & internet → Private DNS → Off (or Automatic),"
echo "     otherwise the phone skips Aegis."
echo
echo "  Something won't load? Pause Aegis from Olympus for 10 minutes, or open the admin page:"
echo "     https://$HOST:$TS_PORT   (or http://localhost:$WEB_PORT on this PC)"
echo "  To turn it off completely: remove $TSIP from the Tailscale DNS page."

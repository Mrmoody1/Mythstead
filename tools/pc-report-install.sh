#!/usr/bin/env bash
# Lets Olympus show this PC (CPU, temperature, memory, graphics, storage, on or off). Run on the OTHER PC, for example
# your main PC when Mythstead lives on a mini PC. Olympus gives you the exact line in Settings › Your PCs:
#
#   curl -fsSL https://<server>.ts.net:9443/pc/install.sh | bash -s -- <key> https://<server>.ts.net:9443
#   sudo bash /opt/mythstead-pc-report/remove.sh   (take it off this PC again, any time)
#
# It only reports: no apps run here and nothing else on this PC changes. It answers on this PC's Tailscale address
# only, and only to Olympus's key.
set -euo pipefail
G=$'\033[38;2;127;185;138m'; RD=$'\033[38;2;224;106;95m'; B=$'\033[1m'; R=$'\033[0m'
die(){ echo "${RD}✗ $*${R}"; exit 1; }
DIR=/opt/mythstead-pc-report; CONF=/etc/mythstead-pc-report; SVC=mythstead-pc-report

if [ "${1:-}" = --remove ]; then
  sudo systemctl disable --now "$SVC" >/dev/null 2>&1 || true
  sudo rm -rf "$DIR" "$CONF" "/etc/systemd/system/$SVC.service"; sudo systemctl daemon-reload
  echo "${G}✓ Removed. Olympus will show this PC as off; remove it there in Settings › Your PCs.${R}"; exit 0
fi

KEY="${1:-}"; BASE="${2:-}"
[[ "$KEY" =~ ^[A-Za-z0-9_-]{20,}$ ]] && [[ "$BASE" =~ ^https?:// ]] || die "Copy the whole line from Olympus › Settings › Your PCs (it has this PC's key in it)."
[ "$(uname -s)" = Linux ] || die "This is for Linux. On Windows, see Olympus › Settings › Your PCs."
command -v tailscale >/dev/null || die "Tailscale isn't on this PC. Install it and sign in with the same account as your server, then run this again."
tailscale ip -4 >/dev/null 2>&1 || die "Tailscale is installed but not connected. Turn it on (sudo tailscale up), then run this again."
command -v python3 >/dev/null || sudo apt-get install -y -qq python3 >/dev/null 2>&1

echo "${B}Letting Olympus show this PC${R}"
sudo -v || die "Your password is needed to set it up."
sudo mkdir -p "$DIR" "$CONF"
curl -fsSL "$BASE/pc/pc-report.py" -o /tmp/pc-report.py || die "Couldn't reach Olympus at $BASE. Check Tailscale is on on both PCs."
sudo install -m 755 /tmp/pc-report.py "$DIR/pc-report.py"; rm -f /tmp/pc-report.py
# Performance (power mode and clean-up) from Olympus: the same tool the server uses, and sudo allows this helper nothing else
if curl -fsSL "$BASE/pc/mythstead-perf.sh" -o /tmp/mythstead-perf.sh; then
  sudo install -m 755 -o root -g root /tmp/mythstead-perf.sh "$DIR/mythstead-perf.sh"; rm -f /tmp/mythstead-perf.sh
  printf 'mythstead-pc ALL=(root) NOPASSWD: %s/mythstead-perf.sh power-set *, %s/mythstead-perf.sh cleanup-preview, %s/mythstead-perf.sh cleanup\n' "$DIR" "$DIR" "$DIR" \
    | sudo tee /etc/sudoers.d/91-mythstead-pc >/dev/null
  sudo chmod 440 /etc/sudoers.d/91-mythstead-pc
  sudo visudo -cf /etc/sudoers.d/91-mythstead-pc >/dev/null || sudo rm -f /etc/sudoers.d/91-mythstead-pc
fi
# so it can be taken off later without the server:  sudo bash /opt/mythstead-pc-report/remove.sh
sudo tee "$DIR/remove.sh" >/dev/null <<'RM'
#!/usr/bin/env bash
systemctl disable --now mythstead-pc-report mythstead-pc-drives.timer >/dev/null 2>&1
rm -rf /opt/mythstead-pc-report /etc/mythstead-pc-report /etc/sudoers.d/91-mythstead-pc /etc/systemd/system/mythstead-pc-report.service \
       /etc/systemd/system/mythstead-pc-drives.service /etc/systemd/system/mythstead-pc-drives.timer
systemctl daemon-reload; userdel mythstead-pc >/dev/null 2>&1
echo "✓ Removed. Olympus shows this PC as off; remove it there in Settings › PCs."
RM
sudo chmod 755 "$DIR/remove.sh"
id -u mythstead-pc >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin mythstead-pc
printf '%s\n' "$KEY" | sudo tee "$CONF/key" >/dev/null
sudo chown mythstead-pc: "$CONF/key"; sudo chmod 600 "$CONF/key"
sudo tee "/etc/systemd/system/$SVC.service" >/dev/null <<UNIT
[Unit]
Description=Mythstead: lets Olympus show this PC
After=network-online.target tailscaled.service
Wants=network-online.target

[Service]
User=mythstead-pc
ExecStart=/usr/bin/python3 $DIR/pc-report.py
Restart=always
RestartSec=10
ProtectHome=read-only
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
UNIT
# drives' health (SMART): reading it needs root, so a small timer does it every 30 minutes and leaves a file pc-report reads
command -v smartctl >/dev/null || sudo apt-get install -y -qq smartmontools >/dev/null 2>&1 || true
if curl -fsSL "$BASE/pc/argus-health.sh" -o /tmp/argus-health.sh; then
  sudo install -m 755 /tmp/argus-health.sh "$DIR/argus-health.sh"; rm -f /tmp/argus-health.sh
  sudo tee /etc/systemd/system/mythstead-pc-drives.service >/dev/null <<UNIT
[Unit]
Description=Mythstead: read this PC's drives' health for Olympus
[Service]
Type=oneshot
ExecStart=/bin/bash $DIR/argus-health.sh
UNIT
  sudo tee /etc/systemd/system/mythstead-pc-drives.timer >/dev/null <<'UNIT'
[Unit]
Description=Mythstead: read this PC's drives' health every 30 minutes
[Timer]
OnBootSec=2min
OnUnitActiveSec=30min
[Install]
WantedBy=timers.target
UNIT
fi
sudo systemctl daemon-reload
sudo systemctl enable --now mythstead-pc-drives.timer >/dev/null 2>&1 || true
sudo systemctl start mythstead-pc-drives.service >/dev/null 2>&1 || true
sudo systemctl enable "$SVC" >/dev/null 2>&1
sudo systemctl restart "$SVC"
# a firewall that blocks Tailscale would hide it from Olympus
if command -v ufw >/dev/null && sudo ufw status 2>/dev/null | grep -q "Status: active"; then
  sudo ufw allow in on tailscale0 to any port 7798 proto tcp >/dev/null
fi
IP=$(tailscale ip -4 | head -1)
for _ in 1 2 3 4 5 6; do
  curl -fs -m 3 -H "Authorization: Bearer $KEY" "http://$IP:7798/stats" >/dev/null && {
    echo "${G}✓ Done. Olympus shows this PC within a few seconds.${R}"
    echo "  To take it off this PC later:  sudo bash $DIR/remove.sh"; exit 0; }
  sleep 2
done
die "It's installed, but not answering yet. See:  sudo journalctl -u $SVC -n 20"

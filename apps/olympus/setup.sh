#!/usr/bin/env bash
# Runs Olympus (the home screen) as a background service that starts with the PC.
# Called by the Mythstead installer. Everything Olympus needs to know (which apps are installed,
# their ports, phone alerts) is in ~/.mythstead/settings.env, which the service reads directly,
# so changing a setting only needs:  sudo systemctl restart olympus
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
SETTINGS="${MYTHSTEAD_SETTINGS:-$HOME/.mythstead/settings.env}"
[ -f "$SETTINGS" ] || { echo "Missing $SETTINGS. Run the Mythstead installer."; exit 1; }
command -v python3 >/dev/null || { echo "python3 is missing: sudo apt install python3"; exit 1; }

sudo tee /etc/systemd/system/olympus.service >/dev/null <<EOF
[Unit]
Description=Olympus home screen (Mythstead)
After=network-online.target navidrome.service jellyfin.service docker.service
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$DIR
EnvironmentFile=$SETTINGS
ExecStart=/usr/bin/python3 $DIR/server.py
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable olympus >/dev/null 2>&1
sudo systemctl restart olympus
sleep 1
systemctl is-active --quiet olympus || { echo "Olympus didn't start. See why with:  journalctl -u olympus -n 30 --no-pager"; exit 1; }

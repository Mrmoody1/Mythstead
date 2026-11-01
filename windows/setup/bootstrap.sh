#!/bin/bash
# Runs once as root inside the Mythstead WSL system: makes the 'mythstead' user, switches on systemd,
# and copies Mythstead in. Called by setup.ps1 with the Windows folder that holds the download.
set -euo pipefail
SRC="$1"
U=mythstead
if ! id "$U" >/dev/null 2>&1; then
  useradd -m -s /bin/bash -G sudo "$U"
  passwd -d "$U" >/dev/null           # no password: this system is only reachable from your Windows account
fi
# This hidden system belongs to one Windows user, and Mythstead's setup needs to install software in it without
# asking for a Linux password nobody knows, so the mythstead user may use sudo freely here.
echo "$U ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/90-mythstead && chmod 440 /etc/sudoers.d/90-mythstead
cat > /etc/wsl.conf <<CONF
[boot]
systemd=true
[user]
default=$U
[automount]
options = "metadata,uid=1000,gid=1000,umask=022"
[interop]
appendWindowsPath=false
CONF
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null 2>&1 || true
apt-get install -y -qq python3 rsync unzip curl ca-certificates >/dev/null 2>&1 || true
install -d -o "$U" -g "$U" /home/$U/mythstead-src
rsync -a --delete "$SRC/" /home/$U/mythstead-src/
chown -R "$U:$U" /home/$U/mythstead-src
find /home/$U/mythstead-src -name '*.sh' -exec chmod +x {} +
echo BOOTSTRAP_OK

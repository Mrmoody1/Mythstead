#!/usr/bin/env bash
# Hermes: your own Drive. Files and folders on all your devices, synced, with share links.
# Mythstead's own app (web-setup.sh) on top of Nextcloud, which does the syncing and keeps the share links.
# Files are kept in $MEDIA_DIR/drive. Reached over Tailscale (https), on this PC and your phone.
#   mythstead add hermes          install, or update to the latest Nextcloud
set -euo pipefail
V="$(cd "$(dirname "$0")/../.." && pwd)/versions.conf"; [ -f "$V" ] && . "$V"   # the tested versions
# Mythstead: use the media folder chosen when Mythstead was installed
MEDIA_DIR="${MEDIA_DIR:-$(grep -oP '^MEDIA_DIR=\K.*' "$HOME/.mythstead/settings.env" 2>/dev/null | tr -d '"' || true)}"; MEDIA_DIR="${MEDIA_DIR:-$MEDIA_DIR}"
DIR=/opt/hermes
DATA=$MEDIA_DIR/drive
PORT=8081      # on this PC only (it opens through the Tailscale address below)
TS_PORT=7843   # https over Tailscale
. "$(dirname "${BASH_SOURCE[0]}")/../../tools/look.sh"   # say, quiet, chatter: one tidy block per app under the installer
wd(){ printf '\n  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "$*"; }   # yellow = goes on your emergency kit
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
command -v docker >/dev/null || { echo "Docker isn't installed."; exit 1; }
sudo docker compose version >/dev/null 2>&1 || { echo "Needs 'docker compose' (the Compose plugin)."; exit 1; }
HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
[ -n "$HOST" ] || { echo "Couldn't get this PC's Tailscale name. Is Tailscale running? (tailscale status)"; exit 1; }
URL="https://$HOST:$TS_PORT"

sudo -v
say "Setting up Hermes in $DIR (files are kept in $DATA)"
sudo mkdir -p "$DIR/html" "$DIR/pgdata" "$DIR/redis" "$DIR/backup" "$DIR/secrets" "$DATA"
sudo mkdir -p "$MEDIA_DIR/documents"     # Athena's letters and bills, shown read-only in your Drive (when Athena is added)
sudo chown 33:33 "$DATA" && sudo chmod 770 "$DATA"        # Nextcloud runs as www-data (33)
sudo chmod 700 "$DIR/secrets"

if ! sudo test -f "$DIR/.env"; then
  DBPASS=$(python3 -c 'import secrets,string;print("".join(secrets.choice(string.ascii_letters+string.digits) for _ in range(32)))')
  echo "COMPOSE_PROJECT_NAME=hermes" | sudo tee "$DIR/.env" >/dev/null
  echo "DB_PASSWORD=$DBPASS" | sudo tee -a "$DIR/.env" >/dev/null
  sudo chmod 600 "$DIR/.env"
fi
# First time = Nextcloud hasn't been installed yet (also covers a run that stopped part way)
FIRST=0
if ! sudo test -f "$DIR/html/config/config.php" || ! sudo grep -q "'installed' => true" "$DIR/html/config/config.php"; then
  FIRST=1
  if [ -n "${MYTHSTEAD_PASS:-}" ] && [ ${#MYTHSTEAD_PASS} -ge 10 ]; then
    AUSER=$MYTHSTEAD_USER; P1=$MYTHSTEAD_PASS; P2=$P1      # your Mythstead account
  else
  say "Create your Hermes account"
  [ -n "${MYTHSTEAD_PASS:-}" ] && echo "  Hermes (Nextcloud) needs a password of at least 10 characters, so it gets its own."
  echo "  Choose a username and password."
  wd "Your Hermes username and password."
  GP=${MS_DRIVE_PASS:-}; [ -z "$GP" ] && [ ${#MYTHSTEAD_PASS} -ge 10 ] && GP=$MYTHSTEAD_PASS
  if [ -n "${MYTHSTEAD_GUIDED:-}" ] && [ -n "${MYTHSTEAD_USER:-}" ] && [ ${#GP} -ge 10 ]; then
    AUSER=$MYTHSTEAD_USER; P1=$GP; P2=$GP; PWSET=1; echo "  Using the username $AUSER and the Drive password you chose."
  else read -rp "  Username [$USER]: " AUSER </dev/tty; AUSER=${AUSER:-$USER}; fi
  unset GP
  while [ -z "${PWSET:-}" ]; do
    read -rsp "  Password (at least 10 characters, hidden): " P1 </dev/tty; echo
    read -rsp "  Same password again: " P2 </dev/tty; echo
    [ "$P1" = "$P2" ] && [ ${#P1} -ge 10 ] && break
    echo "  They didn't match, or it was shorter than 10 characters. Try again."
  done
  fi
  # Handed to Nextcloud once, as files, and deleted as soon as it's installed
  printf '%s' "$AUSER" | sudo tee "$DIR/secrets/admin_user" >/dev/null
  printf '%s' "$P1" | sudo tee "$DIR/secrets/admin_password" >/dev/null
  sudo chmod 600 "$DIR/secrets/admin_user" "$DIR/secrets/admin_password"   # named: the folder is root-only, so * can't be seen
  unset P1 P2
fi

write_compose(){ # $1 = 1 to include the one-time admin secrets
  local admin=""
  if [ "$1" = 1 ]; then admin="      NEXTCLOUD_ADMIN_USER_FILE: /run/secrets/admin_user
      NEXTCLOUD_ADMIN_PASSWORD_FILE: /run/secrets/admin_password"; fi
  sudo tee "$DIR/docker-compose.yml" >/dev/null <<EOF
services:
  db:
    image: ${IMG_HERMES_POSTGRES:-docker.io/library/postgres:18}
    container_name: hermes-db
    restart: unless-stopped
    volumes:
      - $DIR/pgdata:/var/lib/postgresql
    environment:
      POSTGRES_DB: nextcloud
      POSTGRES_USER: nextcloud
      POSTGRES_PASSWORD: \${DB_PASSWORD}
  redis:
    image: ${IMG_HERMES_VALKEY:-docker.io/valkey/valkey:9-alpine}
    container_name: hermes-redis
    restart: unless-stopped
    volumes:
      - $DIR/redis:/data
  app:
    image: ${IMG_NEXTCLOUD:-docker.io/library/nextcloud:stable}
    container_name: hermes
    restart: unless-stopped
    depends_on: [db, redis]
    ports:
      - "127.0.0.1:$PORT:80"
    volumes:
      - $DIR/html:/var/www/html
      - $DATA:/var/www/html/data
      - $MEDIA_DIR/documents:/mnt/athena:ro
      - $DIR/mythstead-https.conf:/etc/apache2/conf-enabled/mythstead-https.conf:ro
$( [ "$1" = 1 ] && printf '      - %s/secrets:/run/secrets:ro\n' "$DIR" )
    environment:
      POSTGRES_HOST: db
      POSTGRES_DB: nextcloud
      POSTGRES_USER: nextcloud
      POSTGRES_PASSWORD: \${DB_PASSWORD}
      REDIS_HOST: redis
      NEXTCLOUD_TRUSTED_DOMAINS: "$HOST localhost 127.0.0.1"
      OVERWRITECLIURL: "$URL"
      TRUSTED_PROXIES: "127.0.0.1 172.16.0.0/12"
      PHP_UPLOAD_LIMIT: 16G
      PHP_MEMORY_LIMIT: 1G
$admin
  cron:
    image: ${IMG_NEXTCLOUD:-docker.io/library/nextcloud:stable}
    container_name: hermes-cron
    restart: unless-stopped
    depends_on: [app]
    entrypoint: /cron.sh
    volumes:
      - $DIR/html:/var/www/html
      - $DATA:/var/www/html/data
      - $MEDIA_DIR/documents:/mnt/athena:ro
EOF
}
# Opened through Tailscale's phone address (https) it says https; opened on this PC (localhost) it stays plain http.
# (Forcing the Tailscale address for everything broke it on Windows, where the PC itself isn't on Tailscale.)
sudo tee "$DIR/mythstead-https.conf" >/dev/null <<'CONF'
SetEnvIfNoCase Host "\.ts\.net(:[0-9]+)?$" HTTPS=on
CONF
write_compose $FIRST

if [ $FIRST = 1 ]; then
  # Nextcloud never finished installing here, so nothing in its database is yours: a half-made one (a run that
  # stopped part way) makes the next try fail ("permission denied for table oc_migrations"), so start it afresh
  if sudo test -n "$(sudo ls -A "$DIR/pgdata" 2>/dev/null)"; then
    (cd "$DIR" && sudo docker compose down >/dev/null 2>&1) || true
    sudo rm -rf "$DIR/pgdata" "$DIR/html/config/config.php"; sudo mkdir -p "$DIR/pgdata"
  fi
  # The Drive folder still holds an earlier install's Drive (Mythstead removed, its media folder kept): Nextcloud
  # refuses to start over it ("files already exist for this user"). Keep it, renamed, and start with an empty one.
  if sudo test -e "$DATA/.ocdata" || sudo test -n "$(sudo find "$DATA" -maxdepth 1 -name 'appdata_*' -print -quit 2>/dev/null)"; then
    OLD="$DATA.before-$(date +%Y-%m-%d-%H%M)"
    sudo mv "$DATA" "$OLD"; sudo mkdir -p "$DATA"; sudo chown 33:33 "$DATA"; sudo chmod 770 "$DATA"
    echo "  Your Drive folder had an earlier install's Drive in it. It's kept as $OLD; copy anything you need from it into Hermes."
  fi
fi

say "Downloading and starting (the first time takes a few minutes)"
bash "$(dirname "${BASH_SOURCE[0]}")/../../tools/compose-pull.sh" "$DIR" && (cd "$DIR" && sudo docker compose up -d 2>&1 | chatter 4)
printf '  Waiting for Hermes to finish setting itself up'
for _ in $(seq 1 120); do
  sudo docker exec -u www-data hermes php occ status --output=json 2>/dev/null | grep -q '"installed":true' && { echo " ✓"; break; }
  printf '.'; sleep 5
done
sudo docker exec -u www-data hermes php occ status --output=json 2>/dev/null | grep -q '"installed":true' || {
  echo; echo "  ✗ It didn't finish. See why with:  cd $DIR && sudo docker compose logs --tail 40 app"; exit 1; }

if [ $FIRST = 1 ]; then          # forget the one-time secrets
  sudo rm -f "$DIR/secrets/admin_user" "$DIR/secrets/admin_password"
  write_compose 0
  (cd "$DIR" && sudo docker compose up -d 2>&1 | chatter 1)
  sudo docker exec -u www-data hermes php occ background:cron >/dev/null       # background jobs via the cron container
  sudo docker exec -u www-data hermes php occ maintenance:repair --include-expensive >/dev/null 2>&1 || true
  sudo docker exec -u www-data hermes php occ config:system:set default_phone_region --value=GB >/dev/null || true
  sudo docker exec -u www-data hermes php occ config:system:set skeletondirectory --value= >/dev/null || true   # your Drive starts empty
  sudo docker exec -u www-data hermes php occ config:system:set templatedirectory --value= >/dev/null || true
fi

# older versions kept the Tailscale address for everything; make sure that's gone
sudo docker exec -u www-data hermes php occ config:system:delete overwritehost >/dev/null 2>&1 || true
sudo docker exec -u www-data hermes php occ config:system:delete overwriteprotocol >/dev/null 2>&1 || true

say "Making it reachable over Tailscale (https, port $TS_PORT)"
timeout 30 sudo tailscale serve --bg --https=$TS_PORT $PORT >/dev/null 2>&1 && echo "  ✓ $URL" || echo "  ⚠ No phone (https) address yet: turn on HTTPS Certificates in the Tailscale admin page (DNS), then run: bash install.sh again"

say "Copying the database every night before the backup"
sudo tee /etc/systemd/system/hermes-dump.service >/dev/null <<EOF
[Unit]
Description=Hermes: copy the Drive database for the nightly backup
[Service]
Type=oneshot
ExecStart=/bin/sh -c 'docker exec hermes-db pg_dump -U nextcloud -d nextcloud --clean --if-exists > $DIR/backup/hermes.sql.tmp && mv $DIR/backup/hermes.sql.tmp $DIR/backup/hermes.sql'
EOF
sudo tee /etc/systemd/system/hermes-dump.timer >/dev/null <<'EOF'
[Unit]
Description=Copy Hermes's database at 2:45 every night (backups run at 3)
[Timer]
OnCalendar=*-*-* 02:45
Persistent=true
[Install]
WantedBy=timers.target
EOF
sudo systemctl daemon-reload && sudo systemctl enable --now hermes-dump.timer >/dev/null 2>&1
sudo systemctl start hermes-dump.service && echo "  ✓ First copy made"

say "Starting Hermes's own app (your files, in Mythstead's style)"
bash "$(dirname "${BASH_SOURCE[0]}")/web-setup.sh"

# From the installer these last steps are in its closing to-do list and emergency kit instead
if ! by_installer; then
say "Done"
HP=$(grep -oP '^TS_HERMES=\K.*' "$HOME/.mythstead/settings.env" 2>/dev/null || echo 7844)
echo "  Open Hermes:  https://$HOST:$HP   (on this PC: http://localhost:$(grep -oP '^PORT_HERMES=\K.*' "$HOME/.mythstead/settings.env" 2>/dev/null || echo 8099))"
echo "  On your phone: open that address, then ⋮ → Add to Home screen."
echo
echo "  To keep a folder in step (offline too): the Nextcloud app (phone) or Nextcloud desktop app (computers),"
echo "  with the server address $URL"
echo "  Your photos already back up to Mnemosyne, so you don't need Nextcloud's photo upload."
fi

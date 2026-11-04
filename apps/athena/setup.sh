#!/usr/bin/env bash
# Athena: your own documents app (Paperless-ngx). Letters, bills, payslips and scans become
# searchable: it reads the text in every page, so you can find anything by a word in it.
#   mythstead add athena          install, or update to the latest Paperless-ngx
set -euo pipefail
# Mythstead: use the media folder chosen when Mythstead was installed
MEDIA_DIR="${MEDIA_DIR:-$(grep -oP '^MEDIA_DIR=\K.*' "$HOME/.mythstead/settings.env" 2>/dev/null | tr -d '"' || true)}"; MEDIA_DIR="${MEDIA_DIR:-$MEDIA_DIR}"
DIR=/opt/athena
DOCS=$MEDIA_DIR/documents              # where Paperless keeps your documents
DROP=$MEDIA_DIR/inbox/documents        # put things here (or use the Olympus drop box) to add them
PORT=8010      # on this PC only
TS_PORT=8843   # https over Tailscale, for your phone
say(){ printf '\n\033[38;2;224;128;95m▸ %s\033[0m\n' "$*"; }
wd(){ printf '\n  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "$*"; }   # yellow = goes on your emergency kit
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
command -v docker >/dev/null || { echo "Docker isn't installed."; exit 1; }
sudo docker compose version >/dev/null 2>&1 || { echo "Needs 'docker compose' (the Compose plugin)."; exit 1; }
HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
[ -n "$HOST" ] || { echo "Couldn't get this PC's Tailscale name. Is Tailscale running? (tailscale status)"; exit 1; }
URL="https://$HOST:$TS_PORT"
TZNAME=$(timedatectl show -p Timezone --value 2>/dev/null || echo Europe/London)

sudo -v
say "Setting up Athena in $DIR (documents are kept in $DOCS)"
sudo mkdir -p "$DIR/data" "$DIR/pgdata" "$DIR/redis" "$DIR/export" "$DIR/backup" "$DOCS" "$DROP"
sudo chown -R "$(id -u):$(id -g)" "$DOCS" "$DROP" "$DIR/data" "$DIR/export"

NEW=0
if ! sudo test -f "$DIR/.env"; then
  NEW=1
  DBPASS=$(python3 -c 'import secrets,string;print("".join(secrets.choice(string.ascii_letters+string.digits) for _ in range(32)))')
  SECRET=$(python3 -c 'import secrets;print(secrets.token_urlsafe(64))')
  sudo tee "$DIR/.env" >/dev/null <<EOF
COMPOSE_PROJECT_NAME=athena
DB_PASSWORD=$DBPASS
EOF
  sudo tee "$DIR/paperless.env" >/dev/null <<EOF
# Paperless-ngx settings (see docs.paperless-ngx.com/configuration)
USERMAP_UID=$(id -u)
USERMAP_GID=$(id -g)
PAPERLESS_SECRET_KEY=$SECRET
PAPERLESS_URL=$URL
PAPERLESS_CSRF_TRUSTED_ORIGINS=$URL,http://localhost:$PORT,http://127.0.0.1:$PORT
PAPERLESS_ALLOWED_HOSTS=$HOST,localhost,127.0.0.1
PAPERLESS_TIME_ZONE=$TZNAME
PAPERLESS_OCR_LANGUAGE=eng
PAPERLESS_CONSUMER_RECURSIVE=true
PAPERLESS_CONSUMER_POLLING=15
PAPERLESS_FILENAME_FORMAT={{ created_year }}/{{ correspondent }}/{{ title }}
EOF
  sudo chmod 600 "$DIR/.env" "$DIR/paperless.env"
fi

# it answers on this PC's own address too, not only the Tailscale one (needed on Windows, where the PC isn't on Tailscale)
sudo grep -q '^PAPERLESS_ALLOWED_HOSTS=' "$DIR/paperless.env" 2>/dev/null \
  || echo "PAPERLESS_ALLOWED_HOSTS=$HOST,localhost,127.0.0.1" | sudo tee -a "$DIR/paperless.env" >/dev/null

# Paperless-ngx's official setup (Postgres + Valkey + Paperless), with your folders and this PC only.
sudo tee "$DIR/docker-compose.yml" >/dev/null <<EOF
services:
  broker:
    image: docker.io/valkey/valkey:9-alpine
    container_name: athena-broker
    restart: unless-stopped
    volumes:
      - $DIR/redis:/data
  db:
    image: docker.io/library/postgres:18
    container_name: athena-db
    restart: unless-stopped
    volumes:
      - $DIR/pgdata:/var/lib/postgresql
    environment:
      POSTGRES_DB: paperless
      POSTGRES_USER: paperless
      POSTGRES_PASSWORD: \${DB_PASSWORD}
  webserver:
    image: ghcr.io/paperless-ngx/paperless-ngx:latest
    container_name: athena
    restart: unless-stopped
    depends_on: [db, broker]
    ports:
      - "127.0.0.1:$PORT:8000"
    volumes:
      - $DIR/data:/usr/src/paperless/data
      - $DOCS:/usr/src/paperless/media
      - $DIR/export:/usr/src/paperless/export
      - $DROP:/usr/src/paperless/consume
    env_file: paperless.env
    environment:
      PAPERLESS_REDIS: redis://broker:6379
      PAPERLESS_DBHOST: db
      PAPERLESS_DBENGINE: postgresql
      PAPERLESS_DBPASS: \${DB_PASSWORD}
EOF

say "Downloading and starting (the first time takes a few minutes)"
bash "$(dirname "${BASH_SOURCE[0]}")/../../tools/compose-pull.sh" "$DIR" && (cd "$DIR" && sudo docker compose up -d 2>&1 | tail -n 4)
printf 'Waiting for Athena to start (the first start sets up its database, which can take ten minutes on a slower PC)'
for i in $(seq 1 300); do
  curl -s -m 2 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/" 2>/dev/null | grep -qE '^(200|30[12])$' && { echo " ✓"; break; }
  [ $((i % 20)) = 0 ] && printf ' %s min' $((i * 3 / 60)) || printf '.'
  sleep 3
done
curl -s -m 2 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/" | grep -qE '^(200|30[12])$' || {
  echo; echo "✗ It didn't start. See why with:  cd $DIR && sudo docker compose logs --tail 40 webserver"; exit 1; }

if [ $NEW = 1 ] && [ -n "${MYTHSTEAD_PASS:-}" ]; then
  # Paperless finishes setting up its database a little after its page answers, so try for up to 2 minutes
  for _ in $(seq 1 12); do
    if DJANGO_SUPERUSER_USERNAME="$MYTHSTEAD_USER" DJANGO_SUPERUSER_PASSWORD="$MYTHSTEAD_PASS" DJANGO_SUPERUSER_EMAIL="" \
      sudo --preserve-env=DJANGO_SUPERUSER_USERNAME,DJANGO_SUPERUSER_PASSWORD,DJANGO_SUPERUSER_EMAIL \
      sh -c "cd '$DIR' && docker compose exec -T -e DJANGO_SUPERUSER_USERNAME -e DJANGO_SUPERUSER_PASSWORD -e DJANGO_SUPERUSER_EMAIL webserver createsuperuser --noinput" >>/tmp/athena-account.log 2>&1
    then echo "✓ Your account is ready (same as your Mythstead account)"; NEW=0; break; fi
    sudo sh -c "cd '$DIR' && docker compose exec -T webserver python3 manage.py shell -c 'from django.contrib.auth.models import User; import sys; sys.exit(0 if User.objects.filter(username=\"$MYTHSTEAD_USER\").exists() else 1)'" >/dev/null 2>&1 \
      && { echo "✓ Your account is ready (same as your Mythstead account)"; NEW=0; break; }
    sleep 10
  done
  rm -f /tmp/athena-account.log
  [ $NEW = 1 ] && echo "⚠ Couldn't make the account automatically, so let's do it by hand:"
fi
if [ $NEW = 1 ] && [ -n "${MYTHSTEAD_GUIDED:-}" ]; then
  echo "⚠ Athena's account wasn't made yet. Run the setup again later and it tries again."
elif [ $NEW = 1 ]; then
  say "Create your Athena account"
  echo "It asks for a username, an email (optional, press Enter) and a password."
  wd "Your Athena username and password."
  (cd "$DIR" && sudo docker compose exec webserver createsuperuser) </dev/tty >/dev/tty 2>&1 || echo "⚠ Skipped. Make it later with:  cd $DIR && sudo docker compose exec webserver createsuperuser"
fi

say "Making it reachable on your phone over Tailscale (https, port $TS_PORT)"
timeout 30 sudo tailscale serve --bg --https=$TS_PORT $PORT >/dev/null 2>&1 && echo "✓ $URL" || echo "⚠ No phone (https) address yet: turn on HTTPS Certificates in the Tailscale admin page (DNS), then run: bash install.sh again"

say "Copying the database every night before the backup"
sudo tee /etc/systemd/system/athena-dump.service >/dev/null <<EOF
[Unit]
Description=Athena: copy the documents database for the nightly backup
[Service]
Type=oneshot
ExecStart=/bin/sh -c 'docker exec athena-db pg_dump -U paperless -d paperless --clean --if-exists > $DIR/backup/athena.sql.tmp && mv $DIR/backup/athena.sql.tmp $DIR/backup/athena.sql'
EOF
sudo tee /etc/systemd/system/athena-dump.timer >/dev/null <<'EOF'
[Unit]
Description=Copy Athena's database at 2:40 every night (backups run at 3)
[Timer]
OnCalendar=*-*-* 02:40
Persistent=true
[Install]
WantedBy=timers.target
EOF
sudo systemctl daemon-reload && sudo systemctl enable --now athena-dump.timer >/dev/null 2>&1
sudo systemctl start athena-dump.service && echo "✓ First copy made"

say "Done"
echo "  On this PC:  http://localhost:$PORT      Anywhere:  $URL"
echo
echo "  Add documents: drop them on the 'Drop letters, bills or scans' box in Olympus,"
echo "  or put them in $DROP. PDFs, photos of letters and scans all work."
echo "  Athena reads every page, so you can search for any word, like 'council tax' or 'P60'."

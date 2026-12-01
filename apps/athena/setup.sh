#!/usr/bin/env bash
# Athena: your letters, bills and scans, read and searchable. Mythstead's own documents app.
# It reads every word (even on a photo of a letter), works out who it's from, what it is, its date, and for bills
# how much and when, and files each one as a PDF in <media>/documents/<year>/. No Docker, no database server.
#   mythstead add athena          install, or update
# Earlier versions of Athena ran Paperless-ngx: this brings every document across, then switches Paperless off
# (its files stay in /opt/athena until you remove them, so nothing is lost).
set -uo pipefail
MEDIA_DIR="${MEDIA_DIR:-$(grep -oP '^MEDIA_DIR=\K.*' "$HOME/.mythstead/settings.env" 2>/dev/null | tr -d '"' || true)}"; MEDIA_DIR="${MEDIA_DIR:-/srv/media}"
APP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OLD=/opt/athena                         # Paperless-ngx, in earlier versions
DOCS=$MEDIA_DIR/documents
DROP=$MEDIA_DIR/inbox/documents
PORT=8010      # on this PC only
TS_PORT=8843   # https over Tailscale, for your phone
SETTINGS="$HOME/.mythstead/settings.env"
. "$(dirname "${BASH_SOURCE[0]}")/../../tools/look.sh"   # say, quiet, chatter: one tidy block per app under the installer
setting(){ grep -E "^$1=" "$SETTINGS" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d '"'; }
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)

sudo -v
say "Setting up Athena (documents are kept in $DOCS)"
sudo mkdir -p "$DOCS" "$DROP"
sudo chown "$(id -u):$(id -g)" "$DOCS" "$DROP"

say "Installing what reads your documents (free programs: OCRmyPDF, Tesseract, Poppler)"
NEED=""
for p in ocrmypdf tesseract-ocr tesseract-ocr-eng poppler-utils img2pdf; do dpkg -s "$p" >/dev/null 2>&1 || NEED="$NEED $p"; done
if [ -n "$NEED" ]; then
  for t in 1 2 3; do
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $NEED >/dev/null 2>&1 && break
    [ $t = 1 ] && sudo apt-get update -qq >/dev/null 2>&1
    sleep 5
  done
fi
for c in ocrmypdf tesseract pdftotext pdftoppm img2pdf; do
  command -v $c >/dev/null || { echo "  ✗ $c didn't install. Try:  sudo apt install ocrmypdf tesseract-ocr-eng poppler-utils img2pdf"; exit 1; }
done
echo "  ✓ Ready"

# ---------- Paperless-ngx from an earlier version: bring everything across, then switch it off ----------
if sudo test -f "$OLD/docker-compose.yml" && sudo grep -q paperless-ngx "$OLD/docker-compose.yml" && [ ! -f "$OLD/MOVED-TO-ATHENA.txt" ]; then
  say "Bringing your documents across from Paperless (the old Athena)"
  if ! sudo docker ps --format '{{.Names}}' | grep -qx athena; then
    echo "  Starting Paperless for a moment, to copy everything out…"
    (cd "$OLD" && sudo docker compose up -d >/dev/null 2>&1)
    for _ in $(seq 1 60); do curl -s -m 2 -o /dev/null "http://127.0.0.1:$PORT/" && break; sleep 3; done
  fi
  pl(){ (cd "$OLD" && sudo docker compose exec -T webserver "$@"); }
  # how many there are, read from its own line (anything else Paperless prints, like log lines, is ignored)
  N=$(pl python3 manage.py shell -c "from documents.models import Document; print('ATHENA-COUNT', Document.objects.count())" 2>/dev/null \
      | sed -n 's/^ATHENA-COUNT \([0-9][0-9]*\)$/\1/p' | tail -n 1)
  if [ "${N:-x}" = 0 ]; then
    echo "  Paperless has no documents in it, so there's nothing to bring across."
  else
    if [ -n "$N" ]; then echo "  Paperless has $N document(s) to bring across"; else echo "  Couldn't ask Paperless how many documents it has, so copying everything out to be sure"; fi
    # empty the export folder, but keep the folder itself: Paperless is using it (it's mounted inside it)
    sudo mkdir -p "$OLD/export" && sudo find "$OLD/export" -mindepth 1 -delete
    sudo chmod 777 "$OLD/export"
    # Paperless must see that folder from inside (an earlier version replaced it while Paperless was running): restart it if not
    if ! pl test -d /usr/src/paperless/export -a -w /usr/src/paperless/export >/dev/null 2>&1; then
      echo "  Restarting Paperless so it can see its export folder…"
      (cd "$OLD" && sudo docker compose up -d --force-recreate webserver >/dev/null 2>&1)
      for _ in $(seq 1 60); do pl test -d /usr/src/paperless/export >/dev/null 2>&1 && curl -s -m 2 -o /dev/null "http://127.0.0.1:$PORT/" && break; sleep 3; done
    fi
    echo "  Copying everything out of Paperless (a few seconds per hundred documents, so a few minutes for a lot)…"
    LOGX=$(mktemp)
    if ! { pl document_exporter ../export --no-progress-bar >"$LOGX" 2>&1 || pl document_exporter ../export >>"$LOGX" 2>&1; } \
       || ! sudo test -f "$OLD/export/manifest.json"; then
      echo "  ✗ Paperless couldn't copy your documents out, so it's been left running as it was. Nothing has changed."
      echo "  What it said:"; tail -n 8 "$LOGX" | sed 's/^/    /'
      rm -f "$LOGX"
      exit 1
    fi
    rm -f "$LOGX"
    sudo chown -R "$(id -u):$(id -g)" "$OLD/export"
    echo "  Bringing them into Athena (about a second each: for thousands, this is a good time for a cup of tea)…"
    if ! MEDIA_DIR="$MEDIA_DIR" python3 -u "$APP/server.py" --import-paperless "$OLD/export"; then
      echo "  ⚠ Some documents couldn't be brought across (listed above). Paperless has been left running, so nothing is lost."
      echo "  Run  mythstead add athena  again to try once more."
      exit 1
    fi
  fi
  echo "  Switching Paperless off (its files stay in $OLD until you remove them)"
  (cd "$OLD" && sudo docker compose down >/dev/null 2>&1)
  sudo systemctl disable --now athena-dump.timer >/dev/null 2>&1 || true
  # Paperless kept its own copies in <documents>/documents: tidy them in with the rest of Paperless, out of Athena's way
  if sudo test -d "$DOCS/documents" && sudo test -d "$DOCS/documents/originals"; then
    sudo mv "$DOCS/documents" "$OLD/paperless-files" 2>/dev/null || true
  fi
  echo "Moved to Mythstead's own Athena on $(date). Paperless's files (and its copies of your documents, in paperless-files) are kept here in case; once you're happy, remove them with:  sudo rm -rf $OLD" \
    | sudo tee "$OLD/MOVED-TO-ATHENA.txt" >/dev/null
  echo "  ✓ Everything's across"
fi

# ---------- the app ----------
say "Starting Athena"
NAV=$(setting NAVIDROME_URL); NAV=${NAV:-http://127.0.0.1:$(setting PORT_NAVIDROME | grep . || echo 4533)}
JF=$(setting JELLYFIN_URL); JF=${JF:-http://127.0.0.1:8096}
sudo systemctl stop athena 2>/dev/null || true
sudo tee /etc/systemd/system/athena.service >/dev/null <<UNIT
[Unit]
Description=Athena: your letters, bills and scans
After=network-online.target
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$APP
ExecStart=/usr/bin/python3 $APP/server.py
EnvironmentFile=-$SETTINGS
Environment=MEDIA_DIR=$MEDIA_DIR
Environment=ATHENA_PORT=$PORT
Environment=NAVIDROME_URL=$NAV
Environment=JELLYFIN_URL=$JF
Restart=on-failure
RestartSec=3
Nice=5

[Install]
WantedBy=multi-user.target
UNIT
# a nightly copy of Athena's index for the backup (the live one may be mid-change at 3am)
sudo tee /etc/systemd/system/athena-dump.service >/dev/null <<UNIT
[Unit]
Description=Athena: copy the documents index for the nightly backup
[Service]
Type=oneshot
User=$USER
Environment=MEDIA_DIR=$MEDIA_DIR
ExecStart=/usr/bin/python3 $APP/server.py --backup-copy
UNIT
sudo tee /etc/systemd/system/athena-dump.timer >/dev/null <<'UNIT'
[Unit]
Description=Copy Athena's index at 2:40 every night (backups run at 3)
[Timer]
OnCalendar=*-*-* 02:40
Persistent=true
[Install]
WantedBy=timers.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now athena athena-dump.timer >/dev/null 2>&1
sudo systemctl restart athena
for _ in $(seq 1 20); do curl -fs -m 2 -o /dev/null "http://127.0.0.1:$PORT/api/health" && break; sleep 1; done
curl -fs -m 2 -o /dev/null "http://127.0.0.1:$PORT/api/health" || { echo "  ✗ Athena didn't start. See why:  journalctl -u athena -n 30 --no-pager"; exit 1; }
echo "  ✓ Running"

if [ -n "$HOST" ]; then
  timeout 30 sudo tailscale serve --bg --https=$TS_PORT $PORT >/dev/null 2>&1 \
    && echo "  ✓ On your phone: https://$HOST:$TS_PORT" \
    || echo "  ⚠ No phone (https) address yet: turn on HTTPS Certificates in the Tailscale admin page (DNS), then run this again"
fi

# From the installer these last steps are in its closing to-do list and emergency kit instead
if ! by_installer; then
say "Done"
echo "  On this PC:  http://localhost:$PORT${HOST:+      Anywhere:  https://$HOST:$TS_PORT}"
echo "  Sign in with your Mythstead account (the same one as Olympus and Apollo)."
echo
echo "  Add documents: drop them on Athena, or on the 'Drop letters, bills or scans' box in Olympus,"
echo "  or put them in $DROP. On your phone, Scan takes a photo of each page."
echo "  Athena reads every word, so you can search for anything, like 'council tax' or 'P60'."
fi

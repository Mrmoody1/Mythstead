#!/usr/bin/env bash
# Update Mythstead on a PC where it's already installed: puts the new version's files in place and restarts the
# apps. No questions, no reinstalling, and your settings, accounts, music, films and passwords are left alone.
#
#   bash update.sh            (from the unzipped new version)
#   mythstead update ~/Downloads/mythstead-x.y.z.zip
#
# Something not right afterwards?   mythstead rollback   puts the previous version back.
set -uo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
SDIR="$HOME/.mythstead"; SETTINGS="$SDIR/settings.env"; DEST="$HOME/mythstead"; LOG="$SDIR/update.log"
. "$SRC/mythstead.conf"
C=$'\e[38;2;224;128;95m'; G=$'\e[32m'; Y=$'\e[33m'; D=$'\e[2m'; B=$'\e[1m'; R=$'\e[0m'
say(){ echo; echo "${C}▸${R} $*"; }
ok(){ echo "  ${G}✓${R} $*"; }
warn(){ echo "  ${Y}!${R} $*"; }
die(){ echo; echo "  ✗ $*"; echo "    Details: $LOG"; exit 1; }

[ -f "$SETTINGS" ] && [ -d "$DEST/apps" ] || {
  echo "${PRODUCT_NAME} isn't installed on this PC yet, so there's nothing to update."
  echo "To install it, run:  bash install.sh"; exit 1; }

setting(){ grep -E "^$1=" "$SETTINGS" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d '"'; }
OLD=$(setting MYTHSTEAD_VERSION); OLD=${OLD:-unknown}
echo
echo "  ${C}${B}${PRODUCT_NAME}${R}  ${D}update${R}"
if [ "$OLD" = "$MYTHSTEAD_VERSION" ]; then echo "  Refreshing version $MYTHSTEAD_VERSION (the latest files go in again)."
else echo "  From version $OLD to $MYTHSTEAD_VERSION."; fi
echo "  Your settings, accounts, music, films and passwords stay as they are."
mkdir -p "$SDIR"; echo "=== update $OLD -> $MYTHSTEAD_VERSION $(date)" >> "$LOG"

# Windows: Mythstead's Docker gets its own private connection (installs from before it get it here), so Docker Desktop
# can't take it over; then, if the docker command still reaches Docker Desktop, stop before changing anything
if grep -qi microsoft /proc/version 2>/dev/null && command -v dockerd >/dev/null; then
  sudo -n true 2>/dev/null || sudo -v || die "No password, so nothing was changed."
  sudo bash "$SRC/tools/docker-own-socket.sh" "$(id -un)" >> "$LOG" 2>&1 || die "Couldn't give Docker its own connection, so nothing was changed."
fi
if DD=$(bash "$SRC/tools/docker-desktop-check.sh"); then
  echo "Docker Desktop found: $DD" >> "$LOG"
  die "Docker Desktop has taken over Mythstead's Docker (its WSL integration is on for Mythstead), and Mythstead needs its own. Nothing was changed.
    In Docker Desktop: Settings › Resources › WSL integration, switch off Mythstead (and ‘Enable integration with my default WSL distro’ if it's on), click Apply, then run Mythstead Setup again.
    (If Docker Desktop says the integration with 'Mythstead' unexpectedly stopped, choose Skip WSL distro integration.)"
fi

sudo -n true 2>/dev/null || { echo; echo "  Your PC password is needed to restart the apps."; sudo -v || die "No password, so nothing was changed."; }

# ---------- 1. keep the version you have now, so it can be put back ----------
say "Keeping a copy of the current version"
rsync -a --delete --exclude '__pycache__' "$DEST/" "$SDIR/previous/" >>"$LOG" 2>&1 || die "Couldn't keep a copy of the current version, so nothing was changed."
cp "$SETTINGS" "$SDIR/previous-settings.env"
ok "Saved (mythstead rollback puts it back)"

# ---------- 2. the new files ----------
say "Putting the new version in place"
if [ "$SRC" != "$DEST" ]; then
  rsync -a --delete --exclude 'apps/olympus/chrysos.json' --exclude '__pycache__' "$SRC/" "$DEST/" >>"$LOG" 2>&1 || die "Couldn't copy the new files. Run  mythstead rollback  to be safe."
fi
find "$DEST" -name '*.sh' -exec chmod +x {} +
# the version, and any setting a newer version needs that this PC doesn't have yet
if grep -q '^MYTHSTEAD_VERSION=' "$SETTINGS"; then sed -i "s/^MYTHSTEAD_VERSION=.*/MYTHSTEAD_VERSION=$MYTHSTEAD_VERSION/" "$SETTINGS"
else echo "MYTHSTEAD_VERSION=$MYTHSTEAD_VERSION" >> "$SETTINGS"; fi
add_setting(){ grep -q "^$1=" "$SETTINGS" || echo "$1=$2" >> "$SETTINGS"; }
add_setting PORT_ECHO "$PORT_ECHO"
# repair: each app's address matches its port, and every extra app that's installed is listed (so Olympus shows it)
for a in APOLLO PHANTASOS CERBERUS BUDGET INVESTMENTS; do
  p=$(setting PORT_$a); [ -n "$p" ] && grep -q "^${a}_URL=" "$SETTINGS" && sed -i "s|^${a}_URL=http://127.0.0.1:[0-9]*\$|${a}_URL=http://127.0.0.1:$p|" "$SETTINGS"
done
p=$(setting PORT_OLYMPUS); [ -n "$p" ] && sed -i "s|^OLYMPUS_PORT=.*|OLYMPUS_PORT=$p|" "$SETTINGS"
APPS_NOW=$(setting MYTHSTEAD_APPS)
for x in mnemosyne:/opt/mnemosyne clio:/opt/clio aegis:/opt/AdGuardHome athena:/opt/athena hermes:/opt/hermes hestia:/opt/hestia; do
  n=${x%%:*}; [ -d "${x#*:}" ] && [[ ",$APPS_NOW," != *",$n,"* ]] && APPS_NOW="${APPS_NOW:+$APPS_NOW,}$n"
done
grep -q '^MYTHSTEAD_APPS=' "$SETTINGS" && sed -i "s|^MYTHSTEAD_APPS=.*|MYTHSTEAD_APPS=$APPS_NOW|" "$SETTINGS"
ok "Done"

# ---------- 3. the helpers that live outside the Mythstead folder ----------
# the everyday commands are always put in place (an install that stopped early may not have them yet)
sudo install -m 755 "$DEST/tools/mythstead" /usr/local/bin/mythstead >>"$LOG" 2>&1
if [ -f "$DEST/tools/mythstead-serve.sh" ]; then
  sudo install -m 755 "$DEST/tools/mythstead-serve.sh" /usr/local/bin/mythstead-serve >>"$LOG" 2>&1
  if [ ! -f /etc/sudoers.d/mythstead-serve ]; then                # so Olympus's "Fix it" button can set up phone addresses
    T=$(mktemp); echo "$USER ALL=(root) NOPASSWD: /usr/local/bin/mythstead-serve status, /usr/local/bin/mythstead-serve add *" > "$T"
    sudo visudo -cf "$T" >/dev/null 2>&1 && sudo install -m 440 "$T" /etc/sudoers.d/mythstead-serve; rm -f "$T"
  fi
fi
for pair in argus-health.sh:argus-health iris-scan.py:iris-scan mythstead-perf.sh:mythstead-perf talos-check.py:talos-check; do
  from=${pair%%:*}; to=${pair##*:}
  [ -f "/usr/local/bin/$to" ] && [ -f "$DEST/tools/$from" ] && sudo install -m 755 "$DEST/tools/$from" "/usr/local/bin/$to" >>"$LOG" 2>&1
done

# nightly app updates: always the newest helper; the timer itself is made if this PC never had it (older installs)
UPD=/usr/local/bin/mythstead-update
sed "s/^ME=@ME@;/ME=$USER;/" "$DEST/tools/mythstead-update.sh" | sudo tee "$UPD" >/dev/null && sudo chmod 755 "$UPD"
if [ ! -f /etc/sudoers.d/mythstead-update ]; then
  T=$(mktemp); echo "$USER ALL=(root) NOPASSWD: $UPD check, $UPD apply *" > "$T"
  sudo visudo -cf "$T" >/dev/null 2>&1 && sudo install -m 440 "$T" /etc/sudoers.d/mythstead-update; rm -f "$T"
fi
if ! systemctl cat mythstead-update.timer >/dev/null 2>&1; then
  printf '[Unit]\nDescription=Mythstead: download new versions of the apps, ready to update\nAfter=network-online.target\n[Service]\nType=oneshot\nExecStart=%s fetch\n' "$UPD" \
    | sudo tee /etc/systemd/system/mythstead-update.service >/dev/null
  printf '[Unit]\nDescription=Check for app updates at 4:30 every night (after the backup)\n[Timer]\nOnCalendar=*-*-* 04:30\nPersistent=true\n[Install]\nWantedBy=timers.target\n' \
    | sudo tee /etc/systemd/system/mythstead-update.timer >/dev/null
  sudo systemctl daemon-reload
  echo "made the app-update timer" >> "$LOG"
fi
systemctl is-enabled -q mythstead-update.timer 2>/dev/null || sudo systemctl enable --now mythstead-update.timer >>"$LOG" 2>&1 || true

# ---------- 4. restart the apps, so they run the new version ----------
set -a; . "$SETTINGS"; set +a
# two apps given the same port (an older installer could do that): say so plainly
DUP=$(grep -E '^PORT_(OLYMPUS|APOLLO|PHANTASOS|ECHO|CERBERUS|BUDGET|INVESTMENTS)=' "$SETTINGS" | cut -d= -f2 | sort | uniq -d | head -1)
[ -n "$DUP" ] && warn "Two apps are set to use the same port ($DUP): $(grep -E "^PORT_[A-Z]+=$DUP\$" "$SETTINGS" | cut -d= -f1 | sed 's/PORT_//' | tr 'A-Z\n' 'a-z ')- only one of them can run. Send this to support."
has(){ [[ ",${MYTHSTEAD_APPS:-}," == *",$1,"* ]]; }
unit(){ systemctl cat "$1.service" >/dev/null 2>&1; }
say "Restarting the apps"
sudo systemctl daemon-reload
FAILED=()
for svc in apollo phantasos olympus; do
  unit "$svc" || continue
  sudo systemctl restart "$svc"
  for _ in $(seq 1 12); do sleep 1; systemctl is-active --quiet "$svc" && break; done
  if systemctl is-active --quiet "$svc"; then ok "$svc"
  else
    FAILED+=("$svc")
    if journalctl -u "$svc" -n 15 --no-pager -o cat 2>/dev/null | grep -q "Address already in use"; then
      # something else has its port: say what, in plain words
      case $svc in olympus) P=${PORT_OLYMPUS:-8097};; apollo) P=${PORT_APOLLO:-8090};; phantasos) P=${PORT_PHANTASOS:-8095};; esac
      warn "$svc didn't start: something else is using its port ($P). This is what:"
      sudo ss -ltnp "sport = :$P" 2>/dev/null | tail -n +2 | sed 's/^/      /' | tee -a "$LOG"
    else
      warn "$svc didn't start. This is why:"
      journalctl -u "$svc" -n 12 --no-pager -o cat 2>/dev/null | sed 's/^/      /' | tee -a "$LOG"
    fi
  fi
done

# From here each app's own setup runs as it does under the installer: its steps indented under the heading here,
# download and package detail in the update log, and no first-time "do this next" steps.
export MYTHSTEAD=1 MYTHSTEAD_UPDATE=1 MYTHSTEAD_LOG="$LOG"

# ---------- 5. voice control (new in this version, or updated) ----------
# (only if it's installed: it's optional, and can be added with  mythstead add echo)
if { has apollo || has phantasos; } && unit echo; then
  say "Updating Echo (voice control)"
  PORT_ECHO=${PORT_ECHO:-8093} PORT_ECHO_VOICE=${PORT_ECHO_VOICE:-8094} PORT_ECHO_KOKORO=${PORT_ECHO_KOKORO:-8092} NAVIDROME_URL=http://127.0.0.1:${PORT_NAVIDROME:-4533} JELLYFIN_URL=http://127.0.0.1:${PORT_JELLYFIN:-8096} \
    bash "$DEST/apps/echo/setup.sh" 2>&1 | tee -a "$LOG" \
    || warn "Voice control didn't finish. Everything else is updated; run the update again later to try once more."
fi

# ---------- 5b. music: each album folder is one album in Apollo (songs added at different times can disagree) ----------
if has apollo; then
  MD=$(grep -E '^MEDIA_DIR=' "$SETTINGS" | tail -1 | cut -d= -f2- | tr -d '"'); MD=${MD:-/srv/media}
  if [ -d "$MD/music" ]; then
    say "Checking your albums are in one piece"
    N_AL=$(find "$MD/music" -mindepth 2 -maxdepth 2 -type d -not -path '*/.*' 2>/dev/null | wc -l)
    echo "  ${D}·${R} Looking through $N_AL album$([ "$N_AL" = 1 ] || echo s)"
    OUT_AL=$(timeout 600 python3 -u "$DEST/apps/apollo/tidy-music.py" --media "$MD" --albums --quiet </dev/null 2>&1); echo "$OUT_AL" >>"$LOG"
    if [ -n "$OUT_AL" ]; then echo "$OUT_AL" | sed 's/^/  /'; else ok "Every album is already in one piece"; fi
  fi
fi

# ---------- 5c. Athena (documents): Mythstead's own app now; brings documents across from Paperless the first time ----------
if has athena || [ -d /opt/athena ]; then
  if systemctl cat athena.service >/dev/null 2>&1; then say "Updating Athena (documents)"; else say "Moving Athena to Mythstead's own documents app"; fi
  bash "$DEST/apps/athena/setup.sh" </dev/null 2>&1 | tee -a "$LOG"
  systemctl cat athena.service >/dev/null 2>&1 && ! systemctl is-active --quiet athena && FAILED+=(athena)
fi

# ---------- 5d. Chrysos (money): its own budget app now; brings an Actual budget across the first time ----------
if sudo test -f /etc/mythstead-backup/env; then   # (root-only folder: a plain test can't see inside it)
  say "Updating Kronos (backups)"
  bash "$DEST/backup/setup.sh" --refresh </dev/null 2>&1 | tee -a "$LOG"
fi
if has chrysos || [ -d /opt/chrysos ]; then
  if unit chrysos; then say "Updating Chrysos (budget)"; else say "Moving Chrysos to Mythstead's own budget app"; fi
  bash "$DEST/apps/chrysos/budget-setup.sh" </dev/null 2>&1 | tee -a "$LOG"
  # Investments' cache moved from Redis to Valkey (same job, simpler open-source licence). Only the cache is
  # renewed: Ghostfolio's data is in /opt/chrysos/postgres and isn't touched.
  if sudo docker inspect -f '{{.Config.Image}}' chrysos-redis 2>/dev/null | grep -qv valkey; then
    say "Updating Chrysos Investments (its cache now uses Valkey)"
    CHRYSOS_NEW=0 bash "$DEST/apps/chrysos/setup.sh" </dev/null 2>&1 | tee -a "$LOG" | grep -E "✓|✗|⚠|Waiting"
  fi
  unit chrysos && ! systemctl is-active --quiet chrysos && FAILED+=(chrysos)
  # settings.env may have a new budget port: read it again for what follows
  . "$SDIR/settings.env" 2>/dev/null || true
fi

# ---------- 6. Clio's own app, on top of Audiobookshelf (when Clio is installed) ----------
if has clio || [ -d /opt/clio ]; then
  if unit clio; then say "Updating Clio (books)"; else say "Adding Clio's own app (books, in the same style as Apollo and Phantasos)"; fi
  bash "$DEST/apps/clio/web-setup.sh" 2>&1 | tee -a "$LOG"
  unit clio && ! systemctl is-active --quiet clio && FAILED+=(clio)
fi

# ---------- 6b. Hermes's own app, on top of Nextcloud (when Hermes is installed) ----------
if has hermes || [ -d /opt/hermes ]; then
  if unit hermes; then say "Updating Hermes (your Drive)"; else say "Adding Hermes's own app (your files, in the same style as Athena and Apollo)"; fi
  bash "$DEST/apps/hermes/web-setup.sh" 2>&1 | tee -a "$LOG"
  unit hermes && ! systemctl is-active --quiet hermes && FAILED+=(hermes)
fi

# ---------- 6c. Aegis: the recommended settings (once; your own changes are kept) and names for your devices ----------
if [ -x /opt/AdGuardHome/AdGuardHome ]; then
  say "Aegis (ad blocking)"
  if [ -f "$SDIR/aegis.json" ]; then
    python3 "$DEST/apps/aegis/defaults.py" apply 2>&1 | tee -a "$LOG" || true
  else
    echo "  To see what it blocks and switch on the recommended settings: Olympus → Aegis → Your devices & setup → Connect"
  fi
fi

# ---------- 7. phone addresses: each one points at the port its app really uses ----------
# (an app that ended up on a different port, say 8092 instead of 8090, would otherwise not open on the phone)
if command -v tailscale >/dev/null 2>&1; then
  set -a; . "$SETTINGS"; set +a
  SERVED=$(tailscale serve status --json 2>/dev/null | python3 -c '
import json, re, sys
d = json.load(sys.stdin) or {}
for hp, conf in (d.get("Web") or {}).items():
    for h in (conf.get("Handlers") or {}).values():
        m = re.search(r":(\d+)/?$", h.get("Proxy") or "")
        if m: print(hp.rsplit(":", 1)[-1], m.group(1))' 2>/dev/null)
  for app in OLYMPUS APOLLO PHANTASOS CLIO HERMES BUDGET; do
    ts=$(eval echo "\${TS_$app:-}"); lp=$(eval echo "\${PORT_$app:-}")
    [ -n "$ts" ] && [ -n "$lp" ] || continue
    curl -s -m 2 -o /dev/null "http://127.0.0.1:$lp/" || continue          # not installed, or not running
    now=$(echo "$SERVED" | awk -v t="$ts" '$1 == t {print $2}')
    [ "$now" = "$lp" ] && continue
    timeout 30 sudo tailscale serve --bg --https="$ts" "$lp" >>"$LOG" 2>&1 \
      && ok "Phone address for $(echo "$app" | sed 's/.*/\L&/;s/^./\u&/') fixed (it pointed at ${now:-nothing})" \
      || warn "Couldn't fix the phone address for $app. Olympus › Settings › Addresses has a Fix it button."
  done
fi

# ---------- done ----------
echo
if [ ${#FAILED[@]} -eq 0 ]; then
  echo "  ${G}${B}Updated to $MYTHSTEAD_VERSION.${R}"
else
  echo "  ${Y}${B}Updated to $MYTHSTEAD_VERSION, but ${FAILED[*]} didn't start.${R}"
  echo "  To go back to the version you had:  mythstead rollback"
fi
echo "  Open Olympus and press Ctrl+Shift+R (or pull down to refresh on your phone) to load the new version."
echo
[ ${#FAILED[@]} -eq 0 ]

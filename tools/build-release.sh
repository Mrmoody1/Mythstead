#!/usr/bin/env bash
# Builds the buyer's download:  dist/mythstead-<version>.zip         (the full product, for the Shop)
#   tools/build-release.sh --update  →  dist/mythstead-update-<version>.zip  (for members: only updates a
#                                       Mythstead that's already installed; it won't install from scratch)
# Contains everything a buyer needs, and none of the developer tools or git history.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT/mythstead.conf"
UPDATE=0; [ "${1:-}" = --update ] && UPDATE=1
WINDOWS=0; [ "${1:-}" = --windows ] && WINDOWS=1
NAME="mythstead-$MYTHSTEAD_VERSION"; [ $UPDATE = 1 ] && NAME="mythstead-update-$MYTHSTEAD_VERSION"
OUT="$ROOT/dist"; STAGE=$(mktemp -d)
mkdir -p "$OUT" "$STAGE/$NAME"
(cd "$ROOT" && tar cf - --exclude=./.git --exclude=./dist --exclude=__pycache__ --exclude='*.pyc' \
  --exclude=./tools/rebrand.py --exclude=./tools/build-release.sh --exclude=./tools/pin-versions.sh --exclude=./tools/upstream-check.py --exclude=./windows --exclude=./apps/olympus/chrysos.json .) | (cd "$STAGE/$NAME" && tar xf -)
find "$STAGE/$NAME" -name '*.sh' -exec chmod +x {} +
chmod +x "$STAGE/$NAME/tools/mythstead"
[ $UPDATE = 1 ] && echo "This download updates an existing Mythstead. It can't install one from scratch." > "$STAGE/$NAME/UPDATE_ONLY"
# reminder: every outside program should be pinned to the version this release was tested with
if grep -qE '^IMG_[A-Z_]+="[^"@]*:(latest|stable)"|^IMMICH_TAG=""' "$ROOT/versions.conf"; then
  echo "⚠ versions.conf still has unpinned versions (latest/stable). Run tools/pin-versions.sh on the test PC."
fi
# sanity: no personal details may ship
# (the seller's own published support address is allowed; nothing else personal is)
if grep -rniE "neil|mrmoody1@|tailcdc|no-neil|192\.168\.0\.102|2c:f0:5d|connorm|macleodconnor|pm\.me" "$STAGE/$NAME" --exclude=hls.min.js \
     | grep -viF "$SUPPORT_EMAIL" | grep -q .; then
  grep -rniE "neil|mrmoody1@|tailcdc|no-neil|192\.168\.0\.102|2c:f0:5d|connorm|macleodconnor|pm\.me" "$STAGE/$NAME" --exclude=hls.min.js | grep -viF "$SUPPORT_EMAIL" | cut -c1-160
  echo "✗ Personal details found in the files above. Not building."; rm -rf "$STAGE"; exit 1
fi
# seller details: required, filled into the licence and README
for v in SELLER_NAME SUPPORT_EMAIL SUPPORT_URL; do
  [ -n "${!v:-}" ] || { echo "✗ $v is empty in mythstead.conf. Fill it in, then build again."; rm -rf "$STAGE"; exit 1; }
done
for f in "$STAGE/$NAME/LICENSE.txt" "$STAGE/$NAME/README.md" "$STAGE/$NAME/REPORTING-A-PROBLEM.md"; do
  python3 - "$f" "$SELLER_NAME" "$SUPPORT_EMAIL" "$SUPPORT_URL" <<'PY'
import sys
p, name, mail, url = sys.argv[1:]
s = open(p).read().replace("{{SELLER_NAME}}", name).replace("{{SUPPORT_EMAIL}}", mail).replace("{{SUPPORT_URL}}", url)
open(p, "w").write(s)
PY
done
# the README and the problem-reporting guide have Linux-only and Windows-only parts: each download keeps just its own
for f in README.md REPORTING-A-PROBLEM.md; do
python3 - "$STAGE/$NAME/$f" "$( [ $WINDOWS = 1 ] && echo windows || echo linux )" <<'PY'
import re, sys
p, keep = sys.argv[1:]
drop = "linux" if keep == "windows" else "windows"
s = open(p).read()
s = re.sub(rf"<!-- {drop} -->\n.*?<!-- /{drop} -->\n", "", s, flags=re.S)
s = re.sub(rf"<!-- /?{keep} -->\n", "", s)
s = re.sub(r"\n{3,}", "\n\n", s)
open(p, "w").write(s)
PY
if grep -n "<!--" "$STAGE/$NAME/$f"; then echo "✗ $f markers left over."; rm -rf "$STAGE"; exit 1; fi
done
if grep -rl "{{[A-Z_]*}}" "$STAGE/$NAME" --include='*.md' --include='*.txt'; then echo "✗ Unfilled {{…}} left in the files above."; rm -rf "$STAGE"; exit 1; fi
if [ $WINDOWS = 1 ]; then
  # Windows download: "Mythstead Setup" + its scripts, with the same Mythstead inside (run in WSL)
  W="$STAGE/mythstead-windows-$MYTHSTEAD_VERSION"; mkdir -p "$W"
  cp "$ROOT/windows/Mythstead Setup.cmd" "$ROOT/windows/README.txt" "$W/"
  cp "$STAGE/$NAME/REPORTING-A-PROBLEM.md" "$W/Reporting a problem.txt"   # next to README.txt, where Windows people look
  cp -r "$ROOT/windows/setup" "$W/setup"
  mv "$STAGE/$NAME" "$W/mythstead"
  # Windows PowerShell 5 reads scripts without a BOM as ANSI, which breaks characters like – and …
  for f in "$W"/setup/*.ps1; do printf '\xef\xbb\xbf' | cat - "$f" > "$f.bom" && mv "$f.bom" "$f"; done
  NAME="mythstead-windows-$MYTHSTEAD_VERSION"
fi
(cd "$STAGE" && rm -f "$OUT/$NAME.zip" && zip -qr "$OUT/$NAME.zip" "$NAME")
rm -rf "$STAGE"
echo "✓ $OUT/$NAME.zip ($(du -h "$OUT/$NAME.zip" | cut -f1))"
echo "  sha256 $(sha256sum "$OUT/$NAME.zip" | cut -d' ' -f1)"
cat <<'NOTE'
  Releasing it? 1) test on the main PC, then the Beelink (mythstead selftest on both)
                2) upload to Patreon with the checksums: Shop post (full zips) and members (update zip + what's new)
                3) bump version in latest.json (github.com/Mrmoody1/mythstead-releases), or Olympus never says there's an update
                4) keep a copy of every released zip off this PC (cloud or USB)
                5) GitHub: merge dev into main and tag the version
NOTE

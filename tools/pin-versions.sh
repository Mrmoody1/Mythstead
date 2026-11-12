#!/usr/bin/env bash
# Release tool (not shipped). Run on the PC where this release was tested and everything works:
#   bash tools/pin-versions.sh            → writes ~/Downloads/mythstead-versions.conf
# It records the exact image each running app uses (tag plus its digest), so buyers get exactly that.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; [ -f "$ROOT/versions.conf" ] || ROOT="$(dirname "$0")"; OUT="$HOME/Downloads/mythstead-versions.conf"
D=docker; $D ps >/dev/null 2>&1 || D="sudo docker"
. "$ROOT/versions.conf" 2>/dev/null || true
pin(){ # $1 variable  $2 container  $3 current value
  local img ref dig ver
  img=$($D inspect -f '{{.Image}}' "$2" 2>/dev/null) || { echo "  $1: $2 isn't running here, keeping $3" >&2; echo "$1=\"$3\""; return; }
  ref=$($D inspect -f '{{.Config.Image}}' "$2")
  dig=$($D image inspect -f '{{range .RepoDigests}}{{println .}}{{end}}' "$img" | grep -m1 '@sha256:' | sed 's/.*@//')
  ver=$($D image inspect -f '{{index .Config.Labels "org.opencontainers.image.version"}}' "$img" 2>/dev/null)
  [ -n "$dig" ] || { echo "  $1: no digest for $ref, keeping the tag" >&2; echo "$1=\"$ref\""; return; }
  echo "  $1: ${ver:-?}  ($ref)" >&2; echo "$1=\"${ref%@*}@$dig\"   # ${ver:-version label not set}"
}
{
  echo "# The versions of the outside programs this Mythstead release installs."
  echo "# Pinned $(date +%F) from the release-test PC with tools/pin-versions.sh."
  pin IMG_VAULTWARDEN cerberus "${IMG_VAULTWARDEN:-}"
  pin IMG_GHOSTFOLIO chrysos-ghostfolio "${IMG_GHOSTFOLIO:-}"
  pin IMG_CHRYSOS_POSTGRES chrysos-postgres "${IMG_CHRYSOS_POSTGRES:-}"
  pin IMG_CHRYSOS_REDIS chrysos-redis "${IMG_CHRYSOS_REDIS:-}"
  pin IMG_AUDIOBOOKSHELF clio "${IMG_AUDIOBOOKSHELF:-}"
  pin IMG_HERMES_POSTGRES hermes-db "${IMG_HERMES_POSTGRES:-}"
  pin IMG_HERMES_VALKEY hermes-redis "${IMG_HERMES_VALKEY:-}"
  pin IMG_NEXTCLOUD hermes "${IMG_NEXTCLOUD:-}"
  pin IMG_HOME_ASSISTANT hestia "${IMG_HOME_ASSISTANT:-}"
  v=$(curl -fsS -m 5 http://127.0.0.1:2283/api/server/version 2>/dev/null | python3 -c 'import json,sys;d=json.load(sys.stdin);print(f"v{d[\"major\"]}.{d[\"minor\"]}.{d[\"patch\"]}")' 2>/dev/null)
  [ -n "$v" ] && echo "  IMMICH_TAG: $v" >&2 || echo "  IMMICH_TAG: Mnemosyne isn't running here, keeping \"${IMMICH_TAG:-}\"" >&2
  echo "IMMICH_TAG=\"${v:-${IMMICH_TAG:-}}\""
} > "$OUT"
echo "✓ Written to $OUT. Send it back so it goes into the release."

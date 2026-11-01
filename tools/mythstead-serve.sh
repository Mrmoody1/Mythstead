#!/usr/bin/env bash
# mythstead-serve: Mythstead's phone (https) addresses over Tailscale. Run by Olympus through a narrow sudo rule.
#
#   mythstead-serve status                 JSON: is Tailscale https switched on, and which https ports are set up
#   mythstead-serve add HTTPS:LOCAL ...    set up these addresses (each https port to an app on this PC)
#
# Only Mythstead's own https ports are accepted, and only ever pointing at an app on this PC (localhost).
set -uo pipefail
ALLOWED=" 443 2443 3443 4443 4553 5443 6443 7443 7843 8443 8843 9123 9443 10000 "

status(){
  local st sv
  st=$(tailscale status --json 2>/dev/null) || st='{}'
  sv=$(tailscale serve status --json 2>/dev/null) || sv='{}'
  python3 - "$st" "$sv" <<'PY'
import json, sys
try: st = json.loads(sys.argv[1] or "{}")
except ValueError: st = {}
try: sv = json.loads(sys.argv[2] or "{}") or {}
except ValueError: sv = {}
print(json.dumps({"https": bool(st.get("CertDomains")), "running": st.get("BackendState") == "Running",
                  "served": sorted(int(p) for p in (sv.get("TCP") or {}))}))
PY
}

case "${1:-}" in
  status) status ;;
  add)
    shift; ok=(); bad=()
    for pair in "$@"; do
      h=${pair%%:*}; l=${pair##*:}
      if [[ "$h" =~ ^[0-9]+$ && "$l" =~ ^[0-9]+$ && " $ALLOWED " == *" $h "* && "$l" -ge 1024 && "$l" -le 65535 ]] \
         && timeout 30 tailscale serve --bg --https="$h" "$l" >/dev/null 2>&1; then ok+=("$h"); else bad+=("$h"); fi
    done
    printf '{"ok":[%s],"failed":[%s]}\n' "$(IFS=,; echo "${ok[*]:-}")" "$(IFS=,; echo "${bad[*]:-}")" ;;
  *) sed -n '2,7p' "$0"; exit 1 ;;
esac

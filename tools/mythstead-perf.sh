#!/usr/bin/env bash
# mythstead-perf: power mode and clean-up for Olympus's Performance page. Runs as root (through sudo).
#   mythstead-perf  power-get                   the current power mode and the ones this PC offers (JSON)
#   mythstead-perf  power-set <mode>            power-saver | balanced | performance
#   mythstead-perf  cleanup-preview             what clean-up would free, without touching anything (JSON)
#   mythstead-perf  cleanup                     clear it: unused Docker leftovers, old logs, the package cache, unused packages
# Clean-up never touches your files, your media, running apps or their data.
set -uo pipefail
need_root(){ [ "$(id -u)" = 0 ] || exec sudo -n "$0" "$@"; }

json_str(){ python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$1"; }

power_get(){
  if command -v powerprofilesctl >/dev/null && cur=$(powerprofilesctl get 2>/dev/null); then
    modes=$(powerprofilesctl list 2>/dev/null | grep -oE '^[ *]+(power-saver|balanced|performance):' | tr -d ' *:' | paste -sd, -)
    echo "{\"via\":\"profiles\",\"mode\":\"$cur\",\"modes\":\"$modes\"}"
  elif [ -w /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor ]; then
    g=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor)
    av=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors 2>/dev/null)
    case "$g" in performance) m=performance ;; powersave) [[ " $av " == *" schedutil "* ]] && m=power-saver || m=balanced ;; *) m=balanced ;; esac
    echo "{\"via\":\"governor\",\"mode\":\"$m\",\"modes\":\"power-saver,balanced,performance\"}"
  else
    echo '{"via":null,"mode":null,"modes":""}'
  fi
}

power_set(){
  case "${1:-}" in power-saver|balanced|performance) ;; *) echo '{"error":"not a power mode"}'; exit 2 ;; esac
  if command -v powerprofilesctl >/dev/null && powerprofilesctl get >/dev/null 2>&1; then
    powerprofilesctl set "$1" 2>/dev/null || { echo '{"error":"this PC does not offer that mode"}'; exit 1; }
  else
    av=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors 2>/dev/null)
    case "$1" in performance) g=performance ;; power-saver) g=powersave ;; *) [[ " $av " == *" schedutil "* ]] && g=schedutil || g=powersave ;; esac
    for f in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo "$g" > "$f" 2>/dev/null || true; done
  fi
  power_get
}

bytes(){ du -sb "$1" 2>/dev/null | cut -f1 || echo 0; }

preview(){
  local docker=0 journal=0 apt=0 pkgs=0 pkgnames=""
  if command -v docker >/dev/null; then
    # only leftovers from updates (images no longer tagged) and the build cache: never an image an app uses
    docker=$( { docker image ls -q -f dangling=true 2>/dev/null | xargs -r docker image inspect --format '{{.Size}}' 2>/dev/null; \
               docker system df --format '{{.Type}}|{{.Reclaimable}}' 2>/dev/null | awk -F'|' '$1=="Build Cache"{print "BC "$2}'; } | python3 -c '
import re, sys
units = {"B": 1, "KB": 1e3, "kB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12}
t = 0
for line in sys.stdin:
    line = line.strip()
    if line.isdigit(): t += int(line)
    elif line.startswith("BC "):
        m = re.match(r"([\d.]+)\s*([kKMGT]?B)", line[3:])
        if m: t += float(m.group(1)) * units.get(m.group(2), 1)
print(int(t))' 2>/dev/null || echo 0)
  fi
  journal=$(journalctl --disk-usage 2>/dev/null | python3 -c '
import re, sys
m = re.search(r"take up ([\d.]+)([KMGT]?)", sys.stdin.read())
print(int(float(m.group(1)) * {"": 1, "K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4}[m.group(2)]) if m else 0)')
  apt=$(bytes /var/cache/apt/archives)
  pkgnames=$(apt-get -s autoremove 2>/dev/null | awk '/^Remv /{print $2}' | head -50 | paste -sd' ' -)
  pkgs=$(apt-get -s autoremove 2>/dev/null | grep -c '^Remv ' || true)
  echo "{\"docker\":${docker:-0},\"logsTotal\":${journal:-0},\"aptCache\":${apt:-0},\"unusedPackages\":${pkgs:-0},\"packageNames\":$(json_str "$pkgnames")}"
}

cleanup(){
  local before after
  before=$(df -B1 --output=avail / | tail -1)
  command -v docker >/dev/null && { docker image prune -f >/dev/null 2>&1; docker builder prune -f >/dev/null 2>&1; }
  journalctl --vacuum-time=14d >/dev/null 2>&1
  DEBIAN_FRONTEND=noninteractive apt-get -y -qq autoremove --purge >/dev/null 2>&1
  apt-get -qq clean >/dev/null 2>&1
  after=$(df -B1 --output=avail / | tail -1)
  echo "{\"freed\":$(( after > before ? after - before : 0 ))}"
}

case "${1:-}" in
  power-get) power_get ;;
  power-set) need_root "$@"; power_set "${2:-}" ;;
  cleanup-preview) need_root "$@"; preview ;;
  cleanup) need_root "$@"; cleanup ;;
  *) sed -n '2,7p' "$0"; exit 2 ;;
esac

#!/usr/bin/env bash
# Is Docker Desktop (for Windows) sharing itself into this WSL system? Mythstead needs its own Docker inside its own
# system; with Docker Desktop's "WSL integration" on for it, the docker command and socket point at Docker Desktop instead.
# Prints a line saying what it found and exits 0 when shared, 1 when not (or not on Windows).
grep -qi microsoft /proc/version 2>/dev/null || exit 1
for p in "$(command -v docker 2>/dev/null)" /usr/bin/docker /usr/local/bin/docker /var/run/docker.sock /run/docker.sock; do
  [ -n "$p" ] && { [ -e "$p" ] || [ -L "$p" ]; } || continue
  t=$(readlink -f "$p" 2>/dev/null)
  case "$t" in *docker-desktop*) echo "$p -> $t"; exit 0 ;; esac
done
for d in docker "sudo -n docker"; do
  n=$(timeout 15 $d version --format '{{.Server.Platform.Name}}' 2>/dev/null) && case "$n" in *[Dd]ocker\ [Dd]esktop*) echo "server: $n"; exit 0 ;; esac
done
exit 1

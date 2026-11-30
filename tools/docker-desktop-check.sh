#!/usr/bin/env bash
# Has Docker Desktop (for Windows) taken over Mythstead's Docker? With Docker Desktop's "WSL integration" on for this
# system, the usual docker socket points at Docker Desktop. Mythstead normally uses its own private connection
# (tools/docker-own-socket.sh), so that's harmless; this says when the docker command really reaches Docker Desktop.
# Prints what it found and exits 0 when taken over, 1 when not (or not on Windows).
grep -qi microsoft /proc/version 2>/dev/null || exit 1
for d in docker "sudo -n docker"; do
  n=$(timeout 15 $d version --format '{{.Server.Platform.Name}}' 2>/dev/null) && case "$n" in *[Dd]ocker\ [Dd]esktop*) echo "$d reaches: $n"; exit 0 ;; esac
done
# no answer from the server: only the links can tell (when Mythstead's own connection isn't set up)
if [ "$(docker context show 2>/dev/null)" != mythstead ]; then
  for p in "$(command -v docker 2>/dev/null)" /usr/bin/docker /usr/local/bin/docker /var/run/docker.sock /run/docker.sock; do
    [ -n "$p" ] && { [ -e "$p" ] || [ -L "$p" ]; } || continue
    t=$(readlink -f "$p" 2>/dev/null)
    case "$t" in *docker-desktop*) echo "$p -> $t"; exit 0 ;; esac
  done
fi
exit 1

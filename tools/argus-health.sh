#!/usr/bin/env bash
# argus-health: reads each drive's own health report (SMART) for Olympus, every 30 minutes.
# Runs as root (reading SMART needs it); writes /var/lib/argus/drives.json, which anyone can read.
# Only reads: it never changes anything on the drives.
set -uo pipefail
OUT=${ARGUS_OUT:-/var/lib/argus}
mkdir -p "$OUT" && chmod 755 "$OUT"
command -v smartctl >/dev/null || { echo '{"checked":null,"drives":[],"error":"smartmontools isn'"'"'t installed"}' > "$OUT/drives.json"; exit 0; }
python3 - "$OUT/drives.json" <<'PY'
import json, os, subprocess, sys, time

def smart(args):
    r = subprocess.run(["smartctl", "-j"] + args, capture_output=True, text=True, timeout=60)
    try:
        return json.loads(r.stdout or "{}")
    except ValueError:
        return {}

def raw(table, ident):
    for a in table:
        if a.get("id") == ident:
            return (a.get("raw") or {}).get("value", 0)
    return 0

drives = []
for d in smart(["--scan-open"]).get("devices", []):
    name, kind = d.get("name"), d.get("type")
    if not name:
        continue
    j = smart(["-a", "-d", kind, name] if kind else ["-a", name])
    if not j.get("model_name") and not j.get("device"):
        continue
    nv = j.get("nvme_smart_health_information_log") or {}
    ata = (j.get("ata_smart_attributes") or {}).get("table", [])
    passed = (j.get("smart_status") or {}).get("passed")
    worn = nv.get("percentage_used")
    bad_sectors = raw(ata, 5) + raw(ata, 197) + raw(ata, 198)
    problems, health = [], "good"
    if passed is False:
        health = "failing"; problems.append("its own health check says it is failing")
    if nv.get("critical_warning"):
        health = "failing"; problems.append("it reports a critical warning")
    spare, spare_min = nv.get("available_spare"), nv.get("available_spare_threshold")
    if spare is not None and spare_min is not None and spare < spare_min:
        health = "failing"; problems.append("it has run out of spare space")
    if health == "good":
        if worn is not None and worn >= 90:
            health = "warning"; problems.append(f"it is {worn}% worn out")
        if nv.get("media_errors"):
            health = "warning"; problems.append(f"{nv['media_errors']} read/write errors")
        if bad_sectors:
            health = "warning"; problems.append(f"{bad_sectors} bad sectors")
    drives.append({
        "device": name, "model": (j.get("model_name") or name).strip(),
        "size": (j.get("user_capacity") or {}).get("bytes") or (j.get("nvme_total_capacity") or None),
        "temp": (j.get("temperature") or {}).get("current"),
        "hours": (j.get("power_on_time") or {}).get("hours"),
        "worn": worn, "health": health, "problems": problems,
    })

out = sys.argv[1]
tmp = f"{out}.{os.getpid()}.tmp"     # its own name: Argus and the PC helper can both run this at the same moment
with open(tmp, "w") as f:
    json.dump({"checked": time.time(), "drives": drives}, f)
os.replace(tmp, out)
os.chmod(out, 0o644)
PY

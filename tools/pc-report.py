#!/usr/bin/env python3
"""pc-report: lets Olympus show another PC of yours (CPU, temperature, memory, graphics, storage, uptime).

Runs on that other PC, for example your main PC when Mythstead lives on a mini PC. It only reports: nothing on this
PC is changed, and no apps run here. It answers on this PC's Tailscale address only, and only to requests that carry
the key Olympus gave you, so nothing else on your network or tailnet can read it.

    python3 pc-report.py                 (the installer runs it as a service: mythstead-pc-report)
    PC_REPORT_PORT=7798  PC_REPORT_KEY=/etc/mythstead-pc-report/key
"""
import glob, hmac, json, os, shutil, socket, subprocess, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PC_REPORT_PORT", "7798"))
KEY_FILE = os.environ.get("PC_REPORT_KEY", "/etc/mythstead-pc-report/key")


def key():
    try:
        with open(KEY_FILE) as f:
            return f.read().strip()
    except OSError:
        return ""


def tailscale_ip():
    try:
        out = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5).stdout.split()
        return out[0] if out else ""
    except Exception:
        return ""


def cpu_temp():
    best = None
    for hw in glob.glob("/sys/class/hwmon/hwmon*"):
        try:
            name = open(os.path.join(hw, "name")).read().strip()
        except OSError:
            continue
        if name not in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"):
            continue
        for f in glob.glob(os.path.join(hw, "temp*_input")):
            try:
                t = int(open(f).read()) / 1000
            except (OSError, ValueError):
                continue
            if 0 < t < 120:
                best = max(best or 0, t)
        if best is not None and name != "acpitz":
            break
    return round(best) if best is not None else None


def meminfo():
    m = {}
    try:
        for line in open("/proc/meminfo"):
            k, v = line.split(":", 1)
            m[k] = int(v.split()[0]) * 1024
    except (OSError, ValueError):
        return None
    total, avail = m.get("MemTotal"), m.get("MemAvailable")
    return {"total": total, "used": total - avail} if total and avail is not None else None


_cpu = {"prev": None, "pct": None}


def cpu_percent():
    """How busy the processor is, measured between two readings (a real percentage, not the load average)."""
    try:
        f = [int(x) for x in open("/proc/stat").readline().split()[1:]]
    except (OSError, ValueError):
        return None
    idle, total = f[3] + (f[4] if len(f) > 4 else 0), sum(f)
    prev, _cpu["prev"] = _cpu["prev"], (idle, total)
    if prev and total > prev[1]:
        _cpu["pct"] = round(100 * (1 - (idle - prev[0]) / (total - prev[1])))
    return _cpu["pct"]


def gpu():
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total,power.draw",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3).stdout.strip().splitlines()[0]
        name, util, temp, mu, mt, power = ([x.strip() for x in out.split(",")] + [""] * 6)[:6]
        num = lambda v: float(v) if v.replace(".", "", 1).isdigit() else None
        return {"name": name, "util": int(util), "temp": int(temp), "memUsed": int(mu) * 1048576, "memTotal": int(mt) * 1048576, "power": num(power)}
    except Exception:
        return None


def disks():
    """The PC's main drive, and its other drives that are mounted (not USB sticks, phones or the system's own small ones)."""
    out, seen = [], set()
    try:
        mounts = [l.split() for l in open("/proc/mounts")]
    except OSError:
        mounts = []
    for dev, where, fs, *_ in mounts:
        if not dev.startswith("/dev/") or fs in ("squashfs", "vfat", "iso9660", "tmpfs") or where.startswith(("/boot", "/snap", "/run/user")):
            continue
        if dev in seen:
            continue
        try:
            du = shutil.disk_usage(where)
        except OSError:
            continue
        if du.total < 8e9:
            continue
        seen.add(dev)
        out.append({"path": where, "total": du.total, "used": du.used, "free": du.free})
    out.sort(key=lambda d: (d["path"] != "/", d["path"]))
    return out[:4]


def drive_health():
    """Each drive's own health report (SMART), read every 30 minutes by the argus-health timer."""
    try:
        with open(os.environ.get("PC_REPORT_DRIVES", "/var/lib/argus/drives.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def stats():
    try:
        uptime = float(open("/proc/uptime").read().split()[0])
    except Exception:
        uptime = None
    try:
        load = os.getloadavg()
    except OSError:
        load = (0, 0, 0)
    return {"ok": True, "host": socket.gethostname(), "cpu": cpu_percent(), "cpus": os.cpu_count(), "load": load,
            "cpuTemp": cpu_temp(), "mem": meminfo(), "gpu": gpu(), "disks": disks(), "drives": drive_health(), "uptime": uptime, "at": time.time()}


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        want = key()
        got = (self.headers.get("Authorization") or "").replace("Bearer ", "", 1).strip()
        if self.path.split("?")[0] != "/stats" or not want or not hmac.compare_digest(got, want):
            self.send_error(404); return
        body = json.dumps(stats()).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def main():
    addr = os.environ.get("PC_REPORT_BIND") or tailscale_ip()
    tries = 0
    while not addr and tries < 60:                       # Tailscale may still be starting when the PC boots
        time.sleep(5); tries += 1; addr = tailscale_ip()
    if not addr:
        print("Tailscale isn't running on this PC, so there's no private address to answer on.", file=sys.stderr)
        return 1
    cpu_percent()
    srv = ThreadingHTTPServer((addr, PORT), H)
    print(f"pc-report answering Olympus on {addr}:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    sys.exit(main())

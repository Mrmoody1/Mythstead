#!/usr/bin/env python3
"""Olympus server.

Serves the Olympus home screen, reports on the PC and the apps running on it,
and passes requests through to Navidrome (/nav/) and Jellyfin (/jf/).

Settings (environment variables):
  OLYMPUS_PORT    port Olympus listens on            (default 8097)
  NAVIDROME_URL   default http://127.0.0.1:4533
  JELLYFIN_URL    default http://127.0.0.1:8096
  ODYSSEUS_URL    default http://127.0.0.1:7011
  APOLLO_URL      default http://127.0.0.1:8090
  PHANTASOS_URL       default http://127.0.0.1:8095
  MEDIA_DIR       default /srv/media
  NTFY_URL        where ntfy runs (Odysseus's)      (default http://127.0.0.1:8091)
  NTFY_TOPIC      the topic your phone subscribes to (default olympus)
  NTFY_TOKEN      access token, only if your ntfy needs one
  PHANTASOS_DIR       where Phantasos is installed (for the inbox)  (default ~/mythstead/apps/phantasos)
  APOLLO_DIR      where Apollo is installed (for the inbox) (default ~/mythstead/apps/apollo)
"""
import glob
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

PORT = int(os.environ.get("OLYMPUS_PORT", "8097"))
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
MEDIA = os.environ.get("MEDIA_DIR", "/srv/media")
BACKENDS = {
    "/nav/": os.environ.get("NAVIDROME_URL", "http://127.0.0.1:4533").rstrip("/"),
    "/jf/": os.environ.get("JELLYFIN_URL", "http://127.0.0.1:8096").rstrip("/"),
}
# Which apps this install has (set by the Mythstead installer). Odysseus is only listed when it was found.
APPS = [a for a in os.environ.get("MYTHSTEAD_APPS", "apollo,phantasos,chrysos,cerberus,odysseus").split(",") if a]
URLS = {
    "odysseus": os.environ.get("ODYSSEUS_URL", "http://127.0.0.1:7011").rstrip("/"),
    "apollo": os.environ.get("APOLLO_URL", "http://127.0.0.1:8090").rstrip("/"),
    "phantasos": os.environ.get("PHANTASOS_URL", "http://127.0.0.1:8095").rstrip("/"),
    "cerberus": os.environ.get("CERBERUS_URL", "http://127.0.0.1:8222").rstrip("/"),
    "budget": os.environ.get("BUDGET_URL", "http://127.0.0.1:5006").rstrip("/"),
    "investments": os.environ.get("INVESTMENTS_URL", "http://127.0.0.1:3333").rstrip("/"),
    "mnemosyne": os.environ.get("MNEMOSYNE_URL", "http://127.0.0.1:2283").rstrip("/"),
    "clio": os.environ.get("CLIO_URL", "http://127.0.0.1:8098").rstrip("/"),          # Clio's own app
    "audiobookshelf": os.environ.get("ABS_URL", "http://127.0.0.1:13378").rstrip("/"),  # the books server under it
    "aegis": os.environ.get("AEGIS_URL", "http://127.0.0.1:3080").rstrip("/"),
    "athena": os.environ.get("ATHENA_URL", "http://127.0.0.1:8010").rstrip("/"),
    "hermes": os.environ.get("HERMES_URL", "http://127.0.0.1:8099").rstrip("/"),        # Hermes's own app
    "nextcloud": os.environ.get("NEXTCLOUD_URL", "http://127.0.0.1:8081").rstrip("/"),  # the Drive under it (syncing)
    "hestia": os.environ.get("HESTIA_URL", "http://127.0.0.1:8123").rstrip("/"),
}
# Tailscale https ports for each app (443 = no port in the address)
TS_PORTS = {k: int(os.environ.get(f"TS_{k.upper()}", d)) for k, d in
            {"olympus": 9443, "odysseus": 10000, "apollo": 443, "phantasos": 8443, "cerberus": 7443,
             "budget": 5443, "investments": 3443, "mnemosyne": 6443, "clio": 4444, "audiobookshelf": 4443, "aegis": 4553,
             "athena": 8843, "hermes": 7844, "nextcloud": 7843, "hestia": 9123}.items()}
_all_services = {
    "odysseus": URLS["odysseus"],
    "apollo": URLS["apollo"],
    "navidrome": BACKENDS["/nav/"] + "/ping",
    "phantasos": URLS["phantasos"],
    "jellyfin": BACKENDS["/jf/"] + "/System/Info/Public",
    "cerberus": URLS["cerberus"] + "/alive",
    "budget": URLS["budget"] + "/",
    "investments": URLS["investments"] + "/api/v1/health",
    "mnemosyne": URLS["mnemosyne"] + "/api/server/ping",
    "clio": URLS["clio"] + "/",
    "audiobookshelf": URLS["audiobookshelf"] + "/ping",
    "aegis": URLS["aegis"] + "/",
    "athena": URLS["athena"] + "/",
    "hermes": URLS["hermes"] + "/api/health",
    "nextcloud": URLS["nextcloud"] + "/status.php",
    "hestia": URLS["hestia"] + "/manifest.json",
}
_needs = {"odysseus": "odysseus", "apollo": "apollo", "navidrome": "apollo", "phantasos": "phantasos",
          "jellyfin": "phantasos", "cerberus": "cerberus", "budget": "chrysos", "investments": "chrysos",
          "mnemosyne": "mnemosyne", "clio": "clio", "audiobookshelf": "clio", "aegis": "aegis", "athena": "athena", "hermes": "hermes", "nextcloud": "hermes", "hestia": "hestia"}
HAS_INVESTMENTS = os.environ.get("CHRYSOS_INVESTMENTS", "1") != "0"     # Chrysos's investments (Ghostfolio) are optional
SERVICES = {k: v for k, v in _all_services.items() if _needs[k] in APPS and (k != "investments" or HAS_INVESTMENTS)}   # only check what's installed
ODYSSEUS_INFO = os.environ.get("ODYSSEUS_INFO", "")
NTFY_URL = os.environ.get("NTFY_URL", "http://127.0.0.1:8091").rstrip("/")
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "mythstead")
AEGIS_CONF = os.path.expanduser(os.environ.get("AEGIS_CONF", "~/.mythstead/aegis.json"))
HESTIA_CONF = os.path.expanduser(os.environ.get("HESTIA_CONF", "~/.mythstead/hestia.json"))


def installed_services():
    """The apps this install has (SERVICES is already limited to MYTHSTEAD_APPS)."""
    return dict(SERVICES)
_ts_host = {"name": None, "at": 0}


def ts_host():
    """This PC's Tailscale name, e.g. my-pc.tailnet.ts.net (cached for 10 minutes)."""
    if time.time() - _ts_host["at"] > 600:
        try:
            out = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=5).stdout
            st = json.loads(out)
            _ts_host["name"] = st["Self"]["DNSName"].rstrip(".") or None
            # the Tailscale account this PC signed in with: your phone signs in with the same one
            me = (st.get("User") or {}).get(str(st["Self"].get("UserID"))) or {}
            _ts_host["login"] = me.get("LoginName") or me.get("DisplayName") or None
        except Exception:
            pass
        _ts_host["at"] = time.time()
    return _ts_host["name"]


BACKUP_STATUS = os.environ.get("BACKUP_STATUS", "/var/lib/mythstead-backup/status.json")
NTFY_TOKEN = os.environ.get("NTFY_TOKEN", "")
NICE = {"odysseus": "Odysseus", "apollo": "Apollo", "phantasos": "Phantasos", "cerberus": "Cerberus (passwords)", "budget": "Chrysos budget", "investments": "Chrysos investments", "navidrome": "Navidrome (music library)", "jellyfin": "Jellyfin (film library)", "mnemosyne": "Mnemosyne (photos)", "clio": "Clio (books)", "audiobookshelf": "Audiobookshelf (books server)", "aegis": "Aegis (ad blocking)", "athena": "Athena (documents)", "hermes": "Hermes (drive)", "nextcloud": "Nextcloud (Drive syncing)", "hestia": "Hestia (smart home)"}
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
              "te", "trailers", "transfer-encoding", "upgrade", "host"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


# ---------- PC facts ----------
def check(url):
    t = time.time()
    try:
        OPENER.open(urllib.request.Request(url, method="GET"), timeout=2.5).close()
    except urllib.error.HTTPError:
        pass                       # it answered, so it's up
    except Exception:
        return {"up": False}
    return {"up": True, "ms": round((time.time() - t) * 1000)}


def meminfo():
    vals = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                vals[k] = int(v.split()[0]) * 1024
    except Exception:
        return None
    return {"total": vals.get("MemTotal", 0), "used": vals.get("MemTotal", 0) - vals.get("MemAvailable", 0)}


def cpu_temp():
    for hw in glob.glob("/sys/class/hwmon/hwmon*"):
        try:
            name = open(os.path.join(hw, "name")).read().strip()
        except Exception:
            continue
        if name in ("coretemp", "k10temp", "zenpower", "cpu_thermal"):
            try:
                return round(int(open(os.path.join(hw, "temp1_input")).read()) / 1000)
            except Exception:
                pass
    return None


def fans():
    """Fan speeds the motherboard reports (needs its sensor driver, e.g. nct6775 on many boards)."""
    out = []
    for hw in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        try:
            chip = open(os.path.join(hw, "name")).read().strip()
        except OSError:
            continue
        for f in sorted(glob.glob(os.path.join(hw, "fan*_input"))):
            try:
                rpm = int(open(f).read())
            except (OSError, ValueError):
                continue
            n = os.path.basename(f).split("_")[0]
            try:
                label = open(os.path.join(hw, n + "_label")).read().strip()
            except OSError:
                label = n.replace("fan", "Fan ")
            if rpm > 0:
                out.append({"chip": chip, "name": label, "rpm": rpm})
    return out


ARGUS_DRIVES = os.environ.get("ARGUS_DRIVES", "/var/lib/argus/drives.json")


def drives():
    try:
        with open(ARGUS_DRIVES) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


_gpu = {"t": 0, "v": None}


def gpu():
    if time.time() - _gpu["t"] < 5:
        return _gpu["v"]
    _gpu["t"] = time.time()
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total,fan.speed,power.draw",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3).stdout.strip().splitlines()[0]
        name, util, temp, mu, mt, fan, power = ([x.strip() for x in out.split(",")] + ["", ""])[:7]
        num = lambda v: float(v) if v.replace(".", "", 1).isdigit() else None     # "[N/A]" on some cards
        _gpu["v"] = {"name": name, "util": int(util), "temp": int(temp), "memUsed": int(mu) * 1048576, "memTotal": int(mt) * 1048576,
                     "fan": num(fan), "power": num(power)}
    except Exception:
        _gpu["v"] = None
    return _gpu["v"]


_sizes = {"at": 0, "v": {}}


def folder_sizes_loop():
    while True:
        compute_sizes()
        time.sleep(900)


def compute_sizes():
    sizes = {}
    purge_cleared()
    for sub in ("music", "movies", "shows", "photos", "books", "documents", "inbox", ".cleared"):
        total = 0
        for root, _, files in os.walk(os.path.join(MEDIA, sub)):
            for f in files:
                try:
                    total += os.lstat(os.path.join(root, f)).st_size
                except OSError:
                    pass
        sizes[sub] = total
    _sizes["v"], _sizes["at"] = sizes, time.time()


def system():
    du_path = MEDIA if os.path.exists(MEDIA) else "/"
    du = shutil.disk_usage(du_path)
    try:
        load = os.getloadavg()
    except OSError:
        load = (0, 0, 0)
    try:
        uptime = float(open("/proc/uptime").read().split()[0])
    except Exception:
        uptime = None
    return {
        "disk": {"path": du_path, "total": du.total, "used": du.used, "free": du.free},
        "folders": _sizes["v"],
        "load": load, "cpus": os.cpu_count(), "cpuTemp": cpu_temp(),
        "mem": meminfo(), "uptime": uptime, "gpu": gpu(), "fans": fans(), "drives": drives(),
    }


# ---------- phone alerts (through ntfy) ----------
_alerts = {"last": None, "ok": None}


def notify(title, message, tags="", priority="default", click=""):
    headers = {"Title": title.encode("utf-8"), "Priority": priority}
    if click:
        headers["Click"] = click
    if tags:
        headers["Tags"] = tags
    if NTFY_TOKEN:
        headers["Authorization"] = "Bearer " + NTFY_TOKEN
    try:
        req = urllib.request.Request(f"{NTFY_URL}/{NTFY_TOPIC}", data=message.encode("utf-8"), method="POST")
        for k, v in headers.items():
            req.add_header(k, v)
        urllib.request.urlopen(req, timeout=5).close()
        _alerts["ok"], _alerts["last"] = True, time.time()
        return True
    except Exception as e:
        _alerts["ok"] = False
        print("ntfy failed:", e, flush=True)
        return False


# ---------- Chrysos: hand-updated balances (Moneybox LISA, Cash ISA) ----------
CHRYSOS_CONF = os.environ.get("CHRYSOS_CONF", os.path.join(os.path.dirname(os.path.abspath(__file__)), "chrysos.json"))
_gf = {"jwt": None, "at": 0}


def chrysos_conf():
    try:
        with open(CHRYSOS_CONF) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def gf_call(method, path, body=None):
    c = chrysos_conf()
    if not c:
        raise RuntimeError("Chrysos balances aren't set up")
    base = c.get("ghostfolio_url", "http://127.0.0.1:3333").rstrip("/")

    def raw(m, p, b=None, auth=True):
        req = urllib.request.Request(base + p, method=m, data=json.dumps(b).encode() if b is not None else None,
                                     headers={"Content-Type": "application/json"})
        if auth:
            req.add_header("Authorization", "Bearer " + _gf["jwt"])
        with urllib.request.urlopen(req, timeout=20) as r:
            data = r.read()
            return json.loads(data) if data else None

    if not _gf["jwt"] or time.time() - _gf["at"] > 3600:
        _gf["jwt"] = raw("POST", "/api/v1/auth/anonymous", {"accessToken": c["ghostfolio_token"]}, auth=False)["authToken"]
        _gf["at"] = time.time()
    return raw(method, path, body)


def chrysos_balances():
    c = chrysos_conf()
    if not c:
        return {"setup": False}
    ids = c.get("manual_accounts", [])
    accs = {a["id"]: a for a in gf_call("GET", "/api/v1/accounts")["accounts"]}
    out = []
    for i in ids:
        a = accs.get(i)
        if not a:
            continue
        last = None
        try:
            bal = gf_call("GET", f"/api/v1/accounts/{i}/balances").get("balances", [])
            last = max((b["date"] for b in bal), default=None)
        except Exception:
            pass
        out.append({"id": i, "name": a["name"], "currency": a.get("currency", "GBP"),
                    "balance": a.get("balance", 0), "updated": last})
    return {"setup": True, "accounts": out}


CHRYSOS_KEY = os.path.expanduser(os.environ.get("CHRYSOS_KEY", "~/.mythstead/chrysos/olympus.key"))
_members = {}


def is_member(u, t, s):
    """True if these are real Mythstead (Navidrome) login details, admin or not."""
    if not (u and t and s):
        return False
    key = (u, t, s)
    if time.time() - _members.get(key, 0) < 600:
        return True
    q = urllib.parse.urlencode({"u": u, "t": t, "s": s, "v": "1.16.1", "c": "olympus", "f": "json"})
    try:
        with urllib.request.urlopen(f"{BACKENDS['/nav/']}/rest/ping.view?{q}", timeout=8) as r:
            ok = json.load(r).get("subsonic-response", {}).get("status") == "ok"
    except Exception:
        ok = False
    if ok:
        _members[key] = time.time()
    return ok


def chrysos_glance():
    """This month from Chrysos (the budget app), for the home page."""
    try:
        with open(CHRYSOS_KEY) as f:
            key = f.read().strip()
    except OSError:
        return {"setup": False}
    req = urllib.request.Request(URLS["budget"] + "/api/glance", headers={"X-Chrysos-Key": key})
    with urllib.request.urlopen(req, timeout=8) as r:
        return {"setup": True, **json.load(r)}


def chrysos_reminder(state):
    """1st of each month, after 10am: one nudge to update the hand-kept balances."""
    now = time.localtime()
    key = time.strftime("%Y-%m", now)
    if now.tm_mday != 1 or now.tm_hour < 10 or state.get("month") == key or not chrysos_conf():
        return
    state["month"] = key
    h = ts_host()
    notify("Chrysos: monthly balance update", "Time to update your Moneybox LISA and Cash ISA balances. Tap to open.",
           "moneybag", click=f"https://{h}:9443/#balances" if h else "")


HEALTH_LIMITS = {"cpu": int(os.environ.get("ALERT_CPU_C", "90")), "gpu": int(os.environ.get("ALERT_GPU_C", "85")),
                 "drive": int(os.environ.get("ALERT_DRIVE_C", "70")), "mem": 0.95}


_tskey = {"at": 0, "v": None, "running": False}


def ts_key_expiry():
    """When Tailscale will sign this PC out (a time), or None when it won't (key expiry off) or isn't running."""
    if time.time() - _tskey["at"] < 3600:
        return _tskey["v"]
    _tskey["at"] = time.time()
    try:
        d = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=8).stdout or "{}")
        _tskey["running"] = d.get("BackendState") == "Running"
        e = ((d.get("Self") or {}).get("KeyExpiry") or "")
        from datetime import datetime
        _tskey["v"] = datetime.fromisoformat(e.replace("Z", "+00:00")).timestamp() if e else None
    except Exception:
        _tskey["v"] = None
    return _tskey["v"]


_dd = {"t": 0, "v": False}
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # ~/mythstead
try:
    IS_WSL_PC = "microsoft" in open("/proc/version").read().lower()
except OSError:
    IS_WSL_PC = False


def docker_desktop_shared():
    """Windows only: is Docker Desktop's WSL integration on for Mythstead's system? (checked at most every 10 minutes)"""
    if not IS_WSL_PC:
        return False
    if time.time() - _dd["t"] > 600:
        try:
            r = subprocess.run(["bash", os.path.join(ROOT_DIR, "tools/docker-desktop-check.sh")], capture_output=True, timeout=40)
            _dd["v"] = r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            _dd["v"] = False
        _dd["t"] = time.time()
    return _dd["v"]


def health_problems():
    """What's wrong with the PC right now: [(key, title, message)]."""
    out = []
    t = cpu_temp()
    if t is not None and t >= HEALTH_LIMITS["cpu"]:
        out.append(("cpu-hot", "CPU is running hot", f"The CPU is at {t}°C. Check the fans are spinning and nothing is blocking the air."))
    g = gpu()
    if g and g.get("temp") is not None and g["temp"] >= HEALTH_LIMITS["gpu"]:
        out.append(("gpu-hot", "Graphics card is running hot", f"The graphics card is at {g['temp']}°C."))
    d = drives() or {}
    for x in d.get("drives", []):
        if x.get("health") == "failing":
            out.append(("drive-fail-" + x["device"], "A drive is failing", f"{x['model']}: {'; '.join(x['problems'])}. Make sure your backups are working, and replace it soon."))
        elif x.get("health") == "warning":
            out.append(("drive-warn-" + x["device"], "A drive needs watching", f"{x['model']}: {'; '.join(x['problems'])}."))
        if x.get("temp") is not None and x["temp"] >= HEALTH_LIMITS["drive"]:
            out.append(("drive-hot-" + x["device"], "A drive is running hot", f"{x['model']} is at {x['temp']}°C."))
    exp = ts_key_expiry()
    if exp and exp - time.time() < 14 * 86400:
        days = max(0, int((exp - time.time()) // 86400))
        out.append(("ts-key", "Tailscale will sign this PC out soon",
                    f"In {days} day{'s' if days != 1 else ''}, every address would stop working. Turn it off for good: login.tailscale.com/admin/machines, "
                    f"the … next to {socket.gethostname()}, Disable key expiry."))
    if docker_desktop_shared():
        out.append(("docker-desktop", "Docker Desktop has taken over Mythstead's Docker",
                    "The apps still run, but backups, app updates and checks of passwords, money, photos and your Drive don't work. "
                    "In Docker Desktop: Settings › Resources › WSL integration, switch off Mythstead (and ‘Enable integration with my default WSL distro’ "
                    "if it's on), click Apply, then in PowerShell run: wsl --shutdown"))
    m = meminfo()
    if m and m["total"] and m["used"] / m["total"] >= HEALTH_LIMITS["mem"]:
        out.append(("mem", "Memory nearly full", f"{m['used'] / m['total']:.0%} of the memory is in use. Something may be using too much: Olympus › The PC shows what."))
    return out


_health = {"now": []}


def health_check(state):
    """Alert once when a problem appears (it must be there two checks running), again every 6 hours while it lasts."""
    now = {k: (title, msg) for k, title, msg in health_problems()}
    _health["now"] = [{"key": k, "title": v[0], "message": v[1]} for k, v in now.items()]
    for k, (title, msg) in now.items():
        state["seen"][k] = state["seen"].get(k, 0) + 1
        if state["seen"][k] >= 2 and time.time() - state["sent"].get(k, 0) > 6 * 3600:
            state["sent"][k] = time.time()
            notify(title, msg, "thermometer" if "hot" in k else "warning", "high")
    for k in list(state["seen"]):
        if k not in now:
            state["seen"].pop(k)
            if k in state["sent"] and "hot" in k:
                notify(title_back(k), "Back to a normal temperature.", "white_check_mark")
            state["sent"].pop(k, None)


def title_back(k):
    return {"cpu-hot": "CPU has cooled down", "gpu-hot": "Graphics card has cooled down"}.get(k, "Drive has cooled down")


def watcher():
    time.sleep(90)                       # let everything finish starting after boot
    notify("PC is on", "Olympus is up. Everything is being checked.", "computer")
    fails = {k: 0 for k in SERVICES}
    down = set()
    disk_warned = 0
    reminded = {}
    health_state = {"seen": {}, "sent": {}}
    started_ok = set()          # apps that have answered at least once since Olympus started
    iris_watch = {}
    talos_watch = {}
    while True:
        try:
            chrysos_reminder(reminded)
        except Exception:
            pass
        try:
            aegis_sync_names()
        except Exception:
            pass
        for k, url in installed_services().items():
            if k == "odysseus" and os.environ.get("ODYSSEUS_REMOTE") == "1":
                continue                                  # on another PC that's often off on purpose: no alerts
            up = check(url)["up"]
            fails[k] = 0 if up else fails[k] + 1
            if up:
                started_ok.add(k)
            try:
                booting = float(open("/proc/uptime").read().split()[0]) < 900
            except (OSError, ValueError):
                booting = False
            if booting and k not in started_ok:
                continue                                  # still starting after a restart: not "down", no phone alert
            if fails[k] >= 2 and k not in down:          # two misses in a row = really down (or still not up 15 min after a restart)
                down.add(k)
                notify(f"{NICE[k]} is down", f"{NICE[k]} stopped answering. " + ("Ads aren't being blocked. Try: sudo systemctl restart AdGuardHome" if k == "aegis" else "Try: sudo systemctl restart chrysos" if k == "budget" else f"Try: sudo systemctl restart {k}" if k not in ("odysseus", "cerberus", "investments", "mnemosyne", "audiobookshelf", "nextcloud", "hestia") else "Try: docker ps"), "warning", "high")
            elif up and k in down:
                down.discard(k)
                notify(f"{NICE[k]} is back", f"{NICE[k]} is running again.", "white_check_mark")
        try:
            du = shutil.disk_usage(MEDIA if os.path.exists(MEDIA) else "/")
            if du.free / du.total < 0.08 and time.time() - disk_warned > 86400:
                disk_warned = time.time()
                notify("Storage nearly full", f"Only {du.free / 1e9:.0f} GB left for your media.", "floppy_disk", "high")
        except Exception:
            pass
        try:
            talos_check(talos_watch)
        except Exception as e:
            print("talos check:", e, flush=True)
        try:
            iris_check(iris_watch)
        except Exception as e:
            print("iris check:", e, flush=True)
        try:
            health_check(health_state)
        except Exception as e:
            print("health check:", e, flush=True)
        time.sleep(60)


# ---------- drop box: upload films and music into the inbox, then file them ----------
INBOX = os.path.join(MEDIA, "inbox")
UPLOADING = os.path.join(INBOX, ".uploading")
TIDY_SCRIPTS = [
    os.path.join(os.path.expanduser(os.environ.get("PHANTASOS_DIR", "~/mythstead/apps/phantasos")), "tidy.py"),
    os.path.join(os.path.expanduser(os.environ.get("APOLLO_DIR", "~/mythstead/apps/apollo")), "tidy-music.py"),
    os.path.join(os.path.expanduser(os.environ.get("CLIO_DIR_HOME", "~/mythstead/apps/clio")), "tidy-books.py"),
]
DROP_TYPES = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".webm", ".wmv", ".ts", ".mpg", ".mpeg", ".flv",
              ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wav", ".wma", ".aiff", ".aif", ".ape", ".wv",
              ".srt", ".ass", ".ssa", ".vtt", ".sub", ".idx", ".jpg", ".jpeg", ".png", ".webp",
              ".m4b", ".epub", ".pdf", ".mobi", ".azw3", ".azw", ".cbz", ".cbr", ".fb2", ".tif", ".tiff", ".gif"}
_admins = {}   # (u, t, s) -> time it was checked


_jf_admins = {}


def is_jf_admin(token):
    """True if this Jellyfin sign-in belongs to an administrator (checked with Jellyfin itself, remembered 10 minutes)."""
    if not token or len(token) > 200:
        return False
    if time.time() - _jf_admins.get(token, 0) < 600:
        return True
    base = os.environ.get("JELLYFIN_URL", "http://127.0.0.1:8096").rstrip("/")
    try:
        req = urllib.request.Request(base + "/Users/Me", headers={"Authorization": f'MediaBrowser Client="Olympus", Device="PC", DeviceId="olympus", Version="1", Token="{token}"'})
        with urllib.request.urlopen(req, timeout=10) as r:
            ok = bool((json.load(r).get("Policy") or {}).get("IsAdministrator"))
    except Exception:
        ok = False
    if ok:
        _jf_admins[token] = time.time()
    return ok


_abs_admins = {}


def is_abs_admin(token):
    """True if this Clio (Audiobookshelf) sign-in may add books: checked with Audiobookshelf itself, remembered 10 minutes."""
    if not token or len(token) > 2000:
        return False
    if time.time() - _abs_admins.get(token, 0) < 600:
        return True
    try:
        req = urllib.request.Request(URLS["audiobookshelf"] + "/api/me", headers={"Authorization": "Bearer " + token})
        with urllib.request.urlopen(req, timeout=10) as r:
            me = json.load(r)
        ok = me.get("type") in ("root", "admin") or bool((me.get("permissions") or {}).get("upload"))
    except Exception:
        ok = False
    if ok:
        _abs_admins[token] = time.time()
    return ok


def is_admin(u, t, s):
    """True if these Navidrome login details belong to an admin (checked with Navidrome itself)."""
    if not (u and t and s):
        return False
    key = (u, t, s)
    if time.time() - _admins.get(key, 0) < 600:
        return True
    q = urllib.parse.urlencode({"u": u, "t": t, "s": s, "v": "1.16.1", "c": "olympus", "f": "json", "username": u})
    try:
        with urllib.request.urlopen(f"{BACKENDS['/nav/']}/rest/getUser.view?{q}", timeout=8) as r:
            resp = json.load(r).get("subsonic-response", {})
        ok = resp.get("status") == "ok" and resp.get("user", {}).get("adminRole") is True
    except Exception:
        ok = False
    if ok:
        _admins[key] = time.time()
    return ok


def safe_relpath(raw):
    """Turn 'Album/CD1/01 Song.flac' from the browser into a safe path inside the inbox, or None."""
    parts = []
    for part in urllib.parse.unquote(raw or "").replace("\\", "/").split("/"):
        part = part.strip()
        if part in ("", "."):
            continue
        if part.startswith("."):                                # "..", hidden files and folders: refuse
            return None
        part = "".join(c for c in part if c >= " " and c not in '<>:"|?*').strip().rstrip(".")
        if not part:
            return None
        parts.append(part[:150])
    if not parts or len(parts) > 5 or os.path.splitext(parts[-1])[1].lower() not in DROP_TYPES:
        return None
    return os.path.join(*parts)


def clear_stale_uploads():
    try:
        for f in os.listdir(UPLOADING):
            fp = os.path.join(UPLOADING, f)
            if time.time() - os.path.getmtime(fp) > 86400:
                os.remove(fp)
    except OSError:
        pass


def refresh_films():
    """Ask Jellyfin to look for new films, with the key setup made for the inbox. True if it agreed."""
    try:
        key = open(os.path.expanduser("~/.mythstead/jellyfin-key")).read().strip()
    except OSError:
        return False
    base = os.environ.get("JELLYFIN_URL", "http://127.0.0.1:8096").rstrip("/")
    try:
        req = urllib.request.Request(base + "/Library/Refresh", data=b"", method="POST", headers={"Authorization": f'MediaBrowser Client="Olympus", Device="PC", DeviceId="olympus", Version="1", Token="{key}"'})
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status in (200, 204)
    except Exception:
        return False


def run_tidy():
    """File what's in the inbox now (films with Phantasos's script, music with Apollo's). Returns their output lines."""
    lines = []
    env = {**os.environ, "NTFY_URL": NTFY_URL, "NTFY_TOPIC": NTFY_TOPIC, "NTFY_TOKEN": NTFY_TOKEN}
    for script in TIDY_SCRIPTS:
        if not os.path.exists(script):
            continue
        try:
            out = subprocess.run(["python3", script, "--media", MEDIA, "--quiet"], capture_output=True,
                                 text=True, timeout=900, env=env)
            lines += [l for l in (out.stdout + out.stderr).splitlines() if l.strip()]
        except Exception as e:
            lines.append(f"· {os.path.basename(script)} had a problem: {str(e)[:120]}")
    return lines


# ---------- library check: is everything you've added actually showing, and if not, why (and fix what can be fixed) ----------
VIDEO_TYPES = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".webm", ".wmv", ".ts", ".mpg", ".mpeg", ".flv"}
SONG_TYPES = {".mp3", ".flac", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wav", ".wma", ".aiff", ".aif", ".ape", ".wv", ".alac"}
BOOK_TYPES = {".epub", ".pdf", ".m4b", ".azw3", ".mobi", ".cbz", ".cbr"}


def _jf_key():
    try:
        return open(os.path.expanduser("~/.mythstead/jellyfin-key")).read().strip()
    except OSError:
        return ""


def _jf(method, path, body=None, key=None):
    base = os.environ.get("JELLYFIN_URL", "http://127.0.0.1:8096").rstrip("/")
    data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
    req = urllib.request.Request(base + path, data=data, method=method, headers={
        "Content-Type": "application/json",
        "Authorization": f'MediaBrowser Client="Olympus", Device="PC", DeviceId="olympus", Version="1", Token="{key or _jf_key()}"'})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read()
    return json.loads(raw) if raw.strip() else {}


def _count(folder, types):
    n = 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        n += sum(1 for f in files if os.path.splitext(f)[1].lower() in types)
    return n


# ---------- Lyra (Apollo's music tidier): its optional online extras, off unless switched on ----------
LYRA_SETTINGS = os.path.expanduser("~/.mythstead/lyra.json")      # the same file tidy-music.py reads
LYRA_EXTRAS = [
    ("lyrics", "Online lyrics", "Looks up lyrics in LRCLIB, a free lyrics library, for songs that have none saved"),
    ("covers", "Online album covers", "Finds covers for albums with none, from MusicBrainz and the Cover Art Archive"),
    ("identify", "Online song naming", "Songs with no details (from download sites, say): looks their names up on MusicBrainz together and files them by artist and album. Only the song names are sent"),
]


def _lyra_settings():
    try:
        with open(LYRA_SETTINGS) as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def lyra_extras():
    s = _lyra_settings()
    return [{"key": k, "label": label, "about": about, "on": bool(s.get(k))} for k, label, about in LYRA_EXTRAS]


def set_lyra_extra(what, on):
    if what not in {k for k, _, _ in LYRA_EXTRAS}:
        raise ValueError("That isn't one of Lyra's settings")
    s = _lyra_settings()
    s[what] = bool(on)
    os.makedirs(os.path.dirname(LYRA_SETTINGS), exist_ok=True)
    with open(LYRA_SETTINGS + ".tmp", "w") as f:
        json.dump(s, f)
    os.replace(LYRA_SETTINGS + ".tmp", LYRA_SETTINGS)


SUPPORT_URL_OR_DEFAULT = os.environ.get("SUPPORT_URL") or "https://www.patreon.com/mythstead"


def media_check(lines=None):
    """What's waiting in the inbox and why, and whether films and music on the PC are showing in the apps."""
    reasons = {}
    for l in lines or []:
        if l.startswith("· Left in inbox: "):
            rest = l[17:]
            m = re.match(r"(.+?\.[A-Za-z0-9]{2,5}): (.*)$", rest)
            if m:
                reasons[m.group(1)] = m.group(2)
    waiting = []
    try:                                                          # Lyra's best guesses, for "Say what it is"
        with open(os.path.expanduser("~/.mythstead/lyra-suggest.json")) as f:
            guesses = json.load(f)
        if not isinstance(guesses, dict):
            guesses = {}
    except (OSError, ValueError):
        guesses = {}
    for root, dirs, files in os.walk(INBOX):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (root == INBOX and d == "documents")]
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if f.startswith(".") or ext not in VIDEO_TYPES | SONG_TYPES | BOOK_TYPES:
                continue
            rel = os.path.relpath(os.path.join(root, f), INBOX)
            kind = "film" if ext in VIDEO_TYPES else "song" if ext in SONG_TYPES else "book"
            try:
                size = os.path.getsize(os.path.join(root, f))
            except OSError:
                size = 0
            item = {"path": rel, "kind": kind, "size": size, "why": reasons.get(rel, "waiting to be filed")}
            if kind == "song" and isinstance(guesses.get(rel), dict):
                item["suggest"] = {k: str(guesses[rel].get(k) or "")[:200] for k in ("artist", "title")}
            waiting.append(item)
    films = {"folder": _count(os.path.join(MEDIA, "movies"), VIDEO_TYPES) + _count(os.path.join(MEDIA, "shows"), VIDEO_TYPES)}
    if "phantasos" in APPS or os.path.exists(os.path.expanduser("~/.mythstead/jellyfin-key")):
        if not _jf_key():
            films["problem"] = "nokey"
        else:
            try:
                libs = _jf("GET", "/Library/VirtualFolders") or []
                films["libraries"] = [{"name": l.get("Name"), "paths": l.get("Locations") or []} for l in libs]
                want = {os.path.join(MEDIA, "movies"), os.path.join(MEDIA, "shows")}
                have = {p.rstrip("/") for l in libs for p in (l.get("Locations") or [])}
                if not want <= have:
                    films["problem"] = "paths"
                c = _jf("GET", "/Items/Counts")
                films["showing"] = (c.get("MovieCount") or 0) + (c.get("EpisodeCount") or 0)
                films["movies"], films["shows"] = c.get("MovieCount") or 0, c.get("SeriesCount") or 0
                try:
                    films["scanning"] = any(t.get("Key") == "RefreshLibrary" and t.get("State") == "Running"
                                            for t in _jf("GET", "/ScheduledTasks") or [])
                except Exception:
                    pass
            except Exception as e:
                films["problem"], films["error"] = "jellyfin", str(e)[:100]
    music = {"folder": _count(os.path.join(MEDIA, "music"), SONG_TYPES)}
    return {"inbox": waiting, "films": films, "music": music}


def media_fix():
    """Make the films libraries point at your films folders, and ask Jellyfin to look again."""
    done = []
    if _jf_key():
        try:
            libs = {l.get("Name"): [p.rstrip("/") for p in (l.get("Locations") or [])] for l in (_jf("GET", "/Library/VirtualFolders") or [])}
            for name, kind, sub in (("Movies", "movies", "movies"), ("Shows", "tvshows", "shows")):
                path = os.path.join(MEDIA, sub)
                os.makedirs(path, exist_ok=True)
                if name not in libs:
                    q = urllib.parse.urlencode({"name": name, "collectionType": kind, "paths": path, "refreshLibrary": "false"})
                    _jf("POST", "/Library/VirtualFolders?" + q, {"LibraryOptions": {"PathInfos": [{"Path": path}]}})
                    done.append(f"made the {'films' if sub == 'movies' else 'shows'} library")
                elif path not in libs[name]:
                    _jf("POST", "/Library/VirtualFolders/Paths?refreshLibrary=false", {"Name": name, "PathInfo": {"Path": path}})
                    done.append(f"Phantasos now looks in your {'films' if sub == 'movies' else 'shows'} folder")
            _jf("POST", "/Library/Refresh")
            done.append("asked the films app to look again")
        except Exception as e:
            done.append(f"couldn't reach the films app ({str(e)[:80]})")
    return done


# ---------- storage helper: "clear out" watched films, with 30 days to change your mind ----------
CLEARED = os.path.join(MEDIA, ".cleared")
CLEARED_INDEX = os.path.join(CLEARED, "index.json")
KEEP_CLEARED_DAYS = 30
_clear_lock = threading.Lock()


def _cleared():
    try:
        with open(CLEARED_INDEX) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _save_cleared(items):
    os.makedirs(CLEARED, exist_ok=True)
    tmp = CLEARED_INDEX + ".tmp"
    with open(tmp, "w") as f:
        json.dump(items, f, indent=1)
    os.replace(tmp, CLEARED_INDEX)


def _size(path):
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            try: total += os.lstat(os.path.join(root, f)).st_size
            except OSError: pass
    return total


def clear_target(item_path):
    """Which folder to move for a film file or episode file Jellyfin reported. None if it's not safely ours."""
    real = os.path.realpath(item_path or "")
    movies, shows = os.path.realpath(os.path.join(MEDIA, "movies")), os.path.realpath(os.path.join(MEDIA, "shows"))
    if not os.path.exists(real):
        return None
    VIDEO = (".mkv", ".mp4", ".m4v", ".avi", ".mov", ".webm", ".wmv", ".ts", ".mpg", ".mpeg")
    folder = os.path.dirname(real)
    if real.startswith(movies + os.sep):
        if folder == movies:                       # a film sitting loose in movies/: just that file
            return real
        videos = [f for f in os.listdir(folder) if f.lower().endswith(VIDEO)]
        return folder if len(videos) == 1 else real   # its own folder (with subtitles, posters) if it's alone in it
    if real.startswith(shows + os.sep) and len(os.path.relpath(real, shows).split(os.sep)) == 3:
        return folder                              # shows/<Show>/<Season xx>/<episode> -> that season's folder
    return None


def clear_out(item_path, title):
    target = clear_target(item_path)
    if not target:
        raise ValueError("That isn't in your films or shows folders")
    with _clear_lock:
        items = _cleared()
        cid = uuid.uuid4().hex[:12]
        os.makedirs(CLEARED, exist_ok=True)
        size = _size(target)
        shutil.move(target, os.path.join(CLEARED, cid))
        parent = os.path.dirname(target)                 # a show with no seasons left: remove its empty folder
        if parent.startswith(os.path.realpath(os.path.join(MEDIA, "shows")) + os.sep) and not os.listdir(parent):
            os.rmdir(parent)
        items.append({"id": cid, "title": title or os.path.basename(target), "from": target, "size": size, "at": time.time()})
        _save_cleared(items)
    return {"id": cid, "size": size}


def put_back(cid):
    with _clear_lock:
        items = _cleared()
        it = next((i for i in items if i["id"] == cid), None)
        if not it:
            raise ValueError("Not found")
        if os.path.exists(it["from"]):
            raise ValueError("Something with that name is already back in its place")
        os.makedirs(os.path.dirname(it["from"]), exist_ok=True)
        shutil.move(os.path.join(CLEARED, cid), it["from"])
        _save_cleared([i for i in items if i["id"] != cid])
    return it


def _remove(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path, ignore_errors=True)
    elif os.path.lexists(path):
        os.remove(path)


def delete_now(cid):
    with _clear_lock:
        items = _cleared()
        if not any(i["id"] == cid for i in items) or not re.fullmatch(r"[0-9a-f]{12}", cid):
            raise ValueError("Not found")
        _remove(os.path.join(CLEARED, cid))
        _save_cleared([i for i in items if i["id"] != cid])


def purge_cleared():
    """Things cleared out more than 30 days ago are deleted for good."""
    try:
        with _clear_lock:
            items = _cleared()
            keep = [i for i in items if time.time() - i["at"] < KEEP_CLEARED_DAYS * 86400]
            for i in items:
                if i not in keep and re.fullmatch(r"[0-9a-f]{12}", i["id"]):
                    _remove(os.path.join(CLEARED, i["id"]))
            if len(keep) != len(items):
                _save_cleared(keep)
    except OSError:
        pass


# ---------- your stats: monthly snapshots of song play counts (Navidrome only keeps all-time totals) ----------
STATS_DIR = os.path.expanduser("~/.mythstead/stats")


def stats_bases():
    """The first play-count snapshot of this month and of this year (or the earliest we have)."""
    month, year = time.strftime("%Y-%m"), time.strftime("%Y")
    try:
        files = sorted(f for f in os.listdir(STATS_DIR) if re.fullmatch(r"\d{4}-\d{2}\.json", f))
    except OSError:
        files = []

    def load(name):
        try:
            with open(os.path.join(STATS_DIR, name)) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None
    this_year = [f for f in files if f.startswith(year)]
    return {"month": load(f"{month}.json"), "year": load(this_year[0]) if this_year else None,
            "needSnapshot": f"{month}.json" not in files}


def save_snapshot(counts):
    os.makedirs(STATS_DIR, exist_ok=True)
    name = os.path.join(STATS_DIR, time.strftime("%Y-%m") + ".json")
    if os.path.exists(name):
        return False
    clean = {str(k)[:64]: int(v) for k, v in list(counts.items())[:200000] if isinstance(v, (int, float))}
    with open(name, "w") as f:
        json.dump({"taken": time.time(), "counts": clean}, f)
    return True


# ---------- addresses: every app, on this PC and over Tailscale (read from Tailscale itself) ----------
ADDRESS_APPS = [  # key, name, what it is, local URL
    ("olympus", "Olympus", "Home screen", f"http://127.0.0.1:{PORT}"),
    ("apollo", "Apollo", "Music", URLS["apollo"]),
    ("phantasos", "Phantasos", "Films & shows", URLS["phantasos"]),
    ("odysseus", "Odysseus", "AI workspace", URLS["odysseus"]),
    ("cerberus", "Cerberus", "Passwords", os.environ.get("CERBERUS_URL", "http://127.0.0.1:8222")),
    ("mnemosyne", "Mnemosyne", "Photos", os.environ.get("MNEMOSYNE_URL", "http://127.0.0.1:2283")),
    ("clio", "Clio", "Books & podcasts", URLS["clio"]),
    ("audiobookshelf", "Audiobookshelf", "Books server, for its phone app", URLS["audiobookshelf"]),
    ("athena", "Athena", "Documents", os.environ.get("ATHENA_URL", "http://127.0.0.1:8010")),
    ("hermes", "Hermes", "Your Drive", URLS["hermes"]),
    ("nextcloud", "Nextcloud", "Drive syncing, for its phone and computer apps", URLS["nextcloud"]),
    ("hestia", "Hestia", "Smart home", os.environ.get("HESTIA_URL", "http://127.0.0.1:8123")),
    ("aegis", "Aegis", "Ad blocking (admin page)", os.environ.get("AEGIS_URL", "http://127.0.0.1:3080")),
    ("budget", "Chrysos budget", "Budget", os.environ.get("BUDGET_URL", "http://127.0.0.1:5006")),
    ("investments", "Chrysos investments", "Investments", os.environ.get("INVESTMENTS_URL", "http://127.0.0.1:3333")),
    ("navidrome", "Navidrome", "Music library admin (this PC)", BACKENDS["/nav/"]),
    ("jellyfin", "Jellyfin", "Film library admin (this PC)", BACKENDS["/jf/"]),
    ("ntfy", "ntfy", "Phone alerts server", NTFY_URL),
]
_addr = {"at": 0, "v": None}


def _port(url):
    m = re.search(r":(\d+)", url.split("//", 1)[-1])
    return int(m.group(1)) if m else 80


def served_ports():
    """{local port: tailscale https port} from `tailscale serve status`, or None if it can't be read."""
    try:
        out = subprocess.run(["tailscale", "serve", "status", "--json"], capture_output=True, text=True, timeout=5)
        data = json.loads(out.stdout or "null")
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    found = {}
    for hostport, conf in (data.get("Web") or {}).items():
        ts_port = int(hostport.rsplit(":", 1)[-1])
        for h in (conf.get("Handlers") or {}).values():
            proxy = h.get("Proxy") or ""
            m = re.search(r":(\d+)/?$", proxy) or re.fullmatch(r"(\d+)", proxy)
            if m:
                found[int(m.group(1))] = ts_port
    return found


def addresses():
    if _addr["v"] and time.time() - _addr["at"] < 60:
        return _addr["v"]
    host, served = ts_host(), served_ports()
    rows = []
    for key, name, what, url in ADDRESS_APPS:
        if key in _needs and _needs[key] not in APPS:
            continue
        local_port = _port(url)
        ts_port = served.get(local_port) if served is not None else TS_PORTS.get(key)
        rows.append({"key": key, "name": name, "what": what, "local": f"http://localhost:{local_port}",
                     "remote": (f"https://{host}" + ("" if ts_port == 443 else f":{ts_port}")) if host and ts_port else None})
    _addr["v"], _addr["at"] = {"host": host, "login": _ts_host.get("login"), "fromTailscale": served is not None, "apps": rows}, time.time()
    return _addr["v"]


# ---------- your other PCs (a main PC beside a mini PC server): shown in Olympus by the small pc-report helper ----------
PCS_FILE = os.path.expanduser("~/.mythstead/pcs.json")
PC_REPORT_PORT = 7798
PC_TOOLS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
_pcs_lock = threading.Lock()
_pcs_seen = {}                                                    # id -> last time it answered (this run)


def pcs_load():
    try:
        with open(PCS_FILE) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def pcs_save(d):
    os.makedirs(os.path.dirname(PCS_FILE), exist_ok=True)
    with open(PCS_FILE + ".tmp", "w") as f:
        json.dump(d, f, indent=1)
    os.chmod(PCS_FILE + ".tmp", 0o600)                            # it holds each PC's key
    os.replace(PCS_FILE + ".tmp", PCS_FILE)


def server_name():
    n = (pcs_load().get("serverName") or "").strip()
    if n:
        return n
    h = socket.gethostname().split(".")[0]
    return h[:1].upper() + h[1:] if h else "This PC"


def tailnet_peers():
    """Your other devices on Tailscale that could be a PC (not phones), for 'Add a PC'."""
    try:
        d = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=8).stdout or "{}")
    except Exception:
        return []
    out = []
    for p in (d.get("Peer") or {}).values():
        if (p.get("OS") or "").lower() in ("ios", "android", "tvos"):
            continue
        ips = [ip for ip in p.get("TailscaleIPs") or [] if "." in ip]
        if ips:
            out.append({"host": p.get("HostName") or "", "dns": (p.get("DNSName") or "").rstrip("."), "ip": ips[0],
                        "os": p.get("OS") or "", "online": bool(p.get("Online"))})
    return sorted(out, key=lambda x: (not x["online"], x["host"].lower()))


def olympus_base():
    """This Olympus's address for your other devices (https on Tailscale)."""
    host = ts_host()
    port = (served_ports() or {}).get(PORT) or TS_PORTS.get("olympus", 9443)
    return f"https://{host}" + ("" if port == 443 else f":{port}") if host else ""


def pc_add(body):
    import secrets
    want = str(body.get("host", "")).strip()
    peer = next((p for p in tailnet_peers() if want and want in (p["host"], p["dns"], p["ip"])), None)
    if not peer:
        return {"ok": False, "error": "That PC isn't on your Tailscale. Turn Tailscale on there, then try again."}
    name = (str(body.get("name", "")).strip() or peer["host"])[:40]
    d = pcs_load()
    pcs = [p for p in d.get("pcs", []) if p.get("ip") != peer["ip"]]
    key = secrets.token_urlsafe(24)
    pc = {"id": re.sub(r"[^a-z0-9-]", "", peer["host"].lower())[:30] or "pc", "name": name, "host": peer["host"], "ip": peer["ip"],
          "key": key, "first": True, "added": time.time(), "os": peer.get("os", "")}
    pcs.append(pc)
    d["pcs"] = pcs
    with _pcs_lock:
        pcs_save(d)
    base = olympus_base()
    win = peer["os"].lower() == "windows"
    if not base:
        cmd = ""
    elif win:       # pasted into PowerShell opened as administrator
        cmd = (f"[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; "
               f"& ([scriptblock]::Create((Invoke-RestMethod -UseBasicParsing '{base}/pc/install.ps1'))) -Key '{key}' -Base '{base}'")
    else:
        cmd = f"curl -fsSL {base}/pc/install.sh | bash -s -- {key} {base}"
    return {"ok": True, "id": pc["id"], "name": name, "windows": win, "command": cmd}


def pc_update(body):
    d = pcs_load()
    if "serverName" in body:
        d["serverName"] = str(body.get("serverName") or "").strip()[:40]
    for p in d.get("pcs", []):
        if p.get("id") == body.get("id"):
            if "name" in body:
                p["name"] = str(body.get("name") or p.get("host") or "PC").strip()[:40]
            if "first" in body:
                p["first"] = bool(body.get("first"))
    if body.get("remove"):
        d["pcs"] = [p for p in d.get("pcs", []) if p.get("id") != body.get("remove")]
    with _pcs_lock:
        pcs_save(d)
    return {"ok": True}


def _pc_stats(pc):
    req = urllib.request.Request(f"http://{pc['ip']}:{PC_REPORT_PORT}/stats", headers={"Authorization": "Bearer " + pc.get("key", "")})
    with urllib.request.urlopen(req, timeout=2.5) as r:
        return json.load(r)


def pc_call(pc_id, path, body=None, timeout=15):
    """Ask another PC's helper (Performance): GET without body, POST with one."""
    pc = next((p for p in pcs_load().get("pcs", []) if p.get("id") == pc_id), None)
    if not pc:
        return {"error": "No such PC"}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://{pc['ip']}:{PC_REPORT_PORT}{path}", data=data,
                                 headers={"Authorization": "Bearer " + pc.get("key", ""), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": "That PC's helper is older: run the line from Settings › PCs on it again." if e.code == 404 else f"That PC answered {e.code}"}
    except Exception:
        return {"error": f"{pc.get('name') or 'That PC'} isn't answering. Is it on, with Tailscale on?"}


def pcs_status():
    """Every other PC, with how it's doing now, or since when it's been off."""
    d = pcs_load()
    pcs, out = d.get("pcs", []), []
    results = {}
    def one(pc):
        try:
            results[pc["id"]] = _pc_stats(pc)
        except Exception:
            results[pc["id"]] = None
    threads = [threading.Thread(target=one, args=(pc,)) for pc in pcs]
    [t.start() for t in threads]
    [t.join() for t in threads]
    changed = False
    for pc in pcs:
        st = results.get(pc["id"])
        if st:
            _pcs_seen[pc["id"]] = time.time()
            if time.time() - pc.get("seen", 0) > 300:              # remember now and then, so "off since" survives a restart
                pc["seen"], changed = time.time(), True
        seen = _pcs_seen.get(pc["id"]) or pc.get("seen")
        out.append({"id": pc["id"], "name": pc.get("name") or pc.get("host"), "host": pc.get("host"), "first": pc.get("first", True), "os": pc.get("os", ""),
                    "online": bool(st), "stats": st, "lastSeen": seen, "neverSeen": not seen})
    if changed:
        with _pcs_lock:
            pcs_save(d)
    return {"server": server_name(), "pcs": out}


# ---------- a home server: ready to run all day? and what's left after moving Mythstead here ----------
MOVED_FILE = os.path.expanduser("~/.mythstead/moved.json")
_oldpc = {"at": 0, "on": None}


def _sh_ok(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


def _backup_ok():
    """A backup that worked, in the last 8 days."""
    try:
        with open(BACKUP_STATUS) as f:
            b = json.load(f)
        from datetime import datetime
        when = datetime.fromisoformat(str(b.get("finished", "")).replace("Z", "+00:00")).timestamp() if b.get("finished") else 0
        return bool(b.get("ok")) and not b.get("nowhere") and time.time() - when < 8 * 86400
    except (OSError, ValueError, TypeError):
        return False


def is_server():
    """Always on with no screen (a mini PC, say). Not Windows' own Linux: it has no desktop either, but it's a desktop PC."""
    try:
        wsl = "microsoft" in open("/proc/version").read().lower()
    except OSError:
        wsl = False
    return not wsl and _sh_ok(["systemctl", "get-default"]) == "multi-user.target"


def server_ready():
    """The checks for a PC that's on all day: each one, whether it's done, and how to do it."""
    ticks = set(pcs_load().get("ticks", []))
    try:
        auto = "Unattended-Upgrade \"1\"" in open("/etc/apt/apt.conf.d/20auto-upgrades").read()
    except OSError:
        auto = False
    r = talos_report() or {}
    exp = ts_key_expiry()
    items = [
        ("sleep", "Never goes to sleep", _sh_ok(["systemctl", "is-enabled", "suspend.target"]) == "masked", "mythstead server prepare"),
        ("updates", "Installs security updates by itself", auto, "mythstead server prepare"),
        ("ssh", "You can log in from your main PC (SSH)", _sh_ok(["systemctl", "is-active", "ssh"]) == "active" or _sh_ok(["systemctl", "is-active", "sshd"]) == "active",
         "sudo apt install openssh-server"),
        ("tskey", "Tailscale won't sign it out", _tskey.get("running") and exp is None,
         f"login.tailscale.com/admin/machines › the … next to {socket.gethostname()} › Disable key expiry" if _tskey.get("running")
         else "Tailscale isn't running on this PC: sudo tailscale up"),
        ("firewall", "The firewall is on", bool((r.get("firewall") or {}).get("on")), "Talos shows the right command for this PC"),
        ("backup", "Backed up somewhere", _backup_ok(), "Settings › Backups › Add a backup place"),
        ("bios", "Switches itself back on after a power cut", "bios" in ticks,
         "In the BIOS (tap Del while it starts): State After G3 = S0, or Restore on AC Power Loss = Power On. Then tick it here."),
    ]
    return [{"key": k, "title": t, "done": bool(d), "how": h, "manual": k == "bios"} for k, t, d, h in items]


def moved_status():
    try:
        with open(MOVED_FILE) as f:
            m = json.load(f)
    except (OSError, ValueError):
        return None
    done, apps = set(m.get("done", [])), set(m.get("apps", []))
    old = m.get("fromTs") or m.get("fromHost") or "the old PC"
    old_on = None                                                 # None: can't tell (no Tailscale name), so it's ticked by hand
    if m.get("fromTs"):
        if time.time() - _oldpc["at"] > 60:
            try:
                urllib.request.urlopen(f"https://{m['fromTs']}:{TS_PORTS.get('olympus', 9443)}/config.js", timeout=3)
                _oldpc["on"] = True
            except Exception:
                _oldpc["on"] = False
            _oldpc["at"] = time.time()
        old_on = _oldpc["on"]
    items = [("phones", "Phone apps point here", "Settings › Phone lists each app's new address (and its old one)", None)]
    if "mnemosyne" in apps:
        items.append(("photos", "Photos: signed in to the new address in the Immich app", "It uploads your photos here again", None))
    if "hermes" in apps:
        items.append(("drive", "Drive: signed in to the new address in the Nextcloud app", "Share links need making again", None))
    if "aegis" in apps:
        items.append(("aegis", "Ad blocking switched to this PC", "mythstead aegis-switch", None))
    if "chrysos" in apps:
        items.append(("t212", "Trading 212 sync connected again", "mythstead trading212", None))
    items.append(("backup", "This PC has done a backup", "Settings › Backups", _backup_ok()))
    items.append(("oldpc", "The old PC's apps are off for good", f"On {old}:  mythstead move finish", None if old_on is None else not old_on))
    out = [{"key": k, "title": t, "how": h, "done": bool(auto) if auto is not None else k in done, "auto": auto is not None} for k, t, h, auto in items]
    return {"from": old, "fromName": old.split(".")[0] if not re.fullmatch(r"[\d.]+", old) else old, "at": m.get("at"), "items": out,
            "left": sum(1 for i in out if not i["done"])}


def server_tick(body):
    key, on = str(body.get("key", "")), bool(body.get("done", True))
    if body.get("list") == "moved":
        try:
            with open(MOVED_FILE) as f:
                m = json.load(f)
        except (OSError, ValueError):
            return {"ok": False}
        d = set(m.get("done", []))
        d.add(key) if on else d.discard(key)
        m["done"] = sorted(d)
        if body.get("dismiss"):
            os.replace(MOVED_FILE, MOVED_FILE + ".done")
            return {"ok": True}
        with open(MOVED_FILE, "w") as f:
            json.dump(m, f)
        return {"ok": True}
    d = pcs_load()
    t = set(d.get("ticks", []))
    t.add(key) if on else t.discard(key)
    d["ticks"] = sorted(t)
    with _pcs_lock:
        pcs_save(d)
    return {"ok": True}


# ---------- restore from backups (through the backup command's own browse/restore, never overwriting) ----------
RUNNER = os.environ.get("BACKUP_RUNNER", "/usr/local/bin/mythstead-backup")


class RestoreNotSetUp(Exception):
    pass


def runner(*args, timeout=120, input=None):
    cmd = [RUNNER, *args] if os.environ.get("BACKUP_RUNNER_NO_SUDO") else ["sudo", "-n", RUNNER, *args]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=input)
    if r.returncode != 0 and ("password is required" in r.stderr or "not allowed to execute" in r.stderr or "sudoers" in r.stderr):
        raise RestoreNotSetUp()
    return r


def restore_places():
    out = json.loads(runner("snapshots-json", timeout=180).stdout or "[]")
    for place in out:
        place["snapshots"] = sorted(({"id": x["short_id"], "time": x["time"]} for x in place.get("snapshots") or []),
                                    key=lambda x: x["time"], reverse=True)
    return {"places": out, "roots": [{"name": "Media", "path": MEDIA},
                                     {"name": "Home folder", "path": os.path.expanduser("~")}]}


# ---------- backup places (Kronos): add, see and remove USB drives, hard drives and clouds ----------
def _runner_json(*args, timeout=120, input=None):
    r = runner(*args, timeout=timeout, input=input)
    try:
        return json.loads((r.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise RuntimeError((r.stderr or r.stdout or "no answer").strip()[-200:])


def backup_places():
    return _runner_json("places-json", timeout=60)


def backup_drives():
    return _runner_json("drives-json", timeout=30)


def backup_add(body):
    name = str(body.get("name", ""))[:40]
    if body.get("kind") == "drive":
        out = _runner_json("add-drive", str(body.get("key", ""))[:60], name, timeout=180)
    else:
        provider = str(body.get("provider", ""))
        if provider == "koofr":
            args = ["koofr", str(body.get("email", "")).strip()[:200], name]
        elif provider == "webdav":
            args = ["webdav", str(body.get("url", "")).strip()[:500], str(body.get("user", "")).strip()[:200], name]
        elif provider == "rclone":
            args = ["rclone", str(body.get("remote", "")).strip()[:40], name]
        else:
            raise ValueError("Pick Koofr, a WebDAV cloud, or an rclone remote")
        # the password goes in on its own line, never on the command line (where other programs could see it)
        out = _runner_json("add-cloud", *args, timeout=600, input=str(body.get("password", "")).replace("\n", "") + "\n")
    if out.get("ok"):
        threading.Thread(target=lambda: runner("run-now", timeout=30), daemon=True).start()   # back up to it straight away
    return out


def backup_remove(pid):
    return _runner_json("remove-place", str(pid)[:40], timeout=60)


def restore_ls(place, snap, path):
    r = runner("ls-json", place, snap, path, timeout=180)
    want = os.path.normpath(path)
    items = []
    for line in r.stdout.splitlines():
        try:
            j = json.loads(line)
        except ValueError:
            continue
        if j.get("error"):
            raise ValueError("That folder isn't one Olympus can restore from")
        if j.get("struct_type") == "node" and os.path.dirname(j.get("path", "")) == want:
            items.append({"name": j.get("name"), "type": j.get("type"), "size": j.get("size") or 0,
                          "mtime": j.get("mtime"), "path": j.get("path")})
    items.sort(key=lambda i: (i["type"] != "dir", (i["name"] or "").lower()))
    return {"path": want, "items": items}


def restore_run(place, snap, path):
    r = runner("restore-to", place, snap, path, timeout=7200)
    try:
        j = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise ValueError("The restore didn't finish")
    if j.get("error"):
        raise ValueError("The restore didn't work" if j["error"] != "not allowed" else "That isn't something Olympus can restore")
    return {"to": j["to"].replace(os.path.expanduser("~"), "~", 1)}


# ---------- Aegis: what's been blocked, which of your devices use it, and pausing it ----------
_aegis = {"at": 0, "v": None}
AEGIS_TOOL = os.environ.get("AEGIS_TOOL", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "aegis", "defaults.py"))
AEGIS_SWITCH = os.environ.get("AEGIS_SWITCH_UNIT", "/etc/systemd/system/aegis-switch.service")
_aegis_names = {"at": 0}


def aegis_creds():
    try:
        with open(AEGIS_CONF) as f:
            c = json.load(f)
        return c if c.get("user") and c.get("password") else None
    except (OSError, ValueError):
        return None


def aegis_call(method, path, body=None, c=None, timeout=5):
    c = c or aegis_creds()
    if not c:
        raise PermissionError("not connected")
    import base64
    hdr = {"Authorization": "Basic " + base64.b64encode(f'{c["user"]}:{c["password"]}'.encode()).decode()}
    if body is not None:
        hdr["Content-Type"] = "application/json"      # only with a body: AdGuard refuses an empty "JSON" request
    req = urllib.request.Request((c.get("url") or URLS["aegis"]).rstrip("/") + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None, headers=hdr)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        t = r.read()
    try:
        return json.loads(t)
    except ValueError:            # some AdGuard answers are just "OK"
        return {}


def aegis_answers():
    """Is AdGuard Home running here at all? (Any answer counts, even "sign in first".)"""
    try:
        urllib.request.urlopen(URLS["aegis"] + "/control/status", timeout=3).read()
        return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


def aegis_tool(*args):
    """defaults.py: the recommended settings (once) and names for your devices."""
    if not os.path.exists(AEGIS_TOOL):
        return False
    try:
        return subprocess.run([sys.executable, AEGIS_TOOL, *args], env={**os.environ, "AEGIS_CONF": AEGIS_CONF},
                              capture_output=True, text=True, timeout=600).returncode == 0
    except Exception:
        return False


def ts_ipv4():
    try:
        return subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5).stdout.split()[0]
    except Exception:
        return ""


def aegis_summary(fresh=False):
    if not fresh and _aegis["v"] and time.time() - _aegis["at"] < 20:
        return _aegis["v"]
    c = aegis_creds()
    installed = bool(c) or os.path.exists("/opt/AdGuardHome/AdGuardHome") or aegis_answers()
    if not installed:
        v = {"installed": False}
    elif not c:
        v = {"installed": True, "connected": False, "up": aegis_answers()}
    else:
        try:
            st, stats = aegis_call("GET", "/control/status"), aegis_call("GET", "/control/stats")
            q, b = stats.get("num_dns_queries", 0), stats.get("num_blocked_filtering", 0)
            v = {"installed": True, "connected": True, "up": bool(st.get("running")), "on": bool(st.get("protection_enabled")),
                 "pausedMins": round((st.get("protection_disabled_duration") or 0) / 60000),
                 "queries": q, "blocked": b, "pct": round(b * 100 / q) if q else 0,
                 "top": [list(d.items())[0] for d in (stats.get("top_blocked_domains") or [])[:5]]}
            # the devices that use it, by name where Aegis knows one
            try:
                cl = aegis_call("GET", "/control/clients")
            except Exception:
                cl = {}
            name = {}
            for x in cl.get("auto_clients") or []:
                if x.get("ip") and x.get("name"):
                    name[x["ip"]] = x["name"]
            for x in cl.get("clients") or []:
                for i in x.get("ids") or []:
                    name[i] = x.get("name") or i
            me = ts_ipv4()
            addrs = [a for a in st.get("dns_addresses") or [] if ":" not in a]
            devs = []
            for d in stats.get("top_clients") or []:
                ip, n = list(d.items())[0]
                if ip in ("127.0.0.1", "::1") or ip in addrs:
                    continue          # this PC asking itself
                devs.append({"name": name.get(ip, ip), "ip": ip, "n": n, "ts": ip.startswith("100.")})
            v["devices"] = devs[:12]
            v["ip"] = me or next((a for a in addrs if a.startswith("100.")), "")
            v["home"] = next((a for a in addrs if not a.startswith(("100.", "127."))), "")   # answering on the home network too
            v["switch"] = os.path.exists(AEGIS_SWITCH)
            v["using"] = sum(1 for d in devs if d["ts"])
            try:
                f = aegis_call("GET", "/control/filtering/status")
                on = [x for x in f.get("filters") or [] if x.get("enabled")]
                v["lists"], v["rules"] = len(on), sum(x.get("rules_count") or 0 for x in on)
            except Exception:
                pass
            v["defaults"] = bool(c.get("defaults"))
        except urllib.error.HTTPError as e:
            v = {"installed": True, "connected": e.code not in (401, 403), "up": True, "wrong": e.code in (401, 403)}
        except Exception:
            v = {"installed": True, "connected": True, "up": False}
    _aegis["v"], _aegis["at"] = v, time.time()
    return v


def aegis_connect(user, password):
    """Sign Olympus in to Aegis (its own admin username and password), then apply the recommended settings."""
    if not user or not password:
        raise ValueError("Enter Aegis's admin username and password")
    c = {"url": URLS["aegis"], "user": user, "password": password}
    try:
        aegis_call("GET", "/control/status", c=c)
    except urllib.error.HTTPError as e:
        raise ValueError("Aegis didn't accept that username and password" if e.code in (401, 403) else f"Aegis said no ({e.code})")
    except Exception:
        raise ValueError("Aegis isn't answering on this PC. Try: sudo systemctl restart AdGuardHome")
    old = aegis_creds() or {}
    if old.get("user") == user:
        c["defaults"] = old.get("defaults", 0)
    os.makedirs(os.path.dirname(AEGIS_CONF), exist_ok=True)
    fd = os.open(AEGIS_CONF + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(c, f)
    os.replace(AEGIS_CONF + ".tmp", AEGIS_CONF)
    _aegis["v"] = None
    threading.Thread(target=lambda: (aegis_tool("apply"), _aegis.__setitem__("v", None)), daemon=True).start()


def aegis_sync_names():
    """From the watcher, once an hour: new Tailscale devices show by name in Aegis."""
    if time.time() - _aegis_names["at"] < 3600 or not aegis_creds():
        return
    _aegis_names["at"] = time.time()
    aegis_tool("names")


# ---------- getting started: what's been set up so far (for the welcome tour) ----------
LAYOUT_FILE = os.path.expanduser("~/.mythstead/layout.json")
SETUP_FILE = os.path.expanduser("~/.mythstead/setup.json")


def setup_seen(key):
    try:
        with open(SETUP_FILE) as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    if not d.get(key):
        d[key] = time.time()
        os.makedirs(os.path.dirname(SETUP_FILE), exist_ok=True)
        with open(SETUP_FILE, "w") as f:
            json.dump(d, f)


def setup_status():
    try:
        with open(SETUP_FILE) as f:
            seen = json.load(f)
    except (OSError, ValueError):
        seen = {}
    try:
        with open(BACKUP_STATUS) as f:
            b = json.load(f)
        backups = bool(b.get("ok"))
    except (OSError, ValueError):
        backups = False
    logs = [os.path.expanduser(x) for x in ("~/.mythstead/tidy.log", "~/.mythstead/music-tidy.log", "~/.mythstead/books-tidy.log")]
    inbox = any(os.path.exists(x) and os.path.getsize(x) > 0 for x in logs)
    out = {"phone": bool(seen.get("phone")), "alerts": bool(_alerts.get("last") or seen.get("alerts")),
           "backups": backups, "inbox": inbox, "kit": bool(seen.get("kit"))}
    if is_server():                                                   # a server with no screen: show your main PC here too
        out["otherpc"] = bool(pcs_load().get("pcs")) or bool(seen.get("otherpc"))
    if "cerberus" in APPS:   # done once the account is made and sign-ups are closed (mythstead cerberus-lock)
        try:
            with open(os.environ.get("CERBERUS_COMPOSE", "/opt/cerberus/docker-compose.yml")) as f:
                out["passwords"] = 'SIGNUPS_ALLOWED: "false"' in f.read()
        except OSError:
            out["passwords"] = False
    if "aegis" in APPS:      # done once Olympus is connected to Aegis and your devices are using it
        try:
            a = aegis_summary()
            out["adblock"] = bool(a.get("connected") and a.get("up") and (a.get("switch") or a.get("using") or a.get("home")))
        except Exception:
            out["adblock"] = False
    return out


# ---------- Hestia: lights and plugs on the home screen ----------
HESTIA_KINDS = ("light", "switch", "fan", "input_boolean")


def hestia_call(method, path, body=None):
    with open(HESTIA_CONF) as f:
        c = json.load(f)
    req = urllib.request.Request(c["url"].rstrip("/") + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + c["token"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=6) as r:
        t = r.read()
    try:
        return json.loads(t)
    except ValueError:
        return {}


def hestia_devices():
    if not os.path.exists(HESTIA_CONF):
        return {"connected": False}
    try:
        states = hestia_call("GET", "/api/states")
    except Exception:
        return {"connected": True, "up": False, "devices": []}
    devices = []
    for st in states:
        eid = st.get("entity_id", ""); kind = eid.split(".")[0]
        a = st.get("attributes") or {}
        if kind not in HESTIA_KINDS or st.get("state") in ("unavailable", "unknown") or a.get("hidden"):
            continue
        devices.append({"id": eid, "kind": kind, "name": a.get("friendly_name") or eid, "on": st.get("state") == "on"})
    devices.sort(key=lambda d: (d["kind"] != "light", d["name"].lower()))
    return {"connected": True, "up": True, "devices": devices[:16]}


# ---------- updates for the apps (through olympus-update, which runs as root via sudo) ----------
UPDATER = os.environ.get("OLYMPUS_UPDATER", "/usr/local/bin/mythstead-update")
UPDATE_STATE = os.environ.get("OLYMPUS_UPDATE_STATE", "/var/lib/mythstead-update")


def updates_status():
    try:
        with open(os.path.join(UPDATE_STATE, "status.json")) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {"setup": os.path.exists(UPDATER), "items": [], "checked": None}
    try:
        with open(os.path.join(UPDATE_STATE, "running.json")) as f:
            d["running"] = json.load(f)
    except (OSError, ValueError):
        d["running"] = None
    d["setup"] = True
    return d


def updater(*args, timeout=600):
    cmd = [UPDATER, *args] if os.environ.get("OLYMPUS_UPDATER_NO_SUDO") else ["sudo", "-n", UPDATER, *args]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0 and ("password is required" in r.stderr or "not allowed to execute" in r.stderr):
        raise RestoreNotSetUp()
    return r


# ---------- Iris: your home network (iris-scan checks it every 5 minutes as root; speed tests run here) ----------
IRIS_DIR = os.environ.get("IRIS_DIR", "/var/lib/iris")
IRIS_STATE = os.path.expanduser(os.environ.get("IRIS_STATE", "~/.mythstead/iris.json"))
SPEED_EVERY = int(os.environ.get("IRIS_SPEED_HOURS", "6")) * 3600
# Internet speed tests need an outside server, so they're off until the owner turns them on and picks one (in Iris).
SPEED_SETTINGS = os.path.expanduser("~/.mythstead/iris-speed.json")
SPEED_SERVERS = {   # key -> (name shown, address, measures upload too)
    "cloudflare": ("Cloudflare's public speed test", "https://speed.cloudflare.com", True),
}
SPEED_TEST_BYTES = 25_000_000                                        # per download stream (4 streams), so about 100 MB a test


def speed_settings():
    try:
        with open(SPEED_SETTINGS) as f:
            s = json.load(f)
        if not isinstance(s, dict):
            s = {}
    except (OSError, ValueError):
        s = {}
    server = s.get("server") if s.get("server") in SPEED_SERVERS or s.get("server") == "custom" else "cloudflare"
    return {"on": bool(s.get("on")), "server": server, "url": str(s.get("url") or "")[:500]}


def set_speed_settings(on, server, url):
    url = (url or "").strip()
    if server not in SPEED_SERVERS and server != "custom":
        raise ValueError("Pick one of the test servers")
    if on and server == "custom" and not re.fullmatch(r"https?://[^\s/]+(/\S*)?", url):
        raise ValueError("Paste the full address of a large file, starting with https://")
    os.makedirs(os.path.dirname(SPEED_SETTINGS), exist_ok=True)
    with open(SPEED_SETTINGS + ".tmp", "w") as f:
        json.dump({"on": bool(on), "server": server, "url": url}, f)
    os.replace(SPEED_SETTINGS + ".tmp", SPEED_SETTINGS)


def speed_target():
    """(name, download address, upload address or None) for the server the owner picked."""
    s = speed_settings()
    if s["server"] == "custom":
        return "your own test file", s["url"], None
    name, base, upload = SPEED_SERVERS[s["server"]]
    return name, f"{base}/__down?bytes={SPEED_TEST_BYTES}", (f"{base}/__up" if upload else None)
_iris_lock = threading.Lock()
_speed = {"running": False}


def iris_state():
    try:
        with open(IRIS_STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"devices": {}, "speed": []}


def iris_save(st):
    os.makedirs(os.path.dirname(IRIS_STATE), exist_ok=True)
    with open(IRIS_STATE + ".tmp", "w") as f:
        json.dump(st, f)
    os.replace(IRIS_STATE + ".tmp", IRIS_STATE)


def iris_now():
    try:
        with open(os.path.join(IRIS_DIR, "now.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def iris_history(hours=24):
    since, out = time.time() - hours * 3600, []
    for f in sorted(glob.glob(os.path.join(IRIS_DIR, "history", "*.jsonl")))[-2:]:
        try:
            for line in open(f):
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("at", 0) >= since:
                    out.append(d)
        except OSError:
            pass
    return out


def speed_test():
    """Download (and, where the server takes it, upload) speed in Mb/s, against the test server the owner picked."""
    name, down_url, up_url = speed_target()

    def down(_):
        req = urllib.request.Request(down_url, headers={"User-Agent": "Olympus-Iris"})
        n = 0
        with urllib.request.urlopen(req, timeout=60) as r:
            while n < SPEED_TEST_BYTES:                           # a big file of your own: stop after the same amount
                b = r.read(262144)
                if not b:
                    break
                n += len(b)
        return n

    def up(_):
        data = os.urandom(10_000_000)
        req = urllib.request.Request(up_url, data=data, method="POST", headers={"User-Agent": "Olympus-Iris", "Content-Type": "application/octet-stream"})
        with urllib.request.urlopen(req, timeout=60) as r:
            r.read()
        return len(data)

    from concurrent.futures import ThreadPoolExecutor
    res = {"at": time.time(), "server": name}
    for kind, fn, streams in (("down", down, 4), ("up", up, 2)):
        if kind == "up" and not up_url:
            res["up"] = None; continue
        t = time.time()
        try:
            with ThreadPoolExecutor(streams) as ex:
                total = sum(ex.map(fn, range(streams)))
            res[kind] = round(total * 8 / (time.time() - t) / 1e6, 1)
        except Exception as e:
            res[kind] = None
            res["error"] = str(e)[:120]
    return res


def run_speed_test():
    if _speed["running"] or not speed_settings()["on"]:
        return
    _speed["running"] = True
    try:
        r = speed_test()
        with _iris_lock:
            st = iris_state()
            st["speed"] = (st.get("speed", []) + [r])[-120:]
            iris_save(st)
    finally:
        _speed["running"] = False


# ---------- Phone (https) addresses: spot any that are missing and set them up from Olympus ----------
SERVE_TOOL = os.environ.get("SERVE_TOOL", "/usr/local/bin/mythstead-serve")
_phone = {"at": 0, "data": None}


def serve_tool(*args, timeout=60):
    cmd = [SERVE_TOOL, *args] if os.environ.get("SERVE_TOOL_NO_SUDO") else ["sudo", "-n", SERVE_TOOL, *args]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": (r.stderr or r.stdout).strip()[:200] or "no answer"}


def expected_addresses():
    """Each installed app's https port on Tailscale and the port it runs on here."""
    port = lambda u: int(u.rsplit(":", 1)[1]) if u.rsplit(":", 1)[-1].isdigit() else None
    keys = ["olympus"] + [k for k in APPS if k in TS_PORTS and k != "odysseus"]
    if "chrysos" in APPS:
        keys += ["budget"] + (["investments"] if HAS_INVESTMENTS else [])
    if "clio" in APPS:
        keys += ["audiobookshelf"]
    if "hermes" in APPS:
        keys += ["nextcloud"]
    out = []
    for k in dict.fromkeys(keys):
        local = PORT if k == "olympus" else port(URLS.get(k, ""))
        if local and k in TS_PORTS:
            out.append({"key": k, "ts": TS_PORTS[k], "local": local})
    nt = port(NTFY_URL)
    if nt and os.environ.get("TS_NTFY"):
        out.append({"key": "ntfy", "ts": int(os.environ["TS_NTFY"]), "local": nt})
    return out


def phone_addresses(fresh=False):
    if not fresh and _phone["data"] and time.time() - _phone["at"] < 60:
        return _phone["data"]
    if not os.path.exists(SERVE_TOOL):
        return {"setup": False}
    st = serve_tool("status", timeout=15)
    if st.get("error"):
        return {"setup": True, "error": st["error"]}
    want = expected_addresses()
    # only apps that are actually running here count (one that's stopped shows up in its own tile instead)
    def up(p):
        try:
            with socket.create_connection(("127.0.0.1", p), timeout=1):
                return True
        except OSError:
            return False
    missing = [w for w in want if w["ts"] not in st.get("served", []) and up(w["local"])]
    names = {"olympus": "Olympus", "budget": "Chrysos budget", "investments": "Chrysos investments", "ntfy": "Phone alerts"}
    for m in missing:
        m["name"] = names.get(m["key"]) or NICE.get(m["key"], m["key"]).split(" (")[0]
    data = {"setup": True, "https": st.get("https"), "running": st.get("running"), "missing": missing}
    _phone.update(at=time.time(), data=data)
    return data


# ---------- New Mythstead versions: a small public JSON file, checked once a day ----------
VERSION = os.environ.get("MYTHSTEAD_VERSION", "")
LATEST_URL = os.environ.get("LATEST_URL", "")
SUPPORT = {"email": os.environ.get("SUPPORT_EMAIL", ""), "url": os.environ.get("SUPPORT_URL", "")}
latest_state = {"checked": None, "latest": None, "url": None, "notes": None}


def _vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def latest_check():
    if not (LATEST_URL.startswith("https://") or LATEST_URL.startswith("http://127.0.0.1")):
        return
    import urllib.request
    try:
        with urllib.request.urlopen(urllib.request.Request(LATEST_URL, headers={"User-Agent": "Mythstead/" + VERSION}), timeout=10) as r:
            d = json.loads(r.read(20000))
        v = str(d.get("version", ""))[:20]
        url = str(d.get("url", ""))[:300]
        latest_state.update(checked=time.time(), latest=v or None, url=url if url.startswith("https://") else None,
                            notes=str(d.get("notes", ""))[:300] or None)
    except Exception as e:
        print("version check:", e, flush=True)


def latest_loop():
    time.sleep(int(os.environ.get("LATEST_DELAY", "120")))
    while True:
        latest_check()
        time.sleep(24 * 3600)


def version_info():
    newer = bool(latest_state["latest"] and VERSION and _vtuple(latest_state["latest"]) > _vtuple(VERSION))
    return {"version": VERSION, "newer": newer, **{k: latest_state[k] for k in ("latest", "url", "notes", "checked")}, "support": SUPPORT}


def speed_loop():
    time.sleep(600)
    while True:
        last = (iris_state().get("speed") or [{}])[-1].get("at", 0)
        if speed_settings()["on"] and time.time() - last >= SPEED_EVERY:
            run_speed_test()
        time.sleep(300)


def _median(vals):
    v = sorted(x for x in vals if x is not None)
    return v[len(v) // 2] if v else None


STEP_NAMES = {"router": "the link between this PC and your router", "provider": "the link to your provider",
              "internet": "the internet past your provider", "dns": "looking up website names"}
_GOOD = {"level": "good", "title": "Everything looks normal", "detail": "Your home network, your provider and the internet are all responding as usual."}


def iris_verdict(now, hist, speeds, hush=None):
    """Where any slowness is coming from, in plain words. A problem has to last (3 checks in a row, about 15 minutes)
    before it's shown, it's judged against what's normal for your connection, and one you've said is normal for you
    stays quiet unless it gets much worse. An outage always shows straight away."""
    if not now:
        return {"level": "unknown", "title": "Not checked yet", "detail": "Iris checks your network every 5 minutes. The first check is on its way."}
    wifi = (now.get("link") or {}).get("wifi")
    v = _verdict_at(now, hist, speeds, wifi)
    if v["level"] == "warn" and v.get("where") != "speed":
        before = [h for h in hist if h.get("at", 0) < now.get("at", 0)][-2:]
        if len(before) < 2 or any(_verdict_at(h, hist, [], wifi).get("where") != v["where"] for h in before):
            v = _GOOD
    hushed = []
    for where, h in (hush or {}).items():
        hushed.append({"where": where, "what": STEP_NAMES.get(where, where)})
        if v["level"] == "warn" and v.get("where") == where:
            s = now.get(where) or {}
            much_worse = s.get("loss", 0) >= 10 or (h.get("ms") and s.get("ms") and s["ms"] > 3 * h["ms"] + 20)
            if not much_worse:
                v = _GOOD
    out = dict(v)
    if v["level"] == "warn" and v.get("where") in STEP_NAMES:
        out["hushable"] = True
    out["hushed"] = hushed
    return out


def _verdict_at(now, hist, speeds, wifi):
    r, p, i, d = now.get("router") or {}, now.get("provider") or {}, now.get("internet") or {}, now.get("dns")
    med = lambda key: _median([(h.get(key) or {}).get("ms") for h in hist])
    rm = med("router")
    router_limit = max(40 if wifi else 15, 2.5 * rm if rm else 0)       # what's slow for *your* router, not any router
    if r.get("loss", 0) >= 100:
        return {"level": "bad", "where": "router", "title": "This PC can't reach your router",
                "detail": "Check the cable or Wi-Fi on this PC, and that the router is switched on."}
    if i.get("loss", 0) >= 100:
        where = "provider" if p and p.get("loss", 0) >= 100 else "internet"
        return {"level": "bad", "where": where, "title": "The internet is down",
                "detail": "Your router answers, but nothing past it does. It's your provider's side: check their status page, or restart the router."}
    if r.get("loss", 0) >= 5 or (r.get("ms") or 0) > router_limit:
        return {"level": "warn", "where": "router", "title": "The slowdown is inside your home",
                "detail": "Between this PC and your router" + (" (it's on Wi-Fi: try moving closer, or a cable)." if wifi else ". Try another cable or router port, or restart the router.")}
    pm, im = med("provider"), med("internet")
    if p and (p.get("loss", 0) >= 5 or (p.get("ms") and pm and p["ms"] > max(3 * pm, pm + 30))):
        return {"level": "warn", "where": "provider", "title": "The slowdown is at your provider",
                "detail": f"Your home network is fine. The link from your router to your provider is {'losing packets' if p.get('loss', 0) >= 5 else 'much slower than usual'}. If it lasts, contact your provider."}
    if i.get("loss", 0) >= 5 or (i.get("ms") and im and i["ms"] > max(3 * im, im + 40)):
        return {"level": "warn", "where": "internet", "title": "The slowdown is out on the internet",
                "detail": "Your home and your provider look fine. It's further out, so it often clears by itself."}
    jit = max([(x or {}).get("jitter") or 0 for x in (p, i)])
    if jit >= 30:
        where = "provider" if (p.get("jitter") or 0) >= 30 else "internet"
        return {"level": "warn", "where": where, "title": "The connection is jumpy",
                "detail": f"The delay keeps jumping about (by around {jit:.0f} ms), which makes video calls stutter and online games lag, even when speed tests look fine. "
                          + ("It starts at your provider." if where == "provider" else "It's past your provider.") + " Something uploading a lot on your network can cause it too."}
    if d is not None and d > 500:
        return {"level": "warn", "where": "dns", "title": "Looking up websites is slow",
                "detail": f"Finding a website's address took {d} ms (normally under 100). If Aegis is on, check it's running; otherwise it's your provider's lookups."}
    sp = [s for s in speeds if s.get("down")]
    if len(sp) >= 4 and sp[-1]["down"] < 0.5 * _median([s["down"] for s in sp[-28:]]):
        return {"level": "warn", "where": "speed", "title": "Speed is lower than usual",
                "detail": f"The last test got {sp[-1]['down']:.0f} Mb/s, about half your usual. Something on your network may be using it, or your provider is busy."}
    return _GOOD


# Devices are known by their hardware (MAC) address. Phones and laptops often use a made-up one, and some change it
# now and then; when a "new" one gives the same name as a device you already have (Sam's iPhone, say), it's the same
# device, so it's linked to it rather than counted as new.
GENERIC_NAMES = {"", "iphone", "ipad", "android", "galaxy", "pixel", "phone", "laptop", "macbook", "macbook pro", "macbook air",
                 "localhost", "unknown", "espressif", "esp", "amazon", "google", "chromecast", "your router", "router"}


def iris_fp(d):
    """A name the device gives itself, if it's specific enough to recognise it by."""
    n = (d.get("name") or "").strip()
    if not n and "it announces its name" in (d.get("how") or []):
        n = d.get("guess") or ""
    n = re.sub(r"[^a-z0-9']+", " ", n.lower()).strip()
    return "" if n in GENERIC_NAMES or len(n) < 4 else n


def iris_rec(devs, mac):
    """The record for a device, following a link from an address it used to use."""
    r = devs.get(mac) or {}
    for _ in range(5):
        if r.get("same") and r["same"] in devs:
            mac, r = r["same"], devs[r["same"]]
        else:
            break
    return mac, r


def iris_home_net(now):
    """Your home network (like 192.168.0.0/24): only devices in it are yours to see."""
    import ipaddress
    try:
        if now.get("net"):
            return ipaddress.ip_network(now["net"], strict=False)
        if now.get("gateway"):
            return ipaddress.ip_network(now["gateway"] + "/24", strict=False)
    except ValueError:
        pass
    return None


def iris_on_net(d, net):
    import ipaddress
    try:
        return net is None or ipaddress.ip_address(d.get("ip", "")) in net
    except ValueError:
        return False


def iris_summary():
    now, hist = iris_now(), iris_history(24)
    if now:            # an older check may still list the PC's own app networks (Docker's): never show those
        net = iris_home_net(now)
        now = {**now, "devices": [d for d in now.get("devices", []) if iris_on_net(d, net)]}
    st = iris_state()
    recs = st.get("devices", {})
    here, devs = set(), []
    for d in (now or {}).get("devices", []):
        key, r = iris_rec(recs, d["mac"])
        here.add(key)
        devs.append({**d, "key": key, "label": r.get("name") or "", "new": r.get("known") is False, "stranger": bool(r.get("stranger")),
                     "first": r.get("first")})
    # your named devices that aren't connected right now (seen in the last 30 days)
    away = [{"key": m, "label": r.get("name"), "last": r.get("last"), "kind": r.get("kind") or "unknown"}
            for m, r in recs.items() if r.get("name") and not r.get("same") and m not in here and time.time() - (r.get("last") or 0) < 30 * 86400]
    away.sort(key=lambda x: -(x["last"] or 0))
    return {"now": now, "history": hist, "speed": st.get("speed", [])[-60:], "speedRunning": _speed["running"],
            "devices": devs, "away": away[:40], "verdict": iris_verdict(now, hist, st.get("speed", []), st.get("hush")), "speedEveryHours": SPEED_EVERY // 3600,
            "speedSettings": speed_settings(), "speedServers": [{"key": k, "name": v[0], "upload": v[2]} for k, v in SPEED_SERVERS.items()]}


def iris_check(state):
    """Run from the watcher: new devices, outages and packet loss, each time iris-scan has written a fresh check."""
    now = iris_now()
    if not now or now.get("at") == state.get("last"):
        return
    state["last"] = now["at"]
    # new devices (the first time Iris runs, everything already there is taken as known)
    with _iris_lock:
        st = iris_state(); devs = st.setdefault("devices", {})
        first_run = not st.get("baseline")
        if st.get("version", 1) < 2:
            # earlier versions also counted the PC's own app networks (Docker's 172.x addresses) as devices:
            # they come and go with every restart, so anything never named is cleared, and starts fresh here
            st["devices"] = devs = {m: r for m, r in devs.items() if r.get("name")}
            st["version"] = 2
            first_run = True            # what's on the network now is taken as yours (as on the very first check), not alerted
        fresh = []
        net = iris_home_net(now)
        for d in [x for x in now.get("devices", []) if iris_on_net(x, net)]:
            mac = d["mac"]
            if mac not in devs:
                fp = iris_fp(d)
                twin = next((m for m, r in devs.items() if fp and not r.get("same") and r.get("fp") == fp), None)
                if twin:                                                      # the same device, with a new address
                    devs[mac] = {"same": twin, "first": now["at"]}
                else:
                    devs[mac] = {"first": now["at"], "known": True if first_run else False, "name": "", "fp": fp}
                    if not first_run:
                        fresh.append(d)
            key, r = iris_rec(devs, mac)
            r["last"] = now["at"]
            r["kind"] = d.get("kind") or r.get("kind")
            if not r.get("fp"):
                r["fp"] = iris_fp(d)
        # tidy: devices you never named that haven't been seen for 30 days are forgotten
        cutoff = now["at"] - 30 * 86400
        for m in [m for m, r in devs.items() if not r.get("name") and (r.get("last") or r.get("first") or 0) < cutoff]:
            devs.pop(m, None)
        st["baseline"] = True
        iris_save(st)
    if fresh:
        def who(d):
            return d.get("guess") or d.get("name") or ("A phone or laptop" if (d.get("vendor") or "").startswith("Private") else d.get("vendor") or "A device")
        if len(fresh) == 1:
            notify("New device on your network", f"{who(fresh[0])} joined. Is it yours? Olympus › Iris asks.", "satellite", "high")
        else:
            notify(f"{len(fresh)} new devices on your network", ", ".join(who(d) for d in fresh[:4]) + ". Are they yours? Olympus › Iris asks.", "satellite", "high")
    # internet down: told when it's back (while it's down, your phone can't hear the PC)
    i = now.get("internet") or {}
    if i.get("loss", 0) >= 100:
        state["down"] = state.get("down") or now["at"]
    elif state.get("down"):
        mins = max(1, round((now["at"] - state["down"]) / 60))
        notify("Your internet was down", f"It was out for about {mins} minute{'s' if mins != 1 else ''}, from {time.strftime('%H:%M', time.localtime(state['down']))}. It's back now.", "warning")
        state["down"] = None
    # dropping packets for 15 minutes
    if 10 <= i.get("loss", 0) < 100:
        state["lossy"] = state.get("lossy", 0) + 1
        if state["lossy"] == 3:
            v = iris_verdict(now, iris_history(24), [])
            notify("Your internet is dropping packets", v.get("detail", "") or "Olympus › Iris shows where.", "warning")
    else:
        state["lossy"] = 0


# ---------- Performance: power mode, what's using the PC, clean-up ----------
PERF_TOOL = os.environ.get("PERF_TOOL", "/usr/local/bin/mythstead-perf")
FRIENDLY = [("jellyfin", "Phantasos (Jellyfin)"), ("ffmpeg", "Video conversion (Jellyfin)"), ("navidrome", "Apollo (Navidrome)"),
            ("AdGuardHome", "Aegis (AdGuard)"), ("tailscaled", "Tailscale"), ("ollama", "AI models (Ollama)"),
            ("dockerd", "Docker"), ("containerd", "Docker"), ("restic", "Backup (running now)"), ("rclone", "Backup upload (cloud)"),
            ("Xorg", "Desktop"), ("cinnamon", "Desktop"), ("gnome-shell", "Desktop"), ("Xwayland", "Desktop"), ("pipewire", "Sound"),
            ("firefox", "Firefox"), ("chrome", "Chrome"), ("chromium", "Chromium"), ("steam", "Steam"), ("discord", "Discord"),
            ("code", "VS Code"), ("python3", None), ("node", None)]
CONTAINER_NAMES = [("cerberus", "Cerberus (passwords)"), ("chrysos", "Chrysos (money)"), ("plutus", "Plutus (money)"),
                   ("immich", "Mnemosyne (photos)"), ("mnemosyne", "Mnemosyne (photos)"), ("clio", "Clio (books)"),
                   ("athena", "Athena (documents)"), ("hermes", "Hermes (drive)"), ("hestia", "Hestia (smart home)"),
                   ("odysseus", "Odysseus (AI)"), ("ntfy", "Phone alerts (ntfy)")]
_perf = {"t": 0, "v": None}


def _containers():
    try:
        out = subprocess.run(["docker", "ps", "--no-trunc", "--format", "{{.ID}} {{.Names}}"], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return {}
    return dict(line.split(" ", 1) for line in out.splitlines() if " " in line)


def _proc_name(pid, comm, cmdline, cgroup, containers):
    m = re.search(r"([0-9a-f]{64})", cgroup)
    if m and m.group(1) in containers:
        cname = containers[m.group(1)]
        for pre, nice in CONTAINER_NAMES:
            if cname.startswith(pre) or pre in cname:
                return nice
        return cname
    for key, nice in FRIENDLY:
        if comm.startswith(key):
            if nice:
                return nice
            for part in cmdline:                       # a Python or Node app: name it after its folder
                if part.endswith((".py", ".js")):
                    folder = os.path.basename(os.path.dirname(part)).lower()
                    return {"apollo": "Apollo", "theia": "Phantasos", "phantasos": "Phantasos", "olympus": "Olympus",
                            "chrysos": "Chrysos sync", "plutus": "Plutus sync"}.get(folder, folder.title() or comm)
            return comm
    return comm


def _ticks():
    out = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/stat") as f:
                st = f.read()
            comm = st[st.index("(") + 1:st.rindex(")")]
            rest = st[st.rindex(")") + 2:].split()
            out[int(d)] = (comm, int(rest[11]) + int(rest[12]), int(rest[21]))   # name, CPU ticks, resident pages
        except (OSError, ValueError, IndexError):
            continue
    return out


def top_apps():
    """What's using the PC right now, grouped into apps with friendly names (a 1-second sample)."""
    if _perf["v"] and time.time() - _perf["t"] < 4:
        return _perf["v"]
    hz, page, cpus = os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE"), os.cpu_count() or 1
    a = _ticks(); t0 = time.time(); time.sleep(1); b = _ticks(); dt = time.time() - t0
    containers = _containers()
    gpu_mem = {}
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3).stdout
            for line in out.splitlines():
                pid, mem = [x.strip() for x in line.split(",")]
                gpu_mem[int(pid)] = int(mem) * 1048576
        except Exception:
            pass
    groups = {}
    for pid, (comm, ticks, rss) in b.items():
        cpu = max(0, ticks - a.get(pid, (comm, ticks, rss))[1]) / hz / dt / cpus * 100
        try:
            cmdline = open(f"/proc/{pid}/cmdline").read().split("\0")
            cgroup = open(f"/proc/{pid}/cgroup").read()
        except OSError:
            cmdline, cgroup = [], ""
        if not cmdline or not cmdline[0]:
            continue                                   # kernel threads
        name = _proc_name(pid, comm, cmdline, cgroup, containers)
        g = groups.setdefault(name, {"name": name, "cpu": 0.0, "mem": 0, "gpu": 0, "n": 0})
        g["cpu"] += cpu; g["mem"] += rss * page; g["gpu"] += gpu_mem.get(pid, 0); g["n"] += 1
    apps = sorted((g for g in groups.values() if g["cpu"] >= 0.2 or g["mem"] >= 50e6 or g["gpu"]),   # skip tiny background bits
                  key=lambda g: (g["cpu"], g["mem"]), reverse=True)
    for g in apps:
        g["cpu"] = round(g["cpu"], 1)
    _perf["v"], _perf["t"] = {"apps": apps[:12], "byMemory": sorted(groups.values(), key=lambda g: g["mem"], reverse=True)[:5], "cpus": cpus}, time.time()
    return _perf["v"]


def perf_tool(*args, timeout=120):
    cmd = [PERF_TOOL, *args] if args[0] == "power-get" or os.environ.get("PERF_TOOL_NO_SUDO") else ["sudo", "-n", PERF_TOOL, *args]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0 and ("password is required" in r.stderr or "not allowed" in r.stderr):
        raise RestoreNotSetUp()
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": (r.stderr or r.stdout).strip()[:200] or "no answer"}


# ---------- Performance history: the PC recorded every minute, bottlenecks, throttling, benchmark ----------
PERF_HIST = os.path.expanduser(os.environ.get("PERF_HISTORY", "~/.mythstead/perf"))
BENCH_FILE = os.path.join(PERF_HIST, "benchmarks.json")
_bench = {"running": False}


def _stat():
    out = {}
    with open("/proc/stat") as f:
        for line in f:
            if not line.startswith("cpu"):
                break
            p = line.split(); v = [int(x) for x in p[1:]]
            idle = v[3] + (v[4] if len(v) > 4 else 0)
            out[p[0]] = (idle, sum(v), v[4] if len(v) > 4 else 0)
    return out


def cpu_sample(dt=1.0):
    """CPU use overall and per core (%), and time spent waiting for disks (%)."""
    a = _stat(); time.sleep(dt); b = _stat()
    pct = lambda k: round(100 * (1 - (b[k][0] - a[k][0]) / max(1, b[k][1] - a[k][1])), 1)
    cores = [pct(k) for k in sorted((k for k in b if k != "cpu"), key=lambda k: int(k[3:]))]
    iow = round(100 * (b["cpu"][2] - a["cpu"][2]) / max(1, b["cpu"][1] - a["cpu"][1]), 1)
    return {"all": pct("cpu"), "cores": cores, "iowait": iow}


def clocks():
    cur, mx = [], 0
    for f in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq"):
        try:
            cur.append(int(open(f).read()) / 1000)
        except (OSError, ValueError):
            pass
    for f in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/cpuinfo_max_freq"):
        try:
            mx = max(mx, int(open(f).read()) / 1000)
        except (OSError, ValueError):
            pass
    if not cur:
        try:
            cur = [float(m) for m in re.findall(r"cpu MHz\s*:\s*([\d.]+)", open("/proc/cpuinfo").read())]
        except OSError:
            pass
    return {"mhz": round(sum(cur) / len(cur)) if cur else None, "mhzTop": round(max(cur)) if cur else None, "mhzMax": round(mx) or None}


def gpu_detail():
    if not shutil.which("nvidia-smi"):
        return None
    for reasons in ("clocks_event_reasons", "clocks_throttle_reasons"):
        q = (f"utilization.gpu,temperature.gpu,power.draw,power.limit,clocks.sm,clocks.max.sm,"
             f"{reasons}.hw_thermal_slowdown,{reasons}.sw_thermal_slowdown,{reasons}.sw_power_cap,memory.used,memory.total")
        try:
            r = subprocess.run(["nvidia-smi", f"--query-gpu={q}", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=4)
        except Exception:
            return None
        if r.returncode != 0 or not r.stdout.strip():
            continue
        v = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]
        num = lambda x: float(x) if re.fullmatch(r"[\d.]+", x) else None
        hot = "Active" in (v[6], v[7]); cap = v[8] == "Active"
        return {"util": num(v[0]), "temp": num(v[1]), "power": num(v[2]), "powerLimit": num(v[3]), "mhz": num(v[4]), "mhzMax": num(v[5]),
                "throttle": "heat" if hot else "power" if cap else None, "memUsed": num(v[9]), "memTotal": num(v[10])}
    return None


def swap_used():
    try:
        m = dict((l.split(":")[0], int(l.split()[1])) for l in open("/proc/meminfo") if ":" in l)
        return (m.get("SwapTotal", 0) - m.get("SwapFree", 0)) * 1024
    except Exception:
        return 0


def perf_point(dt=2.0):
    c = cpu_sample(dt); k = clocks(); g = gpu_detail(); m = meminfo() or {}
    return {"at": time.time(), "cpu": c["all"], "coreMax": max(c["cores"]) if c["cores"] else None, "iowait": c["iowait"],
            "mhz": k["mhz"], "mhzMax": k["mhzMax"], "cpuT": cpu_temp(),
            "gpu": g["util"] if g else None, "gpuT": g["temp"] if g else None, "gpuW": g["power"] if g else None, "gpuThr": g["throttle"] if g else None,
            "mem": round(100 * m["used"] / m["total"], 1) if m.get("total") else None, "swap": swap_used()}


def perf_history_loop():
    time.sleep(30)
    while True:
        try:
            p = perf_point()
            os.makedirs(PERF_HIST, exist_ok=True)
            with open(os.path.join(PERF_HIST, time.strftime("%Y-%m-%d") + ".jsonl"), "a") as f:
                f.write(json.dumps(p) + "\n")
            for old in sorted(glob.glob(os.path.join(PERF_HIST, "*.jsonl")))[:-30]:
                os.remove(old)
        except Exception as e:
            print("perf history:", e, flush=True)
        time.sleep(58)


def perf_history(hours=24):
    since, out = time.time() - hours * 3600, []
    for f in sorted(glob.glob(os.path.join(PERF_HIST, "*.jsonl")))[-(hours // 24 + 2):]:
        try:
            for line in open(f):
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("at", 0) >= since:
                    out.append(d)
        except OSError:
            pass
    if len(out) > 720:                               # thin a week out to about 720 points for the graph
        step = len(out) / 720
        out = [out[int(i * step)] for i in range(720)]
    return out


def throttling(live, k, g):
    out = []
    t = cpu_temp()
    if t is not None and t >= 90 and live["all"] >= 60 and k.get("mhz") and k.get("mhzMax") and k["mhz"] < 0.85 * k["mhzMax"]:
        out.append({"what": "cpu", "why": "heat", "text": f"The CPU is slowing itself down to cool off ({t}°C, {k['mhz']} of {k['mhzMax']} MHz). Check the CPU cooler and fans."})
    if g and g.get("throttle") == "heat":
        out.append({"what": "gpu", "why": "heat", "text": f"The graphics card is slowing itself down to cool off ({g['temp']:.0f}°C). Check its fans and the airflow in the case."})
    elif g and g.get("throttle") == "power" and (g.get("util") or 0) > 90:
        out.append({"what": "gpu", "why": "power", "text": "The graphics card is at its power limit. That's normal at full load in a game."})
    return out


def bottleneck(points, live):
    """What's holding the PC back over the last 10 minutes, in plain words."""
    recent = [p for p in points if p["at"] >= time.time() - 600]
    avg = lambda key: (sum(p[key] for p in recent if p.get(key) is not None) / max(1, len([p for p in recent if p.get(key) is not None]))) if recent else None
    cpu, core, iow, gpu, mem = avg("cpu"), avg("coreMax"), avg("iowait"), avg("gpu"), avg("mem")
    if cpu is None:
        cpu, core, iow = live["all"], max(live["cores"] or [0]), live["iowait"]
    swap_grow = len(recent) > 2 and (recent[-1].get("swap") or 0) - (recent[0].get("swap") or 0) > 200e6
    if mem is not None and mem >= 90 or swap_grow:
        return {"level": "warn", "what": "memory", "title": "Memory is the bottleneck",
                "detail": "The PC is nearly out of memory" + (" and moving things to the much slower disk (swap)" if swap_grow else "") + ". Close something big, or see which app is using it below."}
    if iow is not None and iow >= 20:
        return {"level": "warn", "what": "disk", "title": "A disk is the bottleneck",
                "detail": f"The CPU spends {iow:.0f}% of its time waiting for a disk. Something is reading or writing a lot: a backup, a download or video conversion."}
    if gpu is not None and gpu >= 90 and cpu < 70:
        return {"level": "info", "what": "gpu", "title": "The graphics card is working flat out",
                "detail": "That's the ideal limit for games and AI: the CPU keeps up, the graphics card does the work."}
    if cpu >= 85:
        return {"level": "warn", "what": "cpu", "title": "The CPU is the bottleneck",
                "detail": f"It has averaged {cpu:.0f}% over the last 10 minutes. The list below shows which app is using it."}
    if core is not None and core >= 95 and cpu < 50:
        return {"level": "info", "what": "core", "title": "One app is maxing out a single core",
                "detail": "Overall the CPU has room, but one task can only use one core, so that task is as fast as it gets. Common with older games and some video work."}
    return {"level": "good", "what": None, "title": "Nothing is holding it back",
            "detail": "CPU, graphics card, memory and disks all have room to spare."}


def benchmark():
    """A quick check of CPU, memory and disk speed (about 30 seconds) to compare before and after a change."""
    res = {"at": time.time()}
    def openssl(multi):
        args = ["openssl", "speed", "-seconds", "3", "-evp", "sha256"] + (["-multi", str(os.cpu_count() or 1)] if multi else [])
        out = subprocess.run(args, capture_output=True, text=True, timeout=120).stdout
        nums = [line for line in out.splitlines() if line.lower().startswith("sha256")]
        return round(float(nums[-1].split()[-1].rstrip("k")) / 1000, 1) if nums else None    # MB/s at 16 KB blocks
    try:
        res["cpu1"] = openssl(False); res["cpuAll"] = openssl(True)
    except Exception:
        pass
    try:   # memory: copy 8 GB through it
        out = subprocess.run(["dd", "if=/dev/zero", "of=/dev/null", "bs=1M", "count=8192"], capture_output=True, text=True, timeout=60).stderr
        m = re.search(r"([\d.,]+)\s*([MG])B/s", out.replace(",", "."))
        res["mem"] = round(float(m.group(1)) / (1000 if m.group(2) == "M" else 1), 1) if m else None          # GB/s
    except Exception:
        pass
    target = os.path.join(MEDIA if os.path.isdir(MEDIA) else os.path.expanduser("~"), ".olympus-bench")
    try:
        w = subprocess.run(["dd", "if=/dev/zero", f"of={target}", "bs=4M", "count=128", "oflag=direct", "conv=fsync"], capture_output=True, text=True, timeout=180).stderr
        r = subprocess.run(["dd", f"if={target}", "of=/dev/null", "bs=4M", "iflag=direct"], capture_output=True, text=True, timeout=180).stderr
        sp = lambda s: (lambda m: round(float(m.group(1)) * {"k": .001, "M": 1, "G": 1000}[m.group(2)]) if m else None)(re.search(r"([\d.,]+)\s*([kMG])B/s", s.replace(",", ".")))
        res["diskWrite"], res["diskRead"] = sp(w), sp(r)
    except Exception:
        pass
    finally:
        try:
            os.remove(target)
        except OSError:
            pass
    return res


def run_benchmark():
    if _bench["running"]:
        return
    _bench["running"] = True
    try:
        r = benchmark()
        try:
            data = json.load(open(BENCH_FILE))
        except (OSError, ValueError):
            data = []
        os.makedirs(PERF_HIST, exist_ok=True)
        with open(BENCH_FILE, "w") as f:
            json.dump((data + [r])[-50:], f)
    finally:
        _bench["running"] = False


def perf_detail(hours=24):
    live = cpu_sample(1.0); k = clocks(); g = gpu_detail()
    pts = perf_history(hours)
    try:
        benches = json.load(open(BENCH_FILE))
    except (OSError, ValueError):
        benches = []
    return {"live": live, "clocks": k, "gpu": g, "cpuT": cpu_temp(), "history": pts, "throttling": throttling(live, k, g),
            "bottleneck": bottleneck(perf_history(1), live), "benchmarks": benches[-10:], "benchRunning": _bench["running"]}


# ---------- Iris extras: live bandwidth, and which apps use the network ----------
IRIS_TOOL = os.environ.get("IRIS_TOOL", "/usr/local/bin/iris-scan")
_bw = {"last": None}


def _default_dev():
    try:
        for line in open("/proc/net/route").read().splitlines()[1:]:
            p = line.split()
            if p[1] == "00000000":
                return p[0]
    except OSError:
        pass
    return None


def bandwidth():
    """Download and upload right now (Mb/s) on the connection to your router."""
    dev = ((iris_now() or {}).get("link") or {}).get("dev") or _default_dev()
    if not dev:
        return {"dev": None}
    try:
        line = next(l for l in open("/proc/net/dev") if l.strip().startswith(dev + ":"))
        v = line.split(":", 1)[1].split(); rx, tx = int(v[0]), int(v[8])
    except (OSError, StopIteration, ValueError, IndexError):
        return {"dev": dev}
    now, last = time.time(), _bw["last"]
    if last and last[0] == dev and now - last[3] < 1.5:
        return _bw.get("v") or {"dev": dev, "down": None, "up": None}       # asked again too soon (two screens open): same reading
    _bw["last"] = (dev, rx, tx, now)
    if not last or last[0] != dev or now - last[3] > 30:
        return {"dev": dev, "down": None, "up": None}
    dt = now - last[3]
    _bw["v"] = {"dev": dev, "down": round((rx - last[1]) * 8 / dt / 1e6, 2), "up": round((tx - last[2]) * 8 / dt / 1e6, 2)}
    return _bw["v"]


def network_apps():
    cmd = [IRIS_TOOL, "apps"] if os.environ.get("IRIS_TOOL_NO_SUDO") else ["sudo", "-n", IRIS_TOOL, "apps"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
    if r.returncode != 0 and ("password is required" in r.stderr or "not allowed" in r.stderr):
        raise RestoreNotSetUp()
    rows = json.loads(r.stdout or "[]")
    containers, groups = _containers(), {}
    for x in rows:
        if not x.get("pid"):
            continue
        pid = x["pid"]
        try:
            cmdline = open(f"/proc/{pid}/cmdline").read().split("\0"); cgroup = open(f"/proc/{pid}/cgroup").read()
        except OSError:
            cmdline, cgroup = [x["path"]], ""
        name = _proc_name(pid, os.path.basename(x["path"]), cmdline, cgroup, containers)
        g = groups.setdefault(name, {"name": name, "down": 0.0, "up": 0.0})
        g["down"] += x["recv"] * 8 / 1000; g["up"] += x["sent"] * 8 / 1000          # KB/s -> Mb/s
    out = sorted(groups.values(), key=lambda g: g["down"] + g["up"], reverse=True)
    for g in out:
        g["down"], g["up"] = round(g["down"], 2), round(g["up"], 2)
    return [g for g in out if g["down"] + g["up"] >= 0.01]


# ---------- Talos: the security check-up (talos-check runs as root every 6 hours, or when asked) ----------
TALOS_TOOL = os.environ.get("TALOS_TOOL", "/usr/local/bin/talos-check")
TALOS_REPORT = os.environ.get("TALOS_REPORT", "/var/lib/talos/report.json")
_talos = {"running": False}


def talos_report():
    try:
        with open(TALOS_REPORT) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


TALOS_STATE = os.path.expanduser(os.environ.get("TALOS_STATE", "~/.mythstead/talos.json"))
# what each port is, in plain words: Mythstead's apps by the ports they use here, then well-known ones
PORT_NAMES = {11434: ("AI models (Ollama)", "ai"), 68: ("Getting this PC's address from your router", "dhcp"),
              7359: ("Jellyfin letting TVs and phone apps at home find it", "jfdiscovery"), 53: ("Aegis, blocking ads for your devices", "aegis"), 631: ("Printing", "print"),
              5353: ("Finding devices on your home network", "discovery"), 1900: ("Finding devices on your home network", "discovery"),
              18555: ("Hestia's camera streaming", "hestia"), 22: ("SSH: logging in from another computer", "ssh"), 4533: ("Navidrome, Apollo's music library", "apollo"),
              8096: ("Jellyfin, Phantasos's film library", "phantasos"), 13378: ("Audiobookshelf, Clio's books", "clio"), 8081: ("Nextcloud, Hermes's syncing", "hermes"),
              8091: ("Phone alerts (ntfy)", "ntfy"), 8092: ("Echo's voice", "echo"), 8093: ("Echo, voice control", "echo"), 8094: ("Echo's other voices", "echo"),
              2283: ("Mnemosyne, your photos", "mnemosyne"), 3080: ("Aegis's settings page", "aegis"), 8123: ("Hestia, your smart home", "hestia"),
              8222: ("Cerberus, your passwords", "cerberus"), 5006: ("Chrysos budget", "chrysos"), 8089: ("Chrysos budget", "chrysos"), 3333: ("Chrysos investments", "chrysos"),
              7011: ("Odysseus, your AI workspace", "odysseus"), 8010: ("Athena, letters and bills", "athena")}
APP_TITLES = {"olympus": "Olympus", "apollo": "Apollo, your music", "phantasos": "Phantasos, films and shows", "clio": "Clio, books",
              "audiobookshelf": "Audiobookshelf, Clio's books", "athena": "Athena, letters and bills", "hermes": "Hermes, your Drive",
              "nextcloud": "Nextcloud, Hermes's syncing", "mnemosyne": "Mnemosyne, your photos", "cerberus": "Cerberus, your passwords",
              "budget": "Chrysos budget", "investments": "Chrysos investments", "hestia": "Hestia, your smart home", "aegis": "Aegis's settings page",
              "odysseus": "Odysseus, your AI workspace", "ntfy": "Phone alerts (ntfy)"}
# open to your home network: is it expected, and what to do if you don't want it
HOME_ADVICE = {"ai": ("Only needed if another computer at home uses these AI models. If not, close it.", "sudo ufw delete allow 11434/tcp"),
               "aegis": ("Expected if you've set up ad blocking for every device at home (mythstead aegis-home).", ""),
               "discovery": ("Normal: it's how devices find each other at home (printers, speakers, phones).", ""),
               "dhcp": ("Normal: every PC uses it to get its address from the router.", ""),
               "jfdiscovery": ("Normal: it's how the Jellyfin and TV apps find your films at home.", ""),
               "print": ("Normal if this PC shares a printer.", ""),
               "ssh": ("Lets another computer log in to this PC. Keep it if you log in from your main PC; close it if you don't use that.",
                       "sudo ufw status numbered, then  sudo ufw delete <the number of each port 22 line>"),
               "hestia": ("Smart home devices on your network may need to reach Hestia.", "")}


def talos_state():
    try:
        with open(TALOS_STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def talos_reach(r):
    """Who can reach what on this PC, grouped and in plain words (one line per app, not per port)."""
    st = talos_state()
    ok = set(st.get("keepOpen", []))
    by_port = {}
    for k, u in URLS.items():
        p = int(u.rsplit(":", 1)[1]) if u.rsplit(":", 1)[-1].isdigit() else None
        if p:
            by_port.setdefault(p, (APP_TITLES.get(k, NICE.get(k, k)), k))
    by_port.setdefault(PORT, ("Olympus", "olympus"))
    ts_ports = {v: k for k, v in TS_PORTS.items()}
    groups = {"open": {}, "ts": {}, "blocked": {}, "pc": {}}
    for x in (r or {}).get("ports", []):
        prog, pt, reach = x.get("program") or "?", x.get("port"), x.get("reach")
        if reach == "Tailscale" or (prog == "tailscaled" and reach != "network-open"):
            k = ts_ports.get(pt) if prog == "tailscaled" else None
            name, key = ((APP_TITLES.get(k, NICE.get(k, k)), k) if k else
                         by_port.get(pt) or PORT_NAMES.get(pt) or (("Tailscale itself", "tailscale") if prog == "tailscaled" else ((x.get("what") or prog), prog)))
            grp = "ts"
        else:
            name, key = by_port.get(pt) or PORT_NAMES.get(pt) or ((x.get("what") or "").split(",")[0] or prog, prog)
            if prog == "docker-proxy" and pt not in by_port and pt not in PORT_NAMES:
                name, key = "An app running in Docker", "docker"
            if prog == "python3" and pt not in by_port and pt not in PORT_NAMES:
                name, key = "A Mythstead app", "mythstead"
            grp = {"network-open": "open", "network-blocked": "blocked"}.get(reach, "pc")
        item = groups[grp].setdefault(name, {"name": name, "key": key, "ports": [], "programs": set(), "known": bool(x.get("what")) or pt in by_port or pt in PORT_NAMES or grp == "ts"})
        item["ports"].append(f"{x.get('proto')} {pt}")
        item["programs"].add(prog)
    out = {}
    for g, items in groups.items():
        rows = []
        for it in items.values():
            it["programs"] = sorted(it["programs"])
            it["id"] = it["key"] + ":" + ",".join(sorted(set(it["ports"])))
            if g == "open":
                adv = HOME_ADVICE.get(it["key"])
                it["advice"], it["fix"] = adv if adv else (("Part of Mythstead: other devices at home can open it." if it["key"] in APP_TITLES or it["key"] in ("mythstead", "olympus") else
                                                            "Not recognised. If you don't know what it is, close it."),
                                                           "" if it["key"] in APP_TITLES else "sudo ufw deny " + it["ports"][0].split()[1])
                it["kept"] = it["id"] in ok or it["key"] in ("discovery", "dhcp", "jfdiscovery")
                it["look"] = not it["kept"] and (not it["known"] or bool(it["fix"]))
            rows.append(it)
        rows.sort(key=lambda i: (not i.get("look"), i["name"].lower()))
        out[g] = rows
    return out


def talos_run():
    if _talos["running"]:
        return
    _talos["running"] = True
    try:
        cmd = [TALOS_TOOL] if os.environ.get("TALOS_TOOL_NO_SUDO") else ["sudo", "-n", TALOS_TOOL]
        subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    finally:
        _talos["running"] = False


def talos_check(state):
    """Alerts: a program newly open to your home network, or someone trying to guess their way in."""
    r = talos_report()
    if not r or r.get("at") == state.get("at"):
        return
    state["at"] = r["at"]
    opened = {(p["proto"], p["port"], p["program"]) for p in r.get("ports", []) if p["reach"] == "network-open"}
    if "open" in state:
        for proto, port, prog in sorted(opened - state["open"]):
            notify("Something new is open to your network", f"{prog} is now accepting connections from your home network on port {port}. If you didn't set that up, look at Olympus › Talos.", "shield", "high")
    state["open"] = opened
    for c in r.get("checks", []):
        if c["key"] == "logins" and c["level"] == "bad" and time.time() - state.get("loginsSent", 0) > 86400:
            state["loginsSent"] = time.time()
            notify("Someone is trying to log in", c["title"] + ". " + c["detail"], "shield", "high")


# ---------- web server ----------
# ---------- Windows: Mythstead runs inside WSL there, so the PC's own numbers come from health.ps1 ----------
# (a background Windows task writes them to %ProgramData%\Mythstead\health, seen here as WIN_HEALTH)
WIN_HEALTH = os.environ.get("WIN_HEALTH", "")
if WIN_HEALTH:
    if os.path.exists("/usr/lib/wsl/lib/nvidia-smi") and "/usr/lib/wsl/lib" not in os.environ.get("PATH", ""):
        os.environ["PATH"] = os.environ.get("PATH", "") + ":/usr/lib/wsl/lib"      # Windows' graphics card, seen from WSL

    def win_json(name, fresh):
        try:
            with open(os.path.join(WIN_HEALTH, name), encoding="utf-8-sig") as f:
                d = json.load(f)
            return d if time.time() - d.get("at", 0) < fresh else None
        except (OSError, ValueError):
            return None

    def _wperf():
        return win_json("perf.json", 60)

    def meminfo():
        p = _wperf()
        return p.get("mem") if p else None

    def cpu_temp():
        p = _wperf()
        return p.get("cpuTemp") if p else None

    def fans():
        return []

    def cpu_sample(dt=1.0):
        p = _wperf()
        if not p:
            return {"all": 0.0, "cores": [], "iowait": 0.0}
        return {"all": round(float(p.get("cpu") or 0), 1), "cores": [round(float(c), 1) for c in p.get("cores") or []], "iowait": 0.0}

    def clocks():
        return {"mhz": None, "mhzTop": None, "mhzMax": None}

    def swap_used():
        return 0

    def top_apps():
        p = _wperf() or {}
        apps = p.get("apps") or []
        return {"apps": apps, "byMemory": sorted(apps, key=lambda a: a.get("mem", 0), reverse=True)[:5], "cpus": p.get("cpus") or os.cpu_count()}

    def bandwidth():
        n = (_wperf() or {}).get("net")
        if not n:
            return {"dev": "this PC", "down": None, "up": None}
        return {"dev": "this PC", "down": round(n["down"] * 8 / 1e6, 2), "up": round(n["up"] * 8 / 1e6, 2)}

    def talos_run():
        open(os.path.join(WIN_HEALTH, "run-talos"), "w").close()     # the Windows task notices within a few seconds

    _system_wsl = system

    def system():
        s = _system_wsl()
        p = _wperf()
        if p:
            cpus = p.get("cpus") or 1
            s["load"] = (float(p.get("cpu") or 0) * cpus / 100,) * 3
            s["cpus"], s["uptime"] = cpus, p.get("uptime")
        return s



# ---------- Echo (voice control): passed through to the Echo service on this PC ----------
ECHO_URL = f"http://127.0.0.1:{os.environ.get('PORT_ECHO', '8093')}"
_ECHO_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def echo_pass(handler):
    """Send /api/echo/... to Echo with the caller's sign-in and address (so it knows which device spoke)."""
    n = int(handler.headers.get("Content-Length") or 0)
    big = handler.path.startswith("/api/echo/voices/upload")       # your own voice: up to 300 MB
    if n > (300 * 1024 * 1024 if big else 2_400_000):              # else 12 s of speech at the microphone's own rate
        handler.rfile.read(n)
        handler.send_error(413)
        return
    body = handler.rfile.read(n) if n else None
    req = urllib.request.Request(ECHO_URL + handler.path[len("/api/echo"):], data=body if handler.command == "POST" else None,
                                 method=handler.command)
    for key in ("X-Nav-U", "X-Nav-T", "X-Nav-S", "X-Jf-Token", "X-Echo-App", "Content-Type"):
        if handler.headers.get(key):
            req.add_header(key, handler.headers[key])
    req.add_header("X-Forwarded-For", (handler.headers.get("X-Forwarded-For") or handler.client_address[0]).split(",")[0].strip())
    try:
        with _ECHO_OPENER.open(req, timeout=900 if "/voices/" in handler.path else 40) as r:
            code, ctype, data = r.status, r.headers.get("Content-Type", "application/json"), r.read()
    except urllib.error.HTTPError as e:
        code, ctype, data = e.code, e.headers.get("Content-Type", "application/json"), e.read()
    except Exception:
        code, ctype, data = 503, "application/json", b'{"error": "Echo (voice control) isn\'t running on the PC"}'
    try:
        handler.send_response(code)
        handler.send_header("Content-Type", ctype)
        handler.send_header("Content-Length", str(len(data)))
        handler.send_header("Cache-Control", "no-cache")
        handler.end_headers()
        handler.wfile.write(data)
    except (BrokenPipeError, ConnectionResetError):
        pass

class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".webmanifest": "application/manifest+json", ".js": "text/javascript"}

    def __init__(self, *a, **k):
        super().__init__(*a, directory=WEB_DIR, **k)

    def log_message(self, *a):
        pass

    def _backend(self):
        for prefix, url in BACKENDS.items():
            if self.path.startswith(prefix):
                return url + self.path[len(prefix) - 1:]
        return None

    def _json(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        super().end_headers()
        self.wfile.write(body)

    def end_headers(self):
        if not self._backend():
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        if self.path.startswith("/api/echo/"):
            return echo_pass(self)
        # Opened through Tailscale (a phone or another device): the "phone" step of getting started is done
        if self.headers.get("Host", "").split(":")[0].endswith(".ts.net") and self.path in ("/", "/index.html"):
            try: setup_seen("phone")
            except OSError: pass
        if self.path == "/api/layout":
            try:
                with open(LAYOUT_FILE) as f:
                    return self._json(json.load(f))
            except (OSError, ValueError):
                return self._json({})
        if self.path.startswith("/api/perf/detail"):
            hours = 168 if "week" in self.path else 24
            return self._json(perf_detail(hours))
        if self.path == "/api/perf":
            try:
                power = perf_tool("power-get", timeout=10) if os.path.exists(PERF_TOOL) else {"via": None}
            except Exception:
                power = {"via": None}
            return self._json({"power": power, **top_apps()})
        if self.path == "/api/talos":
            r = talos_report()
            return self._json({"report": r, "running": _talos["running"], "reach": talos_reach(r) if r else None})
        if self.path == "/api/iris/live":
            return self._json(bandwidth())
        if self.path == "/api/iris":
            return self._json(iris_summary())
        if self.path == "/api/lyra":
            return self._json({"extras": lyra_extras()})
        if self.path == "/api/health":
            return self._json({"problems": [{"key": k, "title": t, "message": m} for k, t, m in health_problems()], "limits": HEALTH_LIMITS})
        if self.path == "/api/setup":
            return self._json(setup_status())
        if self.path == "/api/status":
            results = {}
            threads = [threading.Thread(target=lambda k=k, u=u: results.__setitem__(k, check(u))) for k, u in installed_services().items()]
            [t.start() for t in threads]
            [t.join() for t in threads]
            try:            # seconds since this system started: apps still coming up after a restart aren't "down"
                results["_boot"] = int(float(open("/proc/uptime").read().split()[0]))
            except (OSError, ValueError):
                pass
            return self._json(results)
        if self.path == "/api/system":
            return self._json(system())
        if self.path == "/api/pcs":
            return self._json(pcs_status())
        m = re.fullmatch(r"/api/pcs/([a-z0-9-]{1,30})/perf", self.path)
        if m:
            return self._json(pc_call(m.group(1), "/perf"))
        if self.path == "/api/server":
            return self._json({"ready": server_ready() if is_server() else [], "server": is_server(), "moved": moved_status(), "host": socket.gethostname()})
        PC_FILES = {"/pc/install.sh": "pc-report-install.sh", "/pc/pc-report.py": "pc-report.py", "/pc/argus-health.sh": "argus-health.sh",
                    "/pc/mythstead-perf.sh": "mythstead-perf.sh", "/pc/install.ps1": "pc-report-install.ps1", "/pc/pc-report.ps1": "pc-report.ps1"}
        if self.path in PC_FILES:
            # the helper for your other PC, Linux or Windows (no secrets in it: its key is given separately)
            fn = os.path.join(PC_TOOLS, PC_FILES[self.path])
            try:
                body = open(fn, "rb").read()
            except OSError:
                self.send_error(404); return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/chrysos/glance":
            h = self.headers
            if not is_member(h.get("X-Nav-U", ""), h.get("X-Nav-T", ""), h.get("X-Nav-S", "")):
                return self._json({"signin": True})
            try:
                return self._json(chrysos_glance())
            except Exception:
                return self._json({"setup": True, "error": True})
        if self.path == "/api/chrysos/balances":
            try:
                return self._json(chrysos_balances())
            except Exception as e:
                return self._json({"setup": True, "error": str(e)[:200]})
        if self.path == "/config.js":
            # Loaded by the page before anything else: which apps exist and where they live.
            cfg = {"apps": APPS, "local": {k: int(u.rsplit(":", 1)[1]) for k, u in URLS.items() if u.rsplit(":", 1)[-1].isdigit()},
                   "ts": TS_PORTS, "tsHost": ts_host(), "odysseusInfo": ODYSSEUS_INFO, "media": MEDIA,
                   "remote": {"odysseus": URLS["odysseus"]} if os.environ.get("ODYSSEUS_REMOTE") == "1" else {},
                   "platform": "windows" if WIN_HEALTH else "linux",
                   "account": os.environ.get("ACCOUNT_USER", ""), "backups": os.path.exists(BACKUP_STATUS),
                   "investments": HAS_INVESTMENTS,
                   "product": os.environ.get("PRODUCT_NAME", "Mythstead"), "version": os.environ.get("MYTHSTEAD_VERSION", "")}
            body = ("window.MYTHSTEAD = " + json.dumps(cfg) + ";").encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            super().end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/links":
            h = ts_host()
            # Some apps only work over https (Bitwarden, Nextcloud), so they always open on their Tailscale address.
            return self._json({k: (f"https://{h}:{TS_PORTS[k]}/" if h else None) for k in ("cerberus", "nextcloud", "budget", "investments")})
        if self.path == "/api/backup":
            try:
                with open(BACKUP_STATUS) as f:
                    return self._json(json.load(f))
            except (OSError, ValueError):
                return self._json({"missing": True})
        if self.path == "/api/storage/cleared":
            items = sorted(_cleared(), key=lambda i: -i["at"])
            return self._json({"items": [{**i, "from": os.path.relpath(i["from"], MEDIA),
                                          "deleteOn": i["at"] + KEEP_CLEARED_DAYS * 86400} for i in items]})
        if self.path == "/api/aegis":
            return self._json(aegis_summary())
        if self.path == "/api/hestia":
            return self._json(hestia_devices())
        if self.path == "/api/phone":
            return self._json(phone_addresses())
        if self.path == "/api/version":
            return self._json(version_info())
        if self.path == "/api/updates":
            return self._json(updates_status())
        if self.path == "/api/addresses":
            return self._json(addresses())
        if self.path == "/api/stats/bases":
            return self._json(stats_bases())
        if self.path == "/api/alerts":
            return self._json({"topic": NTFY_TOPIC, "ok": _alerts["ok"], "last": _alerts["last"]})
        if self._backend():
            return self._proxy()
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/echo/"):
            return echo_pass(self)
        if self.path == "/api/chrysos/balance":
            # Only from this PC itself or via Tailscale (which also arrives from 127.0.0.1), never straight from the LAN.
            if self.client_address[0] not in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
                self.send_error(403)
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                c = chrysos_conf() or {}
                if body.get("id") not in c.get("manual_accounts", []):
                    self.send_error(403)
                    return
                bal = round(float(body["balance"]), 2)
                if bal < 0 or bal > 10_000_000:
                    raise ValueError("balance out of range")
                gf_call("POST", f"/api/v1/accounts/{body['id']}/balances",
                        {"balance": bal, "date": time.strftime("%Y-%m-%d")})
                return self._json({"ok": True, "balance": bal})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path in ("/api/updates/apply", "/api/updates/check"):
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if self.path == "/api/updates/check":
                    updater("check", timeout=300)
                    return self._json({"ok": True, **updates_status()})
                key = str(body.get("key", ""))
                known = {i["key"] for i in updates_status().get("items", [])}
                if key != "all" and key not in known:
                    raise ValueError("Unknown app")
                r = updater("apply", key, timeout=60)
                if "started" not in r.stdout:
                    raise ValueError("The update didn't start")
                return self._json({"ok": True})
            except RestoreNotSetUp:
                return self._json({"ok": False, "setup": True, "error": "Updating from Olympus isn't switched on yet"})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path == "/api/setup/onepc":        # "I only have this PC"
            setup_seen("otherpc")
            return self._json({"ok": True, **setup_status()})
        if self.path == "/api/setup/kit":          # "I've filled in my emergency kit"
            setup_seen("kit")
            return self._json({"ok": True, **setup_status()})
        if self.path == "/api/layout":         # the big tiles on the home screen, the same on every device
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                tiles = [str(k) for k in body.get("tiles", [])][:4]
                if not tiles or not all(re.fullmatch(r"[a-z]{2,20}", k) for k in tiles):
                    raise ValueError("Those aren't tiles")
                os.makedirs(os.path.dirname(LAYOUT_FILE), exist_ok=True)
                with open(LAYOUT_FILE, "w") as f:
                    json.dump({"tiles": tiles}, f)
                return self._json({"ok": True})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path == "/api/perf/benchmark":
            if not self._drop_allowed():
                return
            threading.Thread(target=run_benchmark, daemon=True).start()
            return self._json({"ok": True})
        if self.path in ("/api/phone/fix", "/api/phone/fix-local"):
            if self.path == "/api/phone/fix-local":
                # the "mythstead fix" command on this PC: only straight from this PC, never through Tailscale's proxy
                proxied = any(h.lower().startswith("tailscale-") or h.lower() == "x-forwarded-for" for h in self.headers.keys())
                if self.client_address[0] != "127.0.0.1" or proxied or self.headers.get("X-Local-Fix") != "1":
                    return self._json({"error": "Only from this PC"})
            elif not self._drop_allowed():
                return
            now = phone_addresses(fresh=True)
            if not now.get("setup"):
                return self._json({"error": "This install can't fix phone addresses by itself yet. Run:  bash install.sh  again."})
            if not now.get("https"):
                return self._json({**now, "error": "https"})
            pairs = [f"{m['ts']}:{m['local']}" for m in now.get("missing", [])]
            r = serve_tool("add", *pairs) if pairs else {"ok": [], "failed": []}
            return self._json({"ok": True, **phone_addresses(fresh=True), "result": r})
        if self.path in ("/api/perf/power", "/api/perf/cleanup-preview", "/api/perf/cleanup"):
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if self.path == "/api/perf/power":
                    mode = str(body.get("mode", ""))
                    if mode not in ("power-saver", "balanced", "performance"):
                        raise ValueError("That isn't a power mode")
                    r = perf_tool("power-set", mode, timeout=20)
                elif self.path == "/api/perf/cleanup-preview":
                    r = perf_tool("cleanup-preview", timeout=60)
                else:
                    r = perf_tool("cleanup", timeout=600)
                if r.get("error"):
                    raise ValueError(r["error"])
                return self._json({"ok": True, **r})
            except RestoreNotSetUp:
                return self._json({"ok": False, "setup": True, "error": "Performance controls aren't switched on yet"})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path == "/api/talos/keep":            # "keep it open": it's meant to be reachable at home
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                st = talos_state(); keep = set(st.get("keepOpen", []))
                (keep.add if body.get("on", True) else keep.discard)(str(body.get("id", ""))[:200])
                st["keepOpen"] = sorted(keep)
                os.makedirs(os.path.dirname(TALOS_STATE), exist_ok=True)
                with open(TALOS_STATE, "w") as f:
                    json.dump(st, f)
                return self._json({"ok": True})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path == "/api/talos/run":
            if not self._drop_allowed():
                return
            threading.Thread(target=talos_run, daemon=True).start()
            return self._json({"ok": True})
        if self.path == "/api/iris/apps":
            if not self._drop_allowed():
                return
            try:
                return self._json({"ok": True, "apps": network_apps()})
            except RestoreNotSetUp:
                return self._json({"ok": False, "setup": True, "error": "Per-app network use isn't switched on yet"})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path in ("/api/iris/speedtest", "/api/iris/speed-settings", "/api/iris/name", "/api/iris/mine", "/api/iris/stranger", "/api/iris/forget", "/api/iris/hush"):
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if self.path == "/api/iris/speedtest":
                    if not speed_settings()["on"]:
                        return self._json({"ok": False, "error": "Speed tests are off. Turn them on first."})
                    threading.Thread(target=run_speed_test, daemon=True).start()
                    return self._json({"ok": True})
                if self.path == "/api/iris/speed-settings":
                    set_speed_settings(bool(body.get("on")), str(body.get("server", "cloudflare")), str(body.get("url", "")))
                    if body.get("on") and body.get("test"):
                        threading.Thread(target=run_speed_test, daemon=True).start()
                    return self._json({"ok": True, "speedSettings": speed_settings()})
                if self.path == "/api/iris/hush":            # "this is normal for me" (or undo it)
                    where = str(body.get("where", ""))
                    if where not in STEP_NAMES:
                        raise ValueError("That isn't a step Iris checks")
                    with _iris_lock:
                        st = iris_state(); hush = st.setdefault("hush", {})
                        if body.get("on", True):
                            hush[where] = {"at": time.time(), "ms": _median([(h.get(where) or {}).get("ms") for h in iris_history(24)[-6:]])}   # how it is now: that's your normal
                        else:
                            hush.pop(where, None)
                        iris_save(st)
                    return self._json({"ok": True})
                macs = [str(m).lower() for m in (body.get("macs") or [body.get("mac", "")])][:500]
                if not macs or not all(re.fullmatch(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", m) for m in macs):
                    raise ValueError("That isn't a device")
                with _iris_lock:
                    st = iris_state(); devs = st.setdefault("devices", {})
                    for mac in macs:
                        if self.path == "/api/iris/forget":
                            for m in [m for m, r in devs.items() if m == mac or r.get("same") == mac]:
                                devs.pop(m, None)
                            continue
                        mac, d = iris_rec(devs, mac)
                        d = devs.setdefault(mac, d or {"first": time.time()})
                        d["known"] = True
                        if self.path == "/api/iris/name":
                            d["name"] = str(body.get("name", "")).strip()[:40]
                            d["stranger"] = False
                        elif self.path == "/api/iris/mine":
                            d["stranger"] = False
                        else:                                              # "I don't know this one"
                            d["stranger"] = True
                    iris_save(st)
                return self._json({"ok": True})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path == "/api/hestia/toggle":
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                eid = str(body.get("id", ""))
                if not re.fullmatch(r"(light|switch|fan|input_boolean)\.[a-z0-9_]+", eid):
                    raise ValueError("That isn't a light or switch")
                hestia_call("POST", "/api/services/homeassistant/toggle", {"entity_id": eid})
                return self._json({"ok": True})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path == "/api/aegis/connect":
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                aegis_connect(str(body.get("user", "")).strip(), str(body.get("password", "")))
                return self._json({"ok": True, **aegis_summary(fresh=True)})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path == "/api/aegis/names":
            if not self._drop_allowed():
                return
            ok = aegis_tool("names")
            return self._json({"ok": ok, **aegis_summary(fresh=True)} if ok else {"ok": False, "error": "Couldn't reach Aegis"})
        if self.path == "/api/aegis/pause":
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                mins = max(0, min(24 * 60, int(body.get("minutes", 10))))
                aegis_call("POST", "/control/protection", {"enabled": True} if mins == 0 else {"enabled": False, "duration": mins * 60000})
                return self._json({"ok": True, **aegis_summary(fresh=True)})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        m = re.fullmatch(r"/api/pcs/([a-z0-9-]{1,30})/perf/(power|cleanup-preview|cleanup)", self.path)
        if m:
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                body = {}
            r = pc_call(m.group(1), f"/perf/{m.group(2)}", {"mode": str(body.get("mode", ""))}, timeout=620)
            return self._json({"ok": not r.get("error"), **r})
        if self.path in ("/api/pcs/peers", "/api/pcs/add", "/api/pcs/update", "/api/server/tick"):
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                body = {}
            if self.path == "/api/pcs/peers":
                have = {p.get("ip") for p in pcs_load().get("pcs", [])}
                return self._json({"ok": True, "peers": [p for p in tailnet_peers() if p["ip"] not in have], "server": server_name()})
            if self.path == "/api/pcs/add":
                return self._json(pc_add(body))
            if self.path == "/api/server/tick":
                return self._json(server_tick(body))
            return self._json(pc_update(body))
        if self.path in ("/api/backup/places", "/api/backup/drives", "/api/backup/add", "/api/backup/remove", "/api/backup/run"):
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if self.path == "/api/backup/places":
                    return self._json({"ok": True, **backup_places()})
                if self.path == "/api/backup/drives":
                    return self._json({"ok": True, **backup_drives()})
                if self.path == "/api/backup/add":
                    return self._json(backup_add(body))
                if self.path == "/api/backup/remove":
                    return self._json(backup_remove(body.get("id", "")))
                return self._json(_runner_json("run-now", timeout=30))
            except RestoreNotSetUp:
                return self._json({"ok": False, "setup": True, "error": "Managing backups from Olympus isn't switched on yet. On the PC, run:  mythstead backup-setup"})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path in ("/api/restore/places", "/api/restore/ls", "/api/restore/run"):
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if self.path == "/api/restore/places":
                    return self._json({"ok": True, **restore_places()})
                args = (str(body.get("place", "")), str(body.get("snap", "")), str(body.get("path", "")))
                if self.path == "/api/restore/ls":
                    return self._json({"ok": True, **restore_ls(*args)})
                return self._json({"ok": True, **restore_run(*args)})
            except RestoreNotSetUp:
                return self._json({"ok": False, "setup": True, "error": "Restoring from Olympus isn't switched on yet"})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path in ("/api/storage/clear", "/api/storage/restore", "/api/storage/delete", "/api/stats/snapshot"):
            if not self._drop_allowed():
                return
            if self.path.startswith("/api/storage/"):
                threading.Timer(0.5, compute_sizes).start()      # so the storage bar is right straight away
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if self.path == "/api/storage/clear":
                    return self._json({"ok": True, **clear_out(body.get("path"), str(body.get("title", ""))[:200])})
                if self.path == "/api/storage/restore":
                    it = put_back(str(body.get("id", "")))
                    return self._json({"ok": True, "title": it["title"]})
                if self.path == "/api/storage/delete":
                    delete_now(str(body.get("id", "")))
                    return self._json({"ok": True})
                return self._json({"ok": True, "saved": save_snapshot(body.get("counts") or {})})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200]})
        if self.path == "/api/inbox/file":
            if not self._drop_allowed():
                return
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            lines = run_tidy()
            if any(l.startswith("✓ Filed ") for l in lines):
                refresh_films()                                   # so new films show without a separate films sign-in
            return self._json({"ok": True, "lines": lines})
        if self.path in ("/api/media/check", "/api/media/fix"):
            if not self._drop_allowed():
                return
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            fixed = media_fix() if self.path.endswith("fix") else []
            lines = run_tidy()                                     # file whatever can be filed now, and learn why the rest can't
            if any(l.startswith(("✓ Filed ", "= Already")) for l in lines):
                refresh_films()
            return self._json({**media_check(lines), "fixed": fixed, "lines": lines})
        if self.path == "/api/inbox/remove":
            # take something out of the inbox (it was dropped here, so the original is still where it came from)
            if not self._drop_allowed():
                return
            try:
                rel = str(json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}").get("path", ""))
            except ValueError:
                rel = ""
            src = os.path.realpath(os.path.join(INBOX, rel))
            if rel and src.startswith(os.path.realpath(INBOX) + os.sep) and os.path.isfile(src) \
                    and not src.startswith(os.path.realpath(os.path.join(INBOX, "documents")) + os.sep):
                os.remove(src)
                return self._json({"ok": True})
            return self._json({"ok": False})
        if self.path == "/api/accounts/films":
            # finish the films account if setup couldn't (Jellyfin was still starting): the libraries and the inbox key too
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                body = {}
            pw, user = str(body.get("password", "")), os.environ.get("ACCOUNT_USER", "") or self.headers.get("X-Nav-U", "")
            script = os.path.expanduser("~/mythstead/tools/first-accounts.py")
            if not (pw and user and os.path.exists(script)):
                return self._json({"ok": False})
            try:
                r = subprocess.run(["python3", script, "jellyfin", os.environ.get("JELLYFIN_URL", "http://127.0.0.1:8096").rstrip("/"),
                                    MEDIA, os.path.expanduser("~/.mythstead/jellyfin-key")],
                                   capture_output=True, text=True, timeout=240,
                                   env={**os.environ, "MYTHSTEAD_USER": user, "MYTHSTEAD_PASS": pw})
                return self._json({"ok": r.returncode in (0, 3), "said": r.stdout.strip()[-200:]})
            except Exception as e:
                return self._json({"ok": False, "said": str(e)[:120]})
        if self.path == "/api/scan/films":
            if not self._drop_allowed():
                return
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            return self._json({"ok": refresh_films()})
        if self.path == "/api/lyra":
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                set_lyra_extra(str(body.get("what", "")), bool(body.get("on")))
            except ValueError as e:
                return self._json({"ok": False, "error": str(e)[:120]})
            return self._json({"ok": True, "extras": lyra_extras()})
        if self.path == "/api/inbox/name":
            # a song it couldn't recognise: you say who it's by and what it's called, and it's filed
            if not self._drop_allowed():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                body = {}
            rel, artist, title = str(body.get("path", "")), str(body.get("artist", "")).strip(), str(body.get("title", "")).strip()
            album = str(body.get("album", "")).strip()
            src = os.path.realpath(os.path.join(INBOX, rel))
            if os.path.splitext(rel)[1].lower() in VIDEO_TYPES:
                # a film it couldn't name: you give the name and year, it's renamed to 'Name (Year).mkv' and filed
                year = str(body.get("year", "")).strip()
                clean = re.sub(r'[\\/:*?"<>|]+', " ", title).strip()[:150]
                if not (clean and re.fullmatch(r"(19|20)\d\d", year)) or not src.startswith(os.path.realpath(INBOX) + os.sep) or not os.path.isfile(src):
                    return self._json({"ok": False, "error": "Needs the film's name and the year it came out (like 1982)."})
                dst = os.path.join(os.path.dirname(src), f"{clean} ({year}){os.path.splitext(src)[1].lower()}")
                if os.path.exists(dst) and os.path.realpath(dst) != src:
                    return self._json({"ok": False, "error": "There's already a file with that name waiting."})
                os.rename(src, dst)
                lines = run_tidy()
                if any(l.startswith(("✓ Filed ", "= Already")) for l in lines):
                    refresh_films()
                return self._json({"ok": True, "lines": [l for l in lines if os.path.basename(dst) in l or l.startswith(("✓ Filed movies", "= Already have movies"))]})
            if not (rel and artist and title) or not src.startswith(os.path.realpath(INBOX) + os.sep) or not os.path.isfile(src):
                return self._json({"ok": False, "error": "That song isn't in the inbox any more."})
            env = {**os.environ, "NTFY_URL": NTFY_URL, "NTFY_TOPIC": NTFY_TOPIC, "NTFY_TOKEN": NTFY_TOKEN}
            try:
                out = subprocess.run(["python3", TIDY_SCRIPTS[1], "--media", MEDIA, "--quiet", "--name", rel,
                                      "--artist", artist[:200], "--title", title[:200]] + (["--album", album[:200]] if album else []),
                                     capture_output=True, text=True, timeout=300, env=env)
                lines = [l for l in (out.stdout + out.stderr).splitlines() if l.strip()]
            except Exception as e:
                lines = [f"· Left in inbox: {rel}: {str(e)[:120]}"]
            return self._json({"ok": True, "lines": lines})
        if self.path == "/api/alerts/test":
            ok = notify("Test from Olympus", "Phone alerts are working.", "tada")
            if ok:
                try: setup_seen("alerts")
                except OSError: pass
            return self._json({"ok": ok, "topic": NTFY_TOPIC})
        if self._backend():
            return self._proxy()
        self.send_error(405)

    def _drop_allowed(self):
        # Only from this PC itself or via Tailscale (which arrives from 127.0.0.1), and only the Navidrome admin.
        if self.client_address[0] not in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            self.send_error(403, "Uploads only work on this PC or over Tailscale")
            return False
        h = self.headers
        if h.get("X-Jf-Token") and is_jf_admin(h.get("X-Jf-Token", "")):
            return True                                           # dropped onto Phantasos: its films admin may add files too
        if h.get("X-Abs-Token") and is_abs_admin(h.get("X-Abs-Token", "")):
            return True                                           # dropped onto Clio: whoever may add books there
        if not is_admin(h.get("X-Nav-U", ""), h.get("X-Nav-T", ""), h.get("X-Nav-S", "")):
            self.send_error(401, "Sign in to Olympus with the Navidrome admin account to add files")
            return False
        return True

    def do_PUT(self):
        if not self.path.startswith("/api/inbox/upload?"):
            self.send_error(405)
            return
        if not self._drop_allowed():
            return
        rel = safe_relpath(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("path", [""])[0])
        length = int(self.headers.get("Content-Length") or -1)

        def refuse(code, msg):
            # read (and throw away) what the browser is still sending, or it only sees "the connection dropped"
            left = max(length, 0)
            try:
                while left > 0:
                    chunk = self.rfile.read(min(1024 * 1024, left))
                    if not chunk:
                        break
                    left -= len(chunk)
            except OSError:
                pass
            self.send_error(code, msg)

        if rel is None:
            refuse(415, "Only films, music, subtitles and cover pictures can go in the inbox")
            return
        if length < 0:
            self.send_error(411)
            return
        dst = os.path.join(INBOX, rel)
        if os.path.exists(dst):
            # the same file is already in the inbox (an earlier drop): keep that one, and let filing say what's up with it
            refuse_ok = True
            left = max(length, 0)
            try:
                while left > 0:
                    chunk = self.rfile.read(min(1024 * 1024, left))
                    if not chunk:
                        break
                    left -= len(chunk)
            except OSError:
                refuse_ok = False
            if refuse_ok:
                return self._json({"ok": True, "already": True})
            return
        os.makedirs(UPLOADING, exist_ok=True)
        clear_stale_uploads()
        if shutil.disk_usage(INBOX).free < length + 2 * 1024 ** 3:
            refuse(507, "Not enough space on the PC")
            return
        part = os.path.join(UPLOADING, uuid.uuid4().hex + ".part")
        try:
            with open(part, "wb") as f:
                left = length
                while left > 0:
                    chunk = self.rfile.read(min(1024 * 1024, left))
                    if not chunk:
                        raise ConnectionError("upload stopped part-way")
                    f.write(chunk)
                    left -= len(chunk)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.replace(part, dst)
            old = time.time() - 600          # it's complete, so the inbox scripts can file it straight away
            os.utime(dst, (old, old))
        except Exception as e:
            try: os.remove(part)
            except OSError: pass
            self.send_error(500, str(e)[:100])
            return
        return self._json({"ok": True, "path": rel})

    def _proxy(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        req = urllib.request.Request(self._backend(), data=body, method=self.command)
        for k, v in self.headers.items():
            if k.lower() not in HOP_BY_HOP:
                req.add_header(k, v)
        try:
            resp = OPENER.open(req, timeout=60)
        except urllib.error.HTTPError as err:
            resp = err
        except Exception:
            self.send_error(502, "Backend unreachable")
            return
        try:
            self.send_response(resp.status if hasattr(resp, "status") else resp.code)
            for k, v in resp.headers.items():
                if k.lower() not in HOP_BY_HOP and k.lower() not in ("server", "date"):
                    self.send_header(k, v)
            self.send_header("Connection", "close")
            super().end_headers()
            while True:
                chunk = resp.read(64 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            resp.close()


def main():
    threading.Thread(target=folder_sizes_loop, daemon=True).start()
    threading.Thread(target=watcher, daemon=True).start()
    threading.Thread(target=speed_loop, daemon=True).start()
    threading.Thread(target=latest_loop, daemon=True).start()
    threading.Thread(target=perf_history_loop, daemon=True).start()
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True
    print(f"Olympus is up on http://localhost:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Mythstead Setup: the installer as a page in your browser, so nobody has to answer questions in a terminal.

    python3 tools/setup-server.py            # prints the address to open, e.g. http://localhost:8079/#t=…

It only listens on this PC (127.0.0.1), and every request needs the one-time code in that address.
The page collects the answers, then runs the normal installer (install.sh) in guided mode and shows its progress.
Secrets meant for the emergency kit are shown on the page once, then deleted.

Windows passes facts about the PC through the environment:
    MS_PLATFORM=windows, MS_HOST_RAM_GB, MS_WIN_DRIVES='[{"letter":"D","label":"Data","freeGB":812,"sizeGB":931}]'
"""
import http.server
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time

# Windows hands its facts (drives, memory, the one-time code) over in a small file, read once and deleted
if os.environ.get("MS_ENV_FILE"):
    try:
        with open(os.environ["MS_ENV_FILE"], encoding="utf-8-sig") as _f:
            for _k, _v in json.load(_f).items():
                os.environ[str(_k)] = _v if isinstance(_v, str) else json.dumps(_v)
        os.remove(os.environ["MS_ENV_FILE"])
    except (OSError, ValueError):
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)                              # the unzipped Mythstead folder
WEB = os.path.join(HERE, "setup-web")
PORT = int(os.environ.get("SETUP_PORT", "8079"))      # not 8099: Hermes has that one once it's installed
TOKEN = os.environ.get("SETUP_TOKEN") or secrets.token_urlsafe(18)
SDIR = os.path.expanduser("~/.mythstead")
KIT = os.path.join(SDIR, "kit-pending.txt")
PLATFORM = os.environ.get("MS_PLATFORM", "linux")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

state = {"started": False, "lines": [], "events": [], "done": False, "exit": None, "result": None}
lock = threading.Lock()


def conf():
    out = {}
    try:
        for line in open(os.path.join(SRC, "mythstead.conf")):
            m = re.match(r'^([A-Z_]+)="?([^"#]*)"?', line.strip())
            if m:
                out[m.group(1)] = m.group(2).strip()
    except OSError:
        pass
    return out


def settings():
    out = {}
    try:
        for line in open(os.path.join(SDIR, "settings.env")):
            if "=" in line and not line.startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                out[k] = v.strip('"')
    except OSError:
        pass
    return out


def ram_gb():
    if os.environ.get("MS_HOST_RAM_GB"):
        return int(float(os.environ["MS_HOST_RAM_GB"]))
    try:
        kb = int(re.search(r"MemTotal:\s+(\d+)", open("/proc/meminfo").read()).group(1))
        return round(kb / 1024 / 1024)
    except Exception:
        return 0


def linux_drives():
    """Mounted second drives (for backups), as the installer lists them."""
    out = []
    try:
        r = subprocess.run(["lsblk", "-J", "-b", "-o", "MOUNTPOINT,SIZE,LABEL,FSAVAIL"], capture_output=True, text=True, timeout=5)
        def walk(devs):
            for d in devs:
                mp = d.get("mountpoint") or ""
                if re.match(r"^/(media|mnt|run/media)/", mp) and not mp.startswith("/mnt/wsl"):
                    out.append({"path": mp, "label": d.get("label") or os.path.basename(mp),
                                "freeGB": int(int(d.get("fsavail") or 0) / 1e9), "sizeGB": int(int(d.get("size") or 0) / 1e9)})
                walk(d.get("children") or [])
        walk(json.loads(r.stdout).get("blockdevices", []))
    except Exception:
        pass
    return out


def info():
    c, s = conf(), settings()
    installed = [a for a in (s.get("MYTHSTEAD_APPS") or "").split(",") if a]
    drives = []
    if PLATFORM == "windows":
        try:
            drives = json.loads(os.environ.get("MS_WIN_DRIVES") or "[]")
        except ValueError:
            drives = []
    try:
        free_home = shutil.disk_usage(os.path.expanduser("~")).free // 10**9
    except OSError:
        free_home = 0
    return {
        "product": c.get("PRODUCT_NAME", "Mythstead"), "version": c.get("MYTHSTEAD_VERSION", ""),
        "names": {k: c.get(v) for k, v in {"home": "HOME_NAME", "music": "MUSIC_NAME", "films": "FILMS_NAME",
                                             "money": "MONEY_NAME", "passwords": "PASSWORDS_NAME"}.items()},
        "support": {"email": c.get("SUPPORT_EMAIL", ""), "url": c.get("SUPPORT_URL", "")},
        "platform": PLATFORM, "ramGB": ram_gb(), "freeGB": free_home,
        "drives": drives, "linuxDrives": linux_drives() if PLATFORM != "windows" else [],
        "installed": installed, "account": s.get("ACCOUNT_USER", ""), "media": s.get("MEDIA_DIR", ""),
        "hasEcho": os.path.exists("/etc/systemd/system/echo.service"), "hasInvest": os.path.exists("/opt/chrysos/docker-compose.yml"),
        "backupDir": s.get("BACKUP_DIR", ""), "user": os.environ.get("USER", ""),
        "started": state["started"], "done": state["done"],
    }


def run_install(answers_path):
    env = dict(os.environ, MYTHSTEAD_GUIDED="1", MYTHSTEAD_ANSWERS=answers_path)
    p = subprocess.Popen(["bash", os.path.join(SRC, "install.sh")], cwd=SRC, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    for raw in p.stdout:
        line = ANSI.sub("", raw.rstrip("\n"))
        with lock:
            if line.startswith("##"):
                kind, _, rest = line[2:].partition(" ")
                state["events"].append({"n": len(state["events"]), "kind": kind, "text": rest, "at": time.time()})
                if kind == "DONE":
                    state["result"] = rest
            elif line.strip():
                state["lines"].append(line)
                state["lines"] = state["lines"][-600:]
    p.wait()
    with lock:
        state["exit"] = p.returncode
        state["done"] = True
        if p.returncode != 0 and not any(e["kind"] == "DONE" for e in state["events"]):
            last = next((l.strip() for l in reversed(state["lines"]) if l.strip().startswith("✗")), "")
            state["events"].append({"n": len(state["events"]), "kind": "FAILED", "text": last.lstrip("✗ ").strip(), "at": time.time()})


def validate(a):
    apps = [x for x in a.get("apps", []) if x in ("apollo", "phantasos", "cerberus", "chrysos")]
    extras = [x for x in a.get("extras", []) if x in ("mnemosyne", "clio", "aegis", "athena", "hermes", "hestia")]
    if not apps and not extras:
        raise ValueError("Pick at least one app.")
    user = str(a.get("user", "")).strip()
    pw = str(a.get("password", ""))
    need_account = not settings().get("ACCOUNT_USER")
    if need_account:
        if not re.fullmatch(r"[a-z][a-z0-9_.-]{1,31}", user):
            raise ValueError("Usernames use small letters and numbers, starting with a letter (for example alex).")
        if len(pw) < 8:
            raise ValueError("The password needs at least 8 characters.")
    drive_pw = str(a.get("drivePassword", ""))
    already = [x for x in (settings().get("MYTHSTEAD_APPS") or "").split(",") if x]
    if "hermes" in extras and "hermes" not in already and len(pw) < 10 and len(drive_pw) < 10:
        raise ValueError("Your Drive (Hermes) needs a password of at least 10 characters.")
    media = str(a.get("media", "")).strip() or "/srv/media"
    backup_dir = str(a.get("backupDir", "")).strip()
    for p in (media, backup_dir):
        if p and (not p.startswith("/") or any(ch in p for ch in "\n\"$`\\")):
            raise ValueError(f"That folder doesn't look right: {p}")
    if backup_dir and media and (backup_dir == media or backup_dir.startswith(media + "/")):
        raise ValueError("Backups need to go somewhere other than your media folder: ideally another drive.")
    k_email, k_pass = str(a.get("koofrEmail", "")).strip(), str(a.get("koofrPass", ""))
    if k_email and ("@" not in k_email or not k_pass):
        raise ValueError("For Koofr, fill in both the email and the app password (or leave both empty).")
    opts = a.get("options") or []
    return {"MS_APPS": ",".join(apps), "MS_EXTRAS": ",".join(extras), "MS_BACKUP": "1" if a.get("backup", True) else "0",
            "MS_ECHO": "1" if "echo" in opts else "0", "MS_INVEST": "1" if "invest" in opts else "0",
            "MS_MEDIA": media, "MS_USER": user, "MS_PASS": pw, "MS_DRIVE_PASS": drive_pw,
            "MS_BACKUP_DIR": backup_dir, "MS_KOOFR_EMAIL": k_email, "MS_KOOFR_PASS": k_pass}


def shq(v):
    return "'" + str(v).replace("'", "'\"'\"'") + "'"


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(b)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj))

    def _ok(self):
        if self.headers.get("X-Setup-Token") != TOKEN:
            self._json({"error": "This setup page has expired. Start the setup again."}, 403)
            return False
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("localhost", "127.0.0.1"):
            self._json({"error": "Only from this PC."}, 403)
            return False
        return True

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self._send(200, open(os.path.join(WEB, "index.html"), "rb").read(), "text/html; charset=utf-8")
        if path == "/qrcode.js":
            return self._send(200, open(os.path.join(SRC, "apps/olympus/web/qrcode.js"), "rb").read(), "application/javascript")
        if path == "/logo.svg":
            return self._send(200, open(os.path.join(WEB, "logo.svg"), "rb").read(), "image/svg+xml")
        if not self._ok():
            return
        if path == "/api/info":
            return self._json(info())
        if path == "/api/progress":
            m = re.search(r"from=(\d+)", self.path)
            n = int(m.group(1)) if m else 0
            with lock:
                return self._json({"events": state["events"][n:], "tail": state["lines"][-14:], "done": state["done"],
                                   "exit": state["exit"], "result": state["result"]})
        if path == "/api/kit":
            items = []
            try:
                for line in open(KIT):
                    label, _, value = line.rstrip("\n").partition("\t")
                    items.append({"label": label, "value": value})
            except OSError:
                pass
            return self._json({"items": items})
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        if not self._ok():
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            body = {}
        if self.path == "/api/start":
            with lock:
                if state["started"] and not state["done"]:
                    return self._json({"error": "Setup is already running."}, 409)
            try:
                env = validate(body)
            except ValueError as e:
                return self._json({"error": str(e)}, 400)
            os.makedirs(SDIR, exist_ok=True)
            os.chmod(SDIR, 0o700)
            path = os.path.join(SDIR, f"answers-{secrets.token_hex(6)}.env")
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                for k, v in env.items():
                    f.write(f"{k}={shq(v)}\n")
            with lock:
                state.update(started=True, done=False, exit=None, result=None, lines=[], events=[])
            threading.Thread(target=run_install, args=(path,), daemon=True).start()
            return self._json({"ok": True})
        if self.path == "/api/skip-https":
            open(os.path.join(SDIR, "skip-https"), "w").close()
            return self._json({"ok": True})
        if self.path == "/api/kit/done":
            try:
                os.remove(KIT)
            except OSError:
                pass
            return self._json({"ok": True})
        if self.path == "/api/quit":
            self._json({"ok": True})
            threading.Thread(target=lambda: (time.sleep(1), os._exit(0)), daemon=True).start()
            return
        return self._json({"error": "not found"}, 404)


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
    url = f"http://localhost:{PORT}/#t={TOKEN}"
    print(f"SETUP_URL {url}", flush=True)
    if "--open" in sys.argv:
        for opener in ("xdg-open", "sensible-browser"):
            if shutil.which(opener):
                subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                break
    srv.serve_forever()


if __name__ == "__main__":
    main()

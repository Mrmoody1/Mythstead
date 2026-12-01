#!/usr/bin/env python3
"""mythstead selftest: checks everything a Mythstead install relies on, and says plainly what's wrong.

    mythstead selftest              every check (about a minute)
    mythstead selftest --signin     also signs in to music, films and the Drive with your account (asks for the password)
    mythstead selftest --json       the same, as JSON (for support)

It only looks: the one thing it writes is a test song, filed into a throwaway folder and deleted again.
A copy of the report is kept in ~/.mythstead/selftest-latest.txt, to send to support if anything is wrong.
Exit code: 0 all fine, 1 something failed, 2 only warnings.
"""
import getpass, glob, json, os, re, shutil, socket, ssl, subprocess, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request

HOME = os.path.expanduser("~")
SDIR = os.path.join(HOME, ".mythstead")
DEST = os.path.join(HOME, "mythstead")
SETTINGS = os.path.join(SDIR, "settings.env")
results = []          # (section, level, text, fix)
section = [""]


def head(name):
    section[0] = name
    if not JSON:
        print(f"\n\033[1m{name}\033[0m", flush=True)


def note(level, text, fix=""):
    results.append({"section": section[0], "level": level, "text": text, "fix": fix})
    if not JSON:
        mark = {"ok": "\033[32m✓\033[0m", "warn": "\033[33m⚠\033[0m", "fail": "\033[31m✗\033[0m", "info": "·"}[level]
        print(f"  {mark} {text}", flush=True)
        if fix and level in ("warn", "fail"):
            print(f"      → {fix}", flush=True)


def ok(t, fix=""): note("ok", t)
def warn(t, fix=""): note("warn", t, fix)
def fail(t, fix=""): note("fail", t, fix)
def info(t): note("info", t)


def read_env(path):
    out = {}
    try:
        for line in open(path):
            m = re.match(r'^([A-Z_][A-Z0-9_]*)=(.*)$', line.strip())
            if m:
                out[m.group(1)] = m.group(2).strip().strip('"')
    except OSError:
        pass
    return out


def run(cmd, timeout=20, **kw):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 99, str(e)


def http(url, method="GET", body=None, headers=None, timeout=8, form=False):
    """(status, parsed json or text). status 0 = no answer."""
    h = dict(headers or {})
    data = None
    if body is not None:
        if form:
            data = urllib.parse.urlencode(body).encode(); h.setdefault("Content-Type", "application/x-www-form-urlencoded")
        else:
            data = json.dumps(body).encode(); h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            t = r.read(); code = r.status
    except urllib.error.HTTPError as e:
        t = e.read() or b""; code = e.code
    except Exception:
        return 0, None
    try:
        return code, json.loads(t)
    except ValueError:
        return code, t.decode(errors="replace")


def systemd(unit):
    out = run(["systemctl", "is-active", unit], 5)[1].strip().splitlines()
    return out[0] if out and re.fullmatch(r"[a-z-]+", out[0]) else "unknown"


def unit_exists(unit):
    return run(["systemctl", "cat", unit], 5)[0] == 0


def pick_docker():
    """How this user can reach Docker right now: plain (in the docker group), with sudo (password still cached), or not at all."""
    for cmd in (["docker"], ["sudo", "-n", "docker"]):
        if run(cmd + ["ps", "-q"], 10)[0] == 0:
            return cmd
    return None


def docker_state(name):
    if DOCKER is None:
        return None
    rc, out = run(DOCKER + ["inspect", "-f", "{{.State.Status}} {{.State.Restarting}} {{.RestartCount}}", name], 10)
    return out.strip() if rc == 0 else None


def is_wsl():
    try:
        return "microsoft" in open("/proc/sys/kernel/osrelease").read().lower()
    except OSError:
        return False


# ======================================================================================================== checks
def check_system(S):
    head("This PC")
    ver = S.get("MYTHSTEAD_VERSION", "?")
    kind = "Windows (WSL)" if is_wsl() else ("server" if run(["systemctl", "get-default"], 5)[1].strip() == "multi-user.target" else "Linux PC")
    info(f"Mythstead {ver} on {kind}, {socket.gethostname()}")
    st = run(["systemctl", "is-system-running"], 5)[1].strip()
    rc, failed = run(["systemctl", "list-units", "--failed", "--no-legend", "--plain"], 10)
    bad = [l.split()[0] for l in failed.splitlines() if rc == 0 and re.match(r"\S+\.(service|timer|mount|socket)\b", l.strip())]
    bad = [b for b in bad if b not in ("casper-md5check.service",)]    # the install stick's own check, left over from installing Linux
    if is_wsl():
        bad = [b for b in bad if b not in ("systemd-resolved.service", "systemd-networkd-wait-online.service", "systemd-binfmt.service")]
    if not bad and st in ("running", "degraded", ""):
        ok("System services are running")
    elif not bad and st == "starting" and BOOT_S < 900:
        info(f"Still starting up (this system started {BOOT_S // 60} min ago): for a full check, run the self-test again in about 5 minutes")
    elif not bad:
        warn(f"The system says it's {st}", "Restart the PC if this doesn't clear in a few minutes")
    else:
        ours = [b for b in bad if re.match(r"(olympus|apollo|phantasos|navidrome|jellyfin|echo|chrysos|athena|hermes|clio|aegis|mythstead|iris|talos|argus|tailscaled|docker)", b)]
        (fail if ours else warn)(f"Services that failed: {', '.join(bad)}",
                                 "See why with:  journalctl -u " + (ours or bad)[0] + " -n 40")
    if is_wsl():
        rc, out = run(["bash", os.path.join(DEST, "tools/docker-desktop-check.sh")], 20)
        if rc == 0:
            fail("Docker Desktop has taken over Mythstead's Docker: the apps still run, but backups, app updates and checks "
                 "of passwords, money, photos and your Drive stop working",
                 "In Docker Desktop: Settings › Resources › WSL integration, switch off Mythstead (and ‘Enable integration with my default WSL distro’ if it's on), click Apply, then in PowerShell: wsl --shutdown. "
                 "(If Docker Desktop says the integration with 'Mythstead' unexpectedly stopped, choose Skip WSL distro integration.)")
    rc, out = run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], 5)
    if out.strip() == "yes":
        ok("Clock is in sync")
    elif rc == 0:
        warn("The clock isn't in sync", "A wrong clock breaks sign-ins and phone addresses. Restart the PC" + (" (or run: wsl --shutdown in Windows)" if is_wsl() else ""))
    for label, path in (("System", "/"), ("Media folder", S.get("MEDIA_DIR", ""))):
        if not path or not os.path.isdir(path):
            continue
        free = shutil.disk_usage(path).free / 1e9
        if free < 5:
            fail(f"{label} has only {free:.1f} GB free ({path})", "Free some space: mythstead cleanup, or move films to another drive")
        elif free < 20:
            warn(f"{label} has {free:.0f} GB free ({path})", "Getting full. mythstead cleanup shows what can go")
        else:
            ok(f"{label}: {free:.0f} GB free")
    try:
        mi = dict(re.findall(r"^(\w+):\s+(\d+)", open("/proc/meminfo").read(), re.M))
        avail, total = int(mi["MemAvailable"]) / 1024 / 1024, int(mi["MemTotal"]) / 1024 / 1024
        (ok if avail >= 0.5 else warn)(f"Memory: {avail:.1f} GB free of {total:.1f} GB"
                                       + (" (Windows gives Mythstead's system part of the PC's memory)" if is_wsl() else ""),
                                       "Close some apps, or remove ones you don't use: mythstead status")
    except (OSError, KeyError, ValueError):
        pass


def check_apps(S):
    head("Apps answering")
    apps = [a for a in S.get("MYTHSTEAD_APPS", "").split(",") if a]
    P = lambda k, d: S.get(k) or d
    if DOCKER is None:
        info("Didn't look inside Docker (that needs your password): run  mythstead selftest  in a terminal for every check")
    want = []
    if "apollo" in apps or "phantasos" in apps:
        want.append(("Olympus (home screen)", "olympus", f"http://127.0.0.1:{P('PORT_OLYMPUS', 8097)}/"))
    if "apollo" in apps:
        want += [("Apollo (music)", "apollo", f"http://127.0.0.1:{P('PORT_APOLLO', 8090)}/"),
                 ("Navidrome (music server)", "navidrome", S.get("NAVIDROME_URL", "http://127.0.0.1:4533") + "/ping")]
    if "phantasos" in apps:
        want += [("Phantasos (films)", "phantasos", f"http://127.0.0.1:{P('PORT_PHANTASOS', 8095)}/"),
                 ("Jellyfin (films server)", "jellyfin", S.get("JELLYFIN_URL", "http://127.0.0.1:8096") + "/System/Info/Public")]
    if "cerberus" in apps:
        want.append(("Cerberus (passwords)", "docker:cerberus", f"http://127.0.0.1:{P('PORT_CERBERUS', 8222)}/alive"))
    if "chrysos" in apps:
        want.append(("Chrysos (budget)", "chrysos", f"http://127.0.0.1:{P('PORT_BUDGET', 5006)}/"))
        if S.get("CHRYSOS_INVESTMENTS", "1") != "0" or docker_state("chrysos-ghostfolio") is not None:
            want.append(("Chrysos investments", "docker:chrysos-ghostfolio", f"http://127.0.0.1:{P('PORT_INVESTMENTS', 3333)}/api/v1/health"))
    extra = {"mnemosyne": ("Mnemosyne (photos)", "docker:immich_server", "http://127.0.0.1:2283/api/server/ping"),
             "clio": ("Clio (books)", "docker:clio", f"http://127.0.0.1:{P('PORT_CLIO', 8098)}/"),
             "aegis": ("Aegis (ad blocking)", "", "http://127.0.0.1:3080/"),
             "athena": ("Athena (documents)", "athena", "http://127.0.0.1:8010/"),
             "hermes": ("Hermes (your Drive)", "docker:hermes", f"http://127.0.0.1:{P('PORT_HERMES', 8099)}/api/health"),
             "hestia": ("Hestia (smart home)", "docker:hestia", "http://127.0.0.1:8123/manifest.json")}
    for a in apps:
        if a in extra:
            want.append(extra[a])
    if "hermes" in apps:
        want.append(("Nextcloud (Drive syncing)", "", "http://127.0.0.1:8081/status.php"))
    if unit_exists("echo.service"):
        want.append(("Echo (voice control)", "echo", f"http://127.0.0.1:{P('PORT_ECHO', 8093)}/"))
    want.append(("Phone alerts (ntfy)", "", S.get("NTFY_URL", "http://127.0.0.1:8091") + "/v1/health"))
    for name, unit, url in want:
        code, _ = http(url, timeout=10)
        if 0 < code < 500:
            ok(name)
            continue
        why = ""
        if unit.startswith("docker:") and DOCKER:
            st = docker_state(unit[7:])
            why = f" (its container is {st.split()[0] if st else 'missing'})"
        elif unit and not unit.startswith("docker:"):
            st = systemd(unit)
            why = " (it's running but not answering yet; if it restarted in the last few minutes, try again soon)" if st == "active" else f" (its service is {st or 'missing'})"
        fix = (f"Start it with:  sudo docker start {unit[7:]}" if unit.startswith("docker:") else
               f"Start it with:  sudo systemctl restart {unit}   then see:  mythstead logs {unit}" if unit else "mythstead status")
        if code >= 500:
            why = f" (it answers with error {code}{', still starting?' if code in (502, 503) else ''})"
        if BOOT_S < 900:
            warn(f"{name} isn't answering yet: this system started {BOOT_S // 60} min ago, so it's probably still starting", "Run the self-test again in a few minutes")
        else:
            fail(f"{name} isn't answering{why}", fix)
    # containers stuck restarting
    rc, out = run(DOCKER + ["ps", "-a", "--format", "{{.Names}}\t{{.Status}}"], 15) if DOCKER else (1, "")
    if rc == 0:
        stuck = [l.split("\t")[0] for l in out.splitlines() if "\t" in l and re.search(r"Restarting|Exited \([1-9]", l.split("\t")[1])]
        if stuck:
            fail(f"Containers that keep stopping: {', '.join(stuck)}", f"See why with:  sudo docker logs --tail 40 {stuck[0]}")


def check_accounts(S, password):
    head("Accounts")
    apps = [a for a in S.get("MYTHSTEAD_APPS", "").split(",") if a]
    user = S.get("ACCOUNT_USER", "")
    if user:
        info(f"Your account: {user}")
    if "apollo" in apps:
        nav = S.get("NAVIDROME_URL", "http://127.0.0.1:4533")
        code, page = http(nav + "/app/")
        if code == 200 and isinstance(page, str):
            if re.search(r'firstTime\\?"\s*:\s*true', page):
                fail("Music (Navidrome) has no account yet", "Run the setup again, or open Navidrome once and make the account: " + nav)
            else:
                ok("Music has its account")
        if password:
            code, j = http(nav + "/auth/login", "POST", {"username": user, "password": password})
            (ok if code == 200 else fail)(f"Signing in to music as {user}" + ("" if code == 200 else f" (said {code or 'nothing'})"),
                                          "The password may differ from your Mythstead one. Reset it in Navidrome: " + nav)
    if "phantasos" in apps:
        jf = S.get("JELLYFIN_URL", "http://127.0.0.1:8096")
        code, j = http(jf + "/System/Info/Public")
        if code == 200 and isinstance(j, dict):
            if not j.get("StartupWizardCompleted"):
                fail("Films (Jellyfin) has no account yet", "Run the setup again. It waits for Jellyfin to finish starting, then makes it")
            else:
                ok("Films has its account")
        try:
            key = open(os.path.join(SDIR, "jellyfin-key")).read().strip()
        except OSError:
            key = ""
        if not key:
            warn("Films has no key for the inbox (new films won't appear by themselves)", "Run the setup again")
        else:
            code, users = http(jf + "/Users", headers={"Authorization": f'MediaBrowser Client="Mythstead", Device="selftest", DeviceId="mythstead-selftest", Version="1", Token="{key}"'})
            if code == 200 and isinstance(users, list):
                names = [u.get("Name", "") for u in users]
                found = not user or user.lower() in (n.lower() for n in names)      # Jellyfin names aren't case-sensitive
                (ok if found else warn)("Films' key works" + ("" if found else f", but there's no user called {user} (there's {', '.join(names)})"))
            elif code in (401, 403):
                fail(f"Films' key doesn't work any more (said {code})", "Run the setup again to make a new one")
            else:
                warn(f"Couldn't check films' key: Jellyfin said {code or 'nothing'} (still starting?)", "Try again in a couple of minutes")
        if password:
            auth = 'MediaBrowser Client="Mythstead", Device="selftest", DeviceId="mythstead-selftest", Version="1"'
            code, _ = http(jf + "/Users/AuthenticateByName", "POST", {"Username": user, "Pw": password},
                           headers={"Authorization": auth})
            (ok if code == 200 else fail)(f"Signing in to films as {user}" + ("" if code == 200 else f" (said {code or 'nothing'})"),
                                          "Reset it in Jellyfin's dashboard: " + jf)
    if "clio" in apps:
        code, j = http("http://127.0.0.1:13378/status")
        if isinstance(j, dict):
            (ok if j.get("isInit") else fail)("Books has its account" if j.get("isInit") else "Books (Audiobookshelf) has no account yet",
                                              "Run:  mythstead add clio")
    if "hermes" in apps and DOCKER is None:
        info("Your Drive's setup wasn't checked (that needs your password: run the self-test in a terminal)")
    elif "hermes" in apps:
        rc, out = run(DOCKER + ["exec", "-u", "33", "hermes", "php", "occ", "status", "--output=json"], 30)
        try:
            st = json.loads(out[out.index("{"):])
            if st.get("installed") and not st.get("maintenance") and not st.get("needsDbUpgrade"):
                ok(f"Your Drive (Nextcloud {st.get('versionstring', '')}) is set up")
            else:
                fail("Your Drive isn't finished setting up" + (" (in maintenance mode)" if st.get("maintenance") else ""),
                     "Run the setup again and tick Hermes, or:  bash ~/mythstead/apps/hermes/setup.sh")
        except ValueError:
            if rc != 99 and BOOT_S < 900:
                warn("Couldn't ask your Drive how it is yet (still starting?)", "Run the self-test again in a few minutes")
            elif rc != 99:
                fail("Couldn't ask your Drive how it is", "See:  sudo docker logs --tail 40 hermes")
        if password:
            code, _ = http("http://127.0.0.1:8081/ocs/v1.php/cloud/user?format=json",
                           headers={"OCS-APIRequest": "true", "Authorization": "Basic " + __import__("base64").b64encode(f"{user}:{password}".encode()).decode()})
            (ok if code == 200 else warn)(f"Signing in to your Drive as {user}" + ("" if code == 200 else f" (said {code or 'nothing'})"),
                                          "If your Drive has its own password, that's fine. Forgotten it?  mythstead drive-password")


def check_filing(S):
    """A one-second test song goes through the same filing as real music, in a throwaway folder."""
    apps = [a for a in S.get("MYTHSTEAD_APPS", "").split(",") if a]
    if "apollo" not in apps:
        return
    head("Music filing")
    tidy = os.path.join(DEST, "apps/apollo/tidy-music.py")
    ff = shutil.which("ffmpeg")
    if not ff:
        fail("ffmpeg isn't installed, so songs can't be read or named", "Run:  sudo apt-get install -y ffmpeg")
        return
    tmp = tempfile.mkdtemp(prefix="mythstead-selftest-")
    try:
        inbox = os.path.join(tmp, "media/inbox"); os.makedirs(inbox)
        song = os.path.join(inbox, "track01.mp3")
        rc, out = run([ff, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                       "-metadata", "artist=Mythstead Selftest", "-metadata", "title=Test Tone", "-metadata", "album=Selftest",
                       "-metadata", "track=1", song], 30)
        if rc != 0:
            warn("Couldn't make a test song with ffmpeg: " + out.strip()[-120:])
            return
        old = time.time() - 600                                         # a new file counts as "still copying" for a while
        os.utime(song, (old, old))
        env = dict(os.environ, HOME=os.path.join(tmp, "home"))        # Lyra's own memory of your library isn't touched
        os.makedirs(env["HOME"])
        rc, out = run([sys.executable, tidy, "--media", os.path.join(tmp, "media"), "--quiet"], 120, env=env)
        filed = glob.glob(os.path.join(tmp, "media/music/Mythstead Selftest/*/*Test Tone*"))
        if filed:
            ok("A test song was named and filed into Artist › Album")
        else:
            fail("The test song wasn't filed: " + (out.strip().splitlines() or ["no message"])[-1][:160],
                 "Send ~/.mythstead/selftest-latest.txt to support")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    media = S.get("MEDIA_DIR", "")
    if media:
        ib = os.path.join(media, "inbox")
        if not os.path.isdir(ib):
            fail(f"There's no inbox folder ({ib})", f"Make it:  mkdir -p '{ib}'")
        elif not os.access(ib, os.W_OK):
            fail(f"You can't put files in the inbox ({ib})", f"Fix it:  sudo chown $USER '{ib}'")
        else:
            ok(f"The inbox takes new files ({ib})")


def check_backups(S):
    head("Backups")
    if not unit_exists("mythstead-backup.timer"):
        info("Backups aren't part of this install (add them with: mythstead backup-setup)")
        return
    (ok if systemd("mythstead-backup.timer") == "active" else fail)("Nightly backup timer is on" if systemd("mythstead-backup.timer") == "active"
                                                                    else "The nightly backup timer is off", "Turn it on:  sudo systemctl enable --now mythstead-backup.timer")
    try:
        d = json.load(open("/var/lib/mythstead-backup/status.json"))
    except (OSError, ValueError):
        warn("No backup has run yet", "Run one now:  mythstead backup")
        return
    if d.get("nowhere"):
        warn("Backups are on, but have nowhere to go yet", "Add a drive or a cloud: Olympus › Settings › Backups (or: mythstead backup-setup)")
        return
    fin = d.get("finished", "")
    age = None
    try:
        age = (time.time() - time.mktime(time.strptime(fin[:19], "%Y-%m-%dT%H:%M:%S"))) / 86400
    except ValueError:
        pass
    if not d.get("ok"):
        fail(f"The last backup ({fin[:16].replace('T', ' ')}) had a problem", "See what:  mythstead backup check")
    elif age is not None and age > 8:
        warn(f"The last good backup was {age:.0f} days ago", "Is the PC off at 3am? Run one now:  mythstead backup")
    else:
        ok(f"Last backup {fin[:16].replace('T', ' ')}, all fine")


def check_phone(S):
    head("Phone addresses (Tailscale)")
    rc, out = run(["tailscale", "status", "--json"], 10)
    try:
        st = json.loads(out)
    except ValueError:
        fail("Tailscale isn't running", "Start it:  sudo systemctl restart tailscaled   then:  sudo tailscale up")
        return
    if st.get("BackendState") != "Running":
        fail(f"Tailscale is {st.get('BackendState', 'off')}", "Sign in again:  sudo tailscale up")
        return
    me = st.get("Self") or {}
    host = (me.get("DNSName") or "").rstrip(".")
    ips = [i for i in me.get("TailscaleIPs") or [] if "." in i]
    ok(f"Tailscale is on: {host}")
    exp = me.get("KeyExpiry")
    if exp and not me.get("KeyExpiryDisabled", False):
        try:
            days = (time.mktime(time.strptime(exp[:19], "%Y-%m-%dT%H:%M:%S")) - time.time()) / 86400
            if days < 14:
                warn(f"This PC's Tailscale sign-in runs out in {max(days, 0):.0f} days",
                     "In the Tailscale admin page, open this PC's ⋯ menu and choose Disable key expiry")
        except ValueError:
            pass
    if not st.get("CertDomains"):
        fail("Tailscale's HTTPS is off, so phone addresses can't work",
             "Open https://login.tailscale.com/admin/dns, under HTTPS Certificates click Enable, then:  mythstead fix")
        return
    rc, out = run(["tailscale", "serve", "status", "--json"], 10)
    try:
        served = sorted(int(p) for p in (json.loads(out) or {}).get("TCP", {}))
    except (ValueError, TypeError):
        served = []
    if not served:
        fail("No phone addresses are set up", "Run:  mythstead fix")
        return
    ctx = ssl.create_default_context()
    bad = []
    for port in served:
        # connect to this PC's own Tailscale address (some systems, like Windows' WSL, can't look up .ts.net names)
        try:
            with socket.create_connection((ips[0] if ips else host, port), timeout=8) as raw:
                with ctx.wrap_socket(raw, server_hostname=host) as s:
                    s.sendall(f"GET / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
                    line = s.recv(64).decode(errors="replace")
            code = int(line.split()[1]) if line.startswith("HTTP/") else 0
            if not 0 < code < 500:
                bad.append(f"{port} (error {code})")
        except ssl.SSLError as e:
            bad.append(f"{port} (certificate: {getattr(e, 'reason', e)})")
        except OSError as e:
            bad.append(f"{port} ({e.__class__.__name__})")
    if bad and BOOT_S < 900:
        warn(f"{len(bad)} of {len(served)} phone addresses don't open yet: {', '.join(bad)}", "Their apps are probably still starting. Run the self-test again in a few minutes")
    elif bad:
        fail(f"{len(bad)} of {len(served)} phone addresses don't open: {', '.join(bad)}", "Run:  mythstead fix   (Tailscale can take a few minutes after setup)")
    else:
        ok(f"All {len(served)} phone addresses open with a valid certificate")
    oly = S.get("PORT_OLYMPUS") or "8097"
    code, j = http(f"http://127.0.0.1:{oly}/api/phone", timeout=20)
    if isinstance(j, dict) and j.get("missing"):
        warn("Olympus says these have no phone address yet: " + ", ".join(m.get("name", m.get("key", "?")) for m in j["missing"]),
             "Run:  mythstead fix")
    # Aegis switching itself on and off for your devices needs its Tailscale key: if that key stops working, this PC
    # can't take itself off your devices' DNS when it shuts down, and phones lose the internet while it's off
    if os.path.exists("/etc/systemd/system/aegis-switch.service") and run(["systemctl", "is-enabled", "aegis-switch"], 10)[1].strip() == "enabled":
        rc, out = run(["sudo", "-n", "/usr/local/bin/aegis-switch", "status"], 30)
        if rc == 0 and '"listed"' in out:
            ok("Aegis can switch your devices over by itself (its Tailscale key works)")
        elif re.search(r"\b40[13]\b|invalid|unauthori", out, re.I):
            fail("Aegis's Tailscale key doesn't work any more, so this PC can't take itself off your devices' DNS when it's off",
                 "Give it a new key:  mythstead aegis-switch   (or stop it switching:  sudo systemctl disable --now aegis-switch aegis-switch-check.timer)")
        elif "password is required" not in out:
            last = out.strip().splitlines()[-1][:120] if out.strip() else "no answer"
            warn(f"Couldn't ask Tailscale whether Aegis is switched on: {last}", "Run the self-test again in a few minutes")


def check_background(S):
    head("Background jobs")
    timers = ["iris-scan.timer", "mythstead-update.timer"]
    if not is_wsl():
        timers += ["argus-health.timer", "talos-check.timer"]
    off = [t for t in timers if unit_exists(t) and systemd(t) != "active"]
    missing = [t for t in timers if not unit_exists(t)]
    if off or missing:
        warn("Not running: " + ", ".join(off + missing), "Run the setup again (it keeps your settings and data)")
    else:
        ok("Network check, app updates" + ("" if is_wsl() else ", drive health and security check") + " are scheduled")
    wh = S.get("WIN_HEALTH")
    if is_wsl() and wh:
        stale = []
        for f, mins in (("perf.json", 5), ("drives.json", 70), ("network.json", 20)):
            p = os.path.join(wh, f)
            if not os.path.exists(p) or time.time() - os.path.getmtime(p) > mins * 60:
                stale.append(f.split(".")[0])
        if stale:
            warn("Windows' health readings are missing or old: " + ", ".join(stale),
                 "In Windows, run Mythstead Setup from the Start menu (it reinstalls the Mythstead Health task)")
        else:
            ok("Windows sends this PC's health (CPU, drives, network) to Olympus")
    oly = S.get("PORT_OLYMPUS") or "8097"
    code, j = http(f"http://127.0.0.1:{oly}/api/health", timeout=15)
    if isinstance(j, dict):
        probs = j.get("problems") or []
        for p in probs:
            warn(f"Olympus: {p.get('title')}: {p.get('message')}")
        if not probs:
            ok("Olympus sees no problems with this PC")


KNOWN = {18554, 18555, 22, 53, 68, 80, 443, 631, 5353, 7359, 1900, 41641, 2283, 2586, 8091, 3000, 3080, 3333, 4533, 5006, 5432, 6379, 7011, 7798,
         8010, 8079, 8081, 8090, 8092, 8093, 8094, 8095, 8096, 8097, 8098, 8099, 8123, 8222, 10000, 13378}


def check_ports(S):
    head("Open ports")
    known = set(KNOWN)
    for k, v in S.items():
        if k.startswith("PORT_") and v.isdigit():
            known.add(int(v))
    rc, out = run(["ss", "-Hltn"], 5)
    wide = set()
    for l in out.splitlines():
        parts = l.split()
        if len(parts) < 4:
            continue
        addr = parts[3]
        hostpart, _, port = addr.rpartition(":")
        if hostpart in ("0.0.0.0", "*", "[::]") and port.isdigit():
            wide.add(int(port))
    odd = sorted(p for p in wide if p not in known)
    OTHERS = {11434: "Ollama, AI models", 57621: "Spotify", 1716: "KDE Connect", 27036: "Steam", 27040: "Steam",
              32400: "Plex", 8384: "Syncthing", 22000: "Syncthing", 3389: "Remote Desktop", 5900: "screen sharing (VNC)"}
    if odd:
        warn(f"Open to the home network, and not one of Mythstead's: {', '.join(f'{p} ({OTHERS[p]})' if p in OTHERS else str(p) for p in odd)}",
             "Probably another program of yours. See which:  sudo ss -ltnp | grep -E ':(" + "|".join(map(str, odd)) + ") '")
    else:
        ok("Only Mythstead's own ports are open")
    if not is_wsl():
        rc, out = run(["sudo", "-n", "ufw", "status"], 10)
        if rc == 0:
            (ok if "Status: active" in out else warn)("Firewall is on" if "Status: active" in out else "The firewall (ufw) is off",
                                                      "Olympus › Talos shows the one command to turn it on safely")


def main():
    global JSON
    JSON = "--json" in sys.argv
    if not os.path.exists(SETTINGS):
        print("Mythstead isn't installed for this user (no ~/.mythstead/settings.env)."); return 1
    S = read_env(SETTINGS)
    password = os.environ.get("MYTHSTEAD_PASS", "")
    if "--signin" in sys.argv and not password and sys.stdin.isatty():
        password = getpass.getpass(f"  Your Mythstead password (for {S.get('ACCOUNT_USER', 'your account')}; hidden, not saved): ")
    started = time.time()
    if not JSON:
        print(f"\033[38;2;224;128;95m\033[1mMythstead self-test\033[0m  ({time.strftime('%d %b %Y %H:%M')})")
    # Looking inside the apps needs Docker: without the docker group (until you log out and in once) that means sudo,
    # so ask for the password once rather than skip those checks or report them as broken
    global DOCKER
    DOCKER = pick_docker()
    if DOCKER is None and sys.stdin.isatty() and not JSON:
        print("  A few checks look inside the apps, which needs your password (it isn't saved).")
        subprocess.run(["sudo", "-v"])
        DOCKER = pick_docker()
    for fn in (check_system, check_apps, lambda s: check_accounts(s, password), check_filing, check_backups,
               check_phone, check_background, check_ports):
        try:
            fn(S)
        except Exception as e:                  # a check that breaks is reported, the rest still run
            fail(f"This check stopped unexpectedly: {e.__class__.__name__}: {e}")
    fails = [r for r in results if r["level"] == "fail"]
    warns = [r for r in results if r["level"] == "warn"]
    report = [f"Mythstead self-test {time.strftime('%Y-%m-%d %H:%M')}  ({time.time() - started:.0f} s)"]
    sec = None
    for r in results:
        if r["section"] != sec:
            sec = r["section"]; report.append(f"\n{sec}")
        report.append(f"  {dict(ok='OK  ', warn='WARN', fail='FAIL', info='    ')[r['level']]} {r['text']}" + (f"\n         fix: {r['fix']}" if r["fix"] and r["level"] != "ok" else ""))
    try:
        os.makedirs(SDIR, exist_ok=True)
        with open(os.path.join(SDIR, "selftest-latest.txt"), "w") as f:
            f.write("\n".join(report) + "\n")
    except OSError:
        pass
    if JSON:
        print(json.dumps({"results": results, "fails": len(fails), "warnings": len(warns)}, indent=1))
    else:
        print()
        if fails:
            print(f"\033[31m✗ {len(fails)} problem{'s' if len(fails) != 1 else ''}\033[0m, {len(warns)} warning{'s' if len(warns) != 1 else ''}. "
                  "The → lines say what to do.")
        elif warns:
            print(f"\033[33m⚠ Everything works, with {len(warns)} warning{'s' if len(warns) != 1 else ''}.\033[0m")
        else:
            print("\033[32m✓ Everything works.\033[0m")
        print("  Saved in ~/.mythstead/selftest-latest.txt. Need help? Run  mythstead report  and send support the file it makes.")
    return 1 if fails else (2 if warns else 0)


try:
    BOOT_S = int(float(open("/proc/uptime").read().split()[0]))
except (OSError, ValueError):
    BOOT_S = 10 ** 6
JSON = False
DOCKER = None
if __name__ == "__main__":
    sys.exit(main())

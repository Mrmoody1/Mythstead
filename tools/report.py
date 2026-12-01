#!/usr/bin/env python3
"""mythstead report: one file with everything support needs to help, and nothing private.

    mythstead report                 (after setup)
    python3 tools/report.py          (from the unzipped folder, if setup stopped before it finished)

It runs the self-test, then collects: Mythstead's version, this PC (system, memory, disks), which apps are
running, Tailscale's state (not your devices), and the end of the setup and update logs. Passwords, keys,
tokens, email addresses and your Tailscale network's name are taken out before anything is saved.
The first block is the same shape in every report, so reports can be sorted and matched to fixes.
"""
import glob, json, os, platform, re, shutil, subprocess, sys, time

HOME = os.path.expanduser("~")
SDIR = os.path.join(HOME, ".mythstead")
SETTINGS = os.path.join(SDIR, "settings.env")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                      # the Mythstead folder this script came from
REPORT_FORMAT = 1


def run(cmd, timeout=30):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 99, str(e)


def read_env(path):
    out = {}
    try:
        for line in open(path, errors="replace"):
            m = re.match(r'^([A-Z_][A-Z0-9_]*)=(.*)$', line.strip())
            if m:
                out[m.group(1)] = m.group(2).strip().strip('"')
    except OSError:
        pass
    return out


def tail(path, n):
    try:
        with open(path, errors="replace") as f:
            return "".join(f.readlines()[-n:]).rstrip() or "(empty)"
    except OSError:
        return "(not there)"


def is_wsl():
    try:
        return "microsoft" in open("/proc/sys/kernel/osrelease").read().lower()
    except OSError:
        return False


def windows_path(ps_expr):
    """A Windows folder (from PowerShell), as a path this Linux can use; '' if it can't be found."""
    rc, out = run(["powershell.exe", "-NoProfile", "-Command", ps_expr], 30)
    win = out.strip().splitlines()[-1].strip() if rc == 0 and out.strip() else ""
    if not win:
        return ""
    rc, lin = run(["wslpath", "-u", win], 10)
    return lin.strip() if rc == 0 else ""


def os_name():
    try:
        for line in open("/etc/os-release"):
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return platform.platform()


def scrub(text, secrets, keep_email=""):
    """Take out anything private. Applied to the whole report just before it's saved."""
    for s in sorted({s for s in secrets if s and len(s) >= 6}, key=len, reverse=True):
        text = text.replace(s, "[removed]")
    text = re.sub(r"\b[A-Z0-9]{5}(?:-[A-Z0-9]{5}){4}\b", "[removed: backup password]", text)
    text = re.sub(r"(?i)\b(password|passwd|token|secret|api[_-]?key|client[_-]?secret|authorization)\b([\"']?\s*[:=]\s*[\"']?)([^\s\"',}]+)",
                  lambda m: m.group(1) + m.group(2) + "[removed]", text)
    text = re.sub(r"(?<!sha256:)\b[0-9a-fA-F]{32,}\b", "[removed]", text)
    text = re.sub(r"(?<![\w/.:-])[A-Za-z0-9_\-]{40,}(?![\w/.-])", "[removed]", text)
    text = re.sub(r"\btail[0-9a-z]{4,}\.ts\.net\b", "your-tailnet.ts.net", text)
    text = re.sub(r"\bmythstead-[0-9a-f]{12}\b", "mythstead-[phone-alerts-topic]", text)
    text = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", lambda m: m.group(0) if m.group(0) == keep_email else "[email]", text)
    return text


def main():
    S = read_env(SETTINGS)
    conf = read_env(os.path.join(ROOT, "mythstead.conf"))
    support = S.get("SUPPORT_EMAIL") or conf.get("SUPPORT_EMAIL", "")
    dest = os.path.join(HOME, "mythstead")
    print("\033[38;2;224;128;95m\033[1mMythstead report\033[0m  (a minute or so)")

    # a few logs and the apps' state need admin rights: ask once, the same as the self-test
    if run(["sudo", "-n", "true"])[0] != 0 and sys.stdin.isatty():
        print("  It reads a few system logs, which needs your password (it isn't saved, and it isn't in the report).")
        subprocess.run(["sudo", "-v"])
    sudo = run(["sudo", "-n", "true"])[0] == 0

    # 1. a fresh self-test (it saves its own plain-text report)
    selftest = next((p for p in (os.path.join(dest, "tools", "selftest.py"), os.path.join(HERE, "selftest.py")) if os.path.exists(p)), "")
    st_rc = None
    if selftest and os.path.exists(SETTINGS):
        print("  · Running the self-test")
        st_rc, _ = run([sys.executable, selftest], 600)
    st_text = tail(os.path.join(SDIR, "selftest-latest.txt"), 400) if st_rc is not None else "(not run: Mythstead isn't set up on this PC yet)"
    fails = [l.strip()[5:] for l in st_text.splitlines() if l.strip().startswith("FAIL ")]
    warns = [l.strip()[5:] for l in st_text.splitlines() if l.strip().startswith("WARN ")]

    # 2. this PC
    print("  · Collecting versions, apps and logs")
    mem = ""
    try:
        kb = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo") if l.split(":")[0] in ("MemTotal", "MemAvailable")}
        mem = f"{kb['MemAvailable'] / 1048576:.1f} GB free of {kb['MemTotal'] / 1048576:.1f} GB"
    except (OSError, KeyError, ValueError, IndexError):
        pass
    cpu = ""
    try:
        cpu = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
    except (OSError, StopIteration):
        pass
    disks = []
    for label, path in (("system", "/"), ("media", S.get("MEDIA_DIR", "/srv/media"))):
        if os.path.exists(path):
            u = shutil.disk_usage(path)
            disks.append(f"{label} {u.free // 2**30} GB free of {u.total // 2**30} GB")
    up = ""
    try:
        up = f"{int(float(open('/proc/uptime').read().split()[0]) // 60)} min"
    except (OSError, ValueError):
        pass
    win = ""
    if is_wsl():
        rc, out = run(["powershell.exe", "-NoProfile", "-Command", "(Get-CimInstance Win32_OperatingSystem).Caption + ' ' + (Get-CimInstance Win32_OperatingSystem).Version"], 30)
        win = out.strip().splitlines()[-1] if rc == 0 and out.strip() else "Windows (version unknown)"
    apps = S.get("MYTHSTEAD_APPS", "")

    head = [
        f"MYTHSTEAD-REPORT {REPORT_FORMAT}",
        f"made: {time.strftime('%Y-%m-%d %H:%M %z')}",
        f"version: {S.get('MYTHSTEAD_VERSION') or conf.get('MYTHSTEAD_VERSION', '?')}",
        f"system: {(win + ' / WSL ' if win else '') + os_name()} ({platform.machine()}, kernel {platform.release()})",
        f"pc: {cpu or '?'}, {os.cpu_count() or '?'} cores, memory {mem or '?'}",
        f"disks: {'; '.join(disks) or '?'}",
        f"up for: {up or '?'}",
        f"apps: {apps or '(none set up)'}",
        f"selftest: {len(fails)} problem(s), {len(warns)} warning(s)" if st_rc is not None else "selftest: not run",
    ] + [f"problem: {f}" for f in fails[:12]]

    sections = [("About this report", "\n".join(head))]
    sections.append(("Self-test", st_text))

    # 3. the apps: services and containers
    units = ["olympus", "apollo", "phantasos", "navidrome", "jellyfin", "clio", "athena", "hermes", "chrysos", "echo", "echo-voice",
             "echo-kokoro", "AdGuardHome", "aegis-switch", "tailscaled", "docker"]
    rows, broken = [], []
    for u in units:
        rc, state = run(["systemctl", "is-active", u], 10)
        if state in ("inactive", "unknown") and run(["systemctl", "cat", u], 10)[0] != 0:
            continue                                        # not installed here
        rows.append(f"{u:<14} {state}")
        if state not in ("active",):
            broken.append(u)
    timers = run(["systemctl", "list-timers", "--all", "--no-pager"], 15)[1]
    rows.append("")
    rows += [l for l in timers.splitlines() if re.search(r"mythstead|argus|iris|talos|tidy|dump|chrysos-sync|aegis", l)]
    if sudo:
        rows.append("")
        rows.append(run(["sudo", "-n", "docker", "ps", "-a", "--format", "{{.Names}}\t{{.Status}}\t{{.Image}}"], 30)[1] or "(no containers)")
    sections.append(("Apps", "\n".join(rows)))

    # 4. why the ones that aren't running stopped
    if broken and sudo:
        why = []
        for u in broken[:6]:
            why.append(f"--- {u}")
            why.append(run(["sudo", "-n", "journalctl", "-u", u, "-n", "30", "--no-pager", "-o", "short-iso"], 30)[1])
        sections.append(("Apps that aren't running: their last messages", "\n".join(why)))

    # 5. Tailscale (how it is, not who's on it)
    rc, out = run(["tailscale", "status", "--json"], 15)
    ts = []
    try:
        d = json.loads(out)
        me = d.get("Self") or {}
        ts += [f"state: {d.get('BackendState')}", f"online: {me.get('Online')}", f"https certificates: {'yes' if d.get('CertDomains') else 'no'}",
               f"magicdns: {(d.get('CurrentTailnet') or {}).get('MagicDNSEnabled')}", f"other devices: {len(d.get('Peer') or {})}"]
    except ValueError:
        ts.append(f"not answering: {out[:200]}")
    ts.append("version: " + (run(["tailscale", "version"], 10)[1].splitlines() or ["?"])[0])
    rc, out = run(["tailscale", "serve", "status"], 15)
    ts += ["", "phone addresses:", out[:3000] or "(none)"]
    sections.append(("Tailscale", "\n".join(ts)))

    # 6. the logs
    sections.append(("Setup log (the end)", tail(os.path.join(SDIR, "install.log"), 150)))
    sections.append(("Update log (the end)", tail(os.path.join(SDIR, "update.log"), 100)))
    if is_wsl():
        local = windows_path("$env:LOCALAPPDATA")
        if local:
            sections.append(("Windows setup log (the end)", tail(os.path.join(local, "Mythstead", "setup.log"), 120)))

    # 7. versions of the parts underneath
    parts = []
    for name, cmd in (("docker", ["docker", "--version"]), ("python", [sys.executable, "--version"]),
                      ("navidrome", ["navidrome", "--version"]), ("restic", ["/usr/local/bin/restic", "version"])):
        rc, out = run(cmd, 15)
        if rc == 0 and out:
            parts.append(f"{name}: {out.splitlines()[0]}")
    rc, out = run(["dpkg-query", "-W", "-f", "${Package} ${Version}\n", "jellyfin-server", "tailscale"], 15)
    parts += [l for l in out.splitlines() if l and "no packages" not in l]
    sections.append(("Versions underneath", "\n".join(parts) or "(none found)"))

    # put it together, take out anything private, save it
    secrets = []
    for path in (os.path.join(SDIR, "jellyfin-key"),):
        try:
            secrets.append(open(path).read().strip())
        except OSError:
            pass
    try:
        a = json.load(open(os.path.join(SDIR, "aegis.json")))
        secrets.append(a.get("password", ""))
    except (OSError, ValueError):
        pass
    if sudo:
        secrets.append(run(["sudo", "-n", "cat", "/etc/mythstead-backup/restic-pass"], 10)[1])
    secrets += [S.get("NTFY_TOKEN", ""), S.get("NTFY_TOPIC", "")]
    body = [f"Mythstead report. Passwords, keys, tokens, email addresses and your Tailscale network's name have been taken out.",
            f"Have a look before sending if you like. Send it to {support or 'support'} with what you were doing and what happened.", ""]
    for title, text in sections:
        body += ["", "=" * 8 + f" {title} " + "=" * max(4, 60 - len(title)), text]
    report = scrub("\n".join(body) + "\n", secrets, keep_email=support)

    name = f"mythstead-report-{time.strftime('%Y%m%d-%H%M')}.txt"
    path = os.path.join(HOME, name)
    with open(path, "w") as f:
        f.write(report)
    os.chmod(path, 0o600)
    extra = ""
    if is_wsl():                                         # where a Windows email can attach it from
        desk = windows_path("[Environment]::GetFolderPath('Desktop')")
        if desk and os.path.isdir(desk):
            try:
                shutil.copy(path, os.path.join(desk, name)); extra = f"\n  It's on your Windows Desktop too: {name}"
            except OSError:
                pass
    print(f"\n\033[32m✓\033[0m Report made: {path.replace(HOME, '~')}{extra}")
    print("  Passwords, keys and your Tailscale network's name are taken out. Have a look before sending if you like.")
    if support:
        print(f"  Email it to {support}, subject \"Mythstead problem: <a few words>\", saying what you were doing and what happened.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

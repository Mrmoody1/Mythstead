#!/usr/bin/env python3
"""talos-check: a security check-up of this PC for Olympus's Talos page. Runs as root, every 6 hours or when asked.

Looks only: it never changes anything. Writes /var/lib/talos/report.json:
the firewall, which programs accept connections and who can reach them, failed log-in attempts,
SSH settings, startup items that don't come from a normal package, pending security updates,
automatic updates, Secure Boot and disk encryption.
"""
import glob, json, os, pwd, re, subprocess, sys, time

OUT = os.environ.get("TALOS_OUT", "/var/lib/talos")
OURS = re.compile(r"^(olympus|apollo|theia|phantasos|argus-health|iris-scan|olympus-update|mythstead-update|homelab-backup|mythstead-backup|aegis-switch|"
                  r"theia-tidy|phantasos-tidy|apollo-tidy|clio-tidy|athena-dump|hermes-dump|talos-check|AdGuardHome|chrysos-sync|plutus-sync|mythstead-ntfy|"
                  r"clio|chrysos|athena|hermes|echo|echo-voice|echo-kokoro|navidrome|ntfy|mythstead-[a-z-]+|iris-[a-z-]+|kronos[a-z-]*)[.-]")
KNOWN_PORTS = {"jellyfin": "Jellyfin, the film library behind Phantasos", "navidrome": "Navidrome, the music library behind Apollo",
               "sshd": "SSH: logging in to this PC from another computer", "avahi-daemon": "Device discovery on your home network (normal)",
               "cupsd": "Printing", "AdGuardHome": "Aegis (ad blocking)", "tailscaled": "Tailscale", "dnsmasq": "Virtual machines' network (libvirt)",
               "docker-proxy": "An app running in Docker", "kdeconnectd": "KDE Connect (phone link)", "steam": "Steam", "spotify": "Spotify (finding speakers)",
               "rpcbind": "Network file sharing (NFS)", "smbd": "Windows file sharing (Samba)", "nmbd": "Windows file sharing (Samba)",
               "systemd-resolve": "This PC's own name lookups", "chronyd": "Clock sync", "dhclient": "Getting an address from the router", "systemd-network": "Getting an address from the router",
               "systemd-networkd": "Getting an address from the router", "NetworkManager": "Networking",
               "python3": "An Olympus app", "ollama": "AI models (Ollama)", "go2rtc": "Hestia's camera streaming (part of Home Assistant)",
               "hass": "Hestia (Home Assistant)", "home-assistant": "Hestia (Home Assistant)", "nextcloud": "Hermes (Nextcloud)", "node": "A web app", "syncthing": "Syncthing", "minidlnad": "Media sharing to TVs (DLNA)"}


def run(cmd, timeout=30):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def check(key, level, title, detail, fix=""):
    return {"key": key, "level": level, "title": title, "detail": detail, "fix": fix}


def home_subnet():
    """The home network this PC is on (e.g. 192.168.0.0/24), from the interface the default route uses."""
    import ipaddress
    dev = (re.search(r"\bdev (\S+)", run(["ip", "-4", "route", "show", "default"])) or [None, ""])[1]
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+/\d+)", run(["ip", "-4", "-o", "addr", "show", "dev", dev])) if dev else None
    try:
        return str(ipaddress.ip_interface(m.group(1)).network) if m else ""
    except ValueError:
        return ""


def listening_tcp(port):
    return bool(re.search(rf"[:\]]{port}\s", run(["ss", "-tlnH"])))


def firewall_on_cmd(install=False):
    """Turn the firewall on without cutting off what needs the home network: SSH (if it's on) and Hestia's smart home devices."""
    net = home_subnet()
    steps = ["sudo apt install -y ufw"] if install else []
    if net:
        if listening_tcp(22):
            steps.append(f"sudo ufw allow from {net} to any port 22 proto tcp")
        if listening_tcp(8123):
            steps.append(f"sudo ufw allow from {net} to any port 8123 proto tcp")
    steps += ["sudo ufw default deny incoming", "sudo ufw allow in on tailscale0", "sudo ufw enable"]
    return " && ".join(steps)


def firewall():
    out = run(["ufw", "status", "verbose"])
    if not out:
        return {"on": False, "installed": False, "allowed": []}, check("firewall", "warn", "No firewall is installed",
               "Nothing filters connections from your home network to this PC.", firewall_on_cmd(install=True))
    on = "Status: active" in out
    deny = bool(re.search(r"Default: deny \(incoming\)", out)) or bool(re.search(r"Default: reject \(incoming\)", out))
    allowed = []
    for line in out.splitlines():
        m = re.match(r"(.+?)\s+ALLOW IN\s+(.+)", line.strip())
        if m:
            allowed.append({"what": m.group(1), "from": m.group(2).strip()})
    fw = {"on": on, "installed": True, "denyIn": deny, "allowed": allowed}
    if not on:
        return fw, check("firewall", "warn", "The firewall is off", "Any device on your home network can connect to anything this PC offers.",
                         firewall_on_cmd())
    if not deny:
        return fw, check("firewall", "warn", "The firewall lets connections in by default", "It's on, but it only blocks what's listed.", "sudo ufw default deny incoming")
    return fw, check("firewall", "ok", "The firewall is on", f"It blocks connections from your home network unless allowed ({len(allowed)} rule{'s' if len(allowed) != 1 else ''}).")


def ufw_allows(port, proto, fw):
    for r in fw.get("allowed", []):
        w = r["what"]
        if w in (str(port), f"{port}/{proto}") or (r["from"].startswith("Anywhere") and w.split("/")[0] == str(port)):
            if "on tailscale0" in r["from"] or "on tailscale0" in w:
                continue
            return True
    return False


def ports(fw):
    out = run(["ss", "-tulpnH"])
    seen, rows = set(), []
    for line in out.splitlines():
        p = line.split()
        if len(p) < 5:
            continue
        proto, local = p[0], p[4]
        m = re.match(r"(.*):(\d+)$", local)
        if not m:
            continue
        addr, port = m.group(1).strip("[]"), int(m.group(2))
        if proto == "udp" and port >= 32768:
            continue                                   # temporary sockets, not services
        prog = (re.search(r'users:\(\("([^"]+)"', line) or [None, "?"])[1]
        if (proto, port, prog) in seen:
            continue
        seen.add((proto, port, prog))
        if addr in ("127.0.0.1", "::1") or addr.startswith("127.") or addr.endswith("%lo"):
            reach = "this PC"
        elif addr.startswith("100.") or addr.lower().startswith("fd7a:115c:a1e0"):
            reach = "Tailscale"
        elif addr.startswith("192.168.122.") or addr.startswith("172.17.") or addr.startswith("172.18."):
            reach = "virtual"
        else:
            reach = "network-open" if (not fw.get("on") or not fw.get("denyIn") or ufw_allows(port, proto, fw)) else "network-blocked"
        rows.append({"proto": proto, "port": port, "addr": addr, "program": prog, "reach": reach, "what": KNOWN_PORTS.get(prog, "")})
    rows.sort(key=lambda r: (["network-open", "network-blocked", "Tailscale", "virtual", "this PC"].index(r["reach"]), r["port"]))
    odd = [r for r in rows if r["reach"] == "network-open" and not r["what"]]
    if odd:
        c = check("ports", "warn", f"{len(odd)} unrecognised program{'s' if len(odd) != 1 else ''} open to your home network",
                  ", ".join(f"{r['program']} on port {r['port']}" for r in odd[:5]) + ". If you don't know what it is, it's worth looking into.",
                  "Close it, or block it:  sudo ufw deny <port>")
    elif [r for r in rows if r["reach"] == "network-blocked" and not r["what"]]:
        hid = [r for r in rows if r["reach"] == "network-blocked" and not r["what"]]
        c = check("ports", "info", f"{len(hid)} unrecognised program{'s are' if len(hid) != 1 else ' is'} listening, but the firewall blocks {'them' if len(hid) != 1 else 'it'}",
                  ", ".join(f"{r['program']} on port {r['port']}" for r in hid[:5]) + ". Nothing on your network can reach it; worth knowing what it is anyway.")
    else:
        n = len([r for r in rows if r["reach"] == "network-open"])
        c = check("ports", "ok", "Nothing unexpected is open to your network",
                  f"{n} known program{'s are' if n != 1 else ' is'} reachable from your home network; everything else is limited to this PC or your Tailscale devices." if n else
                  "Everything listening is limited to this PC or your Tailscale devices.")
    return rows, c


def logins():
    since = "-7d"
    j = run(["journalctl", "--since", "7 days ago", "-o", "short-iso", "--no-pager", "-q", "-g", "authentication failure|Failed password|Invalid user"], timeout=60)
    by = {"ssh": 0, "sudo": 0, "desktop": 0, "other": 0}
    ips = {}
    last24 = 0; cut = time.time() - 86400
    for line in j.splitlines():
        svc = "ssh" if "sshd" in line else "sudo" if "sudo" in line else "desktop" if re.search(r"lightdm|gdm|cinnamon-screensaver|gnome-screensaver|polkit|login\[", line) else "other"
        by[svc] += 1
        ip = re.search(r"from (\d+\.\d+\.\d+\.\d+)", line)
        if ip:
            ips[ip.group(1)] = ips.get(ip.group(1), 0) + 1
        try:
            if time.mktime(time.strptime(line[:19], "%Y-%m-%dT%H:%M:%S")) >= cut:
                last24 += 1
        except ValueError:
            pass
    total = sum(by.values())
    info = {"week": total, "day": last24, "by": by, "fromIPs": sorted(ips.items(), key=lambda x: -x[1])[:5]}
    if by["ssh"] >= 20:
        c = check("logins", "bad", f"{by['ssh']} failed SSH log-ins this week", "Something is trying to guess its way in over SSH" + (f", mostly from {info['fromIPs'][0][0]}" if ips else "") + ".",
                  "Turn off SSH if you don't use it (sudo systemctl disable --now ssh), or allow keys only")
    elif total >= 10:
        c = check("logins", "warn", f"{total} failed log-ins this week", "Mostly mistyped passwords is normal; lots in a row you didn't make isn't.", "")
    else:
        c = check("logins", "ok", "No signs of anyone trying to get in", f"{total} failed log-in{'s' if total != 1 else ''} this week, which is normal (typos).")
    return info, c


def ssh():
    if not run(["ss", "-tlnpH", "sport", "=", ":22"]).strip():
        return check("ssh", "ok", "SSH is off", "Nobody can log in to this PC from another computer.")
    cfg = run(["sshd", "-T"]).lower()
    pw = "passwordauthentication yes" in cfg; root = "permitrootlogin yes" in cfg
    if root:
        return check("ssh", "bad", "SSH lets root log in with a password", "That's the account attackers try first.", "Set PermitRootLogin no in /etc/ssh/sshd_config")
    if pw:
        return check("ssh", "warn", "SSH is on and accepts passwords", "Fine on a home network behind the firewall; keys are safer.", "Use keys, then set PasswordAuthentication no")
    return check("ssh", "ok", "SSH is on, keys only", "Passwords can't be guessed over SSH.")


def startup():
    lst = run(["systemctl", "list-unit-files", "--type=service", "--state=enabled", "--no-legend"]).split("\n")
    names = [l.split()[0] for l in lst if l.strip()]
    paths = {}
    for n in names:
        fp = run(["systemctl", "show", "-p", "FragmentPath", "--value", n]).strip()
        if fp:
            paths[n] = fp
    owned = set()
    if paths:
        out = run(["dpkg", "-S"] + list(set(paths.values())), timeout=60)
        for line in out.splitlines():
            if ": " in line:
                owned.update(x.strip() for x in line.split(": ", 1)[1].split(","))
    odd = [{"name": n, "path": p, "kind": "service"} for n, p in paths.items() if p not in owned and not OURS.match(n) and not p.startswith("/usr/lib/systemd/")]
    for u in pwd.getpwall():
        if u.pw_uid >= 1000 and os.path.isdir(u.pw_dir):
            for f in glob.glob(os.path.join(u.pw_dir, ".config/autostart/*.desktop")):
                try:
                    txt = open(f, errors="replace").read()
                except OSError:
                    continue
                if "Hidden=true" in txt:
                    continue
                name = (re.search(r"^Name=(.+)$", txt, re.M) or [None, os.path.basename(f)])[1]
                cmd = (re.search(r"^Exec=(.+)$", txt, re.M) or [None, ""])[1]
                odd.append({"name": name, "path": f, "kind": "app", "cmd": cmd[:120], "user": u.pw_name})
        cron = run(["crontab", "-l", "-u", u.pw_name]) if u.pw_uid >= 1000 or u.pw_uid == 0 else ""
        for line in cron.splitlines():
            if line.strip() and not line.strip().startswith("#"):
                odd.append({"name": "Scheduled command", "path": f"crontab ({u.pw_name})", "kind": "cron", "cmd": line.strip()[:120], "user": u.pw_name})
    svc = [o for o in odd if o["kind"] == "service"]
    c = (check("startup", "warn", f"{len(svc)} startup service{'s' if len(svc) != 1 else ''} not from a normal package", ", ".join(o["name"] for o in svc[:5]) + ". Most are fine (things you installed by hand); check any you don't recognise.")
         if svc else check("startup", "ok", "Startup services all come from normal packages or Olympus", f"{len(odd)} startup app{'s' if len(odd) != 1 else ''} and scheduled command{'s' if len(odd) != 1 else ''} listed below for you to glance over." if odd else "Nothing unusual starts with the PC."))
    return odd, c


def updates():
    sim = run(["apt-get", "-s", "-o", "Debug::NoLocking=1", "upgrade"], timeout=120)
    inst = [l for l in sim.splitlines() if l.startswith("Inst ")]
    sec = [l for l in inst if re.search(r"-security|Security", l)]
    auto = False
    for f in glob.glob("/etc/apt/apt.conf.d/*auto-upgrades*") + glob.glob("/etc/apt/apt.conf.d/*unattended*"):
        try:
            if re.search(r'Unattended-Upgrade\s+"1"', open(f).read()):
                auto = True
        except OSError:
            pass
    info = {"waiting": len(inst), "security": len(sec), "auto": auto}
    if sec:
        c = check("updates", "warn", f"{len(sec)} security update{'s' if len(sec) != 1 else ''} waiting", "They fix known holes. The Update Manager installs them.",
                  "Open Update Manager, or: sudo apt update && sudo apt upgrade")
    elif not auto:
        c = check("updates", "info", "Security updates aren't automatic", f"{len(inst)} update{'s' if len(inst) != 1 else ''} waiting. Turning on automatic security updates keeps holes closed without you thinking about it.",
                  "sudo apt install unattended-upgrades && sudo dpkg-reconfigure -plow unattended-upgrades")
    else:
        c = check("updates", "ok", "Security updates install automatically", f"{len(inst)} other update{'s' if len(inst) != 1 else ''} waiting.")
    return info, c


def boot_and_disk():
    sb = run(["mokutil", "--sb-state"])
    secure = "enabled" in sb.lower() if sb else None
    enc = "crypt" in run(["lsblk", "-no", "TYPE"])
    cs = []
    cs.append(check("secureboot", "ok" if secure else "info", "Secure Boot is on" if secure else "Secure Boot is off" if secure is False else "Secure Boot: couldn't tell",
                    "The PC only starts software it trusts." if secure else "Fine for most homes; it guards against tampering at start-up."))
    cs.append(check("encryption", "ok" if enc else "info", "The disk is encrypted" if enc else "The disk isn't encrypted",
                    "If the PC were stolen, nobody could read it without the password." if enc else "Fine for a PC that stays at home. A stolen PC's files could be read, so your backups and passwords matter more."))
    return cs


def main():
    os.makedirs(OUT, exist_ok=True); os.chmod(OUT, 0o755)
    fw, c_fw = firewall()
    pr, c_ports = ports(fw)
    lg, c_log = logins()
    c_ssh = ssh()
    st, c_st = startup()
    up, c_up = updates()
    checks = [c_fw, c_ports, c_log, c_ssh, c_up, c_st] + boot_and_disk()
    rep = {"at": time.time(), "checks": checks, "ports": pr, "firewall": fw, "logins": lg, "startup": st, "updates": up}
    with open(os.path.join(OUT, "report.json.tmp"), "w") as f:
        json.dump(rep, f)
    os.replace(os.path.join(OUT, "report.json.tmp"), os.path.join(OUT, "report.json"))
    os.chmod(os.path.join(OUT, "report.json"), 0o644)
    print(json.dumps({"ok": True, "at": rep["at"]}))


if __name__ == "__main__":
    main()

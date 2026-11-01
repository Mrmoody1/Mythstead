#!/usr/bin/env python3
"""iris-scan: checks your home network for Olympus's Iris page, every 5 minutes.

For each link in the chain  this PC → router → your provider → the internet  it measures the delay
and dropped packets, times how long a website name takes to look up, notes how this PC is connected,
and lists the devices on your home network. Runs as root (listing devices needs it).
Writes /var/lib/iris/now.json and adds a line to /var/lib/iris/history/<date>.jsonl (kept 14 days).
It only sends a few small pings and lookups: no speed test here (Olympus does those, every 6 hours).
"""
import glob, ipaddress, json, os, random, re, socket, subprocess, sys, time

OUT = os.environ.get("IRIS_OUT", "/var/lib/iris")
TARGETS = [("internet", "1.1.1.1"), ("internet2", "8.8.8.8")]


def run(cmd, timeout=20):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def ping(host, count=5):
    """{'ms': average delay, 'loss': 0..100} or None if ping isn't available."""
    out = run(["ping", "-n", "-q", "-c", str(count), "-i", "0.2", "-W", "1", host], timeout=count + 5)
    m = re.search(r"(\d+(?:\.\d+)?)% packet loss", out)
    if not m:
        return {"ms": None, "loss": 100.0}
    a = re.search(r"= [\d.]+/([\d.]+)/", out)
    return {"ms": round(float(a.group(1)), 1) if a else None, "loss": float(m.group(1))}


def default_route():
    out = run(["ip", "-4", "route", "show", "default"])
    m = re.search(r"default via (\S+) dev (\S+)", out)
    return (m.group(1), m.group(2)) if m else (None, None)


def my_ip(dev):
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/", run(["ip", "-4", "addr", "show", "dev", dev])) if dev else None
    return m.group(1) if m else None


def link(dev):
    info = {"dev": dev, "wifi": os.path.exists(f"/sys/class/net/{dev}/wireless")}
    try:
        sp = int(open(f"/sys/class/net/{dev}/speed").read())
        if sp > 0:
            info["speed"] = sp                     # Mb/s, wired
    except (OSError, ValueError):
        pass
    if info["wifi"]:
        out = run(["iw", "dev", dev, "link"])
        s = re.search(r"signal: (-?\d+) dBm", out); r = re.search(r"tx bitrate: ([\d.]+) MBit/s", out)
        ss = re.search(r"SSID: (.+)", out)
        if s: info["signal"] = int(s.group(1))
        if r: info["speed"] = float(r.group(1))
        if ss: info["ssid"] = ss.group(1).strip()
    return info


def provider_hop(gw, cache):
    """The first hop past your router: the start of your provider's network. Found with tracepath, kept for an hour."""
    if cache.get("hop") and time.time() - cache.get("hopAt", 0) < 3600:
        return cache["hop"]
    out = run(["tracepath", "-n", "-m", "6", "1.1.1.1"], timeout=40)
    hops = []
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\??:\s+(\d+\.\d+\.\d+\.\d+)\s", line)
        if m and m.group(2) not in hops:
            hops.append(m.group(2))
    hop = next((h for h in hops if h != gw and h != "1.1.1.1"), None)
    cache["hop"], cache["hopAt"] = hop, time.time()
    return hop


def dns_ms():
    """How long a fresh website name takes to look up (one nobody has asked for yet, so nothing is cached)."""
    name = f"iris-{random.randint(10**8, 10**9)}.cloudflare.com"
    t = time.time()
    try:
        socket.getaddrinfo(name, 80)
    except socket.gaierror:
        pass                                       # "no such name" is the expected answer; it still had to ask
    except Exception:
        return None
    return round((time.time() - t) * 1000)


OUI_FILES = ["/usr/share/arp-scan/ieee-oui.txt", "/usr/share/ieee-data/oui.txt"]
_oui = None


def vendor(mac):
    global _oui
    if _oui is None:
        _oui = {}
        for f in OUI_FILES:
            try:
                for line in open(f, errors="replace"):
                    m = re.match(r"^([0-9A-Fa-f]{6})\s+(.+)", line) or re.match(r"^([0-9A-F]{2}-[0-9A-F]{2}-[0-9A-F]{2})\s+\(hex\)\s+(.+)", line)
                    if m:
                        _oui.setdefault(m.group(1).replace("-", "").upper(), m.group(2).strip())
            except OSError:
                pass
    first = int(mac.split(":")[0], 16)
    if first & 2:
        return "Private address (phones and laptops often use these)"
    return _oui.get(mac.replace(":", "")[:6].upper(), "")


def devices(dev):
    found = {}
    out = run(["arp-scan", "--interface", dev, "--localnet", "--quiet", "--retry", "2"], timeout=60) if dev else ""
    for line in out.splitlines():
        p = line.split("\t")
        if len(p) >= 2 and re.match(r"\d+\.\d+\.\d+\.\d+$", p[0]) and re.match(r"([0-9a-f]{2}:){5}[0-9a-f]{2}$", p[1].lower()):
            found[p[1].lower()] = {"ip": p[0], "mac": p[1].lower(), "vendor": (p[2].strip() if len(p) > 2 else "")}
    for line in run(["ip", "-4", "neigh", "show"]).splitlines():    # also anything the PC has talked to recently
        m = re.match(r"(\d+\.\d+\.\d+\.\d+) dev (\S+) lladdr (\S+) (\S+)", line)
        if m and m.group(4) not in ("FAILED", "INCOMPLETE") and m.group(3).lower() not in found:
            found[m.group(3).lower()] = {"ip": m.group(1), "mac": m.group(3).lower(), "vendor": ""}
    socket.setdefaulttimeout(1)
    for d in found.values():
        if not d["vendor"] or d["vendor"].startswith("(Unknown"):
            d["vendor"] = vendor(d["mac"])
        try:
            d["name"] = socket.gethostbyaddr(d["ip"])[0].split(".")[0]
        except Exception:
            d["name"] = ""
    socket.setdefaulttimeout(None)
    return sorted(found.values(), key=lambda d: tuple(int(x) for x in d["ip"].split(".")))


def main():
    os.makedirs(os.path.join(OUT, "history"), exist_ok=True)
    os.chmod(OUT, 0o755)
    cache_f = os.path.join(OUT, "cache.json")
    try:
        cache = json.load(open(cache_f))
    except (OSError, ValueError):
        cache = {}
    gw, dev = default_route()
    now = {"at": time.time(), "gateway": gw, "me": my_ip(dev), "link": link(dev) if dev else None}
    now["router"] = ping(gw) if gw else None
    hop = provider_hop(gw, cache) if gw else None
    now["providerHop"] = hop
    now["provider"] = ping(hop) if hop else None
    a, b = ping("1.1.1.1"), ping("8.8.8.8")
    now["internet"] = a if (a["loss"] <= b["loss"]) else b          # the better of two, so one site's hiccup isn't "the internet"
    now["dns"] = dns_ms()
    now["devices"] = devices(dev) if "--no-devices" not in sys.argv else []
    with open(cache_f, "w") as f:
        json.dump(cache, f)
    with open(os.path.join(OUT, "now.json.tmp"), "w") as f:
        json.dump(now, f)
    os.replace(os.path.join(OUT, "now.json.tmp"), os.path.join(OUT, "now.json"))
    line = {k: now[k] for k in ("at", "router", "provider", "internet", "dns")}
    line["n"] = len(now["devices"])
    day = time.strftime("%Y-%m-%d")
    with open(os.path.join(OUT, "history", day + ".jsonl"), "a") as f:
        f.write(json.dumps(line) + "\n")
    for old in sorted(glob.glob(os.path.join(OUT, "history", "*.jsonl")))[:-14]:
        os.remove(old)
    for f in [os.path.join(OUT, "now.json")] + glob.glob(os.path.join(OUT, "history", "*.jsonl")):
        os.chmod(f, 0o644)
    os.chmod(os.path.join(OUT, "history"), 0o755)


if __name__ == "__main__":
    main()

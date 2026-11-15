#!/usr/bin/env python3
"""iris-scan: checks your home network for Olympus's Iris page, every 5 minutes.

For each link in the chain  this PC → router → your provider → the internet  it measures the delay
and dropped packets, times how long a website name takes to look up, notes how this PC is connected,
and lists the devices on your home network. Runs as root (listing devices needs it).
Writes /var/lib/iris/now.json and adds a line to /var/lib/iris/history/<date>.jsonl (kept 14 days).
It only sends a few small pings and lookups: no speed test here (Olympus runs those, every 6 hours, once they are switched on in Iris).
"""
import glob, ipaddress, json, os, random, re, socket, subprocess, sys, time

OUT = os.environ.get("IRIS_OUT", "/var/lib/iris")
TARGETS = [("internet", "1.1.1.1"), ("internet2", "8.8.8.8")]


def run(cmd, timeout=20):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def ping(host, count=10):
    """{'ms': average delay, 'loss': 0..100} or None if ping isn't available."""
    out = run(["ping", "-n", "-q", "-c", str(count), "-i", "0.2", "-W", "1", host], timeout=count + 5)   # 10 pings: enough to judge jitter
    m = re.search(r"(\d+(?:\.\d+)?)% packet loss", out)
    if not m:
        return {"ms": None, "loss": 100.0}
    a = re.search(r"= [\d.]+/([\d.]+)/[\d.]+/([\d.]+)", out)
    return {"ms": round(float(a.group(1)), 1) if a else None, "jitter": round(float(a.group(2)), 1) if a else None, "loss": float(m.group(1))}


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


def lan(dev):
    """This PC's home network (like 192.168.0.0/24): only devices in it are listed. The PC also has networks of its
    own inside it (Docker's, one per group of apps, and Tailscale's); those aren't devices in your home."""
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+/\d+)", run(["ip", "-4", "addr", "show", "dev", dev])) if dev else None
    try:
        return ipaddress.ip_network(m.group(1), strict=False) if m else None
    except ValueError:
        return None


def on_lan(ip, net):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return (net is None or a in net) and not (a.is_link_local or a.is_multicast or a.is_loopback) and ip != str(net.broadcast_address if net else "")


def devices(dev):
    found = {}
    net = lan(dev)
    own = (open(f"/sys/class/net/{dev}/address").read().strip().lower() if dev and os.path.exists(f"/sys/class/net/{dev}/address") else "")
    out = run(["arp-scan", "--interface", dev, "--localnet", "--quiet", "--retry", "2"], timeout=60) if dev else ""
    for line in out.splitlines():
        p = line.split("\t")
        if len(p) >= 2 and re.match(r"\d+\.\d+\.\d+\.\d+$", p[0]) and re.match(r"([0-9a-f]{2}:){5}[0-9a-f]{2}$", p[1].lower()):
            if on_lan(p[0], net) and p[1].lower() != own:
                found[p[1].lower()] = {"ip": p[0], "mac": p[1].lower(), "vendor": (p[2].strip() if len(p) > 2 else "")}
    for line in run(["ip", "-4", "neigh", "show", "dev", dev] if dev else ["true"]).splitlines():   # also anything on the home network the PC talked to lately
        m = re.match(r"(\d+\.\d+\.\d+\.\d+) lladdr (\S+) (?:\S+ )*?(\S+)$", line)
        if m and m.group(3) not in ("FAILED", "INCOMPLETE") and on_lan(m.group(1), net) and m.group(2).lower() not in found and m.group(2).lower() != own:
            found[m.group(2).lower()] = {"ip": m.group(1), "mac": m.group(2).lower(), "vendor": ""}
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


# ---------- what each device is: phone, laptop, TV… (from the clues devices give away) ----------
import socket as _sock, struct as _struct
from concurrent.futures import ThreadPoolExecutor

KINDS = ("router", "phone", "tablet", "laptop", "computer", "tv", "speaker", "smart", "printer", "console", "network", "unknown")


def mdns():
    """Names, services and models that devices announce on the network (iPhones, Macs, Chromecasts, printers…)."""
    by_ip = {}
    out = run(["avahi-browse", "-a", "-p", "-r", "-t"], timeout=12)
    for line in out.splitlines():
        p = line.split(";")
        if len(p) < 10 or p[0] != "=" or p[2] != "IPv4":
            continue
        name, stype, host, ip = p[3], p[4], p[6], p[7]
        txt = dict(re.findall(r'"([^"=]+)=([^"]*)"', ";".join(p[9:])))
        d = by_ip.setdefault(ip, {"services": set(), "names": [], "host": "", "txt": {}})
        d["services"].add(stype)
        d["host"] = d["host"] or host.replace(".local", "")
        n = name.replace("\\032", " ").replace("\\.", ".")
        if n and n not in d["names"]:
            d["names"].append((stype, n))
        d["txt"].update(txt)
    return by_ip


def netbios(ip):
    """A Windows PC's own computer name (it answers a NetBIOS name query)."""
    q = _struct.pack(">HHHHHH", random.randint(0, 65535), 0, 1, 0, 0, 0) + b"\x20" + b"CK" + b"A" * 30 + b"\x00" + _struct.pack(">HH", 0x21, 1)
    s = _sock.socket(_sock.AF_INET, _sock.SOCK_DGRAM); s.settimeout(0.6)
    try:
        s.sendto(q, (ip, 137)); data = s.recv(1024)
        n = data[56]
        for i in range(n):
            e = data[57 + i * 18: 57 + i * 18 + 18]
            if e[15] == 0x00 and not (e[16] & 0x80):          # the machine's own (unique) name
                return e[:15].decode(errors="replace").strip()
    except Exception:
        return ""
    finally:
        s.close()
    return ""


PORTS = {62078: "iphone-sync", 8009: "cast", 8008: "cast", 445: "windows", 22: "ssh", 631: "print", 9100: "print", 1400: "sonos", 7000: "airplay"}


def open_ports(ip):
    found = []
    for port in PORTS:
        s = _sock.socket(); s.settimeout(0.3)
        try:
            if s.connect_ex((ip, port)) == 0:
                found.append(PORTS[port])
        except Exception:
            pass
        finally:
            s.close()
    return found


VENDOR_KINDS = [
    (r"apple", "apple"), (r"sonos", "speaker"), (r"roku", "tv"), (r"(lg electronics|tcl|hisense|vizio|panasonic|sharp|philips tv|tp vision)", "tv"),
    (r"sony interactive|nintendo", "console"), (r"(espressif|tuya|shelly|sonoff|itead|signify|philips lighting|lifx|wiz |ring |hive|nest labs|tado|meross|govee)", "smart"),
    (r"amazon", "speaker"), (r"google", "speaker"), (r"(hewlett|hp inc|epson|brother|canon|xerox|kyocera|lexmark)", "printer"),
    (r"raspberry", "computer"), (r"(intel|azurewave|liteon|lite-on|hon hai|cloud network|chicony)", "laptop"),
    (r"(micro-star|asustek|gigabyte|asrock|dell|lenovo|realtek|framework|acer)", "computer"),
    (r"(xiaomi|oneplus|oppo|vivo|huawei device|motorola|hmd global|nokia|fairphone|realme|honor)", "phone"),
    (r"samsung", "samsung"), (r"(tp-link|netgear|ubiquiti|huawei tech|zte|sagemcom|arcadyan|technicolor|askey|sercomm|linksys|eero|mikrotik|d-link)", "network"),
    (r"microsoft", "computer"), (r"private address", "mobile"),
]
HOST_KINDS = [(r"iphone", "phone"), (r"ipad", "tablet"), (r"macbook", "laptop"), (r"(imac|mac-?mini|mac-?pro|mac-?studio)", "computer"),
              (r"(android|galaxy|pixel|oneplus|redmi|xiaomi|moto|sm-[a-z])", "phone"), (r"^laptop-", "laptop"), (r"^desktop-", "computer"),
              (r"(echo|alexa)", "speaker"), (r"(chromecast|googletv|google-tv|lgwebos|webos|samsung-?tv|bravia|roku|firetv|fire-tv|appletv|apple-tv|android-?tv|shield)", "tv"),
              (r"(playstation|ps4|ps5|xbox|nintendo|switch)", "console"), (r"(printer|officejet|deskjet|laserjet|envy|epson|brother|canon)", "printer"),
              (r"raspberrypi", "computer"), (r"(nest|homepod|sonos|google-home|googlehome)", "speaker"), (r"(hue|shelly|tasmota|esp[-_]|tuya|plug|bulb|kasa)", "smart")]
MAKER_GUESS = [(r"amazon", "Amazon Echo or Fire TV"), (r"google", "Google Nest or Chromecast"), (r"espressif|tuya|shelly|sonoff|itead|meross", "Smart plug, light or switch"),
               (r"signify|philips lighting", "Philips Hue"), (r"nintendo", "Nintendo Switch"), (r"sony interactive", "PlayStation"), (r"raspberry", "Raspberry Pi"),
               (r"micro-star", "MSI computer"), (r"microsoft", "Microsoft device (Xbox or Surface)"), (r"^apple", "Apple device"), (r"sonos", "Sonos speaker"),
               (r"roku", "Roku"), (r"ring ", "Ring doorbell or camera"), (r"nest labs", "Nest thermostat or camera"), (r"tp-link", "TP-Link device (extender, plug or camera)")]
LABEL = {"router": "Router", "phone": "Phone", "tablet": "Tablet", "laptop": "Laptop", "computer": "Computer", "tv": "TV or streaming stick",
         "speaker": "Speaker", "smart": "Smart home device", "printer": "Printer", "console": "Games console", "network": "Network device", "unknown": "Unknown"}


def nice_name(n):
    n = re.sub(r"\.(local|lan|home)$", "", n or "").replace("_", " ")
    n = re.sub(r"^([A-Za-z]+)s-(iPhone|iPad|MacBook[- A-Za-z]*|Mac|Galaxy|Pixel|Phone|Laptop)", r"\1's \2", n)
    return n.replace("-", " ").strip()


def classify(d, gw, md, nb, ports):
    """(kind, suggested name, how we know)"""
    how, name = [], ""
    vend = (d.get("vendor") or "").lower()
    if d["ip"] == gw:
        return "router", "Your router", ["it's the way out to the internet"]
    txt, svc = md.get("txt", {}), md.get("services", set())
    host = md.get("host") or nb or d.get("name") or ""
    # names devices give themselves
    for stype, n in md.get("names", []):
        if stype in ("_googlecast._tcp",) and txt.get("fn"):
            name = txt["fn"]; break
        if stype in ("_airplay._tcp", "_raop._tcp", "_companion-link._tcp", "_device-info._tcp", "_ipp._tcp", "_printer._tcp", "_spotify-connect._tcp", "_sonos._tcp"):
            name = nice_name(re.sub(r"^[0-9A-F]{12}@", "", n)); break
    if not name:
        name = nice_name(host)
    if name:
        how.append("it announces its name")
    model = (txt.get("md") or txt.get("model") or txt.get("rpMd") or "")
    kind = None
    # what the device says it is
    if model:
        m = model.lower(); how.append(f"it reports its model ({model})")
        kind = ("phone" if "iphone" in m else "tablet" if "ipad" in m else "laptop" if "macbook" in m else "computer" if re.search(r"imac|macmini|macpro|mac\d|macstudio", m)
                else "tv" if re.search(r"chromecast|google tv|appletv|shield|tv", m) else "speaker" if re.search(r"nest|home|homepod|audio|sonos|one|era", m) else None)
    if not kind and svc:
        if svc & {"_ipp._tcp", "_printer._tcp", "_pdl-datastream._tcp", "_ipps._tcp"}: kind = "printer"
        elif "_amzn-wplay._tcp" in svc or "_androidtvremote2._tcp" in svc: kind = "tv"
        elif "_googlecast._tcp" in svc: kind = "tv" if "chromecast" in host.lower() or "tv" in host.lower() else "speaker"
        elif svc & {"_hap._tcp", "_matter._tcp", "_matterc._udp", "_hue._tcp"}: kind = "smart"
        elif svc & {"_sonos._tcp", "_spotify-connect._tcp"}: kind = "speaker"
        elif "_companion-link._tcp" in svc: kind = "phone"
        elif svc & {"_workstation._tcp", "_ssh._tcp", "_sftp-ssh._tcp", "_smb._tcp", "_rdp._tcp"}: kind = "computer"
        if kind: how.append("the services it offers")
    if not kind and host:
        for pat, k in HOST_KINDS:
            if re.search(pat, host.lower()):
                kind = k; how.append("its name"); break
    if not kind and ports:
        kind = ("phone" if "iphone-sync" in ports else "printer" if "print" in ports else "speaker" if "sonos" in ports
                else "tv" if "cast" in ports else "computer" if ({"windows", "ssh", "airplay"} & set(ports)) else None)
        if kind: how.append("the services it offers")
    if nb and not kind:
        kind = "computer"; how.append("it answers as a Windows PC")
    if not kind:
        for pat, k in VENDOR_KINDS:
            if re.search(pat, vend):
                kind = {"apple": "phone", "samsung": "phone", "mobile": "phone"}.get(k, k)
                how.append("its maker" if k not in ("mobile",) else "it hides its hardware address, which phones and laptops do")
                break
    kind = kind or "unknown"
    if not name:
        for pat, guess in MAKER_GUESS:
            if re.search(pat, vend):
                name = guess; break
        else:
            maker = re.split(r"[,(]| (inc|co|corp|corporation|ltd|limited|llc|gmbh|technologies|technology|electronics|intl|international|foundation)\b", d.get("vendor") or "", flags=re.I)[0].strip()
            if maker and not maker.lower().startswith(("private address", "unknown")):
                name = f"{maker} {LABEL[kind].split(' or ')[0].lower()}" if kind != "unknown" else maker
    return kind, name, how


def identify(devs, gw, cache):
    """Adds kind / guess / how to each device; the slow checks are remembered for 6 hours per device."""
    md = mdns()
    todo = [d for d in devs if not (cache.get(d["mac"], {}).get("ip") == d["ip"] and time.time() - cache[d["mac"]].get("at", 0) < 6 * 3600)]
    with ThreadPoolExecutor(16) as ex:
        nbs = dict(zip([d["mac"] for d in todo], ex.map(lambda d: netbios(d["ip"]), todo)))
        prts = dict(zip([d["mac"] for d in todo], ex.map(lambda d: open_ports(d["ip"]), todo)))
    for d in devs:
        c = cache.get(d["mac"]) if d not in todo else None
        nb, ports = (c["nb"], c["ports"]) if c else (nbs.get(d["mac"], ""), prts.get(d["mac"], []))
        kind, guess, how = classify(d, gw, md.get(d["ip"], {}), nb, ports)
        d.update(kind=kind, guess=guess, how=how)
        if not c:
            cache[d["mac"]] = {"ip": d["ip"], "at": time.time(), "nb": nb, "ports": ports}
    return devs


def apps_now(dev=None):
    """Network use per program over 3 seconds: [{pid, path, sentKBs, recvKBs}]."""
    gw, d = default_route()
    out = run(["nethogs", "-t", "-c", "4", "-d", "1", dev or d or ""], timeout=20)
    block = out.split("Refreshing:")[-1] if "Refreshing:" in out else ""
    rows = []
    for line in block.strip().splitlines():
        p = line.split("\t")
        if len(p) < 3:
            continue
        path = p[0]; m = re.match(r"(.*)/(\d+)/(\d+)$", path)
        try:
            sent, recv = float(p[1]), float(p[2])
        except ValueError:
            continue
        rows.append({"path": m.group(1) if m else path, "pid": int(m.group(2)) if m else None, "sent": sent, "recv": recv})
    return rows


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "apps":
        print(json.dumps(apps_now()))
        return
    os.makedirs(os.path.join(OUT, "history"), exist_ok=True)
    os.chmod(OUT, 0o755)
    cache_f = os.path.join(OUT, "cache.json")
    try:
        cache = json.load(open(cache_f))
    except (OSError, ValueError):
        cache = {}
    if "--windows" in sys.argv:
        # On Windows, Mythstead runs inside WSL, which can't see the home network directly. A small Windows task
        # (health.ps1) measures it and lists the devices Windows knows about; here they're named and sorted as usual.
        try:
            raw = json.load(open(sys.argv[sys.argv.index("--windows") + 1], encoding="utf-8-sig"))
        except (OSError, ValueError, IndexError):
            print("no Windows network data yet", file=sys.stderr)
            return
        if time.time() - raw.get("at", 0) > 20 * 60:
            print("Windows network data is old", file=sys.stderr)
            return
        gw = raw.get("gateway")
        now = {"at": raw.get("at", time.time()), "gateway": gw, "me": raw.get("me"), "link": raw.get("link")}
        for k in ("router", "provider", "internet"):
            now[k] = raw.get(k)
        now["providerHop"], now["dns"] = raw.get("providerHop"), raw.get("dns")
        devs = {}
        try:
            net = ipaddress.ip_network(f"{raw.get('me') or gw}/{int(raw.get('prefix') or 24)}", strict=False) if (raw.get("me") or gw) else None
        except ValueError:
            net = None
        for n in raw.get("neighbours") or []:
            mac = str(n.get("mac", "")).lower().replace("-", ":")
            if not on_lan(str(n.get("ip") or ""), net):
                continue
            if re.match(r"([0-9a-f]{2}:){5}[0-9a-f]{2}$", mac) and mac not in ("ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00") and not mac.startswith("01:00:5e"):
                devs[mac] = {"ip": n.get("ip"), "mac": mac, "vendor": vendor(mac), "name": n.get("name") or ""}
        now["devices"] = sorted(devs.values(), key=lambda d: tuple(int(x) for x in d["ip"].split(".")))
        now["net"] = str(net) if net else None
    else:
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
        now["net"] = str(lan(dev)) if dev and lan(dev) else None
    try:
        identify(now["devices"], gw, cache.setdefault("ident", {}))
    except Exception as e:
        print("identify:", e, file=sys.stderr)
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

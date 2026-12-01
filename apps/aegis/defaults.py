#!/usr/bin/env python3
"""Aegis's recommended settings, and names for your devices.

  python3 defaults.py apply     the recommended settings, once (later changes you make in the admin page are kept)
  python3 defaults.py names     your Tailscale devices by name in Aegis (instead of 100.x numbers); safe to run any time
  python3 defaults.py check     can it sign in? (exit 0 if yes)

It signs in with ~/.mythstead/aegis.json (written when Aegis is set up, or by Olympus when you connect it).
"""
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

CONF = os.path.expanduser(os.environ.get("AEGIS_CONF", "~/.mythstead/aegis.json"))
VERSION = 1            # bump to apply a newer set of recommendations once more

# Encrypted lookups, sent to two well-run, privacy-respecting resolvers at once (whichever answers first wins)
UPSTREAM = ["https://dns.quad9.net/dns-query", "https://cloudflare-dns.com/dns-query"]
BOOTSTRAP = ["9.9.9.9", "1.1.1.1", "149.112.112.112", "1.0.0.1"]
# Lists from AdGuard's own registry: ads and trackers, without breaking everyday sites; plus scams and malware
LISTS = [("AdGuard DNS filter", "https://adguardteam.github.io/HostlistsRegistry/assets/filter_1.txt"),
         ("HaGeZi's Normal Blocklist (ads and trackers)", "https://adguardteam.github.io/HostlistsRegistry/assets/filter_34.txt"),
         ("HaGeZi's Threat Intelligence Feeds (scams and malware)", "https://adguardteam.github.io/HostlistsRegistry/assets/filter_44.txt")]
WEEK_MS = 7 * 24 * 3600 * 1000


def conf():
    with open(CONF) as f:
        return json.load(f)


def call(c, method, path, body=None, timeout=20):
    hdr = {"Authorization": "Basic " + base64.b64encode(f'{c["user"]}:{c["password"]}'.encode()).decode()}
    if body is not None:
        hdr["Content-Type"] = "application/json"            # only with a body: AdGuard refuses an empty "JSON" request
    req = urllib.request.Request(c["url"].rstrip("/") + path, method=method, data=json.dumps(body).encode() if body is not None else None, headers=hdr)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        t = r.read()
    try:
        return json.loads(t)
    except ValueError:
        return {}


def apply(c, force=False):
    """The recommended settings. Returns what it did, in plain words."""
    if c.get("defaults", 0) >= VERSION and not force:
        return []
    done = []
    dns = call(c, "GET", "/control/dns_info")
    want = {**{k: dns[k] for k in dns if k in ("ratelimit", "blocking_mode", "edns_cs_enabled", "dnssec_enabled", "disable_ipv6", "cache_ttl_min", "cache_ttl_max")},
            "upstream_dns": UPSTREAM, "bootstrap_dns": BOOTSTRAP, "upstream_mode": "parallel", "cache_size": 4 * 1024 * 1024,
            "cache_optimistic": True, "dnssec_enabled": True}
    call(c, "POST", "/control/dns_config", want)
    done.append("Lookups are encrypted, sent to Quad9 and Cloudflare, and remembered for speed")
    have = {f.get("url") for f in (call(c, "GET", "/control/filtering/status").get("filters") or [])}
    missing = 0
    for name, url in LISTS:
        if url not in have:
            try:
                call(c, "POST", "/control/filtering/add_url", {"name": name, "url": url, "whitelist": False}, timeout=120)
            except urllib.error.HTTPError:               # can't be downloaded right now: the others still go on, and it's tried again next time
                missing += 1
                print(f"  (couldn't download {name} just now: it's tried again at the next update)", file=sys.stderr)
    call(c, "POST", "/control/filtering/config", {"enabled": True, "interval": 24})
    done.append("Ads, trackers, scams and malware lists switched on, updated daily")
    call(c, "POST", "/control/safebrowsing/enable")
    done.append("Known dangerous sites are blocked")
    call(c, "PUT", "/control/querylog/config/update", {"enabled": True, "interval": WEEK_MS, "anonymize_client_ip": False, "ignored": []})
    call(c, "PUT", "/control/stats/config/update", {"enabled": True, "interval": WEEK_MS, "ignored": []})
    done.append("A week of history is kept (not 90 days)")
    if not missing:
        c["defaults"] = VERSION                            # all done: from now on, your own changes are left alone
        save(c)
    return done


def save(c):
    os.makedirs(os.path.dirname(CONF), exist_ok=True)
    old = os.umask(0o077)
    try:
        with open(CONF + ".tmp", "w") as f:
            json.dump(c, f)
        os.replace(CONF + ".tmp", CONF)
    finally:
        os.umask(old)


def tailnet():
    """[(name, 100.x address)] for this PC and your other Tailscale devices."""
    raw = os.environ.get("AEGIS_TS_JSON")
    try:
        st = json.load(open(raw)) if raw else json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=15).stdout)
    except Exception:
        return []
    out = []
    for p in [st.get("Self") or {}] + list((st.get("Peer") or {}).values()):
        ips = [ip for ip in p.get("TailscaleIPs") or [] if "." in ip]
        name = (p.get("HostName") or p.get("DNSName", "").split(".")[0] or "").strip()
        if ips and name and name.lower() != "localhost":
            out.append((name.replace("-", " ") if name.islower() and "-" in name else name, ips[0]))
    return out


def names(c):
    """Your Tailscale devices as named clients in Aegis, so its lists say "Pixel 8" rather than 100.81.54.96."""
    cl = call(c, "GET", "/control/clients")
    known_ips = {i for x in cl.get("clients") or [] for i in x.get("ids") or []}
    taken = {x.get("name", "").lower() for x in cl.get("clients") or []}
    added = 0
    for name, ip in tailnet():
        if ip in known_ips:
            continue
        n, k = name, 2
        while n.lower() in taken:
            n, k = f"{name} ({k})", k + 1
        try:
            call(c, "POST", "/control/clients/add", {"name": n, "ids": [ip], "use_global_settings": True, "use_global_blocked_services": True,
                                                     "filtering_enabled": True, "safebrowsing_enabled": True, "parental_enabled": False,
                                                     "tags": [], "upstreams": []})
            taken.add(n.lower()); added += 1
        except urllib.error.HTTPError as e:
            print(f"  (couldn't name {n}: {e.code})", file=sys.stderr)
    return added


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "apply"
    try:
        c = conf()
    except (OSError, ValueError):
        print("Aegis isn't connected yet (no ~/.mythstead/aegis.json).", file=sys.stderr); sys.exit(2)
    try:
        if what == "check":
            call(c, "GET", "/control/status"); sys.exit(0)
        if what in ("apply", "both"):
            changed = list(apply(c, "--force" in sys.argv))
            for line in changed:
                print("  ✓ " + line)
            if not changed:
                print("  ✓ The recommended settings are already on")
        if what in ("names", "both", "apply"):
            n = names(c)
            if n:
                print(f"  ✓ {n} of your devices now show by name")
    except urllib.error.HTTPError as e:
        print(f"Aegis said no ({e.code}). {'The username or password in ~/.mythstead/aegis.json is wrong: reconnect it in Olympus.' if e.code in (401, 403) else ''}", file=sys.stderr); sys.exit(1)
    except (urllib.error.URLError, OSError) as e:
        print(f"Couldn't reach Aegis: {e}", file=sys.stderr); sys.exit(1)

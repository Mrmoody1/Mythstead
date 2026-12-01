#!/usr/bin/env python3
"""Upstream check: new versions of the apps Mythstead builds on, and whether their notes touch what Mythstead uses.
For the developer only: it is NOT in the download. Keep it in ~/mythstead-dev/ on the main PC.

    python3 ~/mythstead-dev/upstream-check.py        the report, on screen
    (it reads the tested versions from ~/mythstead/versions.conf, which comes with every release; a tested.conf
     next to this file, with lines like TESTED_NTFY="2.38.3", records ones tested since)
    python3 ~/mythstead-dev/upstream-check.py --notify         the same, and a phone alert (ntfy) when something is new
                                                     since the last alert (reads ~/.mythstead/settings.env)
    python3 ~/mythstead-dev/upstream-check.py --install-timer  run it with --notify every Monday morning (a user timer)
    python3 ~/mythstead-dev/upstream-check.py --json           for other tools (a future support app, say)

Two kinds of app:
  floating  installed at the newest version on the day (Jellyfin, Navidrome, AdGuard Home, ntfy, Tailscale):
            a new version reaches new installs and Olympus's "Update all" straight away, so check these first
  pinned    an exact tested version in versions.conf: a new version only reaches people when a Mythstead
            release moves the pin, after testing

Then, when something needs a look: update the apps on the Beelink first (Olympus › Settings › Apps › Update all),
run  mythstead selftest  there (it signs in to the apps and uses their APIs the way Mythstead does), and only
then move TESTED_* in versions.conf (and the pin, for pinned apps) in a release.
A GitHub token in GITHUB_TOKEN raises GitHub's limit from 60 to 5,000 requests an hour (not needed weekly).
"""
import json, os, re, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.expanduser("~/.mythstead/upstream-seen.json")
# Words in release notes that matter to Mythstead. A plain word matches as a whole word ("auth" isn't "author"),
# "stem*" matches anything starting with it, and anything with punctuation in it is matched as written.
GENERAL = ["breaking change*", "breaking:", "deprecat*", "no longer support*", "removed support", "dropped support",
           "renamed", "minimum supported", "migration required", "manual migration", "must be updated", "action required",
           "security", "cve-*"]   # security fixes: a reason to move a pin sooner

# name, GitHub repo, TESTED_* key, floating?, what Mythstead relies on (words to look for in the release notes)
APPS = [
    ("Jellyfin", "jellyfin/jellyfin", "JELLYFIN", True,
     ["authorization", "authentication", "x-emby*", "header*", "authenticatebyname", "startup wizard", "/startup", "api key*", "apikey*", "virtualfolders"]),
    ("Navidrome", "navidrome/navidrome", "NAVIDROME", True,
     ["subsonic", "createadmin", "/auth", "/ping", "scanschedule", "scanner.schedule", "musicfolder", "navidrome.toml"]),
    ("AdGuard Home", "AdguardTeam/AdGuardHome", "ADGUARD", True,
     ["/control", "install/configure", "http api", "api", "filtering rule*", "upstream dns", "yaml", "bind_hosts", "configuration file"]),
    ("ntfy", "binwiederhier/ntfy", "NTFY", True, ["v1/health", "health", "auth-*", "base-url", "cache-file", "upstream-base-url"]),
    ("Tailscale", "tailscale/tailscale", "TAILSCALE", True,
     ["tailscale serve", "serve", "--bg", "--https", "status --json", "magicdns", "nameserver*", "oauth", "https cert*"]),
    ("Vaultwarden", "dani-garcia/vaultwarden", "VAULTWARDEN", False, ["signups_allowed", "signups", "admin token", "/alive", "web-vault", "database migration*"]),
    ("Ghostfolio", "ghostfolio/ghostfolio", "GHOSTFOLIO", False, ["access token", "security token", "authentication", "/health", "environment variable*", "redis", "postgres*"]),
    ("Audiobookshelf", "advplyr/audiobookshelf", "AUDIOBOOKSHELF", False, ["/init", "/status", "/api/", "authentication", "api token*", "access token*"]),
    ("Immich", "immich-app/immich", "IMMICH", False, ["/server/ping", ".env", "docker-compose", "upload_location", "postgres*", "vectorchord", "environment variable*"]),
    ("Nextcloud", "nextcloud/server", "NEXTCLOUD", False, ["occ", "php 8*", "trusted_domains", "overwritehost", "overwriteprotocol", "background job*"]),
    ("Home Assistant", "home-assistant/core", "HOME_ASSISTANT", False, ["onboarding", "long-lived", "manifest.json", "auth provider*", "trusted_proxies", "http integration"]),
    ("restic", "restic/restic", "RESTIC", False, ["repository format", "repository version", "--json", "--password-file", "rclone backend"]),
]


def pattern(word):
    if word.endswith("*"):
        return re.compile(r"(?<![a-z0-9])" + re.escape(word[:-1]), re.I)
    if re.fullmatch(r"[a-z0-9 ]+", word):
        return re.compile(r"(?<![a-z0-9])" + re.escape(word) + r"s?(?![a-z0-9])", re.I)
    return re.compile(re.escape(word), re.I)


def read_conf(path):
    out = {}
    try:
        for line in open(path):
            m = re.match(r'^([A-Z_][A-Z0-9_]*)="?([^"#\s]*)"?', line.strip())
            if m:
                out[m.group(1)] = m.group(2)
    except OSError:
        pass
    return out


def vtuple(v):
    """'v12.4.1' -> (12, 4, 1); '2026.11.0' -> (2026, 11, 0). Empty for anything without numbers."""
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:4])


def newer(a, b):
    """a newer than b? (missing parts count as 0)"""
    ta, tb = vtuple(a), vtuple(b)
    n = max(len(ta), len(tb))
    return ta + (0,) * (n - len(ta)) > tb + (0,) * (n - len(tb))


def gh(path):
    req = urllib.request.Request("https://api.github.com/" + path, headers={"Accept": "application/vnd.github+json", "User-Agent": "mythstead-upstream-check"})
    if os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def local_version(key):
    """What this PC runs now, when it can be read without a password (this PC is the test bed)."""
    cmds = {"NAVIDROME": ["navidrome", "--version"], "TAILSCALE": ["tailscale", "version"],
            "JELLYFIN": ["dpkg-query", "-W", "-f", "${Version}", "jellyfin-server"],
            "ADGUARD": ["/opt/AdGuardHome/AdGuardHome", "--version"]}
    if key not in cmds:
        return ""
    try:
        out = subprocess.run(cmds[key], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    m = re.search(r"\d+\.\d+(?:\.\d+)?", out)
    return m.group(0) if m else ""


def check():
    conf = read_conf(os.path.join(ROOT, "versions.conf")) or read_conf(os.path.expanduser("~/mythstead/versions.conf"))
    conf.update(read_conf(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tested.conf")))   # noted since the release
    rows, look = [], []
    for name, repo, key, floating, words in APPS:
        tested = conf.get("TESTED_" + key, "")
        row = {"app": name, "repo": repo, "floating": floating, "tested": tested, "here": local_version(key), "latest": "", "date": "", "status": "", "notes": []}
        try:
            rels = [r for r in gh(f"repos/{repo}/releases?per_page=20") if not r.get("draft") and not r.get("prerelease")]
        except Exception as e:                       # one app's error doesn't stop the rest
            row["status"] = f"couldn't ask GitHub ({e.__class__.__name__})"
            rows.append(row); continue
        if not rels:
            row["status"] = "no releases listed"; rows.append(row); continue
        rels.sort(key=lambda r: vtuple(r.get("tag_name", "")), reverse=True)
        top = rels[0]
        row["latest"] = top["tag_name"].lstrip("v")
        row["date"] = (top.get("published_at") or "")[:10]
        if not tested:
            row["status"] = "tested version not recorded"
        elif newer(row["latest"], tested):
            big = vtuple(row["latest"])[:1] != vtuple(tested)[:1]
            row["status"] = ("NEW MAJOR VERSION" if big else "newer") + (" (reaches people now)" if floating else " (only when a release moves the pin)")
            for r in rels:                           # every release since the tested one: what its notes say about what we use
                if not newer(r["tag_name"], tested):
                    continue
                hits = []
                pats = [(w.rstrip("*"), pattern(w)) for w in words + GENERAL]
                for line in (r.get("body") or "").splitlines():
                    found = [w for w, p in pats if p.search(line)]
                    if found and len(line.strip()) > 3 and not line.strip().startswith("[") :
                        hits.append({"line": line.strip()[:220], "words": found})
                row["notes"].append({"version": r["tag_name"], "date": (r.get("published_at") or "")[:10], "url": r.get("html_url", ""),
                                     "hits": hits[:8], "more": max(0, len(hits) - 8)})
            look.append(row)
        else:
            row["status"] = "up to date"
        rows.append(row)
    return rows, look


def show(rows, look):
    print(f"\033[1mMythstead upstream check\033[0m  {time.strftime('%d %b %Y')}\n")
    print(f"  {'App':<16}{'Tested':<12}{'On this PC':<12}{'Latest':<12}{'Released':<12}What it means")
    for r in rows:
        print(f"  {r['app']:<16}{r['tested'] or '-':<12}{r['here'] or '-':<12}{r['latest'] or '-':<12}{r['date'] or '-':<12}{r['status']}")
    if not look:
        print("\n\033[32m✓\033[0m Nothing new since the versions this release was tested with.")
        return
    print(f"\n\033[33m{len(look)} need{'s' if len(look) == 1 else ''} a look\033[0m (floating ones first: they reach people straight away)")
    for r in sorted(look, key=lambda r: not r["floating"]):
        print(f"\n▸ {r['app']} {r['tested']} → {r['latest']}{'   (floating)' if r['floating'] else ''}")
        for i, n in enumerate(r["notes"]):
            if i == 3:                               # the newest three in detail; the rest are on GitHub
                print(f"  … and {len(r['notes']) - 3} older release{'s' if len(r['notes']) != 4 else ''} since {r['tested']}: https://github.com/{r['repo']}/releases")
                break
            print(f"  {n['version']} ({n['date']})  {n['url']}")
            for h in n["hits"]:
                print(f"    · {h['line']}   \033[2m[{', '.join(h['words'])}]\033[0m")
            if n["more"]:
                print(f"    … and {n['more']} more matching lines")
            if not n["hits"]:
                print("    (its notes don't mention anything Mythstead relies on)")
    print("\nNext: update the apps on the Beelink first (Olympus › Settings › Apps › Update all), run  mythstead selftest  there,"
          "\nthen move TESTED_* (and the pin, for pinned apps) in versions.conf in a release.")


def notify(look):
    """A phone alert, only when the list of new versions has changed since the last one."""
    key = sorted(f"{r['app']} {r['latest']}" for r in look)
    try:
        seen = json.load(open(STATE))
    except (OSError, ValueError):
        seen = []
    if not look or key == seen:
        return
    s = read_conf(os.path.expanduser("~/.mythstead/settings.env"))
    url, topic = s.get("NTFY_URL", ""), s.get("NTFY_TOPIC", "")
    lines = []
    for r in sorted(look, key=lambda r: not r["floating"]):
        words = sorted({w for n in r["notes"] for h in n["hits"] for w in h["words"]})
        lines.append(f"{r['app']} {r['tested']} → {r['latest']}" + (" (reaches people now)" if r["floating"] else "") + (f": notes mention {', '.join(words[:5])}" if words else ""))
    if url and topic:
        req = urllib.request.Request(f"{url.rstrip('/')}/{topic}", data="\n".join(lines).encode(), method="POST",
                                     headers={"Title": f"Mythstead: {len(look)} app update{'s' if len(look) != 1 else ''} to check", "Tags": "mag"})
        if s.get("NTFY_TOKEN"):
            req.add_header("Authorization", "Bearer " + s["NTFY_TOKEN"])
        try:
            urllib.request.urlopen(req, timeout=15)
        except Exception as e:
            print(f"(couldn't send the phone alert: {e})")
            return
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(key, open(STATE, "w"))


def install_timer():
    d = os.path.expanduser("~/.config/systemd/user")
    os.makedirs(d, exist_ok=True)
    me = os.path.abspath(__file__)
    open(os.path.join(d, "mythstead-upstream.service"), "w").write(
        f"[Unit]\nDescription=Mythstead: new versions of the apps it builds on\nAfter=network-online.target\n"
        f"[Service]\nType=oneshot\nExecStart=/usr/bin/python3 {me} --notify\n")
    open(os.path.join(d, "mythstead-upstream.timer"), "w").write(
        "[Unit]\nDescription=Check the apps Mythstead builds on, every Monday\n"
        "[Timer]\nOnCalendar=Mon *-*-* 09:13\nPersistent=true\n[Install]\nWantedBy=timers.target\n")
    for cmd in (["systemctl", "--user", "daemon-reload"], ["systemctl", "--user", "enable", "--now", "mythstead-upstream.timer"]):
        subprocess.run(cmd, check=False)
    print("✓ Every Monday at 9:13 (or the next time this PC is on), with a phone alert when something new needs a look.")
    print(f"  It runs this file, so keep it where it is: {me}")
    print("  Stop it with:  systemctl --user disable --now mythstead-upstream.timer")


def main():
    if "--install-timer" in sys.argv:
        install_timer(); return 0
    rows, look = check()
    if "--json" in sys.argv:
        print(json.dumps({"checked": time.strftime("%Y-%m-%dT%H:%M:%S"), "apps": rows}, indent=1))
    else:
        show(rows, look)
    if "--notify" in sys.argv:
        notify(look)
    return 0


if __name__ == "__main__":
    sys.exit(main())

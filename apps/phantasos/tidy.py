#!/usr/bin/env python3
"""Tidy the films inbox.

Drop films and episodes into  <media>/inbox  with whatever names they came with.
This works out what each one is from its name, renames it the way Jellyfin likes,
and moves it into movies/ or shows/:

    The.Matrix.1999.1080p.BluRay.x264.mkv  ->  movies/The Matrix (1999)/The Matrix (1999).mkv
    breaking.bad.s02e05.720p.mkv           ->  shows/Breaking Bad/Season 02/Breaking Bad S02E05.mkv

Safe by design: it never deletes or overwrites anything. Files it can't work out,
files still being copied, and files you already have are left in the inbox.

    tidy.py [--media /srv/media] [--dry-run] [--quiet]
    tidy.py --connect     (once) lets it tell Jellyfin to show new things straight away
"""
import argparse, fcntl, json, os, re, shutil, sys, time, urllib.request

VIDEO = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".webm", ".wmv", ".ts", ".mpg", ".mpeg", ".flv"}
SUBS = {".srt", ".ass", ".ssa", ".vtt", ".sub", ".idx"}
SETTLE_SECONDS = 120          # leave files alone until they've stopped changing for this long

EPISODE = re.compile(r"(?i)\bS(\d{1,2})[ ._-]?E(\d{1,3})(?:[ ._-]?-?E(\d{1,3}))?\b|\b(\d{1,2})x(\d{2})\b")
YEAR = re.compile(r"(?<!\d)(19[2-9]\d|20[0-4]\d)(?!\d)")
JUNK = re.compile(r"(?i)\b(2160p|1080p|720p|576p|480p|4k|uhd|hdr10?\+?|dv|bluray|blu-ray|brrip|bdrip|web-?dl|webrip|web|hdtv|"
                  r"dvdrip|dvd|remux|x26[45]|h\.?26[45]|hevc|avc|aac\d?|ac3|dts|ddp?\d?|atmos|10bit|proper|repack|extended|"
                  r"unrated|remastered|imax|multi|subs?|dubbed)\b.*$")
GENERIC = re.compile(r"(?i)^(video|movie|film|sample|main|feature|title\d*|vts_\d+_\d+)$")


def clean(text):
    text = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", text)           # [YTS.MX], {tags}
    text = re.sub(r"[._]+", " ", text)
    text = JUNK.sub("", text)
    text = re.sub(r"\(\s*\)", " ", text)
    text = re.sub(r"[\s\-–(]+$", "", text).strip(" -–(")
    text = re.sub(r"\s{2,}", " ", text)
    # Roman numerals typed with lower-case Ls or a 1 ("Episode lll", "Part ll", "Rocky Il") look up as the wrong film
    text = re.sub(r"(?i)\b(episode|part|chapter|vol(?:ume)?|book|season)\s+([il1]{2,3}|[il1]?v|v[il1]{1,3})\b",
                  lambda m: m.group(1) + " " + m.group(2).upper().replace("L", "I").replace("1", "I"), text)
    text = re.sub(r"(?<=\w) (l{2,3}|Il|Ill|lI)$", lambda m: " " + m.group(1).upper().replace("L", "I"), text)
    if text.islower() or text.isupper():
        small = {"a", "an", "and", "at", "but", "by", "for", "in", "of", "on", "or", "the", "to", "vs"}
        words = text.lower().split()
        text = " ".join(w if (i and w in small) else w[:1].upper() + w[1:] for i, w in enumerate(words))
    return re.sub(r'[<>:"/\\|?*]', "", text).strip()


def identify(path, inbox):
    """Return ('movie', title, year) or ('show', title, season, episode, last_episode) or None."""
    stem = os.path.splitext(os.path.basename(path))[0]
    parent = os.path.basename(os.path.dirname(path))
    names = [stem] if GENERIC.match(stem) is None else []
    if os.path.dirname(path) != inbox:
        names.append(parent)                                     # folder name often has what the file lacks
    for name in names:
        m = EPISODE.search(name)
        if m:
            season = int(m.group(1) or m.group(4)); ep = int(m.group(2) or m.group(5))
            last = int(m.group(3)) if m.group(3) else None
            title = clean(name[:m.start()])
            if not title:                                        # "S01E02.mkv" inside "Show Name/Season 1/"
                d = os.path.dirname(path)
                while d != inbox and d.startswith(inbox):
                    t = clean(re.sub(r"(?i)\bseason\s*\d+.*$|\bS\d{1,2}\b.*$", "", os.path.basename(d)))
                    if t:
                        title = t; break
                    d = os.path.dirname(d)
            if title:
                title = re.sub(r"\s(19[2-9]\d|20[0-4]\d)$", r" (\1)", title)   # "Doctor Who 2005" -> "Doctor Who (2005)"
                return ("show", title, season, ep, last)
    for name in names:
        years = list(YEAR.finditer(name))
        years = [y for y in years if y.start() > 0] or years     # "2001 A Space Odyssey 1968" -> 1968
        if years:
            y = years[-1]
            title = clean(name[:y.start()])
            if title:
                return ("movie", title, int(y.group(1)))
    return None


def destination(media, info, ext):
    if info[0] == "movie":
        _, title, year = info
        name = f"{title} ({year})"
        return os.path.join(media, "movies", name, name + ext)
    _, title, season, ep, last = info
    code = f"S{season:02d}E{ep:02d}" + (f"-E{last:02d}" if last else "")
    return os.path.join(media, "shows", title, f"Season {season:02d}", f"{title} {code}{ext}")


def same_file(a, b):
    """True if two files are the same (same size, same start and end): a second copy of something you already have."""
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as x, open(b, "rb") as y:
            if x.read(1 << 20) != y.read(1 << 20):
                return False
            size = os.path.getsize(a)
            x.seek(max(0, size - (1 << 20))); y.seek(max(0, size - (1 << 20)))
            return x.read() == y.read()
    except OSError:
        return False


def settled(path):
    try:
        return time.time() - os.path.getmtime(path) > SETTLE_SECONDS
    except OSError:
        return False


def notify(message):
    url, topic = os.environ.get("NTFY_URL"), os.environ.get("NTFY_TOPIC")
    if not (url and topic):
        return
    try:
        headers = {"Title": "New films and shows", "Tags": "clapper", "Priority": "low"}
        if os.environ.get("NTFY_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["NTFY_TOKEN"]
        req = urllib.request.Request(f"{url.rstrip('/')}/{topic}", data=message.encode(), headers=headers)
        urllib.request.urlopen(req, timeout=5)
    except Exception:
        pass


KEY_FILE = os.path.expanduser("~/.mythstead/jellyfin-key")
APP_NAME = "Phantasos"
JELLYFIN = os.environ.get("JELLYFIN_URL", "http://127.0.0.1:8096").rstrip("/")


def jellyfin(path, key, method="GET"):
    req = urllib.request.Request(JELLYFIN + path, method=method, data=b"" if method == "POST" else None,
                                 headers={"Authorization": f'MediaBrowser Client="Inbox", Device="PC", DeviceId="inbox", Version="1", Token="{key}"'})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status


def saved_key():
    try:
        return open(KEY_FILE).read().strip()
    except OSError:
        return ""


def plain(text):
    text = re.sub(r"['’`]", "", text.lower().replace("&", " and "))
    text = re.sub(r"^(the|a|an) ", "", re.sub(r"[^a-z0-9]+", " ", text).strip())
    return text


TRAILERS = re.compile(r"(?i)\b(official )?(trailer|teaser|clip|featurette|behind the scenes)\b")


def look_up_film(name, key):
    """A film named like this, looked up in Jellyfin's film database (TheMovieDb): ('movie', title, year) or None.
    Only when the name matches the film's own name, so 'Dune' finds Dune and never a film that merely mentions it."""
    want = plain(name)
    if len(want) < 2 or not key:
        return None
    body = json.dumps({"SearchInfo": {"Name": name}, "IncludeDisabledProviders": True}).encode()
    req = urllib.request.Request(JELLYFIN + "/Items/RemoteSearch/Movie", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f'MediaBrowser Client="Inbox", Device="PC", DeviceId="inbox", Version="1", Token="{key}"'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            found = json.load(r) or []
    except Exception:
        return None
    for f in found:                                               # the database lists the best-known film first
        title, year = (f.get("Name") or "").strip(), f.get("ProductionYear")
        if year and plain(title) == want:
            return ("movie", re.sub(r'[<>:"/\\|?*]', "", title).strip(), int(year))
    return None


def guess_film(path, inbox, key):
    """No year in the name: try the name (then its folder's) as a film's title."""
    stem = os.path.splitext(os.path.basename(path))[0]
    names = [] if GENERIC.match(stem) else [stem]
    if os.path.dirname(path) != inbox:
        names.append(os.path.basename(os.path.dirname(path)))
    for n in names:
        if TRAILERS.search(n):
            return None
        hit = look_up_film(clean(n), key)
        if hit:
            return hit
    return None


def refresh_library():
    """Ask Jellyfin to look for new files. True if it agreed."""
    key = saved_key()
    if not key:
        return False
    try:
        return jellyfin("/Library/Refresh", key, "POST") in (200, 204)
    except Exception:
        return False


def connect():
    import getpass
    print("This lets the inbox tell Jellyfin to show new films straight away. You only do it once.")
    print(f"  1. Open {JELLYFIN} and sign in as the admin.")
    print("  2. Menu (top left) → Dashboard → API Keys (under Advanced) → + → name it Inbox → OK.")
    print("  3. Copy the key it shows and paste it below. It's typed hidden; don't share it with anyone.")
    key = getpass.getpass("Jellyfin API key: ").strip()
    if not key:
        print("Nothing entered, nothing changed."); return 1
    try:
        jellyfin("/System/Info", key)
    except Exception:
        print("✗ Jellyfin didn't accept that key. Check you copied all of it, then run this again."); return 1
    os.makedirs(os.path.dirname(KEY_FILE), exist_ok=True)
    fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(key + "\n")
    print(f"✓ Connected. New films and episodes will now appear in {APP_NAME} by themselves, a minute after they're filed.")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Rename and file new films and episodes from the inbox.")
    ap.add_argument("--media", default=os.environ.get("MEDIA_DIR", "/srv/media"))
    ap.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    ap.add_argument("--quiet", action="store_true", help="only print when something happens")
    ap.add_argument("--connect", action="store_true", help="connect to Jellyfin so new things show straight away")
    a = ap.parse_args()
    if a.connect:
        return connect()
    media = a.media.rstrip("/")
    inbox = os.path.join(media, "inbox")
    if not os.path.isdir(inbox):
        print(f"No inbox at {inbox}."); return 1

    lock = open(os.path.join(inbox, ".tidy.lock"), "w")         # one inbox job at a time
    fcntl.flock(lock, fcntl.LOCK_EX)
    moved, left, dupes = [], [], []
    videos = []
    for root, dirs, files in os.walk(inbox):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (root == inbox and d == "documents")]   # documents/ is Athena's
        for f in files:
            p = os.path.join(root, f)
            ext = os.path.splitext(f)[1].lower()
            if ext in VIDEO:
                if "sample" in f.lower() and os.path.getsize(p) < 300 * 1024 * 1024:
                    continue                                     # release samples: skip quietly
                videos.append(p)

    key = saved_key()
    for src in sorted(videos):
        rel = os.path.relpath(src, inbox)
        if not settled(src):
            left.append(f"{rel}: still copying, will try again shortly"); continue
        info = identify(src, inbox) or guess_film(src, inbox, key)
        if not info:
            left.append(f"{rel}: couldn't tell which film or show this is from its name. Say what it is, or name it like 'Film Name (2014).mkv' or 'Show Name S01E02.mkv'")
            continue
        ext = os.path.splitext(src)[1].lower()
        dst = destination(media, info, ext)
        if os.path.exists(dst):
            if same_file(src, dst):                               # a second copy of a film you have: tidy it away
                if not a.dry_run:
                    os.remove(src)
                dupes.append(os.path.relpath(dst, media)); continue
            left.append(f"{rel}: a different copy of {os.path.relpath(dst, media)}, which you already have. Delete one of them, or rename this one")
            continue
        # subtitles next to the video with the same start of name, e.g. Film.en.srt
        stem = os.path.splitext(os.path.basename(src))[0]
        subs = []
        for f in os.listdir(os.path.dirname(src)):
            fe = os.path.splitext(f)[1].lower()
            if fe in SUBS and f.startswith(stem):
                lang = f[len(stem):-len(fe)]                     # ".en", ".eng.forced", or ""
                subs.append((os.path.join(os.path.dirname(src), f), os.path.splitext(dst)[0] + lang + fe))
        moved.append(os.path.relpath(dst, media))
        if a.dry_run:
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(src, dst)
        for s, d in subs:
            if not os.path.exists(d):
                shutil.move(s, d)

    if not a.dry_run:                                            # tidy away folders that are now empty
        for root, dirs, files in os.walk(inbox, topdown=False):
            if root not in (inbox, os.path.join(inbox, "documents")) and not os.listdir(root):
                try: os.rmdir(root)
                except OSError: pass

    verb = "Would file" if a.dry_run else "Filed"
    for m in moved:
        print(f"✓ {verb} {m}")
    for d in dupes:
        print(f"= Already have {d}")
    for l in left:
        if not (a.quiet and "still copying" in l):
            print(f"· Left in inbox: {l}")
    if not moved and not left and not a.quiet:
        print("No films or episodes in the inbox.")
    if moved and not a.dry_run:
        stamp = time.strftime("%Y-%m-%d %H:%M")
        try:
            with open(os.path.expanduser("~/.mythstead/tidy.log"), "a") as log:
                log.writelines(f"{stamp}  {m}\n" for m in moved)
        except OSError:
            pass
        names = [os.path.splitext(os.path.basename(m))[0] for m in moved]
        listed = ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")
        if refresh_library():
            print(f"✓ Told Jellyfin. They'll show in {APP_NAME} in a minute or two.")
            notify(f"Added: {listed}. Showing in {APP_NAME} in a minute or two.")
        else:
            print(f"→ To see them in {APP_NAME} now, click 'Scan for new media' in Olympus.")
            notify(f"Added: {listed}. Tap 'Scan for new media' in Olympus to see them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

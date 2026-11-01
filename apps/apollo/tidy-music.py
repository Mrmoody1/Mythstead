#!/usr/bin/env python3
"""Tidy music from the inbox into your Apollo library.

Drop songs or whole albums into  /srv/media/inbox  (the same inbox films use).
This reads each song's own details (artist, album, track number) and files it:

    inbox/some download/03 - track.mp3   ->  music/Daft Punk/Discovery/03 Digital Love.mp3
    inbox/Album/CD2/01.flac               ->  music/Pink Floyd/The Wall/2-01 Hey You.flac

Cover pictures (cover.jpg, folder.jpg…) go with their album. It never deletes or
overwrites anything: songs with no details, songs still copying, and songs you
already have stay in the inbox. Needs ffprobe, which comes with Navidrome.

Songs with no details can be recognised by how they sound (like MusicBrainz Picard):
AcoustID finds the song, the artist, album, track number and year are written into
the file, and the album cover comes from the Cover Art Archive. Turn it on once with
--connect (needs a free AcoustID key and fpcalc: sudo apt install libchromaprint-tools).

    mythstead music [--media /srv/media] [--music /srv/media/music] [--dry-run] [--quiet]
    python3 tidy-music.py --connect
    mythstead music --fix "/srv/media/music/Artist/Album/03 Song.mp3"   (a song that was named wrongly)
"""
import argparse, fcntl, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

AUDIO = {".mp3", ".flac", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wav", ".wma", ".aiff", ".aif", ".ape", ".wv", ".alac"}
COVERS = re.compile(r"(?i)^(cover|folder|front|albumart\w*|album)\.(jpe?g|png|webp)$")
SETTLE_SECONDS = 120


def safe(name, fallback="Unknown"):
    name = str(name or "").replace("/", "-").replace("\\", "-")
    name = re.sub(r"\s*:\s*", " - ", name)                    # "Hells Bells: Live" -> "Hells Bells - Live"
    name = re.sub(r'[*?"<>|\x00-\x1f]', "", name).strip().rstrip(".")
    name = re.sub(r"\s{2,}", " ", name)
    return name[:120] or fallback


def tags(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", path],
                             capture_output=True, text=True, timeout=30).stdout
        t = json.loads(out or "{}").get("format", {}).get("tags", {})
    except Exception:
        return {}
    return {k.lower(): v for k, v in t.items()}


def number(v):
    m = re.match(r"\s*(\d+)", str(v or ""))
    return int(m.group(1)) if m else None


def identify(path, inbox):
    """Return (artist, album, disc, discs, track, title) or None."""
    t = tags(path)
    artist = t.get("album_artist") or t.get("albumartist") or t.get("album artist") or t.get("artist")
    album = t.get("album")
    title = t.get("title")
    track = number(t.get("track"))
    disc = number(t.get("disc") or t.get("discnumber"))
    discs = number(str(t.get("disc") or "").partition("/")[2]) or number(t.get("disctotal") or t.get("totaldiscs"))
    stem = os.path.splitext(os.path.basename(path))[0]
    if not title:
        title = re.sub(r"^\s*\d{1,3}\s*[-._ ]\s*", "", stem).strip() or stem
    if track is None:
        track = number(stem)
    if not (artist and album):
        # fall back to folders: inbox/Artist - Album/song  or  inbox/Artist/Album/song
        rel = os.path.relpath(os.path.dirname(path), inbox)
        parts = [p for p in rel.split(os.sep) if p and p != "." and not re.match(r"(?i)^(cd|disc|disk)\s*\d+$", p)]
        if len(parts) >= 2 and not (artist and album):
            artist, album = artist or parts[-2], album or parts[-1]
        elif len(parts) == 1 and " - " in parts[0]:
            a, _, b = parts[0].partition(" - ")
            artist, album = artist or a, album or b
    if not (artist and album):
        return None
    return safe(artist), safe(album), disc, discs, track, safe(title, stem)


def destination(music, info, ext):
    artist, album, disc, discs, track, title = info
    num = ""
    if track:
        num = (f"{disc}-" if disc and (discs or 1) > 1 or (disc or 1) > 1 else "") + f"{track:02d} "
    return os.path.join(music, artist, album, f"{num}{title}{ext.lower()}")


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
        headers = {"Title": "New music", "Tags": "notes", "Priority": "low"}
        if os.environ.get("NTFY_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["NTFY_TOKEN"]
        urllib.request.urlopen(urllib.request.Request(f"{url.rstrip('/')}/{topic}", data=message.encode(), headers=headers), timeout=5)
    except Exception:
        pass


# ---------- recognising songs with no details (AcoustID + MusicBrainz + Cover Art Archive) ----------
KEY_FILE = os.path.expanduser("~/.mythstead/acoustid-key")
ACOUSTID = os.environ.get("ACOUSTID_URL", "https://api.acoustid.org/v2/lookup")
COVER_ART = os.environ.get("COVER_ART_URL", "https://coverartarchive.org")
UA = {"User-Agent": "Apollo-home-music/1.0 (personal home server)"}
MIN_SCORE = 0.75


def acoustid_key():
    try:
        return open(KEY_FILE).read().strip()
    except OSError:
        return ""


def lookup(key, duration, fingerprint):
    body = urllib.parse.urlencode({"client": key, "duration": int(duration), "fingerprint": fingerprint,
                                   "meta": "recordings releasegroups releases tracks sources", "format": "json"}).encode()
    req = urllib.request.Request(ACOUSTID, data=body, headers={**UA, "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:                          # AcoustID answers problems with an error code
        try:                                                     # and a JSON reason, which is what we want
            return json.loads(e.read().decode() or "{}")
        except ValueError:
            raise e


def names(artists):
    return "".join(a.get("name", "") + a.get("joinphrase", (" & " if i < len(artists) - 1 else ""))
                   for i, a in enumerate(artists or [])).strip(" &")


def releases_of(rec):
    """Every (release group, release) a recording appears on, with how 'original' it is (lower is better)."""
    out = []
    for rg in rec.get("releasegroups") or [{"releases": rec.get("releases") or []}]:
        kind = (rg.get("type") or "").lower()
        extra = {t.lower() for t in rg.get("secondarytypes") or []}
        penalty = 0 if kind == "album" and not extra else 1 if kind in ("single", "ep") and not extra else \
                  3 if {"live", "compilation", "remix", "soundtrack", "dj-mix"} & extra else 2
        for rel in rg.get("releases") or [{}]:
            year = (rel.get("date") or {}).get("year") or 9999
            out.append(((penalty, year), rg, rel))
    return out


def best_match(data):
    """The strongest match first (which song it is), then its most original album (where to file it)."""
    for res in sorted(data.get("results", []), key=lambda r: -r.get("score", 0)):
        if res.get("score", 0) < MIN_SCORE:
            break
        recs = [r for r in res.get("recordings") or [] if r.get("title") and releases_of(r)]
        if not recs:
            continue
        # A fingerprint can be linked to more than one recording; trust the one most people confirmed.
        rec = max(recs, key=lambda r: (r.get("sources") or 0, min(c[0] for c in releases_of(r)) < (1, 0)))
        for _, rg, rel in sorted(releases_of(rec), key=lambda c: c[0]):
            album = rg.get("title") or rel.get("title")
            album_artist = names(rg.get("artists") or rel.get("artists") or rec.get("artists"))
            if not (album and album_artist):
                continue
            disc = track = None
            for m in rel.get("mediums") or []:
                for t in m.get("tracks") or []:
                    disc, track = m.get("position"), t.get("position")
            year = (rel.get("date") or {}).get("year")
            return {"title": rec["title"], "artist": names(rec.get("artists")), "album_artist": album_artist,
                    "album": album, "year": year, "disc": disc, "discs": rel.get("medium_count"),
                    "track": track, "release_id": rel.get("id")}
    return None


def recognise(path, key):
    """Fingerprint a song and look it up. Returns (match or None, problem text or None)."""
    try:
        fp = json.loads(subprocess.run(["fpcalc", "-json", path], capture_output=True, text=True, timeout=120).stdout)
    except Exception:
        return None, "couldn't listen to it (is it a real song file?)"
    try:
        data = lookup(key, fp["duration"], fp["fingerprint"])
    except Exception:
        return None, "couldn't reach the song-recognition service, will try again later"
    if data.get("status") != "ok":
        if (data.get("error") or {}).get("code") == 4:
            return None, "the song-recognition key isn't working. Run: mythstead music --connect"
        return None, "couldn't recognise it. Put it in a folder like 'Artist - Album' and it'll be picked up"
    time.sleep(0.4)                                               # AcoustID asks for at most 3 lookups a second
    m = best_match(data)
    return (m, None) if m else (None, "couldn't recognise it. Put it in a folder like 'Artist - Album' and it'll be picked up")


def write_tags(path, m, workdir):
    """Write the recognised details into the song file itself (a copy is made, then swapped in)."""
    ext = os.path.splitext(path)[1].lower()
    os.makedirs(workdir, exist_ok=True)
    tmp = os.path.join(workdir, f"tagging-{os.getpid()}{ext}")
    meta = {"title": m["title"], "artist": m["artist"], "album_artist": m["album_artist"], "album": m["album"]}
    if m.get("track"): meta["track"] = str(m["track"])
    if m.get("disc"): meta["disc"] = f'{m["disc"]}/{m["discs"]}' if m.get("discs") else str(m["disc"])
    if m.get("year"): meta["date"] = str(m["year"])
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", path, "-map", "0", "-c", "copy", "-map_metadata", "0"]
    for k, v in meta.items():
        cmd += ["-metadata", f"{k}={v}"]
    if ext == ".mp3":
        cmd += ["-id3v2_version", "3"]
    try:
        r = subprocess.run(cmd + [tmp], capture_output=True, text=True, timeout=300)
        if r.returncode != 0 or not os.path.getsize(tmp):
            raise RuntimeError(r.stderr[-200:])
        st = os.stat(path)
        os.replace(tmp, path)
        os.utime(path, (st.st_atime, st.st_mtime))
        return True
    except Exception:
        try: os.remove(tmp)
        except OSError: pass
        return False


def fetch_cover(release_id, folder):
    if not release_id or any(COVERS.match(f) for f in os.listdir(folder)):
        return
    try:
        req = urllib.request.Request(f"{COVER_ART}/release/{release_id}/front-500", headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            img = r.read()
        if len(img) > 1000:
            with open(os.path.join(folder, "cover.jpg"), "wb") as f:
                f.write(img)
    except Exception:
        pass


def connect():
    import getpass
    print("This lets Apollo recognise songs that come with no details, by how they sound.")
    print("You need a free AcoustID key (personal use is free). You only do this once:")
    print("  1. Go to https://acoustid.org/new-application and sign in (a MusicBrainz or Google account works).")
    print("  2. Application name: Apollo · Version: 1.0 · Website: leave empty → Register.")
    print("  3. Copy the API key it shows and paste it below. It's typed hidden; don't share it with anyone.")
    if not shutil.which("fpcalc"):
        print("\nFirst install the listening tool:  sudo apt install libchromaprint-tools   then run this again.")
        return 1
    key = getpass.getpass("AcoustID API key: ").strip()
    if not key:
        print("Nothing entered, nothing changed."); return 1
    try:
        data = lookup(key, 30, "AQAAAA")
    except Exception:
        print("✗ Couldn't reach AcoustID. Check the internet connection and try again."); return 1
    if (data.get("error") or {}).get("code") == 4:
        print("✗ AcoustID didn't accept that key. Check you copied all of it, then run this again."); return 1
    os.makedirs(os.path.dirname(KEY_FILE), exist_ok=True)
    fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(key + "\n")
    print("✓ Connected. Songs with no details will now be recognised, tagged and given their album cover.")
    return 0


def fix(paths, music):
    """Recognise songs already in the library again (ignoring what's written in them) and move them if needed."""
    key = acoustid_key()
    if not key or not shutil.which("fpcalc"):
        print("Song recognition isn't on yet. Run:  mythstead music --connect"); return 1
    for path in paths:
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isfile(path) or os.path.splitext(path)[1].lower() not in AUDIO:
            print(f"· {path}: not a song file"); continue
        m, problem = recognise(path, key)
        if not m:
            print(f"· {os.path.basename(path)}: {problem}"); continue
        info = (safe(m["album_artist"]), safe(m["album"]), m.get("disc"), m.get("discs"), m.get("track"), safe(m["title"]))
        dst = destination(music, info, os.path.splitext(path)[1])
        if not write_tags(path, m, os.path.join(music, ".tagging")):
            print(f"· {os.path.basename(path)}: recognised, but couldn't write the details into it"); continue
        if os.path.abspath(dst) == path:
            print(f"✓ Already right: {os.path.relpath(dst, music)}"); continue
        if os.path.exists(dst):
            print(f"· {os.path.basename(path)} is {os.path.relpath(dst, music)}, which you already have. Left where it is."); continue
        old_dir = os.path.dirname(path)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(path, dst)
        fetch_cover(m["release_id"], os.path.dirname(dst))
        print(f"✓ Moved to {os.path.relpath(dst, music)}")
        # The old album folder: if no songs are left in it, take away the cover we added and the empty folders.
        if not any(os.path.splitext(f)[1].lower() in AUDIO for f in os.listdir(old_dir)):
            for f in os.listdir(old_dir):
                if COVERS.match(f):
                    os.remove(os.path.join(old_dir, f))
            d = old_dir
            while d.startswith(music + os.sep) and not os.listdir(d):
                os.rmdir(d); d = os.path.dirname(d)
    try: os.rmdir(os.path.join(music, ".tagging"))
    except OSError: pass
    print("→ Apollo picks up the changes within a minute or two. If not, click 'Scan for new media' in Olympus.")
    return 0


def main():
    ap = argparse.ArgumentParser(description="File new music from the inbox into the Apollo library.")
    ap.add_argument("--media", default=os.environ.get("MEDIA_DIR", "/srv/media"))
    ap.add_argument("--music", default=os.environ.get("MUSIC_DIR"))
    ap.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    ap.add_argument("--quiet", action="store_true", help="only print when something happens")
    ap.add_argument("--connect", action="store_true", help="turn on song recognition (one-time AcoustID key)")
    ap.add_argument("--fix", nargs="+", metavar="SONG", help="recognise songs already in the library again and move them if wrong")
    a = ap.parse_args()
    if a.connect:
        return connect()
    if a.fix:
        return fix(a.fix, (a.music or os.path.join(a.media.rstrip("/"), "music")).rstrip("/"))
    media = a.media.rstrip("/")
    inbox = os.path.join(media, "inbox")
    music = (a.music or os.path.join(media, "music")).rstrip("/")
    if not os.path.isdir(inbox):
        print(f"No inbox at {inbox}."); return 1
    lock = open(os.path.join(inbox, ".tidy.lock"), "w")         # one inbox job at a time
    fcntl.flock(lock, fcntl.LOCK_EX)
    if not shutil.which("ffprobe"):
        print("ffprobe is missing (it comes with Navidrome). Install it with:  sudo apt install ffmpeg"); return 1

    songs = []
    for root, dirs, files in os.walk(inbox):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (root == inbox and d == "documents")]   # documents/ is Athena's
        songs += [os.path.join(root, f) for f in files if os.path.splitext(f)[1].lower() in AUDIO]

    moved, left, albums, cover_moves, releases, recognised = [], [], {}, {}, {}, 0
    key = acoustid_key() if shutil.which("fpcalc") else ""
    for src in sorted(songs):
        rel = os.path.relpath(src, inbox)
        if re.search(r"(?i)audio ?books?", rel) or re.search(r"(?i)audio ?books?|spoken|speech", tags(src).get("genre", "")):
            continue                                              # an audiobook: Clio's inbox files it
        if not settled(src):
            left.append(f"{rel}: still copying, will try again shortly"); continue
        info = identify(src, inbox)
        release_id = None
        if not info and key:
            m, problem = recognise(src, key)
            if not m:
                left.append(f"{rel}: {problem}"); continue
            if not a.dry_run and not write_tags(src, m, os.path.join(inbox, ".tagging")):
                left.append(f"{rel}: recognised as {m['title']} by {m['artist']}, but couldn't write that into the file"); continue
            recognised += 1
            release_id = m["release_id"]
            info = (safe(m["album_artist"]), safe(m["album"]), m.get("disc"), m.get("discs"), m.get("track"), safe(m["title"]))
        if not info:
            hint = "Put it in a folder like 'Artist - Album'" if key else \
                   "To have songs like this recognised automatically, run once: mythstead music --connect. Or put it in a folder like 'Artist - Album'"
            left.append(f"{rel}: no artist/album in the song's details. {hint}")
            continue
        dst = destination(music, info, os.path.splitext(src)[1])
        if os.path.exists(dst):
            left.append(f"{rel}: you already have {os.path.relpath(dst, music)}"); continue
        if dst in [d for _, d in moved]:
            left.append(f"{rel}: same name as another song in this batch ({os.path.relpath(dst, music)})"); continue
        moved.append((src, dst))
        if release_id:
            releases.setdefault(os.path.dirname(dst), release_id)
        albums.setdefault((info[0], info[1]), 0)
        albums[(info[0], info[1])] += 1
        cover_moves.setdefault(os.path.dirname(src), os.path.dirname(dst))

    if not a.dry_run:
        for src, dst in moved:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
        for srcdir, dstdir in cover_moves.items():                # cover pictures go with the album
            try:
                for f in os.listdir(srcdir):
                    if COVERS.match(f) and not os.path.exists(os.path.join(dstdir, f)):
                        shutil.move(os.path.join(srcdir, f), os.path.join(dstdir, f))
            except OSError:
                pass
        for folder, release_id in releases.items():               # album covers for recognised songs
            fetch_cover(release_id, folder)
        for root, dirs, files in os.walk(inbox, topdown=False):  # tidy away folders that are now empty
            if root not in (inbox, os.path.join(inbox, "documents")) and not os.listdir(root):
                try: os.rmdir(root)
                except OSError: pass

    verb = "Would file" if a.dry_run else "Filed"
    if recognised:
        print(f"· {'Would recognise' if a.dry_run else 'Recognised'} {recognised} song{'s' if recognised != 1 else ''} by sound")
    for _, dst in moved:
        print(f"✓ {verb} {os.path.relpath(dst, music)}")
    for l in left:
        if not (a.quiet and "still copying" in l):
            print(f"· Left in inbox: {l}")
    if not moved and not left and not a.quiet:
        print("No music in the inbox.")
    if moved and not a.dry_run:
        stamp = time.strftime("%Y-%m-%d %H:%M")
        try:
            with open(os.path.expanduser("~/.mythstead/music-tidy.log"), "a") as log:
                log.writelines(f"{stamp}  {os.path.relpath(d, music)}\n" for _, d in moved)
        except OSError:
            pass
        parts = [f"{al} by {ar} ({n} song{'s' if n != 1 else ''})" for (ar, al), n in list(albums.items())[:4]]
        more = f" and {len(albums) - 4} more albums" if len(albums) > 4 else ""
        print("→ Apollo picks them up within a minute or two. If not, click 'Scan for new media' in Olympus.")
        notify("Added: " + "; ".join(parts) + more + ". In Apollo within a minute or two.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

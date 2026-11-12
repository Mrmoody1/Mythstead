#!/usr/bin/env python3
"""Tidy music from the inbox into your Apollo library.

Drop songs or whole albums into  /srv/media/inbox  (the same inbox films use).
This reads each song's own details (artist, album, track number) and files it:

    inbox/some download/03 - track.mp3   ->  music/Daft Punk/Discovery/03 Digital Love.mp3
    inbox/Album/CD2/01.flac               ->  music/Pink Floyd/The Wall/2-01 Hey You.flac

Cover pictures (cover.jpg, folder.jpg…) go with their album. It never deletes or
overwrites anything: songs with no details, songs still copying, and songs you
already have stay in the inbox. Needs ffprobe, which comes with Navidrome.

Songs with no details are recognised automatically, nothing to turn on:
  - by how they sound (AcoustID), when an AcoustID key is in place (Mythstead's own, or yours with --connect)
  - otherwise by their file name ("Artist - Title", or just the title), checked against MusicBrainz
    together with the song's length, and only used when it's clearly one song.
The artist, album, track number and year are written into the file, and the album cover comes
from the Cover Art Archive.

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
LRCLIB = os.environ.get("LRCLIB_URL", "https://lrclib.net")       # free, open lyrics (synced when they have them)
UA = {"User-Agent": "Apollo-home-music/1.0 (personal home server)"}
MIN_SCORE = 0.75


def acoustid_key():
    try:
        return open(KEY_FILE).read().strip()
    except OSError:
        return os.environ.get("ACOUSTID_CLIENT", "").strip()     # Mythstead's own key, when it has one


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
            return None, "the song-recognition service didn't accept the key"
        return None, "couldn't recognise it. Put it in a folder like 'Artist - Album' and it'll be picked up"
    time.sleep(0.4)                                               # AcoustID asks for at most 3 lookups a second
    m = best_match(data)
    return (m, None) if m else (None, "couldn't recognise it. Put it in a folder like 'Artist - Album' and it'll be picked up")


# ---------- recognising songs by their file name (MusicBrainz, no key needed) ----------
MUSICBRAINZ = os.environ.get("MUSICBRAINZ_URL", "https://musicbrainz.org/ws/2")
MB_UA = {"User-Agent": "Mythstead-Apollo/1.0 ( " + (os.environ.get("SUPPORT_URL") or "https://www.patreon.com/mythstead") + " )"}
SITE = re.compile(r"(?i)\b[a-z0-9]+\.(com|org|net|cc|io|me|to|ru|info|biz|co|tv|fm|xyz|app|site|online|top|club)\b")
NOISE = re.compile(r"(?i)\b(official( music)?( video| audio| lyric video| visualizer)?|lyrics?( video)?|audio|video|hd|hq|4k|"
                   r"full song|mp3|\d{3}\s?kbps|download|free|youtube|ytmp3|y2mate|"
                   r"(\d{4} )?remaster(ed)?( version)?( \d{4})?|mono|stereo( mix)?|explicit|clean)\b")


UNKNOWN = "couldn't tell which song this is from its name"


def plain(text):
    """For comparing titles: small letters and numbers only, without any '(2009 Remaster)' or '- Remastered' ending."""
    text = re.sub(r"\s[-–]\s.*(remaster|version|mix|edit|live|mono|stereo).*$", "", text, flags=re.I)
    text = re.sub(r"[\(\[][^\)\]]*[\)\]]", " ", text)
    text = re.sub(r"['’`]", "", text.lower())                    # don't = dont
    return re.sub(r"[^a-z0-9]+", " ", text.replace("&", " and ")).strip()


def guess_from_name(path):
    """('artist' or None, 'title') worked out from a file name like 'ytmp3free.cc_long-long-long-remastered-2009.mp3'."""
    stem = os.path.splitext(os.path.basename(path))[0].replace("_", " ")
    stem = SITE.sub(" ", stem)
    stem = re.sub(r"[\(\[][^\)\]]*[\)\]]", " ", stem)             # (Official Video), [HD]
    stem = re.sub(r"^\s*\d{1,3}\s*[-.\s]\s*", "", stem.strip(" -–—"))   # a leading track number
    artist = None
    parts = re.split(r"\s[-–—]\s|\s*[–—]\s*", stem)
    if len(parts) >= 2 and parts[0].strip() and parts[1].strip():
        artist, stem = parts[0], " ".join(parts[1:])
    clean = lambda t: re.sub(r"\s{2,}", " ", NOISE.sub(" ", re.sub(r"[.\-]+", " ", t))).strip(" -")
    title = re.sub(r"(?<!\d)(19[5-9]\d|20[0-4]\d)(?!\d)\s*$", "", clean(stem)).strip()
    if re.fullmatch(r"(?i)(track|audio|song|untitled|unknown)?\s*\d*", title):
        title = ""                                                # 'track01' says nothing about the song
    artist = clean(artist) if artist else None
    return (artist or None), title


def duration(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", path],
                             capture_output=True, text=True, timeout=30).stdout
        return float(json.loads(out or "{}").get("format", {}).get("duration") or 0)
    except Exception:
        return 0.0


def credit(ac):
    return "".join((c.get("name") or (c.get("artist") or {}).get("name", "")) + (c.get("joinphrase") or "") for c in ac or []).strip()


def mb_recordings(title, artist, fuzzy=False):
    """MusicBrainz's recordings called `title` (by `artist`, if given). Returns (data or None, why it failed).
    fuzzy: near matches of each word, so 'dont stop' finds "Don't Stop"."""
    if fuzzy:
        words = re.findall(r"[A-Za-z0-9]+", title)
        q = "recording:(" + " AND ".join(w + ("~" if len(w) > 3 else "") for w in words) + ")" if words else f'recording:"{title}"'
    else:
        q = f'recording:"{title}"'
    q += (f' AND artist:"{artist}"' if artist else "")
    url = f"{MUSICBRAINZ}/recording?" + urllib.parse.urlencode({"query": q.replace("\\", ""), "fmt": "json", "limit": "50"})
    why = ""
    for attempt in range(3):                                      # it sometimes says "busy, try again"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=MB_UA), timeout=20) as r:
                data = json.load(r)
            time.sleep(1.1)                                       # MusicBrainz asks for at most one look-up a second
            return data, ""
        except urllib.error.HTTPError as e:
            why = f"it answered {e.code}"
        except Exception as e:
            why = str(getattr(e, "reason", "") or e)[:80]
        time.sleep(1.1 + attempt * 2)
    return None, why


def note(line):
    try:
        with open(os.path.expanduser("~/.mythstead/music-recognise.log"), "a") as log:
            log.write(f"{time.strftime('%Y-%m-%d %H:%M')}  {line}\n")
    except OSError:
        pass


LIBRARY_ALBUMS = set()        # "artist/album" (plain) of the albums you have, filled in when the inbox is tidied


def library_albums(music):
    out = set()
    try:
        for ar in os.listdir(music):
            d = os.path.join(music, ar)
            if os.path.isdir(d) and not ar.startswith("."):
                for al in os.listdir(d):
                    if os.path.isdir(os.path.join(d, al)):
                        name = re.sub(r" [(]\d{4}[)]$", "", al)
                        out.add(plain(ar) + "/" + plain(name))
    except OSError:
        pass
    return out


AMBIGUOUS = "more than one song has that name, so it's left for you to say which"


def choose(data, title, artist, secs, prefer=()):
    """The best recording in a MusicBrainz answer. Returns (match or None, problem or None, how many were called that)."""
    want = plain(title)
    named, timed = [], []
    for rec in data.get("recordings") or []:
        if rec.get("score", 0) < 80 or plain(rec.get("title", "")) != want:
            continue
        who = credit(rec.get("artist-credit"))
        if artist and plain(artist) not in plain(who) and plain(who) not in plain(artist):
            continue
        named.append((who, rec))
        if secs and rec.get("length") and abs(rec["length"] / 1000 - secs) <= max(6, secs * 0.04):
            timed.append((who, rec))                              # the same length too: very likely this recording
    # Prefer matches of the same length; a downloaded file's length can be off, so fall back to the name alone (more strictly)
    cands, need = (timed, 0.7) if timed else (named, 0.8)
    if not cands:
        return None, None, 0
    counts = {}
    for who, _ in cands:
        counts[plain(who)] = counts.get(plain(who), 0) + 1
    ranked = sorted(counts, key=counts.get, reverse=True)
    top = ranked[0]
    if not artist:
        # With only a title: an artist you already have (in your library, or in this batch) settles it;
        # otherwise only when one artist clearly owns the song (the original, not the covers of it)
        mine = [w for w in ranked if w in prefer]
        if mine:
            top = mine[0]
        elif counts[top] / len(cands) < need:
            second = counts[ranked[1]] if len(ranked) > 1 else 0
            if not (counts[top] >= 3 and counts[top] >= 2 * second):
                return None, AMBIGUOUS, len(cands)
        elif len(counts) > 1 and counts[top] < 2:
            return None, AMBIGUOUS, len(cands)
    recs = [rec for who, rec in cands if plain(who) == top]
    best = None
    for rec in recs:
        for rel in rec.get("releases") or []:
            rg = rel.get("release-group") or {}
            kind = (rg.get("primary-type") or "").lower()
            extra = {t.lower() for t in rg.get("secondary-types") or []}
            penalty = (0 if kind == "album" and not extra else 1 if kind in ("single", "ep") and not extra else
                       3 if {"live", "compilation", "remix", "soundtrack", "dj-mix"} & extra else 2)
            if (rel.get("status") or "Official") != "Official":
                penalty += 4
            by = plain(credit(rel.get("artist-credit")))
            if by and by != plain(credit(rec.get("artist-credit"))) and by != "various artists":
                penalty += 5                                      # someone else's album with it on ("... Plays Rumours")
            if f"{by}/{plain(rg.get('title') or rel.get('title') or '')}" in LIBRARY_ALBUMS:
                penalty -= 1                                      # an album you already have: put it with the others
            year = int((rel.get("date") or "9999")[:4] or 9999)
            if best is None or (penalty, year) < best[0]:
                best = ((penalty, year), rec, rel, rg)
    if not best:
        return None, None, len(cands)
    _, rec, rel, rg = best
    disc = track = None
    for med in rel.get("media") or []:
        disc = med.get("position")
        for t in med.get("track") or []:
            track = number(t.get("number"))
    year = (rel.get("date") or "")[:4]
    return {"title": rec["title"], "artist": credit(rec.get("artist-credit")),
            "album_artist": credit(rel.get("artist-credit")) or credit(rec.get("artist-credit")),
            "album": rg.get("title") or rel.get("title"), "year": int(year) if year.isdigit() else None,
            "disc": disc, "discs": None, "track": track, "release_id": rel.get("id")}, None, len(cands)


def find(title, artist, secs, prefer=()):
    """Look a title up (exactly, then nearly). Returns (match, problem, how many, None) or (None, None, 0, why it failed)."""
    data, why = mb_recordings(title, artist)
    if data is None:
        return None, None, 0, why
    m, problem, n = choose(data, title, artist, secs, prefer)
    if n == 0:
        data, _ = mb_recordings(title, artist, fuzzy=True)
        if data:
            m, problem, n = choose(data, title, artist, secs, prefer)
    return m, problem, n, None


def recognise_by_name(path, guess=None, prefer=(), try_artists=()):
    """Look a song up by its file name (or by what you said it is) and its length. Returns (match or None, problem or None).
    prefer: artists you already have (plain names), to settle a title several artists have recorded.
    try_artists: artists in this same batch, to look the title up with each of them."""
    artist, title = guess or guess_from_name(path)
    if len(plain(title)) < 2:
        return None, None
    secs = duration(path)
    m, problem, n, why = find(title, artist, secs, prefer)
    if why is not None:
        note(f"{os.path.basename(path)}: couldn't reach {MUSICBRAINZ} ({why})")
        return None, f"couldn't reach the music database ({why}), will try again later"
    note(f"{os.path.basename(path)}: looked for {artist or '?'} / {title} ({int(secs)}s): {n} found{', ' + problem if problem else ''}")
    if m or artist or guess:
        return m, problem
    # Only a title: songs downloaded together are usually by the same artist, so try theirs
    for who in list(dict.fromkeys(try_artists))[:4]:
        m2, _, _, _ = find(title, who, secs)
        if m2:
            note(f"{os.path.basename(path)}: {title} by {who}, like the others in this batch")
            return m2, None
    if n:
        return None, problem                                      # a real song's name, just by several artists
    # Nothing's called that: the artist's name is probably in it too ('fleetwood-mac-the-chain'), so try splitting it
    words = title.split()
    splits = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, min(5, len(words)))]
    splits += [(" ".join(words[-i:]), " ".join(words[:-i])) for i in range(1, min(4, len(words)))]
    for who, what in splits:
        if len(plain(what)) < 2 or len(plain(who)) < 2:
            continue
        m2, _, _, _ = find(what, who, secs)
        if m2:
            note(f"{os.path.basename(path)}: worked out as {what} by {who}")
            return m2, None
    return None, None


def write_tags(path, m, workdir):
    """Write the recognised details into the song file itself (a copy is made, then swapped in)."""
    ext = os.path.splitext(path)[1].lower()
    os.makedirs(workdir, exist_ok=True)
    tmp = os.path.join(workdir, f"tagging-{os.getpid()}{ext}")
    meta = {"title": m["title"], "artist": m["artist"], "album_artist": m["album_artist"], "album": m["album"]}
    if m.get("track"): meta["track"] = str(m["track"])
    if m.get("disc"): meta["disc"] = f'{m["disc"]}/{m["discs"]}' if m.get("discs") else str(m["disc"])
    if m.get("year"): meta["date"] = str(m["year"])
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", path, "-map", "0", "-c", "copy", "-map_metadata", "0"]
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


# The details that make songs one album in Apollo (Navidrome tells albums apart by these, so they must match)
ALBUM_KEY = re.compile(r"(?i)^(album|album_artist|album ?artist|albumartist|date|year|original ?date|originalyear|release ?date|"
                       r"tdor|tory|release ?type|release ?status|barcode|label|catalog ?number|compilation|"
                       r"musicbrainz[ _]?(album|release[ _]?group)[ _]?(id|artist ?id|type|status|release ?country)|"
                       r"musicbrainz[ _]album[ _]artist[ _]id|musicbrainz_albumartistid|musicbrainz_albumid|musicbrainz_releasegroupid)$")


def raw_tags(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", path],
                             capture_output=True, text=True, timeout=30).stdout
        return json.loads(out or "{}").get("format", {}).get("tags", {}) or {}
    except Exception:
        return {}


def album_part(t):
    return {k: v for k, v in t.items() if ALBUM_KEY.match(k.strip())}


def retag(path, sets, removes, workdir):
    """Set and remove tags in a song file (copy, then swap in)."""
    ext = os.path.splitext(path)[1].lower()
    os.makedirs(workdir, exist_ok=True)
    tmp = os.path.join(workdir, f"retag-{os.getpid()}{ext}")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", path, "-map", "0", "-c", "copy", "-map_metadata", "0"]
    for k, v in sets.items():
        cmd += ["-metadata", f"{k}={v}"]
    for k in removes:
        cmd += ["-metadata", f"{k}="]
    if ext == ".mp3":
        cmd += ["-id3v2_version", "3"]
    try:
        r = subprocess.run(cmd + [tmp], capture_output=True, text=True, timeout=300)
        if r.returncode != 0 or not os.path.getsize(tmp):
            raise RuntimeError(r.stderr[-200:])
        os.replace(tmp, path)                                     # a new time on it, so Apollo reads it again
        return True
    except Exception:
        try: os.remove(tmp)
        except OSError: pass
        return False


def songs_in(folder):
    try:
        return sorted(os.path.join(folder, f) for f in os.listdir(folder) if os.path.splitext(f)[1].lower() in AUDIO)
    except OSError:
        return []


def same_album(folder, workdir, only=None):
    """Songs in one album folder that have the same album name get the same album details (artist, year, release
    ids), taken from the version most of them already have, so Apollo shows them as one album. The album's name
    itself is never changed: a song you've put in an album keeps the album you chose.
    Returns how many songs changed. only: just these songs (the newcomers follow the album, not the other way)."""
    songs = songs_in(folder)
    if len(songs) < 2:
        return 0
    parts = {p: album_part(raw_tags(p)) for p in songs}
    norm = lambda k: k.lower().replace(" ", "").replace("_", "")
    name = lambda t: plain(next((v for k, v in t.items() if norm(k) == "album"), ""))
    key = lambda t: tuple(sorted((norm(k), v) for k, v in t.items()))
    changed = 0
    for album in {name(t) for t in parts.values()}:
        group = [p for p in songs if name(parts[p]) == album]
        if len(group) < 2:
            continue
        mine_only = only
        counts = {}
        for p in group:
            if not (mine_only and p in mine_only):
                counts[key(parts[p])] = counts.get(key(parts[p]), 0) + 1
        if not counts:                                            # all of them are new here: they agree among themselves
            mine_only = None
            for p in group:
                counts[key(parts[p])] = counts.get(key(parts[p]), 0) + 1
        ref_key = max(counts, key=counts.get)
        ref = next(parts[p] for p in group if key(parts[p]) == ref_key and not (mine_only and p in mine_only))
        ref_norm = {norm(k): k for k in ref}
        for p in group:
            if (mine_only and p not in mine_only) or key(parts[p]) == ref_key:
                continue
            mine = parts[p]
            removes = [k for k in mine if norm(k) not in ref_norm]
            sets = dict(ref)
            for k in list(mine):                                  # same tag under another spelling: replace, don't double
                if norm(k) in ref_norm and ref_norm[norm(k)] != k:
                    removes.append(k)
            if retag(p, sets, removes, workdir):
                changed += 1
    return changed


def tidy_albums(music, quiet=False):
    """Every album folder in the library: one album in Apollo, not several with the same name."""
    total, albums = 0, 0
    for ar in sorted(os.listdir(music)):
        d = os.path.join(music, ar)
        if not os.path.isdir(d) or ar.startswith("."):
            continue
        for al in sorted(os.listdir(d)):
            f = os.path.join(d, al)
            if os.path.isdir(f):
                if not quiet:
                    print(f"  … {ar} · {al}", flush=True)
                n = same_album(f, os.path.join(music, ".tagging"))
                if n:
                    total += n; albums += 1
                    if not quiet:
                        print(f"✓ {ar} · {al}: {n} song{'s' if n != 1 else ''} joined the rest of the album")
    try: os.rmdir(os.path.join(music, ".tagging"))
    except OSError: pass
    return total, albums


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


def has_cover(folder, songs):
    """A cover picture in the album's folder, or one inside the songs themselves."""
    if any(COVERS.match(f) for f in os.listdir(folder)):
        return True
    if not shutil.which("ffprobe"):
        return False                                             # can't look inside the songs: go by the folder
    try:
        out = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", "-select_streams", "v", songs[0]],
                             capture_output=True, text=True, timeout=30).stdout
        return bool(json.loads(out or "{}").get("streams"))
    except Exception:
        return False


def album_names(folder, music, song):
    """(artist, album) for an album folder: from the song's own details, else from the folders (music/Artist/Album)."""
    t = tags(song) if shutil.which("ffprobe") else {}
    rel = os.path.relpath(folder, music).split(os.sep)
    artist = t.get("album_artist") or t.get("albumartist") or t.get("album artist") or t.get("artist") or (rel[0] if len(rel) > 1 else "")
    album = t.get("album") or rel[-1]
    album = re.sub(r"\s*[\(\[](?:\d{4}|[^)\]]*(?:remaster|deluxe|edition|version|anniversary|mono|stereo)[^)\]]*)[\)\]]", "", album, flags=re.I).strip()
    return artist.strip(), album


def missing_covers(music, quiet=False, limit=25, force=False):
    """Albums in the library with no cover at all get one from the Cover Art Archive, found by the album's name
    and artist on MusicBrainz. Each album is only looked up once a week (unless asked by hand), at most 25 a run
    (MusicBrainz asks for one look-up a second). Never replaces a cover you have."""
    state_file = os.path.expanduser("~/.mythstead/covers-tried.json")
    try:
        tried = {} if force else json.load(open(state_file))
    except (OSError, ValueError):
        tried = {}
    now, done, found, have, notfound, skipped, problem = time.time(), 0, [], 0, [], 0, ""
    for root, dirs, files in os.walk(music):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        songs = sorted(os.path.join(root, f) for f in files if os.path.splitext(f)[1].lower() in AUDIO)
        if not songs:
            continue
        if has_cover(root, songs):
            have += 1; continue
        if now - tried.get(root, 0) < 7 * 86400:
            skipped += 1; continue
        if done >= limit:
            skipped += 1; continue
        done += 1
        tried[root] = now
        artist, album = album_names(root, music, songs[0])
        q = f'releasegroup:"{album}"' + (f' AND artist:"{artist}"' if artist else "")
        url = f"{MUSICBRAINZ}/release-group?" + urllib.parse.urlencode({"query": q.replace("\\", ""), "fmt": "json", "limit": "10"})
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=MB_UA), timeout=20) as r:
                groups = json.load(r).get("release-groups") or []
        except Exception as e:
            tried.pop(root, None)                                 # couldn't ask: try again next time
            problem = f"couldn't reach MusicBrainz ({str(getattr(e, 'reason', '') or e)[:60]})"
            time.sleep(1.1); continue
        time.sleep(1.1)
        want, got = plain(album), False
        for g in sorted(groups, key=lambda g: -(g.get("score") or 0)):
            title = plain(g.get("title", ""))
            if (g.get("score") or 0) < 80 or not (title == want or (len(want) > 3 and (title.startswith(want) or want.startswith(title)))):
                continue
            try:
                req = urllib.request.Request(f"{COVER_ART}/release-group/{g['id']}/front-500", headers=UA)
                with urllib.request.urlopen(req, timeout=30) as r:
                    img = r.read()
            except Exception:
                continue
            if len(img) > 1000:
                with open(os.path.join(root, "cover.jpg"), "wb") as f:
                    f.write(img)
                found.append(os.path.relpath(root, music)); got = True
                break
        if not got:
            notfound.append(f"{os.path.relpath(root, music)} (looked for “{album}”" + (f" by {artist}" if artist else "") + ")")
    try:
        os.makedirs(os.path.dirname(state_file), exist_ok=True)
        json.dump(tried, open(state_file, "w"))
    except OSError:
        pass
    for f in found:
        print(f"✓ Found the cover for {f}")
    if not quiet or force:
        for n in notfound:
            print(f"· No cover found for {n}")
    if force:
        print(f"Music folder: {music}")
        print(f"Albums: {have + done + skipped} · already had a cover: {have} · looked up: {done}" + (f" · left for later: {skipped}" if skipped else ""))
        if problem:
            print(f"✗ Some weren't looked up: {problem}. Check the internet connection and try again.")
    return found


def song_info(path, music):
    """(artist, title, album, seconds) for a song: its own details, else Artist/Album/NN Title from the folders."""
    t = tags(path) if shutil.which("ffprobe") else {}
    rel = os.path.relpath(path, music).split(os.sep)
    stem = re.sub(r"^\d+(?:-\d+)?\s*[-.]?\s*", "", os.path.splitext(rel[-1])[0])
    artist = t.get("artist") or t.get("album_artist") or (rel[0] if len(rel) > 2 else "")
    title = t.get("title") or stem
    album = t.get("album") or re.sub(r"\s*\(\d{4}\)$", "", rel[-2] if len(rel) > 2 else "")
    secs = duration(path) if shutil.which("ffprobe") else None
    return artist.strip(), title.strip(), album.strip(), secs


def lrclib(artist, title, album, secs):
    """Lyrics from LRCLIB: synced (.lrc with times) when it has them, else the plain words. None if it has neither."""
    q = {"artist_name": artist, "track_name": title}
    if album:
        q["album_name"] = album
    if secs:
        q["duration"] = str(int(round(secs)))
    tries = [f"{LRCLIB}/api/get?" + urllib.parse.urlencode(q),
             f"{LRCLIB}/api/search?" + urllib.parse.urlencode({"artist_name": artist, "track_name": title})]
    for url in tries:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=MB_UA), timeout=20) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                continue
            raise
        for hit in (d if isinstance(d, list) else [d]):
            if not isinstance(hit, dict):
                continue
            if secs and hit.get("duration") and abs(hit["duration"] - secs) > 6:
                continue                                          # a different version (live, remix…)
            if plain(hit.get("trackName", title)) != plain(title):
                continue
            if hit.get("syncedLyrics"):
                return hit["syncedLyrics"]
            if hit.get("plainLyrics"):
                return hit["plainLyrics"]
            if hit.get("instrumental"):
                return "[00:00.00] ♪ Instrumental"
    return None


def lyrics_for(path, music):
    """Find and save the lyrics for one song next to it (Song.lrc). Returns the text, or None."""
    artist, title, album, secs = song_info(path, music)
    if not (artist and title):
        return None
    text = lrclib(artist, title, album, secs)
    if text:
        with open(os.path.splitext(path)[0] + ".lrc", "w", encoding="utf-8") as f:
            f.write(text.strip() + "\n")
    return text


def missing_lyrics(music, quiet=False, limit=100, force=False):
    """Songs with no lyrics get them from LRCLIB, saved as a .lrc file next to the song (Navidrome reads those).
    Each song is looked up once a month (unless asked by hand), at most 100 a run. Never replaces lyrics you have."""
    state_file = os.path.expanduser("~/.mythstead/lyrics-tried.json")
    try:
        tried = {} if force else json.load(open(state_file))
    except (OSError, ValueError):
        tried = {}
    now, n, found, have, none, problem = time.time(), 0, 0, 0, 0, ""
    for root, dirs, files in os.walk(music):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for f in sorted(files):
            if os.path.splitext(f)[1].lower() not in AUDIO:
                continue
            path = os.path.join(root, f)
            if os.path.exists(os.path.splitext(path)[0] + ".lrc"):
                have += 1; continue
            if now - tried.get(path, 0) < 30 * 86400 or n >= limit:
                continue
            n += 1
            try:
                got = lyrics_for(path, music)
            except Exception as e:
                problem = f"couldn't reach LRCLIB ({str(getattr(e, 'reason', '') or e)[:60]})"
                break
            tried[path] = now
            if got:
                found += 1
                if not quiet or force:
                    print(f"✓ Lyrics for {os.path.relpath(path, music)}")
            else:
                none += 1
            time.sleep(0.25)
    try:
        os.makedirs(os.path.dirname(state_file), exist_ok=True)
        json.dump(tried, open(state_file, "w"))
    except OSError:
        pass
    if force:
        print(f"Songs: {have + n} · already had lyrics: {have} · looked up: {n} · found: {found}" + (f" · not in LRCLIB: {none}" if none else ""))
        if problem:
            print(f"✗ Stopped early: {problem}. Check the internet connection and run it again; it carries on where it stopped.")
    return found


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
    key = acoustid_key() if shutil.which("fpcalc") else ""
    for path in paths:
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isfile(path) or os.path.splitext(path)[1].lower() not in AUDIO:
            print(f"· {path}: not a song file"); continue
        m, problem = recognise(path, key) if key else (None, None)
        if not m:
            m, problem2 = recognise_by_name(path)
            problem = problem2 or problem or "couldn't recognise it"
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
    ap.add_argument("--covers", action="store_true", help="find covers for albums in the library that have none")
    ap.add_argument("--lyrics", action="store_true", help="find lyrics for songs in the library that have none")
    ap.add_argument("--name", metavar="SONG", help="a song in the inbox you've said what it is (with --artist and --title)")
    ap.add_argument("--artist", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--albums", action="store_true", help="make each album folder one album in Apollo (same album details)")
    ap.add_argument("--fix", nargs="+", metavar="SONG", help="recognise songs already in the library again and move them if wrong")
    a = ap.parse_args()
    if a.connect:
        return connect()
    if a.fix:
        return fix(a.fix, (a.music or os.path.join(a.media.rstrip("/"), "music")).rstrip("/"))
    media = a.media.rstrip("/")
    inbox = os.path.join(media, "inbox")
    music = (a.music or os.path.join(media, "music")).rstrip("/")
    if a.albums:
        if not os.path.isdir(music):
            print(f"No music folder at {music}."); return 1
        n, al = tidy_albums(music, a.quiet)
        if n or not a.quiet:
            print(f"{n} song{'s' if n != 1 else ''} in {al} album{'s' if al != 1 else ''} put together." if n else "Every album is already in one piece.")
        return 0
    if a.lyrics:
        if not os.path.isdir(music):
            print(f"No music folder at {music}."); return 1
        print("Looking up lyrics (about 4 songs a second)…")
        found = missing_lyrics(music, limit=100000, force=True)
        if found:
            print("Apollo shows them after its next scan ('Scan for new media' in Olympus), or straight away when you open a song's lyrics.")
        return 0
    if a.covers:
        if not os.path.isdir(music):
            print(f"No music folder at {music}. Use  --media  with the folder your films and music are in."); return 1
        found = missing_covers(music, limit=500, force=True)
        print(f"{len(found)} cover{'s' if len(found) != 1 else ''} found." + (" Apollo shows them after its next scan ('Scan for new media' in Olympus)." if found else ""))
        return 0
    if not os.path.isdir(inbox):
        print(f"No inbox at {inbox}."); return 1
    if a.name:
        # you said what it is: find the album and cover if we can, write it into the file, then file it as usual
        src = os.path.realpath(os.path.join(inbox, a.name))
        artist, title = a.artist.strip()[:200], a.title.strip()[:200]
        if not src.startswith(os.path.realpath(inbox) + os.sep) or not os.path.isfile(src) or not (artist and title):
            print(f"· Left in inbox: {a.name}: needs the artist and the song's name"); return 1
        m, _ = recognise_by_name(src, (artist, title))
        if not m or m.get("year") is None and not m.get("album"):
            m = {"title": title, "artist": artist, "album_artist": artist, "album": title, "year": None,
                 "disc": None, "discs": None, "track": None, "release_id": None}     # not in the database: file it as a single
        if not write_tags(src, m, os.path.join(inbox, ".tagging")):
            print(f"· Left in inbox: {a.name}: couldn't write those details into the file"); return 1
        os.utime(src, (time.time() - 600, time.time() - 600))
        named = (src, m.get("release_id"))
    else:
        named = (None, None)
    lock = open(os.path.join(inbox, ".tidy.lock"), "w")         # one inbox job at a time
    fcntl.flock(lock, fcntl.LOCK_EX)
    if not shutil.which("ffprobe"):
        print("ffprobe is missing (it comes with Navidrome). Install it with:  sudo apt install ffmpeg"); return 1

    songs = []
    for root, dirs, files in os.walk(inbox):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (root == inbox and d == "documents")]   # documents/ is Athena's
        songs += [os.path.join(root, f) for f in files if os.path.splitext(f)[1].lower() in AUDIO]

    moved, left, albums, cover_moves, releases, recognised, dupes = [], [], {}, {}, {}, 0, []
    key = acoustid_key() if shutil.which("fpcalc") else ""
    # artists you already have: a song title several artists have recorded goes to the one in your library
    have = set()
    if os.path.isdir(music):
        have = {plain(d) for d in os.listdir(music) if not d.startswith(".") and os.path.isdir(os.path.join(music, d))}
    plan, pending, batch = [], [], []
    LIBRARY_ALBUMS.update(library_albums(music))

    def found(src, rel, m):
        nonlocal recognised
        if not a.dry_run and not write_tags(src, m, os.path.join(inbox, ".tagging")):
            left.append(f"{rel}: recognised as {m['title']} by {m['artist']}, but couldn't write that into the file"); return
        recognised += 1
        batch.extend([m["album_artist"], m["artist"]])
        plan.append((src, rel, (safe(m["album_artist"]), safe(m["album"]), m.get("disc"), m.get("discs"), m.get("track"), safe(m["title"])), m["release_id"]))

    for src in sorted(songs):
        rel = os.path.relpath(src, inbox)
        if re.search(r"(?i)audio ?books?", rel) or re.search(r"(?i)audio ?books?|spoken|speech", tags(src).get("genre", "")):
            continue                                              # an audiobook: Clio's inbox files it
        if not settled(src):
            left.append(f"{rel}: still copying, will try again shortly"); continue
        info = identify(src, inbox)
        if info:
            plan.append((src, rel, info, named[1] if os.path.realpath(src) == named[0] else None))
            if info[0]:
                batch.append(info[0])
            continue
        m, problem = recognise(src, key) if key else (None, None)
        if not m:                                                 # by sound didn't work (or isn't available): try its name
            m, by_name = recognise_by_name(src, prefer=have)
            problem = by_name or problem
        if m:
            found(src, rel, m)
        else:
            pending.append((src, rel, problem))
    # songs downloaded together are usually by the same artists: look the rest up with theirs
    others = [x for x in dict.fromkeys(batch) if x and plain(x) not in ("various artists", "unknown")]
    for src, rel, problem in pending:
        m = None
        if others and not (problem or "").startswith("couldn't reach"):
            m, again = recognise_by_name(src, prefer=have | {plain(x) for x in others}, try_artists=others)
            problem = again or problem
        if m:
            found(src, rel, m)
        else:
            left.append(f"{rel}: {problem or UNKNOWN}")

    for src, rel, info, release_id in plan:
        dst = destination(music, info, os.path.splitext(src)[1])
        if os.path.exists(dst):
            if same_file(src, dst):                               # a second copy of a song you have: tidy it away
                if not a.dry_run:
                    os.remove(src)
                dupes.append(os.path.relpath(dst, music)); continue
            left.append(f"{rel}: a different copy of {os.path.relpath(dst, music)}, which you already have. Delete one of them")
            continue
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
        joined = {}
        for _, dst in moved:
            joined.setdefault(os.path.dirname(dst), set()).add(dst)
        for folder, new in joined.items():                        # songs added to an album you have: one album, not two
            same_album(folder, os.path.join(music, ".tagging"), only=new)
        for root, dirs, files in os.walk(inbox, topdown=False):  # tidy away folders that are now empty
            if root not in (inbox, os.path.join(inbox, "documents")) and not os.listdir(root):
                try: os.rmdir(root)
                except OSError: pass

    verb = "Would file" if a.dry_run else "Filed"
    if recognised:
        print(f"· {'Would recognise' if a.dry_run else 'Recognised'} {recognised} song{'s' if recognised != 1 else ''}")
    for _, dst in moved:
        print(f"✓ {verb} {os.path.relpath(dst, music)}")
    for d in dupes:
        print(f"= Already have {d}")
    for l in left:
        if not (a.quiet and "still copying" in l):
            print(f"· Left in inbox: {l}")
    if not a.dry_run and os.path.isdir(music):
        missing_covers(music, a.quiet)                            # albums with no cover: find one
        missing_lyrics(music, a.quiet)                            # songs with no lyrics: find them
    if not moved and not left and not dupes and not a.quiet:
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

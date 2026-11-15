#!/usr/bin/env python3
"""Tidy music from the inbox into your Apollo library.

Drop songs or whole albums into  /srv/media/inbox  (the same inbox films use).
This reads each song's own details (artist, album, track number) and files it:

    inbox/some download/03 - track.mp3   ->  music/Daft Punk/Discovery/03 Digital Love.mp3
    inbox/Album/CD2/01.flac               ->  music/Pink Floyd/The Wall/2-01 Hey You.flac

Cover pictures (cover.jpg, folder.jpg…) go with their album. It never deletes or
overwrites anything: songs with no details, songs still copying, and songs you
already have stay in the inbox. Needs ffprobe, which comes with Navidrome.

This is Lyra, Apollo's music tidier. It works entirely on this PC: songs with no details are worked out
from the songs they came with, from your own library (by name and length, or by how they sound) and from
their file names ("Artist - Song"). Anything it can't be sure of waits for "Say what it is" in Olympus.
What it works out is written into the file. Online lyrics and covers are optional extras, off until you
turn them on (Olympus › Settings › Music, or --online).

    mythstead music [--media /srv/media] [--music /srv/media/music] [--dry-run] [--quiet]
    mythstead music --fix "/srv/media/music/Artist/Album/03 Song.mp3"   (file a song again after fixing its details)
    mythstead music --online lyrics on|off      mythstead music --online covers on|off
    mythstead music --online identify on|off    (look up songs with no details by name, on MusicBrainz)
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


# ---------- online extras: off unless the owner turns them on (Olympus › Settings › Music) ----------
# Everything Lyra needs to file music works on this PC alone. These two optional extras ask outside services,
# so they stay off until someone switches them on.
SETTINGS = os.path.expanduser("~/.mythstead/lyra.json")
ONLINE = {"lyrics": "Online lyrics (from LRCLIB, a free lyrics library)",
          "covers": "Online album covers (from MusicBrainz and the Cover Art Archive)",
          "identify": "Online song naming (songs with no details are looked up on MusicBrainz by name)"}
COVER_ART = os.environ.get("COVER_ART_URL", "https://coverartarchive.org")
LRCLIB = os.environ.get("LRCLIB_URL", "https://lrclib.net")
MUSICBRAINZ = os.environ.get("MUSICBRAINZ_URL", "https://musicbrainz.org/ws/2")
UA = {"User-Agent": "Mythstead-Apollo/1.0 (personal home server)"}
MB_UA = {"User-Agent": "Mythstead-Apollo/1.0 ( " + (os.environ.get("SUPPORT_URL") or "https://www.patreon.com/mythstead") + " )"}


def online(what):
    """Is this online extra switched on? ('lyrics' or 'covers'). Off unless someone turned it on."""
    try:
        with open(SETTINGS) as f:
            return bool(json.load(f).get(what))
    except (OSError, ValueError, AttributeError):
        return False


def set_online(what, on):
    if what not in ONLINE:
        raise ValueError(what)
    try:
        with open(SETTINGS) as f:
            s = json.load(f)
        if not isinstance(s, dict):
            s = {}
    except (OSError, ValueError):
        s = {}
    s[what] = bool(on)
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    tmp = SETTINGS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(s, f)
    os.replace(tmp, SETTINGS)


def credit(ac):
    return "".join((c.get("name") or (c.get("artist") or {}).get("name", "")) + (c.get("joinphrase") or "") for c in ac or []).strip()



# ---------- Lyra: working out songs that come with no details, all on this PC ----------
# Lyra never asks an outside service who a song is. It goes by, in order:
#   1. the song's own details (artist, album, track), then the folders it came in ('Artist - Album/03 Song.mp3')
#   2. your own library: the same song by name and length, or by how it sounds (fpcalc, on this PC), is one you have
#   3. the songs it came with: an untagged song in a folder of tagged ones belongs to their album
#   4. its file name: 'Artist - Song.mp3' is filed as a single by that artist
# Anything still unclear waits in the inbox, with Olympus's "Say what it is" filled in with Lyra's best guess.
# Optional, off unless switched on (online identify): songs still missing an artist are looked up on MusicBrainz by
# their names, all together. A match is only used when at least two songs from the inbox agree on the same artist,
# so one ambiguous title ("Big Love") is never guessed on its own; it waits, with the likely artist filled in.
SITE = re.compile(r"(?i)\b[a-z0-9]+\.(com|org|net|cc|io|me|to|ru|info|biz|co|tv|fm|xyz|app|site|online|top|club)\b")
NOISE = re.compile(r"(?i)\b(official( music)?( video| audio| lyric video| visualizer)?|lyrics?( video)?|audio|video|hd|hq|4k|"
                   r"full song|mp3|\d{3}\s?kbps|download|free|youtube|ytmp3|y2mate|"
                   r"(\d{4} )?remaster(ed)?( version)?( \d{4})?|mono|stereo( mix)?|explicit|clean)\b")


UNKNOWN = "Lyra couldn't tell what this song is: it has no details and its name doesn't say"
NO_ARTIST = "Lyra couldn't tell who it's by. Press Say what it is: its name is filled in for you"
SUGGEST = os.path.expanduser("~/.mythstead/lyra-suggest.json")      # Olympus fills in "Say what it is" from this
MEMORY = os.path.expanduser("~/.mythstead/lyra-library.json")       # lengths and sounds of your songs, so each is measured once
LEARN_SECONDS = 45                                                   # at most this long a run measuring your library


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


def note(line):
    try:
        with open(os.path.expanduser("~/.mythstead/music-recognise.log"), "a") as log:
            log.write(f"{time.strftime('%Y-%m-%d %H:%M')}  {line}\n")
    except OSError:
        pass



def _pack(ints):
    import base64, struct
    return base64.b64encode(struct.pack(f"<{len(ints)}I", *[i & 0xFFFFFFFF for i in ints])).decode()


def _unpack(text):
    import base64, struct
    raw = base64.b64decode(text or "")
    return list(struct.unpack(f"<{len(raw) // 4}I", raw))


def sound_of(path):
    """A song's sound fingerprint (Chromaprint's fpcalc, run on this PC: nothing is sent anywhere). [] if it can't."""
    if not shutil.which("fpcalc"):
        return []
    try:
        out = subprocess.run(["fpcalc", "-raw", "-json", "-length", "120", path], capture_output=True, text=True, timeout=120).stdout
        return [int(x) & 0xFFFFFFFF for x in json.loads(out or "{}").get("fingerprint") or []]
    except Exception:
        return []


_bits = (lambda x: x.bit_count()) if hasattr(int, "bit_count") else (lambda x: bin(x).count("1"))


def sounds_alike(a, b):
    """How alike two fingerprints are, 0 to 1 (the same recording, even as a different file, is about 0.9 or more;
    two different songs are about 0.5). Lines them up a little either way, in case one starts a moment later."""
    if len(a) < 40 or len(b) < 40:
        return 0.0
    best = 0.0
    for off in range(-16, 17):
        x, y = (a[off:], b) if off >= 0 else (a, b[-off:])
        n = min(len(x), len(y), 600)
        if n < 40:
            continue
        diff = sum(_bits(x[i] ^ y[i]) for i in range(n))
        best = max(best, 1 - diff / (32.0 * n))
        if best > 0.95:
            break
    return best


SAME_SOUND = 0.80


class Library:
    """The songs you already have, as Lyra filed them (music/Artist/Album/03 Song.mp3), and what it remembers of them."""

    def __init__(self, music, learn=LEARN_SECONDS):
        self.music, self.songs, self.titles, self.artists = music, [], {}, {}
        self.deadline = time.time() + learn
        try:
            with open(MEMORY) as f:
                self.memory = json.load(f)
            if not isinstance(self.memory, dict):
                self.memory = {}
        except (OSError, ValueError):
            self.memory = {}
        self.changed = False
        if not os.path.isdir(music):
            return
        for root, dirs, files in os.walk(music):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            rel = [] if root == music else os.path.relpath(root, music).split(os.sep)
            for f in sorted(files):
                if os.path.splitext(f)[1].lower() not in AUDIO:
                    continue
                stem = os.path.splitext(f)[0]
                song = {"path": os.path.join(root, f),
                        "artist": rel[0] if rel else "",
                        "album": re.sub(r" [(]\d{4}[)]$", "", rel[1]) if len(rel) > 1 else "",
                        "track": number(stem),
                        "title": re.sub(r"^\d+(?:-\d+)?\s+", "", stem) if re.match(r"^\d+(?:-\d+)?\s+\S", stem) else stem}
                self.songs.append(song)
                self.titles.setdefault(plain(song["title"]), []).append(song)
                if song["artist"]:
                    self.artists.setdefault(plain(song["artist"]), song["artist"])
        known = {s["path"] for s in self.songs}
        for p in [p for p in self.memory if p not in known]:      # songs that have gone: forget them
            del self.memory[p]; self.changed = True

    def _remember(self, song):
        """What Lyra remembers of a song ({'secs', 'sound'}), refreshed if the file has changed since."""
        p = song["path"]
        try:
            st = os.stat(p)
        except OSError:
            return {}
        stamp = [int(st.st_mtime), st.st_size]
        m = self.memory.get(p)
        if not m or m.get("stamp") != stamp:
            m = self.memory[p] = {"stamp": stamp}
            self.changed = True
        return m

    def secs(self, song):
        m = self._remember(song)
        if "secs" not in m:
            if time.time() > self.deadline:
                return None                                       # learnt enough for one run; the rest next time
            m["secs"] = round(duration(song["path"]), 1); self.changed = True
        return m["secs"]

    def sound(self, song):
        m = self._remember(song)
        if "sound" not in m:
            if time.time() > self.deadline:
                return []
            m["sound"] = _pack(sound_of(song["path"])); self.changed = True
        return _unpack(m["sound"])

    def save(self):
        if not self.changed:
            return
        try:
            os.makedirs(os.path.dirname(MEMORY), exist_ok=True)
            tmp = MEMORY + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self.memory, f)
            os.replace(tmp, MEMORY)
        except OSError:
            pass

    def artist(self, name):
        """Your library's spelling of an artist ('the beatles' -> 'The Beatles'), or None if you have none by them."""
        return self.artists.get(plain(name or "")) if name else None

    def by_name(self, artist, title, secs):
        """The song you have with this name (by this artist, if given) and the same length, if it's clearly one."""
        hits = [s for s in self.titles.get(plain(title or ""), []) if not artist or plain(s["artist"]) == plain(artist)]
        if secs:
            hits = [s for s in hits if (self.secs(s) or 0) and abs(self.secs(s) - secs) <= 3]
        return hits[0] if len(hits) == 1 else None

    def by_sound(self, path, secs):
        """The song you have that sounds the same as this file, if any. Only songs of about the same length are compared."""
        if not secs or not shutil.which("fpcalc"):
            return None
        near = [s for s in self.songs if (self.secs(s) or 0) and abs(self.secs(s) - secs) <= 2][:400]
        if not near:
            return None
        mine = sound_of(path)
        best, score = None, SAME_SOUND
        for s in near:
            k = sounds_alike(mine, self.sound(s))
            if k >= score:
                best, score = s, k
        if best:
            note(f"{os.path.basename(path)}: sounds the same as {os.path.relpath(best['path'], self.music)} ({score:.2f})")
        return best


def single(artist, title):
    """A song that's on no album you have: filed as a single, music/Artist/Song/Song.mp3 (how Apollo shows singles)."""
    return {"title": title, "artist": artist, "album_artist": artist, "album": title, "year": None,
            "disc": None, "discs": None, "track": None, "release_id": None}


def as_found(song):
    """The details of a song you have, for a copy of it that's arrived."""
    return {"title": song["title"], "artist": song["artist"], "album_artist": song["artist"], "album": song["album"] or song["title"],
            "year": None, "disc": None, "discs": None, "track": song.get("track"), "release_id": None}


SMALL_WORDS = {"a", "an", "and", "as", "at", "but", "by", "for", "from", "in", "into", "nor", "of", "on", "or", "the", "to", "with", "vs"}


def nice_title(text):
    """'welcome to the room sara' -> 'Welcome to the Room Sara' (only for names that are all small letters)."""
    if not text or text != text.lower():
        return text
    words = text.split()
    roman = re.compile(r"(?i)^(ii|iii|iv|vi|vii|viii|ix|xi|xii)$")
    return " ".join(w.upper() if roman.match(w) else w if (0 < i < len(words) - 1 and w in SMALL_WORDS) else w[:1].upper() + w[1:]
                    for i, w in enumerate(words))


IDENTIFY_TRIED = os.path.expanduser("~/.mythstead/identify-tried.json")
BUSY = set()                                                     # songs MusicBrainz was too busy to answer about this run
BUSY_WHY = "MusicBrainz was busy, so Lyra looks it up again in a few minutes (or press Say what it is)"


def _mb_recordings(title, artist_id=None):
    words = re.sub(r"[^\w\s']", " ", _long_words(title)).lower().split()   # lower case: in capitals, and/or/not would be search operators
    q = "recording:(" + " ".join(words) + ")"                     # every word, not the exact phrase: "isnt" still finds "Isn't"
    if artist_id:
        q += f" AND arid:{artist_id}"                             # only that artist's songs
    url = f"{MUSICBRAINZ}/recording?" + urllib.parse.urlencode({"query": q, "fmt": "json", "limit": "40"})
    for wait in (2, 5, 0):                                        # MusicBrainz says "slow down" (503) when it's busy: wait and ask again
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=MB_UA), timeout=20) as r:
                return json.load(r).get("recordings") or []
        except urllib.error.HTTPError as e:
            if e.code != 503 or not wait:
                raise
            time.sleep(wait)


def _mb_tracks(release_id):
    """An album's songs in order: [{'title', 'number', 'disc'}]."""
    time.sleep(1.6)
    url = f"{MUSICBRAINZ}/release/{urllib.parse.quote(release_id)}?" + urllib.parse.urlencode({"inc": "recordings", "fmt": "json"})
    with urllib.request.urlopen(urllib.request.Request(url, headers=MB_UA), timeout=20) as r:
        rel = json.load(r)
    out = []
    for med in rel.get("media") or []:
        for t in med.get("tracks") or []:
            out.append({"title": t.get("title") or (t.get("recording") or {}).get("title", ""), "number": number(t.get("number")) or t.get("position"),
                        "disc": med.get("position") or 1})
    return out


def _long_words(text):
    """'you and i pt ii' -> 'you and i part ii' (short forms download sites use)."""
    return re.sub(r"(?i)\bpt\b\.?", "part", re.sub(r"(?i)\bvol\b\.?", "volume", text))


def _same_title(a, b):
    import difflib
    a, b = plain(_long_words(a)), plain(_long_words(b))
    return bool(a) and (a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.88)


def identify_online(items, ask=None, now=None, tracks=None):
    """Look up songs that have a name but no artist on MusicBrainz, all together.
    items: [(rel, title, secs or None)]. Returns ({rel: details}, {rel: likely artist}) for the ones it could place.
    Only songs whose artist is shared by at least two of them are filed; the rest get the likely artist as a suggestion."""
    ask = ask or _mb_recordings
    now = now or time.time()
    try:
        with open(IDENTIFY_TRIED) as f:
            tried = json.load(f)
    except (OSError, ValueError):
        tried = {}
    # what each song name found is kept for a week, so a song asked about before still counts with the others
    tried = {k: v for k, v in tried.items() if isinstance(v, dict) and now - v.get("at", 0) < 7 * 86400}
    cands, asked = {}, 0
    for rel, title, secs in items:
        key = plain(_long_words(title))
        if key in tried:
            cands[rel] = tried[key]["m"]
            continue
        if asked >= 30:                                           # 30 a run: MusicBrainz asks for one a second
            continue
        try:
            recs = ask(title)
        except Exception as e:
            note(f"online naming: couldn't look up '{title}' ({str(e)[:80]})")
            BUSY.add(rel)
            continue
        asked += 1
        if ask is _mb_recordings:
            time.sleep(1.6)
        cands[rel] = _matches(recs, title, secs)
        tried[key] = {"at": now, "m": cands[rel]}
        arts = sorted({m["artist"] for m in cands[rel]})
        note(f"online naming: '{title}': {len(recs)} results, {len(cands[rel])} the same song" + (f" by {', '.join(arts[:6])}" if arts else "")
             + (f"; nearest names: {', '.join(sorted({r.get('title', '') for r in recs[:3]}))}" if not cands[rel] and recs else ""))
    # a second look, for the songs whose names are common ("Big Love"): only among the artist the others agree on
    cover = _cover(cands)
    top = [aid for aid, n in sorted(cover.items(), key=lambda kv: -kv[1]) if n >= 2][:2]
    for rel, title, secs in items:
        if rel not in cands or not top or any(m["artist_id"] in top for m in cands[rel]) or asked >= 45:
            continue
        for aid in top:
            try:
                recs = ask(title, aid)
            except Exception as e:
                note(f"online naming: couldn't look up '{title}' again ({str(e)[:80]})")
                continue
            asked += 1
            if ask is _mb_recordings:
                time.sleep(1.6)
            extra = _matches(recs, title, secs)
            if extra:
                cands[rel] = cands[rel] + extra
                tried[plain(_long_words(title))] = {"at": now, "m": cands[rel]}
                break
    try:
        os.makedirs(os.path.dirname(IDENTIFY_TRIED), exist_ok=True)
        with open(IDENTIFY_TRIED + ".tmp", "w") as f:
            json.dump(tried, f)
        os.replace(IDENTIFY_TRIED + ".tmp", IDENTIFY_TRIED)
    except OSError:
        pass
    cover = _cover(cands)
    return _choose(cands, cover, tracks or _mb_tracks, {rel: title for rel, title, _ in items})


def _matches(recs, title, secs):
    """The search results that really are this song: the same name, an artist, and about the same length."""
    mine = []
    for r in recs:
        if (r.get("score") or 0) < 70 or not _same_title(r.get("title", ""), title):
            continue
        ac = r.get("artist-credit") or []
        aid = ((ac[0].get("artist") or {}).get("id")) if ac else None
        if not aid:
            continue
        if secs and r.get("length") and abs(r["length"] / 1000 - secs) > 40:   # a very different length: another song
            continue
        mine.append({"artist_id": aid, "artist": credit(ac), "title": r.get("title") or title, "releases": r.get("releases") or [],
                     "score": r.get("score") or 0})
    return mine


def _cover(cands):
    """How many of the songs each artist has a match for."""
    cover = {}
    for mine in cands.values():
        for aid in {m["artist_id"] for m in mine}:
            cover[aid] = cover.get(aid, 0) + 1
    return cover


def _choose(cands, cover, tracks, titles):
    chosen, likely = {}, {}
    for rel, mine in cands.items():
        if not mine:
            continue
        best = max(mine, key=lambda m: (cover[m["artist_id"]], m["score"]))
        if cover[best["artist_id"]] >= 2:
            chosen[rel] = [m for m in mine if m["artist_id"] == best["artist_id"]]
        else:
            likely[rel] = best["artist"]
    # the album most of them are on, by that artist: a studio album (not a compilation, a single or a live album) first
    found = {}
    by_artist = {}
    for rel, mine in chosen.items():
        by_artist.setdefault(mine[0]["artist_id"], []).append(rel)
    for aid, rels in by_artist.items():
        groups = {}
        for rel in rels:
            for m in chosen[rel]:
                for rl in m["releases"]:
                    rg = rl.get("release-group") or {}
                    if rl.get("status", "Official") != "Official":
                        continue
                    key = rg.get("id") or rl.get("title")
                    g = groups.setdefault(key, {"title": rg.get("title") or rl.get("title"), "rels": set(), "album": rg.get("primary-type") == "Album",
                                                "plain": not rg.get("secondary-types"), "date": "9999", "release": None})
                    g["rels"].add(rel)
                    d = rl.get("date") or "9999"
                    if d <= g["date"] and rl.get("id"):
                        g["date"], g["release"] = d, rl["id"]
        studio = sorted((g for g in groups.values() if g["album"] and g["plain"] and len(g["rels"]) >= 2),
                        key=lambda g: (-len(g["rels"]), g["date"]))
        listing = {}
        for g in studio[:2]:                                      # the album's own track list: every song on it, numbered
            if g["release"]:
                try:
                    listing[g["title"]] = (g, tracks(g["release"]))
                except Exception as e:
                    note(f"online naming: couldn't read the track list of {g['title']} ({str(e)[:60]})")
        for rel in rels:
            m = max(chosen[rel], key=lambda m: m["score"])
            d = single(m["artist"], m["title"])
            placed = False
            for g in studio[:2]:
                tl = (listing.get(g["title"]) or (None, []))[1]
                hit = next((t for t in tl if _same_title(t["title"], m["title"]) or _same_title(t["title"], titles.get(rel, ""))), None)
                if hit or (rel in g["rels"] and not tl):
                    d.update({"album": g["title"], "year": number(g["date"][:4]) if g["date"] != "9999" else None,
                              "track": hit["number"] if hit else None, "disc": hit["disc"] if hit and hit["disc"] > 1 else None})
                    if hit:
                        d["title"] = hit["title"]
                    placed = True
                    break
            if not placed:
                note(f"online naming: {m['title']} by {m['artist']} isn't on an album the others are on, so it's filed as a single")
            found[rel] = d
    return found, likely


def work_out(path, lib, sibling=None):
    """Lyra's offline guess for a song that came with no artist and album.
    Returns (match or None, why not, suggestion for 'Say what it is' or None)."""
    t = tags(path)
    secs = duration(path)
    name_artist, name_title = guess_from_name(path)
    title = (t.get("title") or "").strip() or nice_title(name_title)
    artist = (t.get("artist") or t.get("album_artist") or "").strip() or name_artist
    # 2. a song you already have (same name and length, or the same sound)
    have, how = (lib.by_name(artist, title, secs), "has the same name and length as") if title else (None, "")
    if not have and not artist:
        have, how = lib.by_sound(path, secs), "sounds the same as"
    if have:
        return None, f"{how} {os.path.relpath(have['path'], lib.music)}, which you already have. Remove it if it's a spare copy", None
    # 3. the songs it came with: an untagged song among an album's songs is part of that album
    if sibling and title:
        album_artist, album, year = sibling
        m = {"title": title, "artist": artist or album_artist, "album_artist": album_artist, "album": album, "year": year,
             "disc": number(t.get("disc") or t.get("discnumber")), "discs": None,
             "track": number(t.get("track")) or number(os.path.splitext(os.path.basename(path))[0]), "release_id": None}
        note(f"{os.path.basename(path)}: part of {album} by {album_artist}, like the songs it came with")
        return m, None, None
    # 4. its name says who it's by: 'Artist - Song'
    if artist and title and len(plain(artist)) >= 2 and len(plain(title)) >= 2 and not re.fullmatch(r"[\d\s]+", artist):
        if not lib.artist(artist) and lib.artist(title):          # 'Song - Artist': the wrong way round
            artist, title = title, artist
        artist = lib.artist(artist) or artist
        note(f"{os.path.basename(path)}: {title} by {artist}, from its {'details' if t.get('artist') else 'name'}")
        return single(safe(artist), safe(title, title)), None, None
    if title and len(plain(title)) >= 2:
        return None, NO_ARTIST, {"artist": artist or "", "title": nice_title(title)}
    return None, UNKNOWN, ({"artist": sibling[0], "title": ""} if sibling else None)


def remember_suggestions(found, gone_from):
    """Keep Lyra's guesses for the songs left waiting, so Olympus can fill in 'Say what it is' (rel path -> guess)."""
    try:
        with open(SUGGEST) as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    keep = {k: v for k, v in (old.items() if isinstance(old, dict) else []) if os.path.exists(os.path.join(gone_from, k))}
    keep.update(found)
    try:
        os.makedirs(os.path.dirname(SUGGEST), exist_ok=True)
        with open(SUGGEST + ".tmp", "w") as f:
            json.dump(keep, f)
        os.replace(SUGGEST + ".tmp", SUGGEST)
    except OSError:
        pass


def write_tags(path, m, workdir):
    """Write the recognised details into the song file itself (a copy is made, then swapped in)."""
    ext = os.path.splitext(path)[1].lower()
    os.makedirs(workdir, exist_ok=True)
    tmp = os.path.join(workdir, f"tagging-{os.getpid()}{ext}")
    meta = {"title": m["title"], "artist": m["artist"], "album_artist": m["album_artist"], "album": m["album"]}
    if m.get("track"): meta["track"] = str(m["track"])
    if m.get("disc"): meta["disc"] = f'{m["disc"]}/{m["discs"]}' if m.get("discs") else str(m["disc"])
    if m.get("year"): meta["date"] = str(m["year"])
    tail = []
    for k, v in meta.items():
        tail += ["-metadata", f"{k}={v}"]
    if ext == ".mp3":
        tail += ["-id3v2_version", "3"]
    # everything in the file first; if that won't go (odd extra streams some download sites add), just the sound and its cover
    for maps in (["-map", "0"], ["-map", "0:a:0", "-map", "0:v:0?"], ["-map", "0:a:0"]):
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", path] + maps + ["-c", "copy", "-map_metadata", "0"] + tail
        try:
            r = subprocess.run(cmd + [tmp], capture_output=True, text=True, timeout=300)
            if r.returncode != 0 or not os.path.getsize(tmp):
                raise RuntimeError((r.stderr or "").strip()[-160:])
            st = os.stat(path)
            os.replace(tmp, path)
            os.utime(path, (st.st_atime, st.st_mtime))
            return True
        except Exception as e:
            note(f"{os.path.basename(path)}: couldn't write its details ({' '.join(maps)}): {str(e)[:160]}")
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
    if not online("covers"):
        if force:
            print("Online album covers are off, so nothing was looked up. Albums use the picture inside their songs or a")
            print("cover.jpg in their folder, and you can pick your own picture in Apollo (⋯ › Change cover).")
            print("To look covers up online (MusicBrainz and the Cover Art Archive), turn it on in Olympus › Settings › Music")
            print("or run:  mythstead music --online covers on")
        return []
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
    if not online("lyrics"):
        if force:
            print("Online lyrics are off, so nothing was looked up. Apollo shows lyrics saved inside a song, or in a")
            print(".lrc file with the same name next to it.")
            print("To look lyrics up online (LRCLIB), turn it on in Olympus › Settings › Music, or run:  mythstead music --online lyrics on")
        return 0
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


def fix(paths, music):
    """File songs in the library again from the details written in them (after fixing them in Apollo or elsewhere)."""
    for path in paths:
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isfile(path) or os.path.splitext(path)[1].lower() not in AUDIO:
            print(f"· {path}: not a song file"); continue
        t = tags(path)
        artist = t.get("album_artist") or t.get("albumartist") or t.get("album artist") or t.get("artist")
        album, title = t.get("album"), t.get("title")
        if not (artist and album and title):
            print(f"· {os.path.basename(path)}: its details don't say the artist, album and song name. Fix them in Apollo (⋯ › Edit details)."); continue
        disc = number(t.get("disc") or t.get("discnumber"))
        discs = number(str(t.get("disc") or "").partition("/")[2]) or number(t.get("disctotal") or t.get("totaldiscs"))
        info = (safe(artist), safe(album), disc, discs, number(t.get("track")), safe(title))
        dst = destination(music, info, os.path.splitext(path)[1])
        if os.path.abspath(dst) == path:
            print(f"✓ Already right: {os.path.relpath(dst, music)}"); continue
        if os.path.exists(dst):
            print(f"· {os.path.basename(path)} is {os.path.relpath(dst, music)}, which you already have. Left where it is."); continue
        old_dir = os.path.dirname(path)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(path, dst)
        lrc = os.path.splitext(path)[0] + ".lrc"
        if os.path.exists(lrc) and not os.path.exists(os.path.splitext(dst)[0] + ".lrc"):
            shutil.move(lrc, os.path.splitext(dst)[0] + ".lrc")
        print(f"✓ Moved to {os.path.relpath(dst, music)}")
        # The old album folder: if no songs are left in it, move its cover along and take away the empty folders.
        if not any(os.path.splitext(f)[1].lower() in AUDIO for f in os.listdir(old_dir)):
            for f in os.listdir(old_dir):
                if COVERS.match(f):
                    target = os.path.join(os.path.dirname(dst), f)
                    if os.path.exists(target): os.remove(os.path.join(old_dir, f))
                    else: shutil.move(os.path.join(old_dir, f), target)
            d = old_dir
            while d.startswith(music + os.sep) and not os.listdir(d):
                os.rmdir(d); d = os.path.dirname(d)
    print("→ Apollo picks up the changes within a minute or two. If not, click 'Scan for new media' in Olympus.")
    return 0


def main():
    ap = argparse.ArgumentParser(description="File new music from the inbox into the Apollo library.")
    ap.add_argument("--media", default=os.environ.get("MEDIA_DIR", "/srv/media"))
    ap.add_argument("--music", default=os.environ.get("MUSIC_DIR"))
    ap.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    ap.add_argument("--quiet", action="store_true", help="only print when something happens")
    ap.add_argument("--connect", action="store_true", help=argparse.SUPPRESS)      # older versions; nothing to connect now
    ap.add_argument("--online", nargs="*", metavar="lyrics|covers|identify on|off", help="turn the online extras on or off (no words: show them)")
    ap.add_argument("--learn", action="store_true", help="measure every song in the library now (Lyra normally does a little each run)")
    ap.add_argument("--covers", action="store_true", help="find covers for albums in the library that have none")
    ap.add_argument("--lyrics", action="store_true", help="find lyrics for songs in the library that have none")
    ap.add_argument("--name", metavar="SONG", help="a song in the inbox you've said what it is (with --artist and --title)")
    ap.add_argument("--artist", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--album", default="", help="with --name: the album it's from (several songs named together)")
    ap.add_argument("--albums", action="store_true", help="make each album folder one album in Apollo (same album details)")
    ap.add_argument("--fix", nargs="+", metavar="SONG", help="file songs in the library again from their details (after fixing them)")
    a = ap.parse_args()
    if a.connect:
        print("Lyra recognises songs on this PC now, so there's nothing to connect. Songs with no details are worked out")
        print("from the songs they came with, your own library and their names; anything else waits for 'Say what it is' in Olympus.")
        return 0
    if a.online is not None:
        if not a.online:
            for k, label in ONLINE.items():
                print(f"{label}: {'on' if online(k) else 'off'}")
            print("Change with:  mythstead music --online lyrics on   (or covers, and on or off)")
            return 0
        if len(a.online) != 2 or a.online[0] not in ONLINE or a.online[1] not in ("on", "off"):
            print("Use:  mythstead music --online lyrics on   (lyrics, covers or identify, then on or off)"); return 1
        set_online(a.online[0], a.online[1] == "on")
        print(f"✓ {ONLINE[a.online[0]]}: {a.online[1]}")
        return 0
    if a.fix:
        return fix(a.fix, (a.music or os.path.join(a.media.rstrip("/"), "music")).rstrip("/"))
    if a.learn:
        music = (a.music or os.path.join(a.media.rstrip("/"), "music")).rstrip("/")
        lib = Library(music, learn=10**9)
        print(f"Measuring {len(lib.songs)} songs (their length{', and how they sound' if shutil.which('fpcalc') else ''})…", flush=True)
        for i, song in enumerate(lib.songs, 1):
            lib.secs(song)
            if shutil.which("fpcalc"):
                lib.sound(song)
            if i % 200 == 0:
                lib.save(); print(f"  {i} done", flush=True)
        lib.save()
        print(f"✓ Lyra knows all {len(lib.songs)} songs in your library.")
        return 0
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
        if online("lyrics"):
            print("Looking up lyrics (about 4 songs a second)…")
        found = missing_lyrics(music, limit=100000, force=True)
        if found:
            print("Apollo shows them after its next scan ('Scan for new media' in Olympus), or straight away when you open a song's lyrics.")
        return 0
    if a.covers:
        if not os.path.isdir(music):
            print(f"No music folder at {music}. Use  --media  with the folder your films and music are in."); return 1
        found = missing_covers(music, limit=500, force=True)
        if online("covers"):
            print(f"{len(found)} cover{'s' if len(found) != 1 else ''} found." + (" Apollo shows them after its next scan ('Scan for new media' in Olympus)." if found else ""))
        return 0
    if not os.path.isdir(inbox):
        print(f"No inbox at {inbox}."); return 1
    if a.name:
        # you said what it is: Lyra fills in the rest from your library and the songs it came with, writes it into the file,
        # then it's filed as usual
        src = os.path.realpath(os.path.join(inbox, a.name))
        artist, title = a.artist.strip()[:200], a.title.strip()[:200]
        if not src.startswith(os.path.realpath(inbox) + os.sep) or not os.path.isfile(src) or not (artist and title):
            print(f"· Left in inbox: {a.name}: needs the artist and the song's name"); return 1
        lib = Library((a.music or os.path.join(media, "music")).rstrip("/"))
        have = lib.by_name(artist, title, duration(src))
        m = as_found(have) if have else single(lib.artist(artist) or artist, title)    # a copy of one you have, or a single
        lib.save()
        if a.album.strip() and not have:                          # named together with others from the same album
            m["album"], m["album_artist"] = a.album.strip()[:200], m["artist"]
        folder = os.path.dirname(src)
        if not have and folder != os.path.realpath(inbox):        # it came in a folder of one album's songs: it's on that album
            infos = {i[:2] for i in (identify(p, inbox) for p in songs_in(folder) if p != src) if i}
            if len(infos) == 1:
                m["album_artist"], m["album"] = next(iter(infos))
                m["track"] = number(os.path.splitext(os.path.basename(src))[0])
        if not write_tags(src, m, os.path.join(inbox, ".tagging")):
            print(f"· Left in inbox: {a.name}: couldn't write those details into the file"); return 1
        os.utime(src, (time.time() - 600, time.time() - 600))
    lock = open(os.path.join(inbox, ".tidy.lock"), "w")         # one inbox job at a time
    fcntl.flock(lock, fcntl.LOCK_EX)
    if not shutil.which("ffprobe"):
        print("ffprobe is missing (it comes with Navidrome). Install it with:  sudo apt install ffmpeg"); return 1

    songs = []
    for root, dirs, files in os.walk(inbox):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (root == inbox and d == "documents")]   # documents/ is Athena's
        songs += [os.path.join(root, f) for f in files if os.path.splitext(f)[1].lower() in AUDIO]

    moved, left, albums, cover_moves, recognised, dupes, suggest = [], [], {}, {}, 0, [], {}
    plan, pending, batch, by_folder, look_up = [], [], [], [], []
    lib = None

    def found(src, rel, m):
        nonlocal recognised
        if not a.dry_run and not write_tags(src, m, os.path.join(inbox, ".tagging")):
            left.append(f"{rel}: recognised as {m['title']} by {m['artist']}, but couldn't write that into the file"); return
        recognised += 1
        plan.append((src, rel, (safe(m["album_artist"]), safe(m["album"]), m.get("disc"), m.get("discs"), m.get("track"), safe(m["title"]))))

    for src in sorted(songs):
        rel = os.path.relpath(src, inbox)
        if re.search(r"(?i)audio ?books?", rel) or re.search(r"(?i)audio ?books?|spoken|speech", tags(src).get("genre", "")):
            continue                                              # an audiobook: Clio's inbox files it
        if not settled(src):
            left.append(f"{rel}: still copying, will try again shortly"); continue
        info = identify(src, inbox)
        if not info:
            pending.append((src, rel)); continue
        t = tags(src)
        if (t.get("album_artist") or t.get("albumartist") or t.get("album artist") or t.get("artist")) and t.get("album"):
            plan.append((src, rel, info))                         # its own details say where it goes
            batch.append((os.path.dirname(src), info))
        else:
            by_folder.append((src, rel, info))                    # only the folder names say: check with the songs beside it
    # what each folder's own songs say: a song in a folder of one album's songs belongs to that album
    albums_in = {}
    for folder, info in batch:
        albums_in.setdefault(folder, set()).add((info[0], info[1]))
    for src, rel, info in by_folder:
        here = albums_in.get(os.path.dirname(src), set())
        artist, album = next(iter(here)) if len(here) == 1 else info[:2]
        found(src, rel, {"title": info[5], "artist": artist, "album_artist": artist, "album": album, "year": None,
                         "disc": info[2], "discs": info[3], "track": info[4], "release_id": None})
    if pending:
        lib = Library(music)
    for src, rel in pending:
        folder = os.path.dirname(src)
        here = albums_in.get(folder, set())
        sibling = None
        if folder != inbox and len(here) == 1:
            ar, al = next(iter(here))
            sibling = (ar, al, number(next((tags(p).get("date") for p, r, i in plan if os.path.dirname(p) == folder), None)))
        m, problem, guess = work_out(src, lib, sibling)
        if m:
            found(src, rel, m)
        elif problem == NO_ARTIST and guess and online("identify"):
            look_up.append((src, rel, guess))                     # try MusicBrainz with the others, below
        else:
            left.append(f"{rel}: {problem}")
            if guess:
                suggest[rel] = guess
    if look_up:
        try:
            got, likely = identify_online([(rel, g["title"], duration(src)) for src, rel, g in look_up])
        except Exception as e:
            got, likely = {}, {}
            note(f"online naming didn't work this time ({str(e)[:80]})")
        for src, rel, g in look_up:
            if rel in got:
                note(f"{os.path.basename(src)}: {got[rel]['title']} by {got[rel]['artist']}, looked up online with the songs it came with")
                found(src, rel, got[rel])
            else:
                left.append(f"{rel}: {BUSY_WHY if rel in BUSY else NO_ARTIST}")
                suggest[rel] = {**g, "artist": g.get("artist") or likely.get(rel, "")}
    if lib:
        lib.save()
    if not a.dry_run:
        remember_suggestions(suggest, inbox)

    for src, rel, info in plan:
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
        missing_covers(music, a.quiet)                            # albums with no cover: find one (only if switched on)
        missing_lyrics(music, a.quiet)                            # songs with no lyrics: find them (only if switched on)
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

#!/usr/bin/env python3
"""Echo: voice control for Olympus, Apollo and Phantasos. Everything runs on this PC; nothing is sent anywhere else.

The browser records a few seconds of speech (16 kHz mono, 16-bit) and posts it here, through Olympus or Apollo.
Vosk (Apache 2.0) turns it into words. To make that fast and accurate it only listens for the words Echo
knows: the command words below, the names in your own music and film libraries, the names of your screens
("living room") and any words of your own you've added in Settings › Voice.
A small parser then turns the words into an action ("play the playlist Morning"), which Olympus or Apollo carries out.

"Hey Olympus" is heard the same way: while it's switched on, the browser streams the microphone here in short
pieces and Echo listens for just that phrase.

Echo also passes commands between your open pages: say "play my morning playlist" in Olympus and the Apollo
open on the same device plays it; say "put on Dune in the living room" and the screen named "Living room" plays it.

Only answers on this PC (127.0.0.1); Olympus, Apollo and Phantasos pass requests through with your music or
film sign-in, which Echo checks with Navidrome or Jellyfin before doing anything.
"""
import difflib
import hashlib
import json
import shutil
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from vosk import KaldiRecognizer, Model, SetLogLevel

PORT = int(os.environ.get("PORT_ECHO", os.environ.get("ECHO_PORT", "8093")))
MODEL_DIR = os.environ.get("ECHO_MODEL", "/opt/echo/model")
NAVIDROME = os.environ.get("NAVIDROME_URL", f"http://127.0.0.1:{os.environ.get('PORT_NAVIDROME', '4533')}").rstrip("/")
JELLYFIN = os.environ.get("JELLYFIN_URL", f"http://127.0.0.1:{os.environ.get('PORT_JELLYFIN', '8096')}").rstrip("/")
DATA_DIR = os.environ.get("ECHO_DATA") or os.environ.get("STATE_DIRECTORY") or "/var/lib/echo"
RATE = 16000
VOICE_URL = os.environ.get("ECHO_VOICE_URL", f"http://127.0.0.1:{os.environ.get('PORT_ECHO_VOICE', '8094')}").rstrip("/")
VOICE_DIR = os.environ.get("ECHO_VOICES", "/opt/echo/voices")
KOKORO_URL = os.environ.get("ECHO_KOKORO_URL", f"http://127.0.0.1:{os.environ.get('PORT_ECHO_KOKORO', '8092')}").rstrip("/")
DEFAULT_VOICE = "kokoro-bm_daniel"
KOKORO_NAMES = {"a": "American", "b": "British"}
# Echo's voices (Piper): a little slower than normal, which sounds calmer
VOICES = {"cori": (["en_GB-cori-high", "en_GB-cori-medium"], 1.1), "northern": (["en_GB-northern_english_male-medium"], 1.05)}
MAX_CLIP = 96000 * 2 * 12                     # 12 seconds of speech at most, at the highest rate a microphone sends


def rate_of(q):
    """The microphone's own sample rate: the recogniser converts it to 16 kHz itself, far better than a browser can."""
    try:
        r = int((q.get("rate") or [RATE])[0])
    except ValueError:
        return RATE
    return r if 8000 <= r <= 96000 else RATE
WAKE_PHRASE = "hey olympus"

SetLogLevel(-1)
MODEL = Model(MODEL_DIR)

# ---------- the words Echo listens for, besides your library's names ----------
COMMAND_WORDS = """
hey olympus play my the a an some songs song music by album albums playlist playlists artist shuffle mix random
pause stop resume continue carry on next skip this previous back last go volume up down louder quieter turn it
what's what is playing this who sang liked favourite favourites favorites loved everything all library
open show me scan for new media check films film movie movies and of in on to from please can you could would
put watch start stick episode series tv now this pc computer screen room here
""".split()
APPS = {  # what you might call each app → its key in Olympus
    "apollo": "apollo", "music": "apollo", "phantasos": "phantasos", "films": "phantasos", "movies": "phantasos",
    "cerberus": "cerberus", "passwords": "cerberus", "chrysos": "chrysos", "money": "chrysos", "budget": "chrysos",
    "mnemosyne": "mnemosyne", "photos": "mnemosyne", "clio": "clio", "books": "clio", "calliope": "calliope",
    "podcasts": "calliope", "hermes": "hermes", "drive": "hermes", "files": "hermes", "hestia": "hestia",
    "aegis": "aegis", "argus": "argus", "talos": "talos", "iris": "iris", "kronos": "kronos", "backups": "kronos",
    "settings": "settings", "athena": "athena", "letters": "athena", "bills": "athena", "odysseus": "odysseus",
    # the dictionary doesn't have every name, so these sound-alikes stand in for them
    "talus": "talos", "tallis": "talos", "security check": "talos", "kris sauce": "chrysos", "chris sauce": "chrysos",
    "cry sauce": "chrysos", "fan tasos": "phantasos", "fantasy": "phantasos", "nemo sign": "mnemosyne",
    "nemo sinai": "mnemosyne", "chronos": "kronos", "cronus": "kronos", "argos": "argus", "pc health": "argus",
    "cleo": "clio", "home network": "iris", "smart home": "hestia", "password": "cerberus", "photo": "mnemosyne",
}
COMMAND_WORDS += [w for k in APPS for w in k.split()]


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def say_number(n):
    n = int(n)
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])
    if n < 10000 and n % 100 and 1900 <= n <= 2099:                  # 2049 → twenty forty nine
        return say_number(n // 100) + " " + (("oh " + ONES[n % 100]) if n % 100 < 10 else say_number(n % 100))
    return " ".join(ONES[int(d)] for d in str(n))


def plain(text):
    """Small letters, numbers as words and single spaces: how names are compared and how they go to Vosk."""
    text = text.lower().replace("&", " and ").replace("’", "'")
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", text)                   # (Remastered 2009), [Live]
    text = re.sub(r"\s-\s.*(remaster|version|mix|edit|live|mono|stereo).*$", "", text)
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
    text = re.sub(r"\b\d{1,4}\b", lambda m: " " + say_number(m.group()) + " ", text)
    return re.sub(r"\s+", " ", text).strip()


# ---------- your sign-in and your library (from Navidrome, with your own sign-in) ----------
_auth_ok, _libs, _lock = {}, {}, threading.Lock()


def subsonic(u, t, s, method, **params):
    q = urllib.parse.urlencode({"u": u, "t": t, "s": s, "v": "1.16.1", "c": "echo", "f": "json", **params})
    with urllib.request.urlopen(f"{NAVIDROME}/rest/{method}?{q}", timeout=20) as r:
        body = json.load(r).get("subsonic-response", {})
    if body.get("status") != "ok":
        raise PermissionError((body.get("error") or {}).get("message", "not allowed"))
    return body


def jellyfin(token, path, **params):
    q = ("?" + urllib.parse.urlencode(params)) if params else ""
    # newer Jellyfin only accepts this form of sign-in (the old X-Emby-Token header is switched off by default)
    req = urllib.request.Request(f"{JELLYFIN}{path}{q}", headers={
        "Authorization": f'MediaBrowser Client="Echo", Device="PC", DeviceId="echo", Version="1", Token="{token}"',
        "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def signed_in(h):
    """Who's asking: their music sign-in (Navidrome) and/or film sign-in (Jellyfin), each checked with its server.
    Passed through by Olympus, Apollo or Phantasos. None if neither checks out."""
    who = {"nav": None, "jf": None}
    u, t, s_ = h.get("X-Nav-U", ""), h.get("X-Nav-T", ""), h.get("X-Nav-S", "")
    if u and t and s_ and len(u + t + s_) <= 300:
        key = hashlib.sha256(f"{u}\0{t}\0{s_}".encode()).hexdigest()
        if time.time() - _auth_ok.get(key, 0) < 600:
            who["nav"] = (u, t, s_)
        else:
            try:
                subsonic(u, t, s_, "ping")
                _auth_ok[key] = time.time()
                who["nav"] = (u, t, s_)
            except Exception:
                pass
    tok = h.get("X-Jf-Token", "")
    if tok and len(tok) <= 200 and re.fullmatch(r"[A-Za-z0-9-]+", tok):
        key = "jf:" + hashlib.sha256(tok.encode()).hexdigest()
        hit = _auth_ok.get(key)
        if hit and time.time() - hit[0] < 600:
            who["jf"] = (tok, hit[1])
        else:
            try:
                me = jellyfin(tok, "/Users/Me")
                _auth_ok[key] = (time.time(), me["Id"])
                who["jf"] = (tok, me["Id"])
            except Exception:
                pass
    if not who["nav"] and not who["jf"]:
        return None
    who["id"] = who["nav"][0] if who["nav"] else "jf:" + who["jf"][1]
    return who


def music(cred):
    """Playlists, artists, albums and songs, each as (plain name, id, display name, extra). Kept 10 minutes."""
    u = cred[0]
    with _lock:
        lib = _libs.get(u)
        if lib and time.time() - lib["at"] < 600:
            return lib
    lib = {"at": time.time(), "playlist": [], "artist": [], "album": [], "song": []}
    try:
        for p in subsonic(*cred, "getPlaylists").get("playlists", {}).get("playlist", []):
            lib["playlist"].append((plain(p["name"]), p["id"], p["name"], ""))
        for idx in subsonic(*cred, "getArtists").get("artists", {}).get("index", []):
            for a in idx.get("artist", []):
                lib["artist"].append((plain(a["name"]), a["id"], a["name"], ""))
        for off in range(0, 5000, 500):
            got = subsonic(*cred, "getAlbumList2", type="alphabeticalByName", size=500, offset=off).get("albumList2", {}).get("album", [])
            lib["album"] += [(plain(a["name"]), a["id"], a["name"], a.get("artist", "")) for a in got]
            if len(got) < 500:
                break
        for off in range(0, 3000, 500):
            got = subsonic(*cred, "search3", query="", songCount=500, songOffset=off, artistCount=0, albumCount=0).get("searchResult3", {}).get("song", [])
            lib["song"] += [(plain(s["title"]), s["id"], s["title"], s.get("artist", "")) for s in got]
            if len(got) < 500:
                break
    except Exception:
        pass
    with _lock:
        _libs[u] = lib
    return lib


def films(jf):
    """Films and shows from Jellyfin, as (plain name, id, display name, year). Kept 10 minutes."""
    tok, uid = jf
    key = "jf:" + uid
    with _lock:
        lib = _libs.get(key)
        if lib and time.time() - lib["at"] < 600:
            return lib
    lib = {"at": time.time(), "film": [], "show": []}
    try:
        got = jellyfin(tok, f"/Users/{uid}/Items", Recursive="true", IncludeItemTypes="Movie,Series", Fields="ProductionYear", Limit=6000)
        for it in got.get("Items", []):
            kind = "film" if it.get("Type") == "Movie" else "show"
            lib[kind].append((plain(it.get("Name", "")), it["Id"], it.get("Name", ""), str(it.get("ProductionYear") or "")))
    except Exception:
        pass
    with _lock:
        _libs[key] = lib
    return lib


def films_household():
    """Films and shows with the household key Olympus uses (~/.mythstead/jellyfin-key). Kept 10 minutes."""
    try:
        key = open(os.path.expanduser("~/.mythstead/jellyfin-key")).read().strip()
    except OSError:
        return None
    if not key:
        return None
    with _lock:
        lib = _libs.get("jf:household")
        if lib and time.time() - lib["at"] < 600:
            return lib
    lib = {"at": time.time(), "film": [], "show": [], "error": ""}
    q = dict(Recursive="true", IncludeItemTypes="Movie,Series", Fields="ProductionYear", Limit=6000)
    got = {}
    try:
        got = jellyfin(key, "/Items", **q)                      # newer Jellyfin
    except Exception as e:
        lib["error"] = f"/Items: {e}"
    if not got.get("Items"):
        try:                                                    # older Jellyfin wants a user: ask as the first admin
            users = jellyfin(key, "/Users")
            admin = next((u for u in users if (u.get("Policy") or {}).get("IsAdministrator")), users[0] if users else None)
            if admin:
                got = jellyfin(key, f"/Users/{admin['Id']}/Items", **q)
        except Exception as e:
            lib["error"] += f" /Users: {e}"
    try:
        for it in got.get("Items", []):
            kind = "film" if it.get("Type") == "Movie" else "show"
            lib[kind].append((plain(it.get("Name", "")), it["Id"], it.get("Name", ""), str(it.get("ProductionYear") or "")))
    except Exception:
        pass
    with _lock:
        _libs["jf:household"] = lib
    return lib


def known(word, _cache={}):
    """Is this word in the speech model's dictionary? (Ones that aren't can't be heard, only guessed around.)"""
    if word not in _cache:
        find = getattr(MODEL, "find_word", None) or getattr(MODEL, "vosk_model_find_word")
        try:
            _cache[word] = find(word) != -1
        except Exception:
            _cache[word] = True
    return _cache[word]


def hearable(phrase):
    return " ".join(w for w in phrase.split() if known(w))


FIXED = """pause|pause the music|pause the film|stop|stop the music|resume|carry on|continue|play|unpause|next|next song|skip
skip this song|next episode|previous|previous song|go back|back|louder|quieter|turn it up|turn it down|volume up|volume down
what's playing|what is playing|what's this song|what song is this|who is this|who sang this|what's on|what film is this
play my liked songs|play my favourites|play my loved songs|shuffle my liked songs|shuffle my music|play some music|play something
shuffle everything|play all my music|scan for new media|check my library|put a film on|put on a film|put a movie on|watch a film
put something on|play this|play this film|play this song|play this one|move this|hey olympus|olympus|on this pc|please|can you""".replace("\n", "|").split("|")


def sentences(lib):
    """What Echo listens for: whole commands, not loose words, so it can't string together 'play play on'.
    Your library's names in the ways people ask for them, every app, your own words, your screens' names."""
    out = set(FIXED)
    for name, *_ in lib["playlist"]:
        out |= {f"play my {name} playlist", f"play the {name} playlist", f"play {name} playlist", f"shuffle my {name} playlist", f"play {name}", f"play playlist {name}"}
    for name, *_ in lib["artist"]:
        out |= {f"play {name}", f"play some {name}", f"play songs by {name}", f"play music by {name}", f"shuffle {name}"}
    for name, _, _, by in lib["album"]:
        out |= {f"play {name}", f"play the album {name}", f"play {name} album", f"shuffle {name}"}
        if by:
            out.add(f"play {name} by {plain(by)}")
    for name, _, _, by in lib["song"]:
        out.add(f"play {name}")
        if by:
            out.add(f"play {name} by {plain(by)}")
    for name, *_ in lib["film"] + lib["show"]:
        out |= {f"put on {name}", f"watch {name}", f"play {name}", f"put {name} on", f"put on the film {name}", f"start {name}"}
    for k in APPS:
        out |= {f"open {k}", f"show me {k}", f"go to {k}"}
    for r in lib["rooms"]:
        r = re.sub(r"^the ", "", plain(r))
        out |= {f"in the {r}", f"in {r}", f"on the {r}", f"to the {r}"}
    for p in lib["phrases"]:
        out.add(plain(p["say"]))
    clean = {hearable(x) for x in out if x}
    return sorted(c for c in clean if c) + ["[unk]"]


_grammars = {}


def library(who):
    """Everything Echo can name for this person: their music, their films, your screens and your own words."""
    lib = {"playlist": [], "artist": [], "album": [], "song": [], "film": [], "show": []}
    if who.get("nav"):
        lib.update({k: v for k, v in music(who["nav"]).items() if k in lib})
    fl = films(who["jf"]) if who.get("jf") else None
    if not fl or not (fl["film"] or fl["show"]):
        fl = films_household() or fl
    if fl:
        lib.update({k: v for k, v in fl.items() if k in lib})
    lib["rooms"] = rooms_known()
    lib["phrases"] = phrases()
    key = hash((tuple(x[0] for k in ("playlist", "artist", "album", "song", "film", "show") for x in lib[k]),
                tuple(lib["rooms"]), json.dumps(lib["phrases"])))
    if key not in _grammars:
        if len(_grammars) > 20:
            _grammars.clear()
        _grammars[key] = json.dumps(sentences(lib))
    lib["grammar"] = _grammars[key]
    return lib


# ---------- what's saved: your own words, and the names your screens have been given ----------
_data_lock = threading.Lock()


def _load():
    try:
        with open(os.path.join(DATA_DIR, "echo.json")) as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = os.path.join(DATA_DIR, "echo.json.tmp")
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, os.path.join(DATA_DIR, "echo.json"))


def phrases():
    return [p for p in _load().get("phrases", []) if isinstance(p, dict) and p.get("say") and p.get("do")]


def screens():
    """device address → the name it was given in Settings › Voice ("Living room")."""
    d = _load().get("screens", {})
    return {k: v for k, v in d.items() if isinstance(k, str) and isinstance(v, str) and v} if isinstance(d, dict) else {}


def rooms_known():
    """Every screen name given, newest first."""
    out = []
    for r in reversed(list(screens().values())):
        if plain(r) not in [plain(x) for x in out]:
            out.append(r)
    return out[:40]


def name_screen(dev, name):
    with _data_lock:
        d = _load()
        sc = screens()
        sc.pop(dev, None)
        if name:
            sc[dev] = name                              # newest last
        d["screens"] = dict(list(sc.items())[-60:])
        _save(d)


# ---------- understanding what was said ----------
FILLER = re.compile(r"^(?:(?:hey )?olympus\s*)?(?:(?:please|can you|could you|would you)\s+)*")


KIND_ORDER = {"playlist": 0, "artist": 0.01, "album": 0.02, "song": 0.03, "film": 0.005, "show": 0.015}
MUSIC, FILMS = ("playlist", "artist", "album", "song"), ("film", "show")


def best(lib, kinds, want, artist=None, prefer=None):
    """The closest name to what was said, among the given kinds. (score, kind, entry) or None."""
    want = plain(want)
    if not want:
        return None
    top = None
    for kind in kinds:
        for entry in lib.get(kind, []):
            name = entry[0]
            if not name:
                continue
            score = difflib.SequenceMatcher(None, want, name).ratio()
            if name == want:
                score = 1.0
            elif want in name.split() or name.startswith(want + " "):
                score = max(score, 0.8)
            if artist and entry[3]:
                score = score * 0.7 + 0.3 * difflib.SequenceMatcher(None, plain(artist), plain(entry[3])).ratio()
            score -= KIND_ORDER[kind]                                    # ties: the bigger thing
            if prefer and kind not in prefer:
                score -= 0.04                                            # in Phantasos, films first; elsewhere, music
            if not top or score > top[0]:
                top = (score, kind, entry)
    return top if top and top[0] >= 0.72 else None


def room_of(name):
    """'in the living room' → how to say it back: 'in the living room', 'in room one', 'in Ellie's room'."""
    low = name.strip()
    if re.match(r"(?i)(room\b|the\b)|.*'s\b", low):
        return "in " + (low if re.match(r"(?i)the\b|room\b", low) else low)
    return "in the " + low.lower()


def split_room(t, rooms):
    """Take a screen's name off the end ('... in the living room') or the start ('in the kitchen, play ...')."""
    if not rooms:
        return t, None
    names = {plain(r): r for r in rooms}
    words = t.split()
    for i in range(len(words) - 1, 0, -1):
        if words[i] not in ("in", "on", "to", "into", "me", "and", "an", "at", "inner", "n"):   # "in" is often misheard
            continue
        tail = re.sub(r"^the ", "", " ".join(words[i + 1:]))
        tail = re.sub(r" (?:now|please)$", "", tail)
        for key, room in names.items():
            k = re.sub(r"^the ", "", key)
            if tail == k or (len(tail) > 3 and difflib.SequenceMatcher(None, tail, k).ratio() >= 0.86):
                return " ".join(words[:i]).strip(), room
    # "in the" can get lost: a screen's name right at the end still counts, as long as something comes before it
    for key, room in sorted(names.items(), key=lambda kv: -len(kv[0])):
        k = re.sub(r"^the ", "", key)
        if t.endswith(" " + k):
            before = re.sub(r"(?: (?:in|on|to|into|me|and|an|at|n))?(?: the)?$", "", t[: -len(k) - 1]).strip()
            if before and before not in ("play", "put on", "watch", "shuffle", "start", "put", "open", "show me"):   # not "play kitchen", which may be a playlist
                return before, room
    m = re.match(r"(?:in|on) (?:the )?(.+?) (?=(?:play|put|watch|pause|stop|resume|next|skip|shuffle|turn|start)\b)", t)
    if m:
        for key, room in names.items():
            if difflib.SequenceMatcher(None, m.group(1), re.sub(r"^the ", "", key)).ratio() >= 0.86:
                return t[m.end():].strip(), room
    return t, None


def understand(text, lib, app=None):
    """Words → an action. Every action carries 'say': a short reply that can be spoken back, and 'room' when
    it's meant for another screen ("... in the living room")."""
    heard = plain(text).replace("[unk]", "").strip()
    t = re.sub(r"\s+", " ", heard)
    for _ in range(2):                                     # "hey olympus", sometimes heard twice after the wake word
        t = re.sub(r"^(?:\S+ ){0,2}olympus\b\s*", "", t)
    t = re.sub(r"^(?:on|from) this (?:pc|computer|screen|device|one)\s*", "", t)
    t = FILLER.sub("", t).strip()
    t = re.sub(r"^(?:(?:me|uh|um|er|and|so|ok|okay|right|just|now|yeah|i|i'd like to|can i|let's)\s+)+(?=(?:play|put|watch|pause|stop|open|shuffle|next|skip|turn|what|start)\b)", "", t)
    t = re.sub(r"^play play\b", "play", t)
    t = re.sub(r"\s+(?:please|now)$", "", t)
    t, room = split_room(t, lib.get("rooms", []))
    t = re.sub(r"\s+(?:please|now|right now)$", "", t)
    # your own words: "bedtime" → "play my sleep playlist in the bedroom"
    for p in lib.get("phrases", []):
        said = plain(p["say"])
        if said and (t == said or (len(said) > 4 and difflib.SequenceMatcher(None, t, said).ratio() >= 0.88)):
            t = FILLER.sub("", plain(p["do"])).strip()
            t2, room2 = split_room(t, lib.get("rooms", []))
            if room2 and not room:
                t, room = t2, room2
            break
    t = FILLER.sub("", t).strip()
    out = parse(t, heard, lib, app, room)
    if room and out["action"] != "none":
        out["room"] = room
        out["say_there"] = out.get("say", "")            # what the other screen shows: without "in the living room"
        if out.get("say"):
            out["say"] = re.sub(r"\.$", "", out["say"]) + " " + room_of(room) + "."
    return out


def parse(t, heard, lib, app, room=None):
    if not t:
        return {"action": "none", "heard": heard, "say": "I'm listening."}
    prefer = FILMS if app == "phantasos" else MUSIC

    def is_(*patterns):
        return any(re.fullmatch(p, t) for p in patterns)

    if is_(r"(?:pause|stop)(?: (?:the )?(?:music|it|this|playing|film|movie|show|tv))?"):
        return {"action": "pause", "say": "Paused."}
    # "play this in the living room": whatever's on this screen, moved to another one
    if is_(r"(?:play|put|watch|move|send|stick|put on|continue) (?:this|that)(?: (?:film|movie|show|song|music|one|episode|programme))?(?: on)?") \
            or (room and is_(r"play ?list(?: (?:film|movie|show|song|music|one))?")):    # "play this" can sound like "playlist"
        return {"action": "this", "say": "Playing it."}
    if is_(r"(?:resume|continue|carry on|play|unpause)(?: (?:the )?(?:music|it|film|movie|show))?"):
        return {"action": "resume", "say": "Playing."}
    if is_(r"(?:next|skip)(?: (?:song|track|this|one|this song|episode))?", r"play (?:the )?next(?: song| episode)?"):
        return {"action": "next", "say": "Next."}
    if is_(r"(?:previous|go back|back|last)(?: (?:song|track|one))?", r"play (?:the )?(?:previous|last) (?:song|one)"):
        return {"action": "prev", "say": "Going back."}
    if is_(r"(?:volume up|louder|turn it up|turn up(?: the)?(?: volume| music| tv)?)"):
        return {"action": "volume", "by": 0.15, "say": "Louder."}
    if is_(r"(?:volume down|quieter|turn it down|turn down(?: the)?(?: volume| music| tv)?)"):
        return {"action": "volume", "by": -0.15, "say": "Quieter."}
    if is_(r"(?:what's|what is|what|who is|who's|who) (?:this|playing|this song|singing|is playing|song is this|on)(?: song| now| right now)?",
           r"who sang this(?: song)?", r"what (?:song|music|film|movie|show) is (?:this|playing|on)", r"(?:what's|what is) (?:on|playing now)"):
        return {"action": "now", "say": ""}
    if is_(r"(?:scan for new media|check (?:my |the )?(?:library|media)|scan (?:my |the )?(?:library|media))"):
        return {"action": "scan", "say": "Checking your library."}
    m = re.fullmatch(r"(?:open|show(?: me)?|go to|start) (?:my |the )?(.+)", t)
    if m and plain(m.group(1)) in APPS:
        app_ = APPS[plain(m.group(1))]
        return {"action": "open", "app": app_, "say": f"Opening {app_.capitalize()}."}
    # "put a film on", "put movies on": open Phantasos to choose
    if is_(r"(?:put|stick) (?:a |some |the )?(?:film|movie|films|movies|tv|telly|something)s? on",
           r"(?:put on|watch) (?:a |some )?(?:film|movie|films|movies|tv|telly|something)"):
        return {"action": "open", "app": "phantasos", "say": "Opening your films."}

    # films and shows: "put on Dune", "watch the film Dune", "play Severance", "put Dune on"
    m = re.fullmatch(r"(?:put on|watch|start|play|stick on|put|stick) (?:the |a )?(film|movie|show|series|tv show|episode of)? ?(.+?)(?: on)?", t)
    if m and re.match(r"(?:put|watch|start|stick)\b", t) or (m and m.group(1)):
        kind_word, title = m.group(1), m.group(2)
        kinds = ["film"] if kind_word in ("film", "movie") else ["show"] if kind_word else list(FILMS)
        title = re.sub(r"^(?:the )?(?:next )?(?:episode of )", "", title)
        hit = best(lib, kinds, title) or (best(lib, kinds, "the " + title) if not title.startswith("the ") else None)
        if hit:
            _, kind, (name, ident, display, year) = hit
            say = f"Putting on {display}." if kind == "film" else f"Putting on {display}."
            return {"action": "play", "kind": kind, "id": ident, "name": display, "say": say}
        if kind_word or re.match(r"(?:put|watch|stick)\b", t):
            if not (lib.get("film") or lib.get("show")):
                return {"action": "none", "heard": heard, "say": "Sign in to your films in Phantasos or Olympus first."}
            return {"action": "none", "heard": heard, "say": f"I couldn't find {title} in your films."}

    shuffle = False
    m = re.fullmatch(r"(?:shuffle|mix)(?: (.*))?", t)
    if m:
        shuffle, rest = True, (m.group(1) or "")
    else:
        m = re.fullmatch(r"play (.+)", t)
        if m:
            rest = m.group(1)
        else:
            # no "play" heard (it can be lost right after "Hey Olympus", or "put" swallowed before "on"):
            # only a name that clearly matches
            hit = best(lib, list(MUSIC + FILMS), re.sub(r"^(?:(?:what's |what is )?on (?:the film )?|my |the film )", "", t), prefer=prefer)
            liked = re.fullmatch(r"(?:my )?(?:liked|loved|favourite|favorite)(?: songs| ones| music)?", t)
            if not liked and not (hit and hit[0] >= 0.85):
                return {"action": "none", "heard": heard, "say": "Sorry, I didn't catch that."}
            rest = t
    rest = re.sub(r"^(?:me |us )?(?:some |a bit of |a little )?", "", rest).strip()
    if re.fullmatch(r"(?:(?:my |the )?(?:music|library|songs|everything|all(?: my)? (?:music|songs))|something|anything)?", rest):
        return {"action": "play", "kind": "all", "shuffle": True, "say": "Shuffling your music."}
    if re.fullmatch(r"(?:my |the )?(?:liked|loved|favourite|favorite)(?: songs| ones| music)?|my favourites|my favorites", rest):
        return {"action": "play", "kind": "liked", "shuffle": shuffle, "say": "Playing your liked songs."}

    kinds, artist = list(MUSIC + FILMS), None
    m = re.fullmatch(r"(?:my |the )?(?:playlist )?(.+?) playlist|(?:my |the )?playlist (.+)", rest)
    if m:
        kinds, rest = ["playlist"], (m.group(1) or m.group(2))
    else:
        m = re.fullmatch(r"(?:the )?album (.+?)(?: by (.+))?|(?:the )?(.+?) album(?: by (.+))?", rest)
        if m:
            kinds, rest, artist = ["album"], (m.group(1) or m.group(3)), (m.group(2) or m.group(4))
        else:
            m = re.fullmatch(r"(?:songs|music|tracks|stuff) (?:by|from) (.+)|(?:the )?artist (.+)", rest)
            if m:
                kinds, rest = ["artist"], (m.group(1) or m.group(2))
            else:
                m = re.fullmatch(r"(?:the )?(?:song )?(.+?) by (.+)", rest)
                if m:
                    kinds, rest, artist = ["song", "album"], m.group(1), m.group(2)
    rest = re.sub(r"^my ", "", rest)
    hit = best(lib, kinds, rest, artist, prefer) or (best(lib, kinds, "the " + rest, artist, prefer) if not rest.startswith("the ") else None)
    if not hit:
        return {"action": "none", "heard": heard, "say": f"I couldn't find {rest} in your music." if not shuffle and kinds != list(MUSIC + FILMS) or not (lib.get("film") or lib.get("show")) else f"I couldn't find {rest}."}
    _, kind, (name, ident, display, by) = hit
    if kind in FILMS:
        return {"action": "play", "kind": kind, "id": ident, "name": display, "say": f"Putting on {display}."}
    if kind == "artist":
        shuffle = True
    verb = "Shuffling" if shuffle and kind != "artist" else "Playing"
    say = {"playlist": f"{verb} your {display} playlist.", "artist": f"Playing {display}.",
           "album": f"{verb} {display}{' by ' + by if by else ''}.", "song": f"Playing {display}{' by ' + by if by else ''}."}[kind]
    return {"action": "play", "kind": kind, "id": ident, "name": display, "by": by, "shuffle": shuffle, "say": say}


def hear(pcm, grammar, rate=RATE):
    if len(pcm) % 2:
        pcm = pcm[:-1]
    rec = KaldiRecognizer(MODEL, rate, grammar)
    rec.AcceptWaveform(pcm)
    return json.loads(rec.FinalResult()).get("text", "")


# ---------- "Hey Olympus": a listener per open page, fed in short pieces ----------
_wake, _wake_lock = {}, threading.Lock()
WAKE_GRAMMAR = json.dumps([WAKE_PHRASE, "olympus", "hey", "[unk]"])


def wake_feed(session, pcm, rate=RATE):
    """One listener per open page. Vosk crashes the whole of Echo if one listener is fed from two requests at once
    (a slow moment, two tabs), so each has its own lock and a piece that arrives while the last is still being
    heard is skipped: the next one carries on."""
    if len(pcm) % 2:
        pcm = pcm[:-1]                                   # 16-bit samples: never half of one
    with _wake_lock:
        for k in [k for k, v in _wake.items() if time.time() - v["at"] > 60 and not v["lock"].locked()]:
            del _wake[k]
        w = _wake.get(session)
        if not w:
            rec = KaldiRecognizer(MODEL, rate, WAKE_GRAMMAR)
            rec.SetWords(True)
            w = _wake[session] = {"rec": rec, "at": time.time(), "lock": threading.Lock()}
        w["at"] = time.time()
    if not w["lock"].acquire(blocking=False):
        return False
    try:
        rec = w["rec"]
        done = rec.AcceptWaveform(pcm)
        res = json.loads(rec.Result() if done else rec.PartialResult())
        text = res.get("text") or res.get("partial") or ""
        if WAKE_PHRASE in text:
            words = res.get("result") or []
            confident = not words or min((x.get("conf", 1) for x in words if x.get("word") in ("hey", "olympus")), default=1) >= 0.6
            rec.Reset()
            return confident
        return False
    finally:
        w["lock"].release()


# ---------- Echo's voice: replies spoken by Piper, on this PC ----------
_said, _said_lock = {}, threading.Lock()                  # recent replies, so "Paused." comes back instantly


VOICE_ID = re.compile(r"^[a-z]{2,3}_[A-Z]{2}-[A-Za-z0-9_]+-(?:x_low|low|medium|high)$|^own-[a-z0-9-]{1,40}$")
ABOUT = {"cori": "calm, British (woman)", "northern_english_male": "Northern English (man)", "alba": "Scottish (woman)",
         "alan": "British (man)", "jenny_dioco": "British (woman)", "southern_english_female": "Southern English (woman)",
         "lessac": "American (woman)", "amy": "American (woman)", "ryan": "American (man)", "joe": "American (man)"}
LANGS = {"en_GB": "English (UK)", "en_US": "English (US)"}


def voice_name(vid, cfg=None):
    """'en_GB-cori-high' → 'Cori: calm, British (woman)'; your own → the name you gave it."""
    if vid.startswith("own-"):
        return ((cfg or {}).get("echo_name") or vid[4:].replace("-", " ").title()) + " (your own voice)"
    parts = vid.split("-")
    who = parts[1] if len(parts) > 2 else vid
    about = ABOUT.get(who) or LANGS.get(parts[0], parts[0])
    return f"{who.replace('_', ' ').title()}: {about}" + (f" · {parts[-1].replace('_', ' ')}" if parts[-1] in ("low", "x_low") else "")


_kokoro = {"at": 0, "voices": []}


def kokoro_voices():
    """Kokoro's English voices (British first), from its own program. Asked again every minute."""
    # a list is kept for a minute; "not answering" only for a few seconds (it takes a moment to start)
    if time.time() - _kokoro["at"] < (60 if _kokoro["voices"] else 5):
        return _kokoro["voices"]
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(KOKORO_URL + "/info", timeout=3) as r:
            names = json.load(r).get("voices") or []
    except Exception:
        names = []
    out = []
    for v in names:
        if len(v) > 3 and v[0] in KOKORO_NAMES and v[2] == "_":
            who = v[3:].replace("_", " ").title()
            out.append({"id": "kokoro-" + v, "name": f"{who}: {KOKORO_NAMES[v[0]]} ({'woman' if v[1] == 'f' else 'man'})",
                        "own": False, "language": "en_GB" if v[0] == "b" else "en_US", "engine": "kokoro"})
    out.sort(key=lambda x: (x["language"] != "en_GB", x["id"] != DEFAULT_VOICE, "woman" in x["name"], x["name"]))
    _kokoro.update(at=time.time(), voices=out)
    return out


def installed():
    """Every voice: Kokoro's first, then the Piper voices in the voices folder (a .onnx with its .onnx.json)."""
    out = list(kokoro_voices())
    try:
        names = sorted(os.listdir(VOICE_DIR))
    except OSError:
        return out
    for f in names:
        if not f.endswith(".onnx") or not os.path.exists(os.path.join(VOICE_DIR, f + ".json")):
            continue
        vid = f[:-5]
        try:
            cfg = json.load(open(os.path.join(VOICE_DIR, f + ".json")))
        except (OSError, ValueError):
            continue
        out.append({"id": vid, "name": voice_name(vid, cfg), "own": vid.startswith("own-"),
                    "language": (cfg.get("language") or {}).get("code") or vid.split("-")[0]})
    return out


def voices():
    """The two built-in choices, by their old short names (Settings saved 'cori' or 'northern' before)."""
    have = {v["id"] for v in installed()}
    pick = lambda *ns: next((n for n in ns if n in have), None)
    return {"cori": pick("en_GB-cori-high", "en_GB-cori-medium"), "northern": pick("en_GB-northern_english_male-medium")}


def resolve_voice(voice):
    have = [v["id"] for v in installed()]
    if voice in have:
        return voice
    if DEFAULT_VOICE in have:
        return DEFAULT_VOICE
    short = voices()
    return short.get(voice) or short.get("cori") or (have[0] if have else None)


def voice_service(method, path, body=None, timeout=20):
    req = urllib.request.Request(VOICE_URL + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method, headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout) as r:
        return r.read()


VOICE_LIBRARY = os.environ.get("PIPER_VOICES_URL", "https://huggingface.co/rhasspy/piper-voices/resolve/main")


def download_voice(vid):
    """A voice from Piper's library, straight into the voices folder: its settings file, then the voice itself
    (each saved under a temporary name first, so a half-finished download is never mistaken for a voice)."""
    m = re.match(r"^(([a-z]{2,3})_[A-Z]{2})-([A-Za-z0-9_]+)-(x_low|low|medium|high)$", vid)
    if not m:
        raise ValueError("not a library voice")
    code, family, name, quality = m.groups()
    base = f"{VOICE_LIBRARY}/{family}/{code}/{name}/{quality}/{vid}"
    os.makedirs(VOICE_DIR, exist_ok=True)
    for ext in (".onnx.json", ".onnx"):
        dst = os.path.join(VOICE_DIR, vid + ext)
        if os.path.exists(dst) and os.path.getsize(dst) > 0:
            continue
        req = urllib.request.Request(base + ext + "?download=true", headers={"User-Agent": "Mythstead-Echo/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r, open(dst + ".part", "wb") as f:
            shutil.copyfileobj(r, f, 1024 * 1024)
        if os.path.getsize(dst + ".part") < (100 if ext == ".onnx.json" else 100_000):
            os.remove(dst + ".part")
            raise ValueError("the library sent an empty file")
        os.replace(dst + ".part", dst)


_library = {"at": 0, "list": []}


def library_voices():
    """Piper's voice library (asked through the voice service, which knows where it lives). Kept a day."""
    if time.time() - _library["at"] < 86400 and _library["list"]:
        return _library["list"]
    raw = json.loads(voice_service("GET", "/all-voices", timeout=60) or b"{}")
    out = []
    for vid, v in raw.items():
        lang = v.get("language") or {}
        size = sum((f or {}).get("size_bytes", 0) for name, f in (v.get("files") or {}).items() if name.endswith(".onnx"))
        who = vid.split("-")[1] if vid.count("-") >= 2 else vid
        lname = f'{lang.get("name_english", "")} ({lang.get("country_english", "")})'.replace(" ()", "")
        out.append({"id": vid, "name": voice_name(vid) if who in ABOUT else f"{who.replace('_', ' ').title()}: {lname or vid.split('-')[0]}",
                    "quality": v.get("quality", ""),
                    "language": lang.get("code") or vid.split("-")[0],
                    "language_name": f'{lang.get("name_english", "")} ({lang.get("country_english", "")})'.replace(" ()", ""),
                    "mb": round(size / 1e6) if size else None, "speakers": v.get("num_speakers", 1)})
    out.sort(key=lambda x: (x["language"], x["id"]))
    _library.update(at=time.time(), list=out)
    return out


def headroom(wav, peak=0.5):
    """Piper makes every reply as loud as it can be (right up to the limit), which crackles and distorts once
    a browser converts it for the speakers and the volume is up. Bring the loudest moment down to half the
    limit (about -6 dB), with a gentle fade in and out so it never starts or stops with a click."""
    import array, io, wave
    try:
        with wave.open(io.BytesIO(wav)) as w:
            if w.getsampwidth() != 2:
                return wav
            params, frames = w.getparams(), w.readframes(w.getnframes())
        a = array.array("h", frames)
        top = max((abs(x) for x in a), default=0)
        if not top:
            return wav
        k = min(1.0, peak * 32767 / top)
        fade = min(len(a) // 4, int(params.framerate * 0.012))
        for i in range(len(a)):
            g = k * (min(1.0, i / fade, (len(a) - 1 - i) / fade) if fade else 1.0)
            a[i] = int(a[i] * g)
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setparams(params)
            w.writeframes(a.tobytes())
        return out.getvalue()
    except Exception:
        return wav


def speak(text, voice):
    """WAV audio of Echo saying this, or None if the voice service isn't there."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()[:300]
    if not text:
        return None
    name = resolve_voice(voice)
    if not name:
        return None
    scale = next((sc for k, (ns, sc) in VOICES.items() if name in ns), 1.05)   # a touch slower: calmer
    key = (name, text)
    with _said_lock:
        if key in _said:
            return _said[key]
    if name.startswith("kokoro-"):
        body = json.dumps({"text": text, "voice": name[7:], "speed": 0.95}).encode()
        req = urllib.request.Request(KOKORO_URL + "/synthesize", data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=30) as r:
                wav = r.read()
        except Exception:
            wav = b""
        if len(wav) < 100:
            # Kokoro isn't answering: say it in a Piper voice rather than not at all
            fallback = voices().get("cori")
            return speak(text, fallback) if fallback else None
        with _said_lock:
            if len(_said) > 80:
                _said.pop(next(iter(_said)))
            _said[key] = wav
        return wav
    # a little less of Piper's random variation: smoother, without the gravelly edge some voices get
    body = json.dumps({"text": text, "voice": name, "length_scale": scale, "noise_scale": 0.5, "noise_w_scale": 0.6}).encode()
    req = urllib.request.Request(VOICE_URL + "/synthesize", data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=20) as r:
            wav = r.read()
    except Exception:
        return None
    if len(wav) < 100:
        return None
    wav = headroom(wav)
    with _said_lock:
        if len(_said) > 80:
            _said.pop(next(iter(_said)))
        _said[key] = wav
    return wav


# ---------- passing commands between open pages: the same device, or a named screen ----------
# Each open Olympus, Apollo or Phantasos waits here (long-poll) with its device, its screen name and which app it is.
_waiters, _bus_lock = {}, threading.Condition()     # slot → {dev, room, app, page, at, cmd}
MEDIA = {"apollo", "phantasos"}


def device(h, peer):
    fwd = (h.get("X-Forwarded-For") or "").split(",")[0].strip()
    return fwd or peer


_acks = {}                                           # ack id → time: the page really got it


def deliver(cmd, dev, room, want, sender):
    """Hand a command to the right open page. want: 'apollo', 'phantasos' or 'any' (pause/next... for whatever's
    playing). With a screen name, an open Olympus on that screen will do: it opens the app there.
    The page confirms it got it; a page that was just closed (its request still hanging here) can't, so the
    command goes to the next one instead of being lost."""
    tried = set()
    for _ in range(4):
        with _bus_lock:
            here = [w for w in _waiters.values() if w["page"] != sender and w["cmd"] is None and (w["page"] or id(w)) not in tried
                    and ((room and plain(w["room"]) == plain(room)) or (not room and w["dev"] == dev))]
            here.sort(key=lambda w: -w["at"])
            if want == "any":
                got = [w for w in here if w["app"] in MEDIA]
            else:
                got = [w for w in here if w["app"] == want][:1]
                if not got and room:
                    got = [w for w in here if w["app"] == "olympus"][:1]
            if not got:
                return {"delivered": False, "app": None}
            ids = []
            for w in got:
                ack = os.urandom(8).hex()
                ids.append(ack)
                w["cmd"] = {**cmd, "_ack": ack}
            _bus_lock.notify_all()
            end = time.time() + 3
            while time.time() < end and not all(a in _acks for a in ids):
                _bus_lock.wait(end - time.time())
            ok = [w for w, a in zip(got, ids) if _acks.pop(a, None)]
            for k in [k for k, t in _acks.items() if time.time() - t > 60]:
                del _acks[k]
        if ok:
            return {"delivered": True, "app": ok[0]["app"]}
        tried.update((w["page"] or id(w)) for w in got)
    return {"delivered": False, "app": None}


class Handler(BaseHTTPRequestHandler):
    server_version = "Echo"

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self, limit):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            self.rfile.read(n)
            return None
        return self.rfile.read(n)

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/health":
            return self._json({"ok": True})
        if url.path == "/ui.js":
            # the microphone button, listening bar and Settings › Voice, shared by Olympus, Apollo and Phantasos
            body = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "ui.js"), "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            return self.wfile.write(body)
        who = signed_in(self.headers)
        if not who:
            return self._json({"error": "sign in to your music or films first"}, 401)
        q = urllib.parse.parse_qs(url.query)
        arg = lambda k, n=60: (q.get(k) or [""])[0].strip()[:n]
        if url.path == "/bus/wait":
            # an open page waits here for commands meant for it
            app, page = arg("app", 12), arg("page", 40)
            if app not in ("apollo", "phantasos", "olympus"):
                return self._json({"error": "bad request"}, 400)
            dev = device(self.headers, self.client_address[0])
            room = screens().get(dev, "")
            slot = object()
            with _bus_lock:
                for k in [k for k, w in _waiters.items() if w["page"] == page and page]:
                    _waiters[k]["cmd"] = {"action": "_replaced"}        # the same page asking again
                _bus_lock.notify_all()
                _waiters[slot] = {"dev": dev, "room": room, "app": app,
                                  "page": page, "at": time.time(), "cmd": None}
                end = time.time() + 25
                while _waiters[slot]["cmd"] is None and time.time() < end:
                    _bus_lock.wait(end - time.time())
                cmd = _waiters.pop(slot)["cmd"]
            return self._json({"cmd": cmd} if cmd and cmd.get("action") != "_replaced" else {})
        if url.path == "/rooms":
            with _bus_lock:
                live = {}
                for w in _waiters.values():
                    if w["room"]:
                        live.setdefault(plain(w["room"]), set()).add(w["app"])
            return self._json({"rooms": [{"name": r, "open": sorted(live.get(plain(r), []))} for r in rooms_known()]})
        if url.path == "/screen":
            return self._json({"name": screens().get(device(self.headers, self.client_address[0]), "")})
        if url.path == "/phrases":
            return self._json({"phrases": phrases()})
        if url.path == "/voices":
            return self._json({**{k: bool(v) for k, v in voices().items()}, "installed": installed(), "default": resolve_voice(DEFAULT_VOICE)})
        if url.path == "/voices/library":
            try:
                return self._json({"voices": library_voices()})
            except Exception:
                return self._json({"error": "Couldn't reach Piper's voice library. Check the internet connection."}, 502)
        if url.path == "/vocab":
            lib = library(who)
            out = {k: len(lib[k]) for k in ("playlist", "artist", "album", "song", "film", "show")}
            out["film_source"] = "your sign-in" if who.get("jf") else ("household key" if os.path.exists(os.path.expanduser("~/.mythstead/jellyfin-key")) else "none")
            hh = _libs.get("jf:household")
            if hh and hh.get("error") and not (hh["film"] or hh["show"]):
                out["film_error"] = hh["error"][:200]
            return self._json(out)
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        url = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(url.query)
        who = signed_in(self.headers)
        if not who:
            self._body(300 * 1024 * 1024)
            return self._json({"error": "sign in to your music or films first"}, 401)
        app = (self.headers.get("X-Echo-App") or "")[:12]
        if url.path == "/recognize":
            rate = rate_of(q)
            pcm = self._body(rate * 2 * 12)
            if pcm is None:
                return self._json({"error": "too long"}, 413)
            lib = library(who)
            text = hear(pcm, lib["grammar"], rate)
            intent = understand(text, lib, app)
            intent["heard"] = text.replace("[unk]", "").strip()
            return self._json(intent)
        if url.path == "/understand":
            # typed words, for testing and for checking your own words
            try:
                text = json.loads(self._body(4096) or b"{}").get("text", "")
            except ValueError:
                text = ""
            return self._json(understand(text, library(who), app))
        if url.path == "/wake":
            rate = rate_of(q)
            pcm = self._body(rate * 2 * 3)
            session = (q.get("session") or [""])[0][:64]
            if pcm is None or not session:
                return self._json({"error": "bad request"}, 400)
            return self._json({"wake": wake_feed(f"{who['id']}:{session}:{rate}", pcm, rate)})
        if url.path == "/bus/send":
            try:
                msg = json.loads(self._body(8192) or b"{}")
                cmd, want = msg["cmd"], msg.get("want") or "any"
                assert isinstance(cmd, dict) and want in ("apollo", "phantasos", "any")
            except (ValueError, KeyError, AssertionError):
                return self._json({"error": "bad request"}, 400)
            room = str(msg.get("room") or "")[:60]
            return self._json(deliver(cmd, device(self.headers, self.client_address[0]), room, want, str(msg.get("from") or "")[:40]))
        if url.path == "/speak":
            try:
                msg = json.loads(self._body(4096) or b"{}")
            except ValueError:
                return self._json({"error": "bad request"}, 400)
            wav = speak(msg.get("text"), str(msg.get("voice") or "cori"))
            if not wav:
                return self._json({"error": "Echo's voice isn't running"}, 503)
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(wav)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(wav)
            return
        if url.path == "/voices/add":
            # a voice from Piper's library, downloaded onto the PC by the voice service
            try:
                vid = str(json.loads(self._body(1024) or b"{}").get("id", ""))
            except ValueError:
                vid = ""
            if not VOICE_ID.match(vid) or vid.startswith("own-"):
                return self._json({"error": "That isn't a voice from the library."}, 400)
            try:
                download_voice(vid)
            except Exception as e:
                return self._json({"error": f"Couldn't download that voice: {str(getattr(e, 'reason', '') or e)[:120]}. Try again in a minute."}, 502)
            if not any(v["id"] == vid for v in installed()):
                return self._json({"error": "The download didn't finish. Try again."}, 502)
            return self._json({"ok": True, "installed": installed()})
        if url.path == "/voices/upload":
            # your own Piper voice: the .onnx.json first (it's checked), then the .onnx
            kind, name = (q.get("file") or [""])[0], re.sub(r"[^a-z0-9]+", "-", (q.get("name") or [""])[0].lower()).strip("-")[:40]
            if kind not in ("onnx", "json") or not name:
                return self._json({"error": "bad request"}, 400)
            data = self._body(300 * 1024 * 1024)
            if not data:
                return self._json({"error": "That file is too big for a voice."}, 413)
            vid = "own-" + name
            path = os.path.join(VOICE_DIR, vid + (".onnx.json" if kind == "json" else ".onnx"))
            if kind == "json":
                try:
                    cfg = json.loads(data)
                    assert isinstance(cfg, dict) and "audio" in cfg and ("phoneme_id_map" in cfg or "phoneme_type" in cfg)
                except (ValueError, AssertionError):
                    return self._json({"error": "That .onnx.json isn't a Piper voice's settings file."}, 422)
                cfg["echo_name"] = (q.get("name") or [""])[0].strip()[:40]
                data = json.dumps(cfg).encode()
            elif data[:1] != b"\x08":                            # an ONNX file starts with its version field
                return self._json({"error": "That .onnx doesn't look like a voice model."}, 422)
            try:
                os.makedirs(VOICE_DIR, exist_ok=True)
                with open(path + ".part", "wb") as f:
                    f.write(data)
                os.replace(path + ".part", path)
            except OSError:
                return self._json({"error": "Echo couldn't save the voice on the PC."}, 500)
            return self._json({"ok": True, "id": vid, "installed": installed()})
        if url.path == "/voices/remove":
            try:
                vid = str(json.loads(self._body(1024) or b"{}").get("id", ""))
            except ValueError:
                vid = ""
            if not VOICE_ID.match(vid) or vid not in [v["id"] for v in installed()]:
                return self._json({"error": "No such voice."}, 404)
            if vid.startswith("kokoro-"):
                return self._json({"error": "That's one of Echo's built-in voices."}, 409)
            if len(installed()) <= 1:
                return self._json({"error": "Echo needs at least one voice."}, 409)
            for ext in (".onnx", ".onnx.json"):
                try:
                    os.remove(os.path.join(VOICE_DIR, vid + ext))
                except OSError:
                    pass
            return self._json({"ok": True, "installed": installed()})
        if url.path == "/screen":
            # this device's name, for every app open on it
            try:
                name = re.sub(r"\s+", " ", str(json.loads(self._body(1024) or b"{}").get("name", ""))).strip()[:40]
            except ValueError:
                return self._json({"error": "bad request"}, 400)
            if name and not re.search(r"[A-Za-z]", name):
                return self._json({"error": "Use a name with letters, like “Room 1”."}, 422)
            dev = device(self.headers, self.client_address[0])
            if name and any(plain(v) == plain(name) for k, v in screens().items() if k != dev):
                return self._json({"error": f"Another screen is already called “{name}”."}, 409)
            try:
                name_screen(dev, name)
            except OSError:
                return self._json({"error": "Echo couldn't save that on the PC"}, 500)
            with _bus_lock:
                for w in _waiters.values():
                    if w["dev"] == dev:
                        w["room"] = name
            return self._json({"name": name})
        if url.path == "/bus/ack":
            ack = (q.get("id") or [""])[0][:32]
            self._body(1024)
            with _bus_lock:
                _acks[ack] = time.time()
                _bus_lock.notify_all()
            return self._json({"ok": True})
        if url.path == "/phrases":
            # your own words, shared by every screen: [{"say": "bedtime", "do": "play my sleep playlist"}]
            try:
                items = json.loads(self._body(32768) or b"{}").get("phrases", [])
                assert isinstance(items, list) and len(items) <= 60
            except (ValueError, AssertionError, AttributeError):
                return self._json({"error": "bad request"}, 400)
            clean, lib = [], library(who)
            for p in items:
                say_, do = str(p.get("say", "")).strip()[:80], str(p.get("do", "")).strip()[:120]
                if not plain(say_) or not plain(do):
                    continue
                if any(plain(c["say"]) == plain(say_) for c in clean):
                    continue
                lib["phrases"] = []
                if understand(do, lib, app)["action"] == "none":
                    return self._json({"error": f"Echo doesn't understand “{do}” yet. Try something like “play my morning playlist”."}, 422)
                clean.append({"say": say_, "do": do})
            with _data_lock:
                d = _load()
                d["phrases"] = clean
                try:
                    _save(d)
                except OSError:
                    return self._json({"error": "Echo couldn't save that on the PC"}, 500)
            return self._json({"phrases": clean})
        self._json({"error": "not found"}, 404)


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()

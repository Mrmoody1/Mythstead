#!/usr/bin/env python3
"""Echo: voice control for Olympus and Apollo. Everything runs on this PC; nothing is sent anywhere else.

The browser records a few seconds of speech (16 kHz mono, 16-bit) and posts it here, through Olympus or Apollo.
Vosk (Apache 2.0) turns it into words. To make that fast and accurate it only listens for the words Echo
knows: the command words below plus the names in your own music library (playlists, artists, albums, songs).
A small parser then turns the words into an action ("play the playlist Morning"), which Olympus or Apollo carries out.

"Hey Olympus" is heard the same way: while it's switched on, the browser streams the microphone here in short
pieces and Echo listens for just that phrase.

Echo also passes commands between your devices' open pages: say "play my morning playlist" in Olympus and the
Apollo open on the same device plays it.

Only answers on this PC (127.0.0.1); Olympus and Apollo pass requests through, with your music sign-in, which
Echo checks with Navidrome before doing anything.
"""
import difflib
import hashlib
import json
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
RATE = 16000
MAX_CLIP = RATE * 2 * 12                      # 12 seconds of speech at most
WAKE_PHRASE = "hey olympus"

SetLogLevel(-1)
MODEL = Model(MODEL_DIR)

# ---------- the words Echo listens for, besides your library's names ----------
COMMAND_WORDS = """
hey olympus play my the a an some songs song music by album albums playlist playlists artist shuffle mix random
pause stop resume continue carry on next skip this previous back last go volume up down louder quieter turn it
what's what is playing this who sang liked favourite favourites favorites loved everything all library
open show me scan for new media check films film movie and of in on to from please can you could would
""".split()
APPS = {  # what you might call each app → its key in Olympus
    "apollo": "apollo", "music": "apollo", "phantasos": "phantasos", "films": "phantasos", "movies": "phantasos",
    "cerberus": "cerberus", "passwords": "cerberus", "chrysos": "chrysos", "money": "chrysos", "budget": "chrysos",
    "mnemosyne": "mnemosyne", "photos": "mnemosyne", "clio": "clio", "books": "clio", "calliope": "calliope",
    "podcasts": "calliope", "hermes": "hermes", "drive": "hermes", "files": "hermes", "hestia": "hestia",
    "aegis": "aegis", "argus": "argus", "talos": "talos", "iris": "iris", "kronos": "kronos", "backups": "kronos",
    "settings": "settings",
}
COMMAND_WORDS += [w for k in APPS for w in k.split()]


def plain(text):
    """Small letters, numbers and single spaces: how names are compared and how they go to Vosk."""
    text = text.lower().replace("&", " and ").replace("’", "'")
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", text)                   # (Remastered 2009), [Live]
    text = re.sub(r"\s-\s.*(remaster|version|mix|edit|live|mono|stereo).*$", "", text)
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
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


def signed_in(h):
    """The caller's Navidrome sign-in (passed through by Olympus or Apollo), checked with Navidrome."""
    u, t, s = h.get("X-Nav-U", ""), h.get("X-Nav-T", ""), h.get("X-Nav-S", "")
    if not (u and t and s) or len(u + t + s) > 300:
        return None
    key = hashlib.sha256(f"{u}\0{t}\0{s}".encode()).hexdigest()
    if time.time() - _auth_ok.get(key, 0) < 600:
        return (u, t, s)
    try:
        subsonic(u, t, s, "ping")
    except Exception:
        return None
    _auth_ok[key] = time.time()
    return (u, t, s)


def library(cred):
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
    words = set(COMMAND_WORDS)
    for kind in ("playlist", "artist", "album", "song"):
        for name, *_ in lib[kind]:
            if name and len(name.split()) <= 8:
                words.add(name)
    for _, _, _, artist in lib["album"] + lib["song"]:
        if artist:
            words.add(plain(artist))
    lib["grammar"] = json.dumps(sorted(w for w in words if w) + ["[unk]"])
    with _lock:
        _libs[u] = lib
    return lib


# ---------- understanding what was said ----------
FILLER = re.compile(r"^(?:(?:hey )?olympus\s*)?(?:(?:please|can you|could you|would you)\s+)*")


def best(lib, kinds, want, artist=None):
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
            score -= {"playlist": 0, "artist": 0.01, "album": 0.02, "song": 0.03}[kind]   # ties: the bigger thing
            if not top or score > top[0]:
                top = (score, kind, entry)
    return top if top and top[0] >= 0.72 else None


def understand(text, lib):
    """Words → an action. Every action carries 'say': a short reply that can be spoken back."""
    heard = plain(text).replace("[unk]", "").strip()
    t = re.sub(r"\s+", " ", heard)
    t = re.sub(r"^(?:\S+ ){0,2}olympus\b\s*", "", t)          # "hey olympus", or a misheard "hey" before it
    t = FILLER.sub("", t).strip()
    t = re.sub(r"\s+please$", "", t)
    if not t:
        return {"action": "none", "heard": heard, "say": "I'm listening. Try “play my morning playlist”."}

    def is_(*patterns):
        return any(re.fullmatch(p, t) for p in patterns)

    if is_(r"(?:pause|stop)(?: (?:the )?(?:music|it|this|playing))?"):
        return {"action": "pause", "say": "Paused."}
    if is_(r"(?:resume|continue|carry on|play|unpause)(?: (?:the )?(?:music|it))?"):
        return {"action": "resume", "say": "Playing."}
    if is_(r"(?:next|skip)(?: (?:song|track|this|one|this song))?", r"play (?:the )?next(?: song)?"):
        return {"action": "next", "say": "Next."}
    if is_(r"(?:previous|go back|back|last)(?: (?:song|track|one))?", r"play (?:the )?(?:previous|last) (?:song|one)"):
        return {"action": "prev", "say": "Going back."}
    if is_(r"(?:volume up|louder|turn it up|turn up(?: the)?(?: volume| music)?)"):
        return {"action": "volume", "by": 0.15, "say": "Louder."}
    if is_(r"(?:volume down|quieter|turn it down|turn down(?: the)?(?: volume| music)?)"):
        return {"action": "volume", "by": -0.15, "say": "Quieter."}
    if is_(r"(?:what's|what is|what|who is|who's|who) (?:this|playing|this song|singing|is playing|song is this)(?: song| now| right now)?",
           r"who sang this(?: song)?", r"what (?:song|music) is (?:this|playing)", r"(?:what's|what is) (?:on|playing now)"):
        return {"action": "now", "say": ""}
    if is_(r"(?:scan for new media|check (?:my |the )?(?:library|media)|scan (?:my |the )?(?:library|media))"):
        return {"action": "scan", "say": "Checking your library."}
    m = re.fullmatch(r"(?:open|show(?: me)?|go to) (?:my |the )?(.+)", t)
    if m and plain(m.group(1)) in APPS:
        app = APPS[plain(m.group(1))]
        return {"action": "open", "app": app, "say": f"Opening {app.capitalize()}."}

    shuffle = False
    m = re.fullmatch(r"(?:shuffle|mix)(?: (.*))?", t)
    if m:
        shuffle, rest = True, (m.group(1) or "")
    else:
        m = re.fullmatch(r"play (.+)", t)
        if m:
            rest = m.group(1)
        else:
            # no "play" heard (it can be lost right after "Hey Olympus"): only a name that clearly matches your music
            hit = best(lib, ["playlist", "artist", "album", "song"], re.sub(r"^my ", "", t))
            liked = re.fullmatch(r"(?:my )?(?:liked|loved|favourite|favorite)(?: songs| ones| music)?", t)
            if not liked and not (hit and hit[0] >= 0.85):
                return {"action": "none", "heard": heard, "say": "Sorry, I didn't catch that."}
            rest = t
    rest = re.sub(r"^(?:me |us )?(?:some |a bit of |a little )?", "", rest).strip()
    if re.fullmatch(r"(?:(?:my |the )?(?:music|library|songs|everything|all(?: my)? (?:music|songs))|something|anything)?", rest):
        return {"action": "play", "kind": "all", "shuffle": True, "say": "Shuffling your music."}
    if re.fullmatch(r"(?:my |the )?(?:liked|loved|favourite|favorite)(?: songs| ones| music)?|my favourites|my favorites", rest):
        return {"action": "play", "kind": "liked", "shuffle": shuffle, "say": "Playing your liked songs."}

    kinds, artist = ["playlist", "artist", "album", "song"], None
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
    hit = best(lib, kinds, rest, artist) or (best(lib, kinds, "the " + rest, artist) if not rest.startswith("the ") else None)
    if not hit:
        return {"action": "none", "heard": heard, "say": f"I couldn't find {rest} in your music."}
    _, kind, (name, ident, display, by) = hit
    if kind == "artist":
        shuffle = True
    verb = "Shuffling" if shuffle and kind != "artist" else "Playing"
    say = {"playlist": f"{verb} your {display} playlist.", "artist": f"Playing {display}.",
           "album": f"{verb} {display}{' by ' + by if by else ''}.", "song": f"Playing {display}{' by ' + by if by else ''}."}[kind]
    return {"action": "play", "kind": kind, "id": ident, "name": display, "by": by, "shuffle": shuffle, "say": say}


def hear(pcm, grammar):
    rec = KaldiRecognizer(MODEL, RATE, grammar)
    rec.AcceptWaveform(pcm)
    return json.loads(rec.FinalResult()).get("text", "")


# ---------- "Hey Olympus": a listener per open page, fed in short pieces ----------
_wake, _wake_lock = {}, threading.Lock()
WAKE_GRAMMAR = json.dumps([WAKE_PHRASE, "olympus", "hey", "[unk]"])


def wake_feed(session, pcm):
    with _wake_lock:
        for k in [k for k, v in _wake.items() if time.time() - v["at"] > 60]:
            del _wake[k]
        w = _wake.get(session)
        if not w:
            rec = KaldiRecognizer(MODEL, RATE, WAKE_GRAMMAR)
            rec.SetWords(True)
            w = _wake[session] = {"rec": rec, "at": time.time()}
        w["at"] = time.time()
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


# ---------- passing commands to the player on the same device ----------
_waiting, _bus_lock = {}, threading.Condition()


def device(h, peer):
    fwd = (h.get("X-Forwarded-For") or "").split(",")[0].strip()
    return fwd or peer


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
            # the microphone button, listening panel and Settings › Voice, shared by Olympus and Apollo
            body = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "ui.js"), "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            return self.wfile.write(body)
        cred = signed_in(self.headers)
        if not cred:
            return self._json({"error": "sign in to your music first"}, 401)
        if url.path == "/bus/wait":
            # an open Apollo waits here for commands spoken on the same device
            dev = device(self.headers, self.client_address[0])
            me = object()
            with _bus_lock:
                _waiting.setdefault(dev, {})[me] = None
                end = time.time() + 25
                while _waiting[dev].get(me) is None and time.time() < end:
                    _bus_lock.wait(end - time.time())
                cmd = _waiting[dev].pop(me, None)
                if not _waiting[dev]:
                    del _waiting[dev]
            return self._json({"cmd": cmd} if cmd else {})
        if url.path == "/vocab":
            lib = library(cred)
            return self._json({k: len(lib[k]) for k in ("playlist", "artist", "album", "song")})
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        url = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(url.query)
        cred = signed_in(self.headers)
        if not cred:
            self._body(MAX_CLIP)
            return self._json({"error": "sign in to your music first"}, 401)
        if url.path == "/recognize":
            pcm = self._body(MAX_CLIP)
            if pcm is None:
                return self._json({"error": "too long"}, 413)
            lib = library(cred)
            text = hear(pcm, lib["grammar"])
            intent = understand(text, lib)
            intent["heard"] = text.replace("[unk]", "").strip()
            return self._json(intent)
        if url.path == "/understand":
            # typed words, for testing and for the search box
            try:
                text = json.loads(self._body(4096) or b"{}").get("text", "")
            except ValueError:
                text = ""
            return self._json(understand(text, library(cred)))
        if url.path == "/wake":
            pcm = self._body(RATE * 2 * 3)
            session = (q.get("session") or [""])[0][:64]
            if pcm is None or not session:
                return self._json({"error": "bad request"}, 400)
            return self._json({"wake": wake_feed(f"{cred[0]}:{session}", pcm)})
        if url.path == "/bus/send":
            try:
                cmd = json.loads(self._body(8192) or b"{}")
            except ValueError:
                return self._json({"error": "bad request"}, 400)
            dev = device(self.headers, self.client_address[0])
            with _bus_lock:
                players = _waiting.get(dev) or {}
                for k in players:
                    if players[k] is None:
                        players[k] = cmd
                delivered = bool(players)
                _bus_lock.notify_all()
            return self._json({"delivered": delivered})
        self._json({"error": "not found"}, 404)


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()

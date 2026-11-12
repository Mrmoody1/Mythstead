"""Change your music library from Apollo: fix a song's (or a whole album's) title, artist and album, which rewrites
the details inside the file and moves it to music/Artist/Album/, or remove songs from the PC.

Navidrome only reads your music, so this is done here, on the PC, then Navidrome is asked to look again.
Only Navidrome's admin account can do it (checked with their own sign-in). Every change is written to
~/.mythstead/music-edits.log.
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import time
import urllib.parse
import urllib.request

NAVIDROME = os.environ.get("NAVIDROME_URL", "http://127.0.0.1:4533").rstrip("/")
AUDIO = {".mp3", ".flac", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wav", ".wma", ".aiff", ".aif", ".ape", ".wv", ".alac"}
COVER = re.compile(r"(?i)^(cover|folder|front|albumart\w*|album)\.(jpe?g|png|webp)$")
LOG = os.path.expanduser("~/.mythstead/music-edits.log")

# the same naming and tagging as filing new music (tidy-music.py)
_spec = importlib.util.spec_from_file_location("tidy_music", os.path.join(os.path.dirname(os.path.abspath(__file__)), "tidy-music.py"))
tidy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tidy)


class Refused(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def music_dir():
    return (os.environ.get("MUSIC_DIR") or os.path.join(os.environ.get("MEDIA_DIR", "/srv/media").rstrip("/"), "music")).rstrip("/")


def sub(cred, method, **params):
    u, t, s = cred
    q = urllib.parse.urlencode({"u": u, "t": t, "s": s, "v": "1.16.1", "c": "Apollo", "f": "json", **params}, doseq=True)
    with urllib.request.urlopen(f"{NAVIDROME}/rest/{method}.view?{q}", timeout=30) as r:
        d = json.load(r)["subsonic-response"]
    if d.get("status") != "ok":
        raise Refused((d.get("error") or {}).get("message") or "Navidrome said no", 401)
    return d


def admin(cred):
    try:
        me = sub(cred, "getUser", username=cred[0]).get("user") or {}
    except Refused:
        raise Refused("Sign in to Apollo again, then try once more.", 401)
    if not me.get("adminRole"):
        raise Refused("Only the main (admin) account can change the music library.", 403)


def locate(song, music):
    """The song's file on the PC. Navidrome may say where it is; otherwise it's the one file of exactly that size
    and type in the music folder."""
    real = os.path.realpath(music)
    path = song.get("path") or ""
    for cand in (path, os.path.join(music, path)):
        full = os.path.realpath(cand) if cand else ""
        if full.startswith(real + os.sep) and os.path.isfile(full):
            return full
    size, ext = song.get("size"), "." + (song.get("suffix") or "").lower()
    hits = []
    for root, dirs, files in os.walk(music):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if os.path.splitext(f)[1].lower() == ext:
                p = os.path.join(root, f)
                try:
                    if os.path.getsize(p) == size:
                        hits.append(p)
                except OSError:
                    pass
    if len(hits) == 1:
        return hits[0]
    want = tidy.plain(song.get("title", ""))
    if len(hits) > 1:                                            # two files the same size: the one with its title in the name
        named = [h for h in hits if want and want in tidy.plain(os.path.basename(h))]
        if len(named) == 1:
            return named[0]
    # its details were just changed (so its size has too, and Apollo hasn't caught up): find it by its name and album
    if want:
        bare = lambda f: tidy.plain(re.sub(r"^\s*(\d+-)?\d{1,3}[ .-]+", "", os.path.splitext(f)[0]))
        named = []
        for root, dirs, files in os.walk(music):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                if os.path.splitext(f)[1].lower() == ext and bare(f) == want:
                    named.append(os.path.join(root, f))
        if len(named) > 1:
            al, ar = tidy.plain(song.get("album", "")), tidy.plain(song.get("artist", ""))
            named = [h for h in named if al and al in tidy.plain(os.path.basename(os.path.dirname(h)))] or \
                    [h for h in named if ar and ar in tidy.plain(os.path.dirname(h))] or named
        if len(named) == 1:
            return named[0]
    raise Refused(f"Couldn't find the file for “{song.get('title', 'this song')}” in {music}.", 404)


def tidy_folders(folder, music):
    """Folders left with no songs go (with any cover picture left in them), up to the music folder itself."""
    real = os.path.realpath(music)
    while os.path.realpath(folder).startswith(real + os.sep):
        try:
            left = os.listdir(folder)
        except OSError:
            return
        if any(os.path.splitext(f)[1].lower() in AUDIO or os.path.isdir(os.path.join(folder, f)) for f in left):
            return
        if any(not COVER.match(f) and not f.startswith(".") for f in left):
            return                                               # something else of yours is in there: leave it
        for f in left:
            try:
                os.remove(os.path.join(folder, f))
            except OSError:
                return
        try:
            os.rmdir(folder)
        except OSError:
            return
        folder = os.path.dirname(folder)


def log(lines):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.writelines(f"{time.strftime('%Y-%m-%d %H:%M')}  {l}\n" for l in lines)
    except OSError:
        pass


def rescan(cred):
    try:
        sub(cred, "startScan")
    except Exception:
        pass


def album_home(cred, artist, album, music, moving=()):
    """The folder an album you already have is in (wherever its songs are), so songs moved to it go right beside them."""
    try:
        r = sub(cred, "search3", query=album, albumCount=50, artistCount=0, songCount=0).get("searchResult3") or {}
    except Exception:
        return None
    want_al, want_ar = tidy.plain(album), tidy.plain(artist)
    for al in r.get("album") or []:
        if tidy.plain(al.get("name", "")) != want_al or (want_ar and tidy.plain(al.get("artist", "")) != want_ar):
            continue
        try:
            songs = sub(cred, "getAlbum", id=al["id"]).get("album", {}).get("song") or []
        except Exception:
            continue
        for s in songs:
            if s.get("id") in moving:
                continue
            try:
                return os.path.dirname(locate(s, music))
            except Refused:
                continue
    return None


def edit(cred, ids, title=None, artist=None, album=None, year=None):
    """New details for these songs; each is retagged and moved to music/Artist/Album/NN Title.ext."""
    admin(cred)
    if not ids or len(ids) > 500:
        raise Refused("No songs given.")
    artist, album = (artist or "").strip()[:200], (album or "").strip()[:200]
    title = (title or "").strip()[:200] if len(ids) == 1 else None
    if not (artist or album or title or year):
        raise Refused("Nothing to change.")
    music = music_dir()
    work = os.path.join(music, ".tagging")
    plan = []
    home = album_home(cred, artist, album, music, ids) if album else None
    for sid in ids:
        s = sub(cred, "getSong", id=sid).get("song") or {}
        src = locate(s, music)
        m = {"title": title or s.get("title") or os.path.splitext(os.path.basename(src))[0],
             "artist": artist or s.get("artist") or "Unknown",
             "album_artist": artist or s.get("albumArtist") or s.get("artist") or "Unknown",
             "album": album or s.get("album") or "Unknown",
             "year": int(year) if str(year or "").isdigit() else s.get("year"),
             "disc": s.get("discNumber"), "discs": None, "track": s.get("track"), "release_id": None}
        info = (tidy.safe(m["album_artist"]), tidy.safe(m["album"]), m["disc"], None, m["track"], tidy.safe(m["title"]))
        dst = tidy.destination(music, info, os.path.splitext(src)[1])
        if home:                                                  # an album you have: right next to its songs
            dst = os.path.join(home, os.path.basename(dst))
        # an album you already have may be in a folder with its year ("Homecoming (1973)"): use that folder
        adir = os.path.dirname(dst)
        if not os.path.isdir(adir) and os.path.isdir(os.path.dirname(adir)):
            name = re.escape(os.path.basename(adir))
            have = [d for d in os.listdir(os.path.dirname(adir)) if re.fullmatch(name + r"(?: \(\d{4}\))?", d, re.I)]
            if have:
                dst = os.path.join(os.path.dirname(adir), have[0], os.path.basename(dst))
        if os.path.exists(dst) and os.path.realpath(dst) != os.path.realpath(src):
            raise Refused(f"There's already a song at {os.path.relpath(dst, music)}. Nothing was changed.", 409)
        plan.append((src, dst, m))
    if len({d for _, d, _ in plan}) < len(plan):
        raise Refused("Two of these songs would end up with the same name. Nothing was changed.", 409)
    done = []
    for src, dst, m in plan:
        if not tidy.write_tags(src, m, work):
            raise Refused(f"Couldn't write the new details into {os.path.basename(src)}." + (f" ({len(done)} moved before it.)" if done else ""), 500)
        if os.path.realpath(dst) != os.path.realpath(src):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            lrc = os.path.splitext(src)[0] + ".lrc"                 # its lyrics go with it
            if os.path.exists(lrc) and not os.path.exists(os.path.splitext(dst)[0] + ".lrc"):
                shutil.move(lrc, os.path.splitext(dst)[0] + ".lrc")
            # the cover goes too, but only when the whole album has moved (not one song out of a compilation)
            old = os.path.dirname(src)
            left = [f for f in os.listdir(old) if os.path.splitext(f)[1].lower() in AUDIO]
            if not left and not any(tidy.COVERS.match(f) for f in os.listdir(os.path.dirname(dst))):
                for f in os.listdir(old):
                    if tidy.COVERS.match(f):
                        shutil.move(os.path.join(old, f), os.path.join(os.path.dirname(dst), f))
                        break
            tidy_folders(old, music)
        try:
            os.utime(dst if os.path.exists(dst) else src, None)   # a new time on it, so Apollo reads its new details
        except OSError:
            pass
        done.append(f"edited  {os.path.relpath(src, music)}  ->  {os.path.relpath(dst, music)}")
    # songs moved into an album you have take on its details (year, release), so Apollo shows one album, not two
    landed = {}
    for _, dst, _ in plan:
        landed.setdefault(os.path.dirname(dst), set()).add(dst)
    for folder, new in landed.items():
        tidy.same_album(folder, work, only=new)
    try:
        os.rmdir(work)
    except OSError:
        pass
    log(done)
    rescan(cred)
    return {"ok": True, "changed": len(done)}


def remove(cred, ids):
    """Delete these songs' files from the PC."""
    admin(cred)
    if not ids or len(ids) > 500:
        raise Refused("No songs given.")
    music = music_dir()
    files = [locate(sub(cred, "getSong", id=sid).get("song") or {}, music) for sid in ids]
    done = []
    for f in files:
        os.remove(f)
        try:
            os.remove(os.path.splitext(f)[0] + ".lrc")                # and its lyrics
        except OSError:
            pass
        tidy_folders(os.path.dirname(f), music)
        done.append(f"removed {os.path.relpath(f, music)}")
    log(done)
    rescan(cred)
    return {"ok": True, "removed": len(done)}


def lyrics(cred, sid):
    """Lyrics for one song, found now and saved next to it (any signed-in listener can ask)."""
    try:
        s = sub(cred, "getSong", id=sid).get("song") or {}
    except Refused:
        raise Refused("Sign in to Apollo again.", 401)
    music = music_dir()
    path = locate(s, music)
    lrc = os.path.splitext(path)[0] + ".lrc"
    if os.path.exists(lrc):
        text = open(lrc, encoding="utf-8", errors="replace").read()
    else:
        text = tidy.lrclib(s.get("artist") or "", s.get("title") or "", s.get("album") or "", s.get("duration"))
        if not text:
            return {"lyrics": None}
        with open(lrc, "w", encoding="utf-8") as f:
            f.write(text.strip() + "\n")
        log([f"lyrics  {os.path.relpath(lrc, music)}"])
        rescan(cred)
    return {"lyrics": text}

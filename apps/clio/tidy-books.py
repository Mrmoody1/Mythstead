#!/usr/bin/env python3
"""File books from the inbox into Clio's library.

Drop books into  /srv/media/inbox  (the same inbox as films and music):

    E-books (.epub .pdf .mobi .azw3 .cbz…):  books/ebooks/<Author>/<Title>/<file>
        Author and title come from inside the book (e-pub), or a name like "Author - Title".
    Audiobooks (.m4b, or audio tagged as an audiobook, or in a folder with "audiobook" in its name):
        books/audiobooks/<Author>/<Title>/<all its chapter files>

It never deletes or overwrites anything; anything it can't work out stays in the inbox.

    mythstead books [--media /srv/media] [--dry-run] [--quiet]
"""
import argparse, fcntl, json, os, re, shutil, subprocess, sys, time, urllib.request, zipfile
import xml.etree.ElementTree as ET

EBOOK = {".epub", ".pdf", ".mobi", ".azw3", ".azw", ".cbz", ".cbr", ".fb2", ".djvu"}
AUDIO = {".mp3", ".m4a", ".m4b", ".ogg", ".opus", ".flac", ".aac", ".wma", ".wav"}
EXTRAS = re.compile(r"(?i)\.(jpe?g|png|webp|cue|nfo|txt|opf)$")
SETTLE_SECONDS = 120
SPOKEN = re.compile(r"(?i)audio ?books?|spoken|speech|hörbuch|livre audio")


def safe(name, fallback):
    name = str(name or "").replace("/", "-").replace("\\", "-")
    name = re.sub(r"\s*:\s*", " - ", name)
    name = re.sub(r'[*?"<>|\x00-\x1f]', "", name)
    name = re.sub(r"\s{2,}", " ", name).strip().rstrip(".")
    return name[:120] or fallback


def settled(path):
    try:
        return time.time() - os.path.getmtime(path) > SETTLE_SECONDS
    except OSError:
        return False


def split_name(text):
    """'Terry Pratchett - Mort' -> ('Terry Pratchett', 'Mort'); 'Mort' -> (None, 'Mort')"""
    text = re.sub(r"[._]+", " ", text)
    text = re.sub(r"\s*[\[(](epub|pdf|mobi|retail|ebook|unabridged|audiobook|m4b|mp3|\d+k?bps)[\])]", "", text, flags=re.I).strip()
    m = re.match(r"^(.+?)\s+[-–]\s+(.+)$", text)
    return (m.group(1).strip(), m.group(2).strip()) if m else (None, text.strip())


def epub_meta(path):
    try:
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read("META-INF/container.xml"))
            opf_path = next(e.get("full-path") for e in root.iter() if e.tag.endswith("rootfile"))
            opf = ET.fromstring(z.read(opf_path))
        title = next((e.text for e in opf.iter() if e.tag.endswith("}title") and e.text), None)
        author = next((e.text for e in opf.iter() if e.tag.endswith("}creator") and e.text), None)
        return (author.strip() if author else None), (title.strip() if title else None)
    except Exception:
        return None, None


def tags(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", path],
                             capture_output=True, text=True, timeout=30).stdout
        return {k.lower(): v for k, v in json.loads(out or "{}").get("format", {}).get("tags", {}).items()}
    except Exception:
        return {}


def is_audiobook(path, inbox, t=None):
    if path.lower().endswith(".m4b") or SPOKEN.search(os.path.relpath(path, inbox)):
        return True
    t = tags(path) if t is None else t
    return bool(SPOKEN.search(t.get("genre", "")))


def notify(message):
    url, topic = os.environ.get("NTFY_URL"), os.environ.get("NTFY_TOPIC")
    if not (url and topic):
        return
    try:
        headers = {"Title": "New books", "Tags": "books", "Priority": "low"}
        if os.environ.get("NTFY_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["NTFY_TOKEN"]
        urllib.request.urlopen(urllib.request.Request(f"{url.rstrip('/')}/{topic}", data=message.encode(), headers=headers), timeout=5)
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser(description="File new e-books and audiobooks from the inbox into Clio.")
    ap.add_argument("--media", default=os.environ.get("MEDIA_DIR", "/srv/media"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    media = a.media.rstrip("/"); inbox = os.path.join(media, "inbox"); books = os.path.join(media, "books")
    if not os.path.isdir(inbox):
        print(f"No inbox at {inbox}."); return 1
    lock = open(os.path.join(inbox, ".tidy.lock"), "w"); fcntl.flock(lock, fcntl.LOCK_EX)

    ebooks, audio_dirs = [], {}
    for root, dirs, files in os.walk(inbox):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (root == inbox and d == "documents")]   # documents/ is Athena's
        for f in files:
            p = os.path.join(root, f); ext = os.path.splitext(f)[1].lower()
            if ext in EBOOK:
                ebooks.append(p)
            elif ext in AUDIO:
                audio_dirs.setdefault(root, []).append(p)

    moves, left, added = [], [], []     # moves: (src, dst)
    for src in sorted(ebooks):
        rel = os.path.relpath(src, inbox)
        if not settled(src):
            left.append(f"{rel}: still copying, will try again shortly"); continue
        author = title = None
        if src.lower().endswith(".epub"):
            author, title = epub_meta(src)
        if not (author and title):
            fa, ft = split_name(os.path.splitext(os.path.basename(src))[0])
            if not fa and os.path.dirname(src) != inbox:
                fa, ft2 = split_name(os.path.basename(os.path.dirname(src)))
                ft = ft if fa is None else (ft or ft2)
            author, title = author or fa, title or ft
        author, title = safe(author, "Unknown author"), safe(title, "Untitled")
        dst = os.path.join(books, "ebooks", author, title, f"{title}{os.path.splitext(src)[1].lower()}")
        if os.path.exists(dst):
            left.append(f"{rel}: you already have {os.path.relpath(dst, media)}"); continue
        moves.append((src, dst)); added.append(f"{title} by {author}")

    for folder, files in sorted(audio_dirs.items()):
        first = sorted(files)[0]; t = tags(first)
        book_files = [f for f in files if is_audiobook(f, inbox, t if f == first else None)]
        if not book_files:
            continue                                        # music: Apollo's inbox files it
        if any(not settled(f) for f in book_files):
            left.append(f"{os.path.relpath(folder, inbox) or 'inbox'}: still copying, will try again shortly"); continue
        groups = [[f] for f in book_files] if folder == inbox else [sorted(book_files)]   # loose files: one book each
        for group in groups:
            t = tags(group[0])
            author = t.get("album_artist") or t.get("albumartist") or t.get("artist") or t.get("composer")
            title = t.get("album") or (t.get("title") if len(group) == 1 else None)
            if not (author and title):
                base = os.path.splitext(os.path.basename(group[0]))[0] if folder == inbox else os.path.basename(folder)
                fa, ft = split_name(base)
                author, title = author or fa, title or ft
            if not author:
                left.append(f"{os.path.relpath(group[0], inbox)}: couldn't tell who wrote it. Name it like 'Author - Title'"); continue
            author, title = safe(author, "Unknown author"), safe(title, "Untitled")
            dest = os.path.join(books, "audiobooks", author, title)
            clash = [f for f in group if os.path.exists(os.path.join(dest, os.path.basename(f)))]
            if clash:
                left.append(f"{os.path.relpath(group[0], inbox)}: you already have {os.path.relpath(dest, media)}"); continue
            for f in group:
                moves.append((f, os.path.join(dest, os.path.basename(f))))
            if folder != inbox:                             # covers and cue sheets go with the book
                for f in os.listdir(folder):
                    if EXTRAS.search(f) and not os.path.exists(os.path.join(dest, f)):
                        moves.append((os.path.join(folder, f), os.path.join(dest, f)))
            added.append(f"{title} by {author} (audiobook)")

    if not a.dry_run:
        for src, dst in moves:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
        for root, dirs, files in os.walk(inbox, topdown=False):
            if root not in (inbox, os.path.join(inbox, "documents")) and not os.listdir(root):
                try: os.rmdir(root)
                except OSError: pass

    verb = "Would file" if a.dry_run else "Filed"
    shown = set()
    for src, dst in moves:
        d = os.path.dirname(dst) if "/audiobooks/" in dst else dst
        if d in shown or EXTRAS.search(dst):
            continue
        shown.add(d); print(f"✓ {verb} {os.path.relpath(d, media)}")
    for l in left:
        if not (a.quiet and "still copying" in l):
            print(f"· Left in inbox: {l}")
    if not moves and not left and not a.quiet:
        print("No books in the inbox.")
    if added and not a.dry_run:
        try:
            with open(os.path.expanduser("~/.mythstead/books-tidy.log"), "a") as log:
                log.writelines(f"{time.strftime('%Y-%m-%d %H:%M')}  {x}\n" for x in added)
        except OSError:
            pass
        print("→ Clio picks them up within a minute or two.")
        notify("Added: " + "; ".join(added[:4]) + (f" and {len(added) - 4} more" if len(added) > 4 else "") + ". In Clio within a minute or two.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

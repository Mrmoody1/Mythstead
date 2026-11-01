#!/usr/bin/env python3
"""
Rename one of Mythstead's names everywhere: inside files and in file/folder names.

    python3 tools/rebrand.py Theia Phantasos          # do it
    python3 tools/rebrand.py Theia Phantasos --dry    # just show what would change

It replaces three spellings of the word: Theia -> Phantasos, theia -> phantasos, THEIA -> PHANTASOS,
only where the word stands on its own (so "theia-downloads" and "THEIA_PORT" change,
but a longer word that merely contains it does not). Binary files and vendored libraries are skipped.
"""
import os, re, sys

SKIP_DIRS = {".git", "__pycache__", "node_modules"}
SKIP_FILES = {"hls.min.js", "rebrand.py"}
TEXT_EXT = {".py", ".sh", ".html", ".js", ".json", ".webmanifest", ".md", ".txt", ".conf", ".env", ".css", ".yml", ".yaml", ""}


def variants(old, new):
    return [(old, new), (old.lower(), new.lower()), (old.upper(), new.upper())]


def pattern(word):
    # the word on its own: no letter immediately before or after (digits, _ - . / are fine)
    return re.compile(r"(?<![A-Za-z])" + re.escape(word) + r"(?![A-Za-z])")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry" in sys.argv
    if len(args) != 2:
        sys.exit(__doc__)
    old, new = args
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pairs = [(pattern(o), n) for o, n in variants(old, new)]
    changed_files, total = 0, 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name in SKIP_FILES or os.path.splitext(name)[1] not in TEXT_EXT:
                continue
            path = os.path.join(dirpath, name)
            try:
                text = open(path, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            out, n = text, 0
            for rx, rep in pairs:
                out, k = rx.subn(rep, out)
                n += k
            if n:
                changed_files += 1
                total += n
                print(f"  {n:4}  {os.path.relpath(path, root)}")
                if not dry:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(out)

    # rename files and folders, deepest first
    renames = []
    for dirpath, dirnames, filenames in os.walk(root, topdown=False):
        if any(s in dirpath.split(os.sep) for s in SKIP_DIRS):
            continue
        for name in filenames + dirnames:
            newname = name
            for rx, rep in pairs:
                newname = rx.sub(rep, newname)
            if newname != name:
                renames.append((os.path.join(dirpath, name), os.path.join(dirpath, newname)))
    for a, b in renames:
        print(f"  rename {os.path.relpath(a, root)} -> {os.path.relpath(b, root)}")
        if not dry:
            os.rename(a, b)

    print(f"{'Would change' if dry else 'Changed'} {total} mentions in {changed_files} files, {len(renames)} renames.")


if __name__ == "__main__":
    main()

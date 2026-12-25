#!/usr/bin/env python3
"""Search the shared project folder fast. It is a network mount: every file costs a round trip (about 90 ms), so grep -r, which
opens one file at a time, spent 2 minutes per search and was often cut off before it finished (25 Dec 2026: 87 searches read back,
17 over 30 s). This opens 64 files at once and always says what it left out.

usage: pf_search.py PATTERN FOLDER [FOLDER ...] [-i] [-l] [--name GLOB] [--max-mb 2] [--per-file 5] [--seconds 90]
  PATTERN     a Python regular expression ("a|b", not "a\\|b")
  -i          ignore case        -l   file names only
  --name      only these files, such as "*.md" (repeat for more)
  --max-mb    skip bigger files (2); --per-file   lines shown per file (5); --seconds   stop after this long (90)
Prints path:line:text, then one line on stderr with the files searched and skipped. Exit 0 = found, 1 = nothing found,
2 = not everything was searched (time ran out or files could not be read), so "nothing" is not proven.
"""
import argparse
import concurrent.futures as cf
import fnmatch
import os
import re
import sys
import time

WORKERS = 64
MEDIA = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".mov", ".webm", ".mp3", ".wav", ".m4a", ".pdf", ".zip", ".gz", ".otf",
         ".ttf", ".woff", ".woff2", ".psd", ".docx", ".xlsx", ".pptx", ".pyc")


def listing(folder):
    """(files as (path, size), subfolders, error) of one folder. Links are not followed, as in grep -r."""
    files, subs = [], []
    try:
        with os.scandir(folder) as it:
            for e in it:
                if e.is_dir(follow_symlinks=False):
                    subs.append(e.path)
                elif e.is_file(follow_symlinks=False):
                    files.append((e.path, e.stat(follow_symlinks=False).st_size))
    except OSError as err:
        return files, subs, f"{folder}: {err.strerror}"
    return files, subs, None


def look(path, rx, per_file, names_only):
    """([(line number, text)], problem) for one file; None for a file that isn't text."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as err:
        return [], f"{path}: {err.strerror}"
    if b"\0" in raw[:8000]:
        return None, None
    hits = []
    for n, line in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
        if rx.search(line):
            hits.append((n, line.strip()))
            if names_only or len(hits) >= per_file:
                break
    return hits, None


def search(rx, folders, names=(), max_bytes=2_000_000, per_file=5, names_only=False, seconds=90, show=print):
    end = time.monotonic() + seconds
    done = {"files": 0, "found": 0, "media": 0, "big": [], "problems": [], "cut": False}
    ex = cf.ThreadPoolExecutor(WORKERS)
    jobs = {}
    for top in folders:
        if os.path.isdir(top):
            jobs[ex.submit(listing, top)] = None
        elif os.path.isfile(top):
            jobs[ex.submit(look, top, rx, per_file, names_only)] = top
        else:
            done["problems"].append(f"{top}: no such file or folder")
    try:
        while jobs:
            ready, _ = cf.wait(jobs, timeout=max(0, end - time.monotonic()), return_when=cf.FIRST_COMPLETED)
            if not ready:
                done["cut"] = True
                break
            for job in ready:
                path = jobs.pop(job)
                if path is None:
                    files, subs, problem = job.result()
                    jobs.update((ex.submit(listing, s), None) for s in subs)
                    for p, size in files:
                        if names and not any(fnmatch.fnmatch(os.path.basename(p), g) for g in names):
                            continue
                        if p.lower().endswith(MEDIA):
                            done["media"] += 1
                        elif size > max_bytes:
                            done["big"].append(p)
                        else:
                            jobs[ex.submit(look, p, rx, per_file, names_only)] = p
                else:
                    hits, problem = job.result()
                    if hits is None:
                        done["media"] += 1
                        continue
                    done["files"] += 1
                    if hits:
                        done["found"] += 1
                        show(path if names_only else "\n".join(f"{path}:{n}:{t[:400]}" for n, t in hits))
                if problem:
                    done["problems"].append(problem)
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    return done


def main(argv):
    if len(argv) < 2:
        print(__doc__.strip())
        return 2
    ap = argparse.ArgumentParser(prog="pf_search.py")
    ap.add_argument("pattern")
    ap.add_argument("folders", nargs="+")
    ap.add_argument("-i", action="store_true")
    ap.add_argument("-l", action="store_true")
    ap.add_argument("--name", action="append", default=[])
    ap.add_argument("--max-mb", type=float, default=2)
    ap.add_argument("--per-file", type=int, default=5)
    ap.add_argument("--seconds", type=float, default=90)
    a = ap.parse_args(argv[1:])
    try:
        rx = re.compile(a.pattern, re.I if a.i else 0)
    except re.error as err:
        print(f"bad pattern: {err}", file=sys.stderr)
        return 2
    start = time.monotonic()
    d = search(rx, a.folders, a.name, a.max_mb * 1e6, a.per_file, a.l, a.seconds, lambda s: print(s, flush=True))
    note = f"{d['found']} of {d['files']} text files match, {time.monotonic() - start:.1f} s"
    if d["media"]:
        note += f"; {d['media']} pictures, videos and other non-text files skipped"
    if d["big"]:
        note += f"; {len(d['big'])} over {a.max_mb:g} MB skipped: " + ", ".join(d["big"][:3])
    if d["problems"]:
        note += f"; {len(d['problems'])} not read: " + "; ".join(d["problems"][:3])
    if d["cut"]:
        note += f"; STOPPED at {a.seconds:g} s, NOT everything was searched: name a smaller folder or raise --seconds"
    print(note, file=sys.stderr)
    return 2 if d["cut"] or d["problems"] else 0 if d["found"] else 1


if __name__ == "__main__":
    code = main(sys.argv)
    sys.stdout.flush()
    os._exit(code)  # reads still waiting on the network must not hold the answer

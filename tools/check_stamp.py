#!/usr/bin/env python3
"""Remember which exact files tools/check.sh passed on, so the commit rule (C1) doesn't make you wait for the same answer twice.

usage:
  check_stamp.py key          prints a fingerprint of every file git would commit here (new ones too)
  check_stamp.py passed KEY   check.sh calls this after a pass; kept only if the files still match KEY
  check_stamp.py fresh        exit 0 if these exact files passed within the last 6 hours on this machine, else 1

The fingerprint is git's own tree id: one changed letter in one file makes a new one. Files git ignores are not in it.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

MAX_AGE = 6 * 3600


def git(*args, **env):
    return subprocess.run(["git", *args], env={**os.environ, **env}, capture_output=True, text=True, check=True).stdout.strip()


def key():
    """Tree id of the working files, through a throwaway index: what is staged stays as it is."""
    top = git("rev-parse", "--show-toplevel")
    index = os.path.abspath(git("rev-parse", "--git-path", "index"))
    with tempfile.TemporaryDirectory() as d:
        tmp = os.path.join(d, "index")
        if os.path.exists(index):
            shutil.copy2(index, tmp)
        git("-C", top, "add", "-A", GIT_INDEX_FILE=tmp)
        return git("-C", top, "write-tree", GIT_INDEX_FILE=tmp)


def store():
    return os.path.abspath(git("rev-parse", "--git-path", "check-passed.json"))


def load(now):
    try:
        with open(store(), encoding="utf-8") as f:
            return {k: t for k, t in json.load(f).items() if 0 <= now - t <= MAX_AGE}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def passed(k, now=None):
    now = now or time.time()
    if not k or key() != k:
        return False
    path, seen = store(), load(now)
    seen[k] = now
    with tempfile.NamedTemporaryFile("w", dir=os.path.dirname(path), delete=False, encoding="utf-8") as f:
        json.dump(seen, f)
    os.replace(f.name, path)
    return True


def fresh(now=None):
    seen = load(now or time.time())
    return bool(seen) and key() in seen


def main(argv):
    if len(argv) < 2 or argv[1] not in ("key", "passed", "fresh"):
        print(__doc__.strip())
        return 2
    try:
        if argv[1] == "key":
            print(key())
            return 0
        ok = passed(argv[2] if len(argv) > 2 else "") if argv[1] == "passed" else fresh()
    except (OSError, subprocess.CalledProcessError) as e:  # no answer means the checks run
        print(f"check_stamp: {e}", file=sys.stderr)
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

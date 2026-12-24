"""Look at one client key without printing it: its length and first 4 characters (rule KY1, dreaming 267, Andy 23 Dec 2026).

usage: key_peek.py CELL [TAB]      one cell, e.g. E48; TAB is _Registry unless you name another
The sheet's id is read from /mnt/project-files/ops/key-guard/sheet-id.txt. It never goes in this public repo.
"""
import csv
import io
import re
import sys
import urllib.parse
import urllib.request

ID_FILE = "/mnt/project-files/ops/key-guard/sheet-id.txt"


def fetch(cell, tab):
    sid = open(ID_FILE, encoding="utf-8").read().strip()
    q = urllib.parse.urlencode({"tqx": "out:csv", "headers": "0", "sheet": tab, "range": f"{cell}:{cell}"})
    with urllib.request.urlopen(f"https://docs.google.com/spreadsheets/d/{sid}/gviz/tq?{q}", timeout=25) as r:
        body = r.read().decode("utf-8")
    if body.lstrip().startswith("<"):
        raise OSError("the sheet didn't open")
    rows = list(csv.reader(io.StringIO(body)))
    return rows[0][0] if rows and rows[0] else ""


def describe(cell, value):
    if not value:
        return f"{cell}: empty"
    return f"{cell}: {len(value)} characters" + (f", starts {value[:4]}" if len(value) >= 16 else ", too short to show any of it")


def main(argv, get=fetch):
    if len(argv) not in (2, 3) or not re.fullmatch(r"[A-Za-z]{1,2}\d{1,4}", argv[1]):
        print(__doc__.strip())
        return 2
    cell = argv[1].upper()
    try:
        print(describe(cell, get(cell, argv[2] if len(argv) == 3 else "_Registry")))
    except Exception as e:  # the address in an error would hold the sheet id
        print(f"{cell}: not read ({type(e).__name__})")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

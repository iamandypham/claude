#!/usr/bin/env python3
"""lessons.md rows and the evals/ failure library: write them right, lint them, find repeats.

  python3 lessons.py add FILE --date 2026-12-04 --thread T --wrong W --words Q --cause C --class K \
          --change S --area A [--status observed|repeat] [--eval F-012] [--repeat-of 2026-11-20]
  python3 lessons.py repeats FILE --cause C --topic "word word"   # earlier rows, same cause + topic
  python3 lessons.py lint FILE [--since 2026-12-05]                # exit 1 on a malformed row
  python3 lessons.py eval-lint DIR                                  # every evals/F-*.md has its fields
  python3 lessons.py eval-tasks DIR                                 # Task lines only, for a blind runner

Formats (were prose in flywheel/SKILL.md):
  row  | date | thread | what was wrong | owner's words / msg id | cause | class | smallest change | status | eval | area |
  eval # F-NNN name / Source: / Task ...: / Bad output ...: / Expected: / Pass rule:
"""
import argparse
import glob
import os
import re
import sys

COLUMNS = ["date", "thread", "what was wrong", "owner's words / msg id", "cause", "class",
           "smallest change", "status", "eval", "area"]
CAUSES = {"missing-instruction", "missing-context", "stale-memory", "weak-skill", "missing-test",
          "bad-tool-contract", "permission", "insufficient-evidence", "ambiguous-task"}
CLASSES = {"reusable", "enforceable"}
STATUS = re.compile(r"^(observed|repeat( of \S+)?|proposed( \(dreaming #?\d+\))?|promoted( \(.+\))?|rejected( \(.+\))?)$")
AREAS = None  # any kebab-case area; set a fixed set here to restrict it
AREA = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
EVAL_FIELDS = [r"^# F-\d{3}\b", r"^Source:", r"^Task\b.*:", r"^Bad output\b.*:", r"^Expected:", r"^Pass rule:"]


def esc(s):
    return " ".join(str(s).replace("|", "/").split())


def parse_rows(text):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\|\s*20\d\d-\d\d-\d\d", line):
            out.append((n, [c.strip() for c in line.strip().strip("|").split("|")]))
    return out


def row_problems(c):
    p = []
    if len(c) != len(COLUMNS):
        return [f"{len(c)} columns, need {len(COLUMNS)}"]
    if c[4] not in CAUSES:
        p.append(f"cause {c[4]!r} not in {sorted(CAUSES)}")
    if c[5] not in CLASSES:
        p.append(f"class {c[5]!r} must be reusable or enforceable (task-only fixes go to progress.md)")
    if not STATUS.match(c[7]):
        p.append(f"status {c[7]!r} not observed/repeat of <date>/proposed/promoted (where)/rejected (why)")
    if c[7].startswith("repeat") and not re.search(r"20\d\d-\d\d-\d\d", c[7] + " " + c[6]):
        p.append("repeat row must name the earlier row's date")
    if (AREAS and c[9] not in AREAS) or not AREA.match(c[9]):
        p.append(f"area {c[9]!r} must be kebab-case" + (f" and in {sorted(AREAS)}" if AREAS else ""))
    if not c[3]:
        p.append("owner's words / msg id is empty")
    return p


def lint(path, since=None):
    problems = []
    for n, c in parse_rows(open(path, encoding="utf-8").read()):
        if since and c[0][:10] < since:
            continue
        problems += [f"line {n}: {x}" for x in row_problems(c)]
    return problems


def add(path, a):
    row = [a.date, a.thread, a.wrong, a.words, a.cause, a.klass, a.change,
           f"repeat of {a.repeat_of}" if a.repeat_of else a.status, a.eval or "", a.area]
    row = [esc(x) for x in row]
    bad = row_problems(row)
    if bad:
        sys.exit("not written: " + "; ".join(bad))
    text = open(path, encoding="utf-8").read() if os.path.exists(path) else "| " + " | ".join(COLUMNS) + " |\n|" + "---|" * len(COLUMNS) + "\n"
    if not text.endswith("\n"):
        text += "\n"
    with open(path, "w", encoding="utf-8") as f:  # re-read just above; append only
        f.write(text + "| " + " | ".join(row) + " |\n")
    return row


def repeats(path, cause, topic):
    toks = {t.lower() for t in re.findall(r"\w{4,}", topic)}
    hits = []
    for n, c in parse_rows(open(path, encoding="utf-8").read()):
        line = " ".join(c).lower()
        if cause in line and toks and sum(t in line for t in toks) >= max(1, len(toks) // 2):
            hits.append((n, c[0], c[2]))
    return hits


def eval_lint(d):
    problems = []
    for f in sorted(glob.glob(os.path.join(d, "F-*.md"))):
        text = open(f, encoding="utf-8").read()
        for rx in EVAL_FIELDS:
            if not re.search(rx, text, re.M):
                problems.append(f"{os.path.basename(f)}: missing {rx.strip('^').split(chr(92))[0]}")
    return problems


def eval_tasks(d):
    out = []
    for f in sorted(glob.glob(os.path.join(d, "F-*.md"))):
        m = re.search(r"^Task\b[^:]*:\s*(.+?)(?=^\S[^:\n]*:|\Z)", open(f, encoding="utf-8").read(), re.M | re.S)
        if m:
            out.append(f"## {os.path.basename(f)[:5]}\n{m.group(1).strip()}\n")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add")
    s.add_argument("file")
    for k in ("date", "thread", "wrong", "words", "cause", "change", "area"):
        s.add_argument("--" + k, required=True)
    s.add_argument("--class", dest="klass", required=True)
    s.add_argument("--status", default="observed")
    s.add_argument("--eval")
    s.add_argument("--repeat-of")
    r = sub.add_parser("repeats")
    r.add_argument("file")
    r.add_argument("--cause", required=True)
    r.add_argument("--topic", required=True)
    li = sub.add_parser("lint")
    li.add_argument("file")
    li.add_argument("--since")
    for name in ("eval-lint", "eval-tasks"):
        sub.add_parser(name).add_argument("dir")
    a = ap.parse_args()
    if a.cmd == "add":
        print("| " + " | ".join(add(a.file, a)) + " |")
        return 0
    if a.cmd == "repeats":
        for n, d, w in repeats(a.file, a.cause, a.topic):
            print(f"line {n} {d}: {w}")
        return 0
    if a.cmd == "eval-tasks":
        print(eval_tasks(a.dir))
        return 0
    problems = lint(a.file, a.since) if a.cmd == "lint" else eval_lint(a.dir)
    for p in problems:
        print("FAIL", p)
    print("ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

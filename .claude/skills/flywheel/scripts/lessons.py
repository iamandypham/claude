#!/usr/bin/env python3
"""lessons.md rows and the evals/ failure library: write them right, lint them, find repeats.

  python3 lessons.py add FILE --date 2026-12-04 --thread T --wrong W --words Q --cause C --class K \
          --change S --area A [--status observed|repeat] [--eval F-012] [--repeat-of 2026-11-20]
  python3 lessons.py repeats FILE --cause C --topic "word word"   # earlier rows, same cause + topic
  python3 lessons.py lint FILE [--since 2026-12-05]                # exit 1 on a malformed row
  python3 lessons.py eval-lint DIR                                  # every evals/F-*.md has its fields
  python3 lessons.py eval-tasks DIR                                 # Task lines only, for a blind runner
  python3 lessons.py model-check FILE --model M --date 2026-12-19 [--done]  # FW-MODEL: new model -> re-test due

FW-MODEL (owner, 19 Dec 2026, "1% of AI" action 6: "a dated re-test within two weeks of each release"):
  FILE is a table | date | model | retest due | retest done |. A model not in the last row starts a row with
  "retest due" = date + 14 days and exits 3 (RETEST DUE). An open row past its due date exits 4 (OVERDUE).
  --done stamps the date on the open row of --model. The re-test means running each "can't" note, not reading it:
  /mnt/project-files/meta/flywheel/cant-retest/procedure.md.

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
AREAS = {"content-ads", "content-statics", "content-reels", "content-video", "content-copy", "content-script",
         "content-hooks", "content-x", "content-research", "book", "ops"}
# Installed in another repo by kit/project-rules: any kebab-case area.
KIT = os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../hooks/pm_rules.json"))
# What ends a Task in the saved evals. Links and "Page:" lines belong to the task; the pass line must never reach the blind runner.
AFTER_TASK = (r"(?i:^[*#\s-]*(?:(?:Bad output|Expected|Pass(?:es|ing)?|Fail(?:s|ure)?)\b[^:\n]*"
              r"|(?:Check(?: that must pass)?|Source|Cause|Case|Rule|Related|Past failures)\b(?: \([^)\n]*\))?)\**:)")
SMALL_WORDS = set("a an the and or of to in on at for is it as by we he i no not was be".split())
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
    if not re.match(r"20\d\d-\d\d-\d\d", c[0]):
        p.append(f"date {c[0]!r} must be YYYY-MM-DD")
    if c[4] not in CAUSES:
        p.append(f"cause {c[4]!r} not in {sorted(CAUSES)}")
    if c[5] not in CLASSES:
        p.append(f"class {c[5]!r} must be reusable or enforceable (task-only fixes go to progress.md)")
    if not STATUS.match(c[7]):
        p.append(f"status {c[7]!r} not observed/repeat of <date>/proposed/promoted (where)/rejected (why)")
    if c[7].startswith("repeat") and not re.search(r"20\d\d-\d\d-\d\d", c[7] + " " + c[6]):
        p.append("repeat row must name the earlier row's date")
    if KIT and not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", c[9]):
        p.append(f"area {c[9]!r} must be kebab-case")
    if not KIT and c[9] not in AREAS:
        p.append(f"area {c[9]!r} not in {sorted(AREAS)}")
    if not c[3]:
        p.append("owner's words / msg id is empty")
    return p


def lint(path, since=None):
    text = open(path, encoding="utf-8").read()
    problems = [f"line {n}: table row without a YYYY-MM-DD date" for n, l in enumerate(text.splitlines(), 1)
                if l.startswith("|") and not re.match(r"\|\s*(date\b|20\d\d-\d\d-\d\d)|[\s|:-]+$", l)]
    for n, c in parse_rows(text):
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
    if os.path.exists(path):
        before = "" if open(path, encoding="utf-8").read().endswith("\n") else "\n"
    else:
        before = "| " + " | ".join(COLUMNS) + " |\n|" + "---|" * len(COLUMNS) + "\n"
    with open(path, "a", encoding="utf-8") as f:  # append only: another thread may be adding a row right now
        f.write(before + "| " + " | ".join(row) + " |\n")
    return row


def repeats(path, cause, topic):
    words = set(re.findall(r"\w{2,}", topic.lower())) - SMALL_WORDS
    if not words:
        sys.exit(f"no usable word in --topic {topic!r}")
    long = {w for w in words if len(w) > 3}
    hits = []
    for n, c in parse_rows(open(path, encoding="utf-8").read()):
        line = " ".join(c).lower()
        found = sum(w in line for w in long) + len((words - long) & set(re.findall(r"\w+", line)))
        if cause in " ".join(c[4:5]).lower() and found >= max(1, len(long) // 2):
            hits.append((n, c[0], c[2]))
    return hits


def eval_lint(d):
    problems = [] if os.path.isdir(d) else [f"no such folder: {d}"]
    for f in sorted(glob.glob(os.path.join(d, "F-*.md"))):
        text = open(f, encoding="utf-8").read()
        for rx in EVAL_FIELDS:
            if not re.search(rx, text, re.M):
                problems.append(f"{os.path.basename(f)}: missing {rx.strip('^').split(chr(92))[0]}")
    return problems


def eval_tasks(d):
    out = []
    for f in sorted(glob.glob(os.path.join(d, "F-*.md"))):
        m = re.search(r"^Task\b[^:]*:\s*(.+?)(?=" + AFTER_TASK + r"|\Z)", open(f, encoding="utf-8").read(), re.M | re.S)
        if m:
            out.append(f"## {os.path.basename(f)[:5]}\n{m.group(1).strip()}\n")
        else:
            print(f"SKIPPED {os.path.basename(f)}: no Task line", file=sys.stderr)
    return "\n".join(out)


MODEL_HEAD = "| date | model | retest due | retest done |\n|---|---|---|---|\n"
RETEST_DAYS = 14


def model_rows(text):
    return [c for _, c in parse_rows(text) if len(c) == 4]


def model_check(path, model, date, done=False):
    """FW-MODEL. Returns (code, message): 0 ok, 3 retest due (new model), 4 overdue."""
    import datetime as dt
    text = open(path, encoding="utf-8").read() if os.path.exists(path) else MODEL_HEAD
    rows = model_rows(text)
    model = esc(model).replace(" ", "")
    if done:
        mine = [(n, c) for n, c in parse_rows(text) if len(c) == 4 and c[1] == model and not c[3]]
        if not mine:
            return 1, f"no open re-test for {model} to mark done"
        n, row = mine[-1]
        lines = text.splitlines()
        lines[n - 1] = "| " + " | ".join(row[:3] + [date]) + " |"
        open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
        return 0, f"re-test for {model} marked done {date}"
    if not rows or rows[-1][1] != model:
        due = (dt.date.fromisoformat(date) + dt.timedelta(days=RETEST_DAYS)).isoformat()
        if not text.endswith("\n"):
            text += "\n"
        open(path, "w", encoding="utf-8").write(text + f"| {date} | {model} | {due} |  |\n")
        prev = rows[-1][1] if rows else "none recorded"
        return 3, f"RETEST DUE by {due}: serving model {model} (was {prev})"
    last = rows[-1]
    if not last[3] and last[2] and date > last[2]:
        return 4, f"OVERDUE: re-test for {model} was due {last[2]}"
    return 0, f"ok: {model} since {last[0]}" + (f", re-test done {last[3]}" if last[3] else f", re-test due {last[2]}")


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
    mc = sub.add_parser("model-check")
    mc.add_argument("file")
    mc.add_argument("--model", required=True)
    mc.add_argument("--date", required=True)
    mc.add_argument("--done", action="store_true")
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
    if a.cmd == "model-check":
        code, msg = model_check(a.file, a.model, a.date, a.done)
        print(msg)
        return code
    if a.cmd == "eval-tasks":
        tasks = eval_tasks(a.dir)
        if not tasks:
            sys.exit(f"no task found in {a.dir}")
        print(tasks)
        return 0
    if a.cmd == "lint":
        problems, checked, kind = lint(a.file, a.since), parse_rows(open(a.file, encoding="utf-8").read()), "rows"
    else:
        problems, checked, kind = eval_lint(a.dir), glob.glob(os.path.join(a.dir, "F-*.md")), "evals"
    for p in problems:
        print("FAIL", p)
    if not checked:
        print("nothing checked: 0 " + kind)
    print("ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""checks.md + progress.md for long tasks: create them, and lint them.

  python3 taskfiles.py init DIR --task "outcome Andy asked for" --check "requirement" [--check ...]
  python3 taskfiles.py lint DIR        # exit 1 on any problem

Lint rules (were prose in long-task/SKILL.md):
  checks.md  table header requirement | verdict | evidence | correction (leading/trailing pipes optional)
             verdict is pass, fail or open (a note may follow: "pass (code)")
             a pass row needs real evidence (not empty, "done", "ok", "yes", "-")
  ads tasks (a folder named ads*/ *-ads* or a checks.md title about ads): checks.md needs a
             conversion-signal row (pixel / Callix / CAPI / conversion event / tracking), rule S1,
             Andy 12 Dec dreaming 211; the hook S1 blocks the ad write itself until it is read
  progress.md has every label (as 'Label:' or a '## Label' heading): Task, Outputs, Completed, Decisions, Open issues, Failed attempts, Next action
"""
import argparse
import os
import re
import sys

HEADER = ["requirement", "verdict", "evidence", "correction"]
VERDICTS = ("pass", "fail", "open")
EMPTY_EVIDENCE = {"", "done", "ok", "yes", "-", "n/a", "tbd", "see above"}
PROGRESS_LABELS = ["Task", "Outputs", "Completed", "Decisions", "Open issues", "Failed attempts", "Next action"]


def cells(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def lint_checks(text):
    problems = []
    lines = text.splitlines()
    hdr_i = next((i for i, l in enumerate(lines) if "|" in l and [c.lower() for c in cells(l)][:4] == HEADER), None)
    if hdr_i is None:
        return ["checks.md: no 'requirement | verdict | evidence | correction' header"]
    rows = []
    for l in lines[hdr_i + 1:]:  # the table ends at the first line without a pipe
        if "|" not in l:
            break
        if not re.fullmatch(r"[\s|:\-]+", l):
            rows.append(l)
    if not rows:
        problems.append("checks.md: no check rows")
    for n, l in enumerate(rows, 1):
        c = cells(l)
        if len(c) < 3:
            problems.append(f"checks.md row {n}: needs requirement | verdict | evidence | correction")
            continue
        verdict = c[1].lower().strip("* ")
        if not verdict.startswith(VERDICTS):
            problems.append(f"checks.md row {n}: verdict {c[1]!r} is not pass/fail/open")
        elif verdict.startswith("pass") and c[2].lower().strip(" .") in EMPTY_EVIDENCE:
            problems.append(f"checks.md row {n}: pass with no evidence ({c[2]!r}); give an id, path or read-back")
    return problems


SIGNAL_ROW = re.compile(r"pixel|callix|capi|conversion|signal|tracking|attribution|/events|validate_pixel", re.I)
ADS_DIR = re.compile(r"(^|[/_-])ads?($|[/_-])", re.I)
ADS_TITLE = re.compile(r"^#.*\b(ads?|ad ?sets?|creatives?|campaigns?)\b", re.I | re.M)


def is_ads_task(d, text):
    return bool(ADS_DIR.search(os.path.abspath(d))) or bool(ADS_TITLE.search(text))


def lint_signal(text):
    """S1: an ads task's checks.md has a row for the conversion signal (open is fine; it stays visible)."""
    rows = [cells(l) for l in text.splitlines() if "|" in l and not re.fullmatch(r"[\s|:\-]+", l)]
    if any(len(c) >= 2 and SIGNAL_ROW.search(c[0]) and c[0].lower() != "requirement" for c in rows):
        return []
    return ["checks.md: ads task with no conversion-signal row (S1): add '| destination page sends conversion "
            "signal (pixel / Callix / Whop events read back) | open | | |' and fill it before any ad loads"]


def lint_progress(text):
    return [f"progress.md: missing '{lab}:'" for lab in PROGRESS_LABELS
            if not re.search(rf"^[#*\s-]*{re.escape(lab)}\b[*\s]*(:|$)", text, re.M | re.I)]


def lint(d):
    problems = []
    for name, fn in (("checks.md", lint_checks), ("progress.md", lint_progress)):
        p = os.path.join(d, name)
        if not os.path.exists(p):
            problems.append(f"{name}: missing in {d}")
        else:
            body = open(p, encoding="utf-8").read()
            problems += fn(body)
            if name == "checks.md" and is_ads_task(d, body):
                problems += lint_signal(body)
    return problems


def init(d, task, checks):
    os.makedirs(d, exist_ok=True)
    made = []
    cp, pp = os.path.join(d, "checks.md"), os.path.join(d, "progress.md")
    if not os.path.exists(cp):
        rows = "".join(f"| {c.replace('|', '/')} | open | | |\n" for c in checks) or "| <acceptance check in Andy's words> | open | | |\n"
        open(cp, "w").write(f"# Checks: {task}\n| requirement | verdict | evidence | correction |\n|---|---|---|---|\n{rows}")
        made.append(cp)
    if not os.path.exists(pp):
        body = "\n".join(f"{lab}: " + (task if lab == "Task" else "-") for lab in PROGRESS_LABELS)
        open(pp, "w").write(f"# Progress: {task}\n{body}\n")
        made.append(pp)
    return made


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("dir")
    i.add_argument("--task", required=True)
    i.add_argument("--check", action="append", default=[])
    l = sub.add_parser("lint")
    l.add_argument("dir")
    a = ap.parse_args()
    if a.cmd == "init":
        for p in init(a.dir, a.task, a.check):
            print("created", p)
        return 0
    problems = lint(a.dir)
    for p in problems:
        print("FAIL", p)
    print("ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

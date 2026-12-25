#!/usr/bin/env python3
"""PreToolUse hook: block a thread message whose weekday doesn't match its date.

Dreaming proposal #2 (11 Oct 2026). Threads kept writing weekdays from memory
("Mon 13 Oct" when 13 Oct 2026 is a Tuesday). This checks every "weekday + date"
pair in the outgoing text and blocks the send with the right weekday.

Skips struck-through text (~~...~~), code, double-quoted text and > quote lines.
A date without a year gets the year that puts it nearest today (PM_TZ, default America/New_York); over 150 days off, this year is right too.
Fails open: any error lets the message through.
"""
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crash  # noqa: E402

DAYS = {
    "mon": 0, "monday": 0,
    "tue": 1, "tues": 1, "tuesday": 1,
    "wed": 2, "weds": 2, "wednesday": 2,
    "thu": 3, "thur": 3, "thurs": 3, "thursday": 3,
    "fri": 4, "friday": 4,
    "sat": 5, "saturday": 5,
    "sun": 6, "sunday": 6,
}
MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Edges use letter/digit look-arounds, not \b, so "showed 12 Oct" and "Simon 14 Oct" don't match
# and "_Mon 13 Oct_" (italics) still does.
START = r"(?<![a-z0-9])"
END = r"(?![a-z0-9])"
SP = r"[^\S\n]"  # a weekday and its date are on one line
WD = START + r"(?P<wd>" + "|".join(sorted(DAYS, key=len, reverse=True)) + r")" + END
MON = (r"(?P<mon>jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)"
       r"(?:uary|ruary|ch|il|e|y|ust|ember|tember|ober)?" + END + r"\.?")  # not "3 decisions"
DAY = r"(?P<day>\d{1,2})(?:st|nd|rd|th)?"
YEAR = r"(?:,?" + SP + r"+(?P<year>20\d\d))?"
DATES = [
    re.compile(START + r"(?P<iso>20\d\d-\d\d-\d\d)" + END, re.I),                                  # 2026-10-11
    re.compile(START + DAY + SP + "+(?:of" + SP + "+)?" + MON + YEAR + END, re.I),                 # 13 Oct (2026)
    re.compile(START + MON + SP + "+" + DAY + YEAR + END, re.I),                                   # Oct 13(, 2026)
    # 10/13(/2026): only from the 13th on, because "Tue 4/7 showed" is a count; so is "Fri 9/13 showed"
    re.compile(START + r"(?P<mon>1[0-2]|0?[1-9])/(?P<day>1[3-9]|2\d|3[01])(?:/(?P<year>(?:20)?\d\d))?(?![\w/])(?!" + SP
               + r"*(?:\(?\d+%|=|(?:calls?|leads?|of|showed|shows?|booked|held|closed|sent|done)\b))(?!" + SP + "+" + MON.replace("?P<mon>", "?:") + ")", re.I),
]
BEFORE = re.compile(WD + r"(?P<sep>\.?,?)" + SP + r"+(?:the" + SP + r"+)?\(?$", re.I)              # Mon, | Tuesday the | Tue (
AFTER = re.compile(r"(?P<link>,?" + SP + r"+|" + SP + r"*(?:\(|=|(?:is|was|will be)\b)" + SP + r"*(?:an?" + SP + r"+)?)" + WD
                   + r"(?=\.?" + SP + r"*(?:$|[,.;:)\n|\d]|at\b)|(?P<word>))", re.I)
OTHER_THING = re.compile(r"\b(?:for|before|after|of|from|until)" + SP + r"+(?:the" + SP + r"+)?$", re.I)  # "the cutoff for 28 Dec is Tuesday"
SKIP = [
    re.compile(r"```.*?```", re.S),
    re.compile(r"`[^`\n]*`"),
    re.compile(r"~~.*?~~", re.S),
    re.compile(r"\"[^\"\n]*\"|“[^”\n]*”"),
    re.compile(r"^\s*>.*$", re.M),
]


def today():
    override = os.environ.get("WEEKDAY_CHECK_TODAY")
    if override:
        return dt.date.fromisoformat(override)
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo(os.environ.get("PM_TZ", "America/New_York"))).date()
    except Exception:
        return dt.date.today()


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def resolve(m, ref):
    """The dates this can mean: the year nearest today, and this year too when the nearest one is over 150 days off."""
    if m.groupdict().get("iso"):
        return [dt.date.fromisoformat(m.group("iso"))]
    month = int(m.group("mon")) if m.group("mon").isdigit() else MONTHS[m.group("mon").lower()[:3]]
    day = int(m.group("day"))
    if m.group("year"):
        return [dt.date(2000 + int(m.group("year")) % 100, month, day)]
    found = []
    for y in (ref.year - 1, ref.year, ref.year + 1):
        try:
            found.append(dt.date(y, month, day))
        except ValueError:
            continue
    if not found and (month, day) != (2, 29):
        raise ValueError("no such date")
    found.sort(key=lambda d: abs((d - ref).days))
    return found[:1] + [d for d in found[1:] if d.year == ref.year and abs((found[0] - ref).days) > 150]


def dates_in(text):
    """Date matches in order, none inside another. A lowercase "3 may" without a year is the verb."""
    out = []
    for m in sorted((m for rx in DATES for m in rx.finditer(text)), key=lambda m: (m.start(), -m.end())):
        if not (out and m.start() < out[-1].end()) and not (m.groupdict().get("mon") == "may" and not m.group("year")):
            out.append(m)
    return out


def pairs(text, ref):
    """(date match, weekday match) for every weekday written next to a date. One weekday belongs to one date."""
    used, found = -1, dates_in(text)
    for i, d in enumerate(found):
        w = BEFORE.search(text, max(0, d.start() - 40), d.start())
        if w and w.start("wd") != used:
            yield d, w
            continue
        w = AFTER.match(text, d.end())
        if not w or OTHER_THING.search(text, max(0, d.start() - 20), d.start()):
            continue
        link, bare = w.group("link"), not w.group("link").strip(" \t,")
        if w.group("word") is not None and (bare or "(" in link):  # "28 Dec, Tuesday's call", "13 Oct (Mon-Fri)"
            continue
        if bare and (w.group("wd").islower() or d.group(0).endswith(".")):  # "28 Dec sat with Jay", "14 Oct. Friday 3 calls"
            continue
        nxt = found[i + 1] if i + 1 < len(found) else None
        lead = nxt and BEFORE.search(text, max(0, nxt.start() - 40), nxt.start())
        if lead and lead.start("wd") == w.start("wd") and "(" not in link:
            if "," in link and "," not in lead.group("sep"):  # "28 Dec, Tue 29 Dec": it names the next date
                continue
            if ("," in link) == ("," in lead.group("sep")) and not fits(d, w, ref):
                continue
        used = w.start("wd")
        yield d, w


def fits(d, w, ref):
    try:
        return DAYS[w.group("wd").lower()] in [x.weekday() for x in resolve(d, ref)]
    except ValueError:
        return False


def problems(text, ref):
    for rx in SKIP:
        text = rx.sub(" ", text)
    found = []
    for d, w in pairs(text, ref):
        said = text[min(d.start(), w.start("wd")):max(d.end(), w.end("wd"))].strip()
        try:
            days = resolve(d, ref)
        except ValueError:
            if d.groupdict().get("iso") or 1 <= int(d.group("day")) <= 31:
                found.append(f'"{said}": there is no such date')
            continue
        if days and not fits(d, w, ref):
            line = f'"{said}": ' + ", ".join(f'{x.day} {x.strftime("%b %Y")} is a {NAMES[x.weekday()]}' for x in days)
            if not d.groupdict().get("iso") and not d.group("year"):
                line += " (another year: write the year)"
            found.append(line)
    return found


def main():
    try:
        data = json.load(sys.stdin)
        text = "\n".join(strings(data.get("tool_input", {})))
        found = problems(text, today())
    except Exception as e:
        return crash.report("weekday_check.py", e)
    if found:
        sys.stderr.write("Weekday check: wrong weekday next to a date. Fix and resend.\n- "
                         + "\n- ".join(dict.fromkeys(found)) + "\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

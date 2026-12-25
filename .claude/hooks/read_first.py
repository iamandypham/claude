#!/usr/bin/env python3
"""Rule RD1, read before you ask: nothing asks Andy or Louis for something on a source that isn't in front of Claude now.

Andy, 22 Dec 2026: "why didn't you read it? didnt we fix that in code with the plan thing? can we write new code in the
repo so all agents HAVE to read all relevant info?" What happened: a Show run opened the Asana card at 7:42 AM ET (its
comments said Nathan was already doing the work and Andy had said "sounds good"), the context was compacted twice, the
summary kept only "waits on Andy", and the ask went out at 7:51 from the summary. So a read counts only when it came
after the last compaction and is under MAX_AGE_MIN old.

  PreToolUse    an ASK (request_decision; post_message / message_coordinator with update_type needs_you or ready, or ask
                words; an Asana comment with "MORNING ASK"; an Asana card "[X→Andy]" or assigned to Andy) is blocked
                until:
                 a. every Asana card it names was opened with its comments (get_task), or made here; a card made here
                    also counts the cards named on it;
                 b. every Slite page it links was opened (get-note), and every Google file or artifact it links was
                    touched by some tool;
                 c. something was searched for an earlier answer (memory, Slite, Asana, project chat, project files);
                 d. if it is about Nathan, Jay, the setter or the closer: a sales call was read in Fathom.
                Then comment lines on those cards that sound already settled are shown once; the same ask sent
                again passes, so a false match costs one retry.
  SessionStart  (after a compaction) lists what was read before it, to open again before relying on it.

An ask that says "unchecked" passes on its second try. Not covered: draft cards (post_widget), sources the ask doesn't name, plain
statements that aren't asks, and whether what was read was understood. Fails open on its own bugs. READ_FIRST=off
disables it. Tests: test_read_first.py.

Usage: python3 read_first.py < hook-event.json   (Claude Code runs it)
"""
import datetime
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crash  # noqa: E402

MAX_AGE_MIN = 60
HB = "mcp__hearthbot__"
ASK_WORDS = re.compile(r"MORNING ASK|\bneeds? (your|an?) (yes|go|ok|okay|answer|approval|call|decision)\b"
                       r"|\bwait(s|ing)? (on|for) (you|your)\b|\byour (yes|go-ahead|approval) (is|needed)\b"
                       r"|\b(want me to|ok(ay)? to|should I|shall I|can I|may I)\b(?:[^.?\n]|\.(?=\S)|(?<=\b[ap]\.m)\.){0,160}\?", re.I)
NEGATED = re.compile(r"\b(nothing|no one|nobody|none|not|never|isn'?t|doesn'?t|don'?t)\b[^.?!\n]*$", re.I)
OWNER_IDS = {"me", "1209693209392806"}  # the connector signs in as Andy
TO_OWNER = re.compile(r"(→|->)\s*(Andy|Louis)\b", re.I)
GID = re.compile(r"(?<![\w/])12\d{14}(?!\d)")
TASK_URL = re.compile(r"https?://app\.asana\.com/(?:\S*?/task/|0/\d+/|\S*?/0/\d+/)(\d{10,})")
NOT_A_CARD = re.compile(r"\b(project|section|workspace|portfolio)s?\s*(id\s*)?[:#]?\s*\d{10,}", re.I)
ANY_ASANA_URL = re.compile(r"https?://app\.asana\.com/\S*")
SLITE_URL = re.compile(r"slite\.com/\S*?/docs/([\w-]{10,})")
FILE_URL = re.compile(r"(?:docs|drive)\.google\.com/\S*?/d/([\w-]{20,})|claude\.ai/(?:artifact|code/artifact)/([\w-]{10,})")
TEAM = re.compile(r"\b(Nathan|Jay)\b|\bthe (setter|closer)s?\b", re.I)
FATHOM = re.compile(r"^mcp__Fathom\w*__(get_meeting_(transcript|summary)|scan_meeting_summaries|search_meetings"
                    r"|find_relevant_meetings|get_relevant_meetings_result)$")
LOOKUP = re.compile(r"^mcp__(memory__memory_(read|search|list)"
                    r"|Slite__(search-notes|get-note|ask-slite)"
                    r"|Asana__(get_tasks?|get_task_stories|search_tasks|search_objects|get_my_tasks)"
                    r"|hearthbot__(read_project_chat|read_thread|read_messages_by_id))$")
FILES = re.compile(r"/mnt/project-files/")
READS = re.compile(r"(?<![\w/.-])(cat(?!\s*>)|head|tail|less|grep|rg|sed|awk|jq|ls|find|python3?)(?=\s)")
MIN_FATHOM = 200  # an empty search result isn't a read
SETTLED = re.compile(
    r"\b(Andy|Louis|Kaydence|Nathan|Jay)\b.{0,100}\b(said|says|picked|approved|answered|agreed|confirmed|tapped|chose"
    r"|withdrew|sounds good)\b"
    r"|\balready\s+(\w+\s+)?(moving|doing|working|done|approved|live|sent|covered|under ?way|agreed|decided|fixed)\b"
    r"|\b(sounds good|go ahead|is on it|withdrawn|superseded|no longer needed)\b|^\W*approved\b", re.I)


def load(path):
    """[{name, input, result, error, ts}] for finished calls, with a {"compact": True} marker per compaction."""
    out, calls = [], {}
    if not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if not isinstance(obj, dict):
                continue
            if obj.get("isCompactSummary"):
                out.append({"compact": True})
                continue
            msg = obj.get("message")
            for b in (msg.get("content") if isinstance(msg, dict) and isinstance(msg.get("content"), list) else []):
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use":
                    calls[b.get("id")] = (b.get("name") or "", b.get("input") or {})
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                    name, inp = calls.pop(b["tool_use_id"])
                    c = b.get("content")
                    if isinstance(c, list):
                        c = "\n".join(x.get("text") or "" for x in c if isinstance(x, dict))
                    out.append({"name": name, "input": inp, "result": str(c or ""), "error": bool(b.get("is_error")),
                                "ts": obj.get("timestamp")})
    return out


def current(events):
    """Finished calls since the last compaction."""
    last = max([i for i, e in enumerate(events) if e.get("compact")], default=-1)
    return [e for e in events[last + 1:] if not e.get("compact")]


def fresh(e, now):
    try:
        t = datetime.datetime.fromisoformat((e.get("ts") or "").replace("Z", "+00:00"))
        return (now - t).total_seconds() <= MAX_AGE_MIN * 60
    except (ValueError, TypeError):
        return True  # no readable time: the compaction test still holds


def card_text(t):
    return "%s\n%s" % (t.get("name") or "", t.get("notes") or t.get("html_notes") or "")


def asks(text):
    """Ask words that aren't inside a "nothing is waiting on you" sentence. A question asks whatever comes before it."""
    return any(m.group(0).endswith("?") or not NEGATED.search(text[:m.start()]) for m in ASK_WORDS.finditer(text))


def ask_text(tool, inp):
    """The text of the ask, or None when this call doesn't ask Andy or Louis for anything."""
    if tool == HB + "request_decision":
        return json.dumps(inp, ensure_ascii=False) if inp.get("question") else None
    if tool in (HB + "post_message", HB + "message_coordinator", HB + "edit_message"):
        t = inp.get("text") or ""
        return t if inp.get("update_type") in ("needs_you", "ready") or asks(t) else None
    if re.match(r"^mcp__Asana__add_comment$", tool):
        t = inp.get("text") or inp.get("html_text") or ""
        return "%s\ncard %s" % (t, inp.get("task_id") or "") if "MORNING ASK" in t else None
    if re.match(r"^mcp__Asana__(create|update)_tasks$", tool):
        hit = [t for t in inp.get("tasks") or [] if isinstance(t, dict)
               and (TO_OWNER.search(t.get("name") or "") or "MORNING ASK" in card_text(t)
                    or str(t.get("assignee") or inp.get("default_assignee")) in OWNER_IDS)]
        return "\n".join(card_text(t) for t in hit) or None
    return None


def cards_in(text):
    ids = TASK_URL.findall(text) + GID.findall(NOT_A_CARD.sub(" ", ANY_ASANA_URL.sub(" ", text)))
    return list(dict.fromkeys(ids))


def card_reads(events, gid):
    """Calls that put this card, comments included, in front of Claude."""
    out = []
    for e in events:
        n, i = e["name"], e["input"]
        if gid not in e["result"] and not e["error"]:
            continue
        if n == "mcp__Asana__get_task" and str(i.get("task_id")) == gid and i.get("include_comments") is not False \
                and (i.get("comment_limit") or 10) >= 5:
            out.append(e)
        elif n == "mcp__Asana__create_tasks":
            out.append(e)
    return out


def cards_inside(events, gid):
    """Cards named on a card this session made: linking the wrapper doesn't hide what it rests on."""
    out = []
    for e in events:
        if e["name"] == "mcp__Asana__create_tasks" and gid in e["result"]:
            for t in e["input"].get("tasks") or []:
                if isinstance(t, dict) and ((t.get("name") or "\0") in e["result"] or len(e["input"]["tasks"]) == 1):
                    out += cards_in(card_text(t))
    return out


def settled_lines(result):
    """Comment lines that sound decided or already happening, newest first."""
    try:
        data = json.loads(result)
        data = data.get("data", data)
        rows = [c for c in data.get("comments") or [] if isinstance(c, dict)]
    except (ValueError, AttributeError):
        return []
    out = []
    for c in sorted(rows, key=lambda c: c.get("created_at") or "", reverse=True):
        for s in re.split(r"(?<=[.!?])\s+|\n+", c.get("text") or ""):
            if SETTLED.search(s):
                out.append(s.strip()[:220])
    return out


def seen_path(session):
    base = os.environ.get("READ_FIRST_DIR") or os.path.join(os.path.expanduser("~"), ".claude", "read-first")
    return os.path.join(base, (re.sub(r"[^\w-]", "", str(session or ""))[:80] or "unknown") + ".json")


def show_once(session, lines, limit=None):
    """Up to `limit` lines not shown to this session yet; marks those shown."""
    path = seen_path(session)
    try:
        with open(path, encoding="utf-8") as f:
            seen = set(json.load(f))
    except (OSError, ValueError):
        seen = set()
    key = lambda s: hashlib.sha1(s.encode()).hexdigest()[:16]
    new = [s for s in dict.fromkeys(lines) if key(s) not in seen][:limit]
    if new:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(sorted(seen | {key(s) for s in new}), f)
    return new


def check(tool, inp, events, session="", now=None):
    """Block reason, or None. An ask that says "unchecked" passes on its second try, so an outage or a connector that
    isn't there can't freeze a thread, and the owner sees the word."""
    text = ask_text(tool, inp)
    if text is None:
        return None
    now = now or datetime.datetime.now(datetime.timezone.utc)
    cur = current(events)
    unchecked = re.search(r"\bunchecked\b", text, re.I)
    ok = lambda e: fresh(e, now) and not e["error"]
    era = sum(1 for e in events if e.get("compact"))
    need, lines = [], []
    cards = cards_in(text)
    for gid in list(dict.fromkeys(cards + [c for g in cards for c in cards_inside(cur, g)])):
        reads = [e for e in card_reads(cur, gid) if ok(e)]
        if not reads:
            need.append("open Asana card %s with its comments (get_task)" % gid)
        else:
            lines += ["card %s: %s" % (gid, s) for s in settled_lines(reads[-1]["result"])]
    for note in dict.fromkeys(SLITE_URL.findall(text)):
        if not any(ok(e) and ((e["name"] == "mcp__Slite__get-note" and e["input"].get("noteId") == note)
                              or (e["name"] == "mcp__Slite__create-note" and note in e["result"])) for e in cur):
            need.append("open Slite page %s (get-note)" % note)
    for fid in dict.fromkeys(a or b for a, b in FILE_URL.findall(text)):
        if not any(not e["name"].startswith(HB) and not e["error"] and fid in json.dumps(e["input"]) + e["result"]
                   for e in cur):
            need.append("open the linked file %s" % fid)
    if not any(not e["error"] and (LOOKUP.match(e["name"]) or (
            e["name"] in ("Bash", "Read", "Grep") and FILES.search(json.dumps(e["input"]))
            and (e["name"] != "Bash" or READS.search(e["input"].get("command") or "")))) for e in cur):
        need.append("search for an earlier answer (memory, Slite, Asana or the project chat)")
    if TEAM.search(text) and not any(FATHOM.match(e["name"]) and ok(e) and len(e["result"]) >= MIN_FATHOM
                                         for e in cur):
        need.append("read the newest sales meeting in Fathom (list_meetings, then get_meeting_summary or transcript): "
                    "is this already agreed or under way?")
    told = need and not show_once(session, ["%d need %s" % (era, n) for n in need])
    if need and not (unchecked and told):
        return ("RD1: this asks Andy or Louis for something, but its sources aren't in front of you (not read, read before "
                "the context was compressed, or over %d minutes old). A summary's \"waits on Andy\" doesn't count. First:\n- "
                % MAX_AGE_MIN + "\n- ".join(need) + "\nIf it's already answered or already happening, drop the ask and say "
                "what is happening. If a source can't be opened, say \"unchecked\" in the ask and send it again.")
    new = [n.split(" ", 1)[1] for n in show_once(session, ["%d %s" % (era, n) for n in lines], 6)]
    if new:
        return ("RD1: these comments may already answer the ask:\n- " + "\n- ".join(new) + "\nIf they do, drop or shrink the "
                "ask. If it is still open, send it again and it passes.")
    return None


def reread_note(events):
    """What was read before the compaction, for the SessionStart note."""
    cards, notes = [], []
    for e in events:
        if e.get("compact"):
            continue
        i = e["input"]
        if e["name"] == "mcp__Asana__get_task" and i.get("task_id"):
            cards.append(str(i["task_id"]))
        elif e["name"] == "mcp__Slite__get-note" and i.get("noteId"):
            notes.append(i["noteId"])
    if not cards and not notes:
        return None
    last = lambda xs: ", ".join(list(dict.fromkeys(reversed(xs)))[:20])
    return ("RD1: your context was compressed. The summary can miss newer comments and decisions. Before you ask Andy or "
            "Louis for anything, or say something is waiting, open its source again. Read earlier:"
            + (" Asana cards " + last(cards) + "." if cards else "") + (" Slite pages " + last(notes) + "." if notes else ""))


def main():
    if os.environ.get("READ_FIRST") == "off":
        return 0
    if sys.stdin.isatty():
        print(__doc__.split("Usage:")[1].strip())
        return 0
    try:
        data = json.load(sys.stdin)
        from project_rules import history_path, log_refusal
        if data.get("hook_event_name") == "SessionStart":
            note = reread_note(load(history_path(data))) if data.get("source") == "compact" else None
            if note:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": note}}))
            return 0
        tool, inp = data.get("tool_name") or "", data.get("tool_input") or {}
        if data.get("agent_id") or ask_text(tool, inp) is None:  # a helper's parent sends the asks
            return 0
        events = load(history_path(data))
        reason = check(tool, inp, events, data.get("session_id"))
    except Exception as e:
        return crash.report("read_first.py", e)
    if reason:
        try:
            if "may already answer" not in reason:  # showing the comments once is planned, not a miss
                log_refusal([(e["name"], e["input"]) for e in events if not e.get("compact")], tool, reason)
        except Exception:
            pass
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

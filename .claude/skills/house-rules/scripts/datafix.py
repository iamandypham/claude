#!/usr/bin/env python3
"""A head stuck on data wakes the Data head, waits for the fix, then posts ONE report with final answers (Andy 23 Dec
2026: "make it so that the heads that get stuck on data wake the data head and have it fix it before continuing so the
morning reports have finals instead of just holds").

Why it exists: on 23 Dec the wake was tied to the week's reconcile card. That card was already open, so a new gap found
at 7:23 AM ET became a comment, nobody was woken, and the report went out with holds. The same gaps were fixed by 7:48.

  DF-ASK      every gap (one id or account reason a verdict can't trust) gets its own wake: a "data_gap" event owned by
              the Data head, keyed datafix:<head>:<ET date>:<hash>, whether or not a card is open. Booking counts are
              left out of the hash, so a gap whose numbers move by one is still the same gap.
  DF-WAIT     the head holds its run card and status post and looks again every RECHECK_MIN minutes on a FRESH record.
              No answer after REASK_MIN = one more wake, in a new ET hour (the Data head runs once per hour). The wait
              ends WAIT_MIN after the first ask of the report. A gap that turns up while waiting shares that deadline;
              one that turns up after it, or an old gap asked again, wakes the Data head but holds nothing.
              Low call-recording coverage (CH-PARTIAL) is named as open but never waited for: only time fixes it.
  DF-FINAL    nothing held any more = post the final report. The hold is not mentioned as news.
  DF-OPEN     time is up, or the Data head said "unresolved" = post anyway, with one "Still open:" line per gap that says
              what disagrees, "owner:" and "next check:". Everything not touched by the gap is still final.
  DF-ANSWER   the Data head closes a data_gap event with "fixed:" (only when a fresh record no longer holds it) or
              "unresolved: <why>". "Waiting on Andy to publish" is not a reason: a tested n8n/GHL bug fix with a backup
              and a rollback is already approved (Andy 25 Sep). --needs names the kinds that do need a person.
  DF-PRE      the Data head's 6:41 AM run checks the other heads' records first, so gaps are gone before they start.
Hook H10 (project_rules.py) holds an early report, a report that hides an open gap, and a "handled" row with no answer.

Usage:
  datafix.py check <head> <verdict.json> [dispatch_rows.json]   ask | wait | post (do this after every head check).
              dispatch_rows.json = swarm_dispatch rows for your datafix: keys (outcome "handled" is the answer)
  datafix.py answer <event.json> fixed "<what was fixed>"        row for swarm_dispatch; re-reads the live record first
  datafix.py answer <event.json> unresolved "<why>" --owner "<who>" --next "<when, ET>" [--needs message|discord|delete|pause|spend|access|vendor|outcome]
  datafix.py precheck [ads show close]                          gaps the heads would hit right now, on live records
"""
import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ET = ZoneInfo("America/New_York")
WAIT_MIN, RECHECK_MIN, REASK_MIN = 60, 10, 30
CYCLE_MIN = 90           # an ask this old belonged to an earlier report; the next report gets its own wait
STALE_ASK_H = 3          # an unanswered ask this old is asked again by a later run
SETTLE_MIN = 15          # after "fixed", how long a record may still show the gap before it counts as open
HEADS = {"ads-head": "ads", "show-head": "show", "close-head": "close"}
EVENTS_TABLE, DISPATCH_TABLE = "kopo81BC6NG7pG17", "6GPk1KYojJStCTsx"
PROJECT_ID = "iet55MyAYP5swTew"
NEEDS = ("message", "discord", "delete", "pause", "spend", "access", "vendor", "outcome")
DERIVED = "id or its set is held this run"   # a knock-on of another gap, never its own
NO_WAIT_RULES = ("CH-PARTIAL",)               # held for lack of recordings, which no data fix can bring back
ANSWER = re.compile(r"^\s*(fixed|unresolved)\s*:\s*(\S.*)", re.I | re.S)
PUBLISH_WAIT = re.compile(r"\b(andy|louis)\b.{0,60}\b(publish|publishes|publishing|approv\w*|tap|sign[- ]?off)\b"
                          r"|\b(publish\w*|approv\w*|sign[- ]?off)\b.{0,60}\b(andy|louis)\b"
                          # "he is ok with noon" is no excuse; "waits on his yes" and "hasn't published" are
                          r"|\A(?=.*(?:\b(?:a?wait\w*|asking|requir\w*|need\w*|pending|hold\w*|until|once|after|before|when|will|has to|have to|must|"
                          r"missing|not|never|yet|publish|fix\w*)\b|n['\u2019]t\b)).*\b(andy|louis)\b.{0,60}\b(yes|ok|go|published|signed off)\b",
                          re.I | re.S)
OPEN_LINE = re.compile(r"still open:[\s*_]*(?=[$\w(\"'\u201c\u2018])(?=[^\n]*\bowner:\s*[A-Za-z])(?=[^\n]*\bnext check:\s*\w)[^\n]+", re.I)
OPEN_SENTENCE = re.compile(r"still open:[\s*_]*[$\w(\"'\u201c\u2018][^\n]{8,}", re.I)
INLINE_TAG = re.compile(r"</?(strong|em|u|s|code|a)\b[^>]*>", re.I)


def _ts(s):
    t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def _norm(why):
    """The gap without its counts: 'tracker 5 vs Callix 4 bookings (14d)' and '6 vs 5' are one gap; 14d stays."""
    return re.sub(r"\$?\b\d[\d,]*(?:\.\d+)?%?(?![\w])", "#", str(why))


def gaps(verdict):
    """DF-ASK: [{key, id, name, why}] this verdict is stuck on; empty when nothing is held on data."""
    v = verdict if isinstance(verdict, dict) else {}
    if not v.get("data_first"):
        return []
    found = {}

    def add(gid, name, why):
        k = hashlib.sha256(f"{gid}|{_norm(why)}".encode()).hexdigest()[:8]
        found.setdefault(k, {"key": k, "id": gid, "name": name, "why": str(why)})

    account = [str(r) for r in (v.get("truth_gate") or {}).get("reasons") or []]
    for r in account:
        add("account", "account", r)
    known = set(account)
    for h in v.get("held") or []:
        known.update(str(w) for w in h.get("held_because") or [])
        if h.get("rule") in NO_WAIT_RULES:
            continue
        for w in h.get("held_because") or []:
            if DERIVED in w or str(w) in account:
                continue
            gid = str(h.get("id") or "")
            # a reason with no id of its own (a head-wide truth rule) is one gap, however many moves it holds
            add(gid or "account", (h.get("name") if gid else None) or gid or "account", w)
    for r in v["data_first"].get("reasons") or []:   # a head's own rule that holds no move (CH-MATCH and the like)
        if str(r) not in known:
            add("account", "account", r)
    if not found and not known:
        add("account", "account", "held with no reason given")
    return list(found.values())


def noted(verdict):
    """Holds nobody waits for (NO_WAIT_RULES), still named in the report."""
    held = [h for h in (verdict or {}).get("held") or [] if h.get("rule") in NO_WAIT_RULES]
    return [{"key": "", "id": "", "name": str(h.get("closer") or h.get("name") or h["rule"]), "why": str(w),
             "because": "only new recordings fix this"} for h in held for w in h.get("held_because") or []]


def answer_mark(key, note):
    """Proof the script made this row; hook H10 looks for it in the session."""
    return "DF-ANSWER ok " + hashlib.sha256(f"{key}|{note}".encode()).hexdigest()[:12]


def _live(ask, now):
    return now < _ts(ask["deadline"])


def answers(state, rows):
    """Copy the Data head's answers from swarm_dispatch rows into the asks."""
    by = {k: a for a in state.get("asks", []) for k in a["events"]}
    for r in rows or []:
        a = by.get(r.get("event_key"))
        m = ANSWER.match(str(r.get("note") or ""))
        if a and m and r.get("outcome") == "handled":
            if not a.get("answer") or str(r.get("at") or "") >= a.get("answered_at", ""):
                a.update(answer=m.group(1).lower(), said=m.group(2).strip()[:400], answered_at=str(r.get("at") or ""))
    return state


def _settled(ask, now):
    """(open_reason or None): why this gap needn't be waited for any longer; None = keep waiting."""
    if ask.get("answer") == "unresolved":
        return ask["said"]
    if ask.get("answer") == "fixed":
        try:
            late = now - _ts(ask["answered_at"]) >= dt.timedelta(minutes=SETTLE_MIN)
        except ValueError:
            late = True
        if late or not _live(ask, now):
            return "marked fixed, but the numbers still disagree"
        return None
    return None if _live(ask, now) else "not fixed within the time limit"


def _event(head, date, new, ask_no, record, deadline, now):
    sig = hashlib.sha256("|".join(sorted(g["key"] for g in new)).encode()).hexdigest()[:8]
    label = head.split("-")[0].capitalize()
    what = "; ".join(f"{g['name']}: {g['why'].split(': ', 1)[-1]}" for g in new[:3])
    return {"event_key": f"datafix:{head}:{date}:{sig}" + (f":{ask_no}" if ask_no > 1 else ""), "signal": "data_gap",
            "owner": "data-head", "created_at": now.isoformat(), "test": False,
            "summary": f"{label} head is waiting on this fix before it reports: {what}"[:300],
            "payload": json.dumps({"head": head, "gaps": new, "record_stamp": record, "answer_by": deadline})}


def step(head, verdict, state=None, rows=None, now=None):
    """DF-ASK/WAIT/FINAL/OPEN: (what to do now, new state). Pure: the caller stores the state."""
    now = now or dt.datetime.now(dt.timezone.utc)
    state = answers(json.loads(json.dumps(state or {"asks": []})), rows)
    found = gaps(verdict)
    extra = noted(verdict)
    if not found:
        for a in state["asks"]:   # everything asked so far is fixed: that report's wait is over
            a["held"], a["closed"] = False, True
        return {"do": "post", "final": not extra, "open": extra}, state
    date, record = verdict.get("date"), str(verdict.get("inputs_stamp") or "")[:12]
    asks, latest = state["asks"], {}
    for a in asks:
        for g in a["gaps"]:
            latest[g] = None if a.get("closed") else a   # back after a clean check = a new gap
    fresh, again, wait, still = [], [], [], []
    for g in found:
        a = latest.get(g["key"])
        if a is None:
            fresh.append(g)
            continue
        why = _settled(a, now)
        if why is None:
            wait.append((g, a))
            continue
        if a.get("answer") != "unresolved" and now - _ts(a["at"]) >= dt.timedelta(hours=STALE_ASK_H):
            again.append(g)
        still.append(dict(g, because=why))
    out = {}
    if fresh or again:
        # one deadline per report: the held asks of the last CYCLE_MIN share it, and once it has passed nothing holds
        cycle = [_ts(a["deadline"]) for a in asks if a.get("held", True)
                 and now - _ts(a["at"]) < dt.timedelta(minutes=CYCLE_MIN)]
        end = min(cycle) if cycle else now + dt.timedelta(minutes=WAIT_MIN)
        hold = bool(fresh) and now < end
        end = (end if hold else now).isoformat()
        used = {k for a in asks for k in a["events"]}
        n = 1
        while (row := _event(head, date, fresh + again, n, record, end, now))["event_key"] in used:
            n += 1
        asks.append({"events": [row["event_key"]], "gaps": [g["key"] for g in fresh + again], "at": now.isoformat(),
                     "deadline": end, "held": hold})
        if hold:
            return {"do": "ask", "row": row, "recheck_min": RECHECK_MIN, "deadline": end}, state
        out["row"] = row
        still += [dict(g, because="found after the wait ended; the Data head has it now") for g in fresh]
    if wait:
        end = min(_ts(a["deadline"]) for _, a in wait)
        out |= {"do": "wait", "deadline": end.isoformat(), "waiting_on": [g["why"] for g, _ in wait],
                # never past the hour: a second wake held for the new hour must still go out before the deadline
                "recheck_min": max(1, min(RECHECK_MIN, int((end - now).total_seconds() // 60) + 1, 60 - now.minute))}
        for _, a in wait:   # one more wake when the first got no answer (its hour's Data run may already have ended)
            age, at = now - _ts(a["at"]), _ts(a["at"])
            new_hour = at.astimezone(ET).strftime("%d%H") != now.astimezone(ET).strftime("%d%H")
            woke = any(r.get("event_key") == a["events"][0] and r.get("outcome") == "woke" for r in rows or [])
            if (not a.get("answer") and len(a["events"]) == 1 and "row" not in out and age >= dt.timedelta(minutes=REASK_MIN)
                    and (new_hour or age >= dt.timedelta(minutes=REASK_MIN + 15) and not woke)):
                key = a["events"][0] + ":again"
                a["events"].append(key)
                mine = [g for g, b in wait if b is a]
                out["row"] = dict(_event(head, date, mine, 1, record, a["deadline"], now), event_key=key)
                break
        return out, state
    return dict(out, do="post", final=False, open=still + extra), state


def report_problem(action, body, need_lines=True):
    """DF-OPEN: what a report that goes out with gaps still open is missing, or None."""
    if action["do"] != "post":
        return "the Data head is still fixing the numbers"
    if action["final"]:
        return None
    if need_lines:
        text = re.sub(r"<[^>]+>", "\n", INLINE_TAG.sub("", body or ""))
        lines = {" ".join(html.unescape(m.group(0)).lower().split()) for m in OPEN_LINE.finditer(text)}   # the same line twice is one
        have = len(lines)
        if have < len(action["open"]):
            return (f"{len(action['open'])} gap(s) are still open and the report names {have}. Add one line each: "
                    "'Still open: <what disagrees and by how much> · owner: <who> · next check: <when, ET>'")
        lost = [g["name"] for g in action["open"] if g["id"] not in ("", "account")
                and not any(" ".join(str(n).lower().split()) in x for n in (g["name"], g["id"]) for x in lines)]
        if lost and len(action["open"]) > 1:
            return "no 'Still open:' line names " + ", ".join(lost) + " (use the name or id)"
    elif not OPEN_SENTENCE.search(body or ""):
        return "say in one sentence what is still open, who has it and when it's checked next ('Still open: ...')"
    return None


def instructions(head, action, verdict_path="<verdict.json>"):
    """The next steps in words, so a head follows them without a procedure file."""
    again = (f"Then set send_later (delay_minutes {action.get('recheck_min', RECHECK_MIN)}, initiation own_followup, message "
             f"'datafix recheck {head}') and end the turn with no_reply_needed. Post nothing yet: no run card, no status. "
             f"On the recheck: get the swarm_dispatch rows ({DISPATCH_TABLE}, project {PROJECT_ID}) whose event_key starts "
             f"'datafix:{head}:', save them to a file, fetch a fresh record, redo inputs + your check, run "
             f"`datafix.py check {head} {verdict_path} <rows.json>` again.")
    if action["do"] == "ask":
        return f"Add `row` to swarm_events ({EVENTS_TABLE}, project {PROJECT_ID}) with add_data_table_rows. " + again
    if action["do"] == "wait":
        return ("Add `row` to swarm_events first (second wake). " if action.get("row") else "") + again
    if action["final"]:
        return "Nothing is held on data. Post the run card and status with the final answers."
    first = (f"Add `row` to swarm_events ({EVENTS_TABLE}, project {PROJECT_ID}) so the Data head gets it; don't wait for it. "
             if action.get("row") else "")
    return (first + "Post now. Give final answers on everything the open gaps don't touch, and one line per gap: 'Still open: <name or id>: <what "
            "disagrees> · owner: <who> · next check: <when, ET>'. The status post says it in one sentence.")


def state_path(verdict_path, date):
    """One state file per head and ET day, next to the run folders, so later runs that day know what was asked."""
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(verdict_path))), str(date), "datafix.json")


def load_state(path):
    try:
        with open(path) as f:
            s = json.load(f)
        return s if isinstance(s, dict) and isinstance(s.get("asks"), list) else {"asks": []}
    except (OSError, ValueError):
        return {"asks": []}


def live_verdict(head, fetch=None):
    """(this head's verdict on the builder's newest record, the record)."""
    import importlib
    import data_head
    short = HEADS[head]
    rec = (fetch or data_head.fetch)(short)
    return importlib.import_module(short + "_head").decide(data_head.make_inputs(rec)), rec


def answer(event, kind, why, owner="", nxt="", needs="", fetch=None, now=None):
    """DF-ANSWER: the swarm_dispatch row, or ValueError with what is wrong."""
    now = now or dt.datetime.now(dt.timezone.utc)
    p = event.get("payload")
    p = json.loads(p) if isinstance(p, str) else (p or {})
    head = p.get("head")
    if event.get("signal") != "data_gap" or head not in HEADS:
        raise ValueError("not a data_gap event")
    if not (why or "").strip():
        raise ValueError("say what was fixed, or why it isn't")
    if kind == "fixed":
        v, rec = live_verdict(head, fetch)
        asked = {g["key"] for g in p.get("gaps", [])}
        ids = {g["id"] for g in p.get("gaps", [])} - {"account"}
        rules = {g["why"].split(":")[0] for g in p.get("gaps", []) if g["id"] == "account"}
        # an account-wide block replaces each move's own reason, so an asked id can be hidden behind it: not provably fixed.
        # Account reasons are listed side by side, so only one from an asked rule blocks an account gap.
        left = [g for g in gaps(v) if g["key"] in asked or g["id"] in ids
                or g["id"] == "account" and (ids or g["why"].split(":")[0] in rules)]
        if left:
            raise ValueError("DF-ANSWER: still open on record " + rec["stamp"][:12] + " (built " + str(rec.get("built_at")) + "): "
                             + "; ".join(f"{g['name']}: {g['why']}" for g in left)
                             + ". Run the builder after the fix and answer again, or answer unresolved.")
        note = f"fixed: {why} (record {rec['stamp'][:12]})"
    elif kind == "unresolved":
        if not owner or not nxt:
            raise ValueError("unresolved needs --owner and --next")
        if needs and needs not in NEEDS:
            raise ValueError(f"--needs is one of {', '.join(NEEDS)}")
        if PUBLISH_WAIT.search(why + " " + owner) and not needs:
            raise ValueError("DF-ANSWER: publishing a tested bug fix with a backup and a rollback is already approved (Andy 25 "
                             "Sep). Publish it, run the builder, answer fixed. If it truly needs a person, name it with --needs.")
        note = f"unresolved: {why} · owner: {owner} · next check: {nxt}"
    else:
        raise ValueError("answer is fixed or unresolved")
    return {"event_key": event["event_key"], "owner": "data-head", "outcome": "handled", "at": now.isoformat(),
            "run_ref": "data-head:" + now.astimezone(ET).strftime("%Y-%m-%dT%H"), "note": note}


def _opt(argv, name):
    value = argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else ""
    return "" if value.startswith("--") else value


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "check" and len(argv) in (4, 5) and argv[2] in HEADS:
        with open(argv[3]) as f:
            verdict = json.load(f)
        rows = []
        if len(argv) == 5:
            with open(argv[4]) as f:
                rows = json.load(f)
            rows = rows.get("rows", rows.get("data")) if isinstance(rows, dict) else rows
            if not isinstance(rows, list):
                print("dispatch_rows.json must be a list of rows, or an object with rows or data")
                return 2
        path = state_path(argv[3], verdict.get("date"))
        action, state = step(argv[2], verdict, load_state(path), rows)
        if state["asks"]:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                json.dump(state, f, indent=1)
        print(json.dumps(dict(action, next=instructions(argv[2], action, argv[3])), indent=1, ensure_ascii=False))
        return 0
    if cmd == "answer" and len(argv) >= 5:
        with open(argv[2]) as f:
            event = json.load(f)
        try:
            row = answer(event, argv[3], argv[4], _opt(argv, "--owner"), _opt(argv, "--next"), _opt(argv, "--needs"))
        except ValueError as e:
            print(e)
            return 1
        print(json.dumps(row, ensure_ascii=False))
        print(answer_mark(row["event_key"], row["note"]), file=sys.stderr)
        return 0
    if cmd == "precheck":
        bad = 0
        for short in argv[2:] or list(HEADS.values()):
            v, rec = live_verdict(short + "-head")
            found = gaps(v)
            bad += len(found)
            print(f"{short}: {len(found)} gap(s) on record {rec['stamp'][:12]} built {rec.get('built_at')}")
            for g in found:
                print(f"  {g['name']} ({g['id']}): {g['why']}")
        return 1 if bad else 0
    print(__doc__.split("Usage:")[1].strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

#!/usr/bin/env python3
"""Swarm sentinel, dispatcher and Meta executor rules (Andy 14 Dec 2026, 01:50Z: "Hourly push: wake the right head on
real events, not on 'still behind'" ... "as long as this can keep memory via slite"; 01:52Z: "auto pausing at $700
with no booking as long as its verified and attribution is correct").

  SW-SENTINEL  n8n "BG — Swarm sentinel" (BeiqAgsXeOCRoDZN, hourly :17) writes events to swarm_events. Fixed signals,
               one owner each (SIGNAL_OWNER). An event_key is written once (dedupe). "Still behind" is never an event:
               only new facts (kill line, payment, booking on a test, HQ card) and band CHANGES (CPBC band, ROAS band
               drop, leads behind pace by noon once a day). Baseline rows (owner "none") never wake anything.
  SW-PENDING   (Andy 15 Dec: "the data head didn't immediately wake") the sentinel's 5-min poll ("Undispatched?") fires
               the dispatcher when a head-pushed event (an [X→Y] hq_card) has no swarm_dispatch row, at most every 20 min.
  SW-DATABLOCK (Andy 21 Dec 2026: "If that's a constraint, why isn't that immediately being fixed? Why doesn't it
               immediately wake that to fix that?") the sentinel's hourly Decide writes a data_block event owned by the
               Data head whenever the record fails a truth-gate check it can see (TG-HEALTH, TG-FRESH, TG-UNKNOWN,
               TG-COVER; same thresholds as truth_gate.py), once per reason set per ET day. Real event? then fires the
               dispatcher, so the Data head wakes within the hour of the block instead of at its next daily run, and
               no longer depends on a head's once-a-week [X→Data] card.
  DF-ASK       (Andy 23 Dec 2026) a head stuck on data pushes a "data_gap" event (datafix.py) for every new gap, card or no
               card, then waits for the fix before it reports. The 5-min poll fires on it with a 5-min cooldown, not 20.
  SW-DISPATCH  the hourly dispatcher task (trig_01Ev3M5xUf6RvEtWwEJrbsVH, fresh session) runs `sentinel.py dispatch`
               and fires ONLY the owning head's own event task (HEAD_TRIGGERS), one wake per head per hour carrying all
               its pending events, never the coordinator (COORDINATOR_TRIGGERS, hook H5). Events older than 24h expire.
               Payments (cash-head) go to the Close head until a Cash head exists (HEAD_FALLBACK); any other owner
               with no event task is recorded "queued_no_head" for the morning plan.
  SW-COST      cost guard: per-head daily wake caps and a total cap, plus a daily token budget (est tokens per run x
               wakes); over a cap = "capped" (goes to the morning plan, no wake). Caps live in swarm_control.
  SW-KILL      one kill switch for every head: the newest swarm_control row (key "swarm"). mode "off" = the dispatcher
               wakes nobody, the executor refuses every write, and head runs stop at step 0.
  SW-EXEC      n8n "BG — Swarm Meta executor" (23Jw80ESPSQMr2mn): pause / resume / budget / draft on BG's account
               act_2389616335178001 only. Pause needs rule AH-AUTO-700 with today's verdict date, or an approval ref;
               resume, budget and draft always need Andy's approval ref (cmsg_/card:/andy:/louis:). Budget raise at
               most 30% a day (house cap). Drafts are created PAUSED. Every write logs its before-state and undo in
               swarm_exec_log first and reads back after. exec_check() mirrors the n8n guard for tests and dry checks.
  SW-RERUN     (Andy 15 Dec 2026 11:14 PM ET: "Ads head needs to run as many times as possible in a day as needed to
               improve its scoreb[oard]" ... "And all heads for that matter") every head run ends with `sentinel.py
               rerun-check <head> <verdict.json>`. When the run left work it could not finish (a held or blocked move,
               open data-head fixes, required research) the head asks for another run next ET hour; when its number is
               only behind goal, in RERUN_BEHIND_H hours. The row is a "rerun" event the head pushes to swarm_events
               with created_at = the target hour :01, so the 5-min poll and the dispatcher only see it then, and the
               head's event task (claim = ET hour) can't collide with the run that asked. No rerun is asked for after
               RERUN_LAST_H or before RERUN_FIRST_H ET (the daily runs cover the morning). The Data head, after it
               fixes data a head's [X→Data] card asked for, pushes `rerun-event <X-head> "<what was fixed>"` so the
               blocked head re-decides next hour. Caps (SW-COST) still bound it: one wake per head per ET hour.
  SW-EVENTRUN  a head woken by an event reads its Slite memory pages (swarm.MEMORY: shared + own) before acting and
               appends one line with a projection or "no move" before resolving (hook H2), so memory carries over.

Usage: sentinel.py dispatch <events.json> <dispatch_rows.json> <control.json> [now_iso] [--include-test] [--project bg-clone]
       sentinel.py exec-check <request.json> <before.json> [today]      (before.json also holds "control" = the
                                                     swarm_control rows, none = off, and "reads" for an auto-pause)
       sentinel.py hq-event <card gid> "<card name>"   (row to add to swarm_events after creating a card)
       sentinel.py rerun-check <head> <verdict.json> [now_iso] [--prev "<blocked of the rerun event that woke you>"]
                                                     (row to add to swarm_events, or exit 1: no rerun)
       sentinel.py rerun-event <head> "<why>" [now_iso]          (row to add: wake <head> next hour, e.g. data fixed)
"""
import datetime as dt
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import swarm  # noqa: E402
import truth_gate  # noqa: E402

ET = ZoneInfo("America/New_York")
ACCOUNT = "2389616335178001"
EXEC_WF = "23Jw80ESPSQMr2mn"
SENTINEL_WF = "BeiqAgsXeOCRoDZN"
DISPATCH_TRIGGER = "trig_01Ev3M5xUf6RvEtWwEJrbsVH"
# Poke-only fresh-session event tasks, per Claude project. The bg-clone project ("Shared BG") took over the heads on
# 14 Dec 2026 (/mnt/project-files/swarm/handover-2026-12-14/trigger-map.md). Chosen only by `--project bg-clone`
# on the command line, never by the environment: bg-clone's dispatcher task maps the bg-marketing ids itself and
# fires nothing it can't map, so a silent switch would stop every wake. Default = bg-marketing.
PROJECT_HEAD_TRIGGERS = {
    "bg-marketing": {"ads-head": "trig_015ikMHBhRhJNX94zdYZ4xz7", "show-head": "trig_017z8RoWPp8kFqmWsE4A39fj",
                     "close-head": "trig_01SJLfGC1ktDuhRFFoSmseNi", "data-head": "trig_01CXiEiiahdfUReaRy1NJjQh"},
    "bg-clone": {"ads-head": "trig_018MvcWG5WPLD29X5mrpHckv", "show-head": "trig_017M8Q6SCFzBmkkqKkYa3DHc",
                 "close-head": "trig_01Gs5GQuKxFUjT7CxSmfSgCg", "data-head": "trig_01XTx8veuyYSQ4Y3uFRSmTFd"},
}
HEAD_TRIGGERS = PROJECT_HEAD_TRIGGERS["bg-marketing"]
# An owner with no event task yet is routed to the head that covers it (payments go to the Close head until a Cash head).
HEAD_FALLBACK = {"cash-head": "close-head"}
COORDINATOR_TRIGGERS = {"trig_01QpmmZp14q8e8k5UNfN16QM"}
EVENT_KEYS = {"ads-head-event": "ads-head", "show-head-event": "show-head", "close-head-event": "close-head",
              "data-head-event": "data-head"}
HQ_LABEL_OWNER = {"Ads": "ads-head", "Show": "show-head", "Close": "close-head", "Cash": "cash-head",
                  "Data": "data-head"}  # Data added 14 Dec: [Ads→Data] card 1221451356746961 made no event
SIGNAL_OWNER = {"kill_line": "ads-head", "leads_pace": "ads-head", "test_booking": "ads-head", "cpbc_band": "ads-head",
                "roas_band": "ads-head", "payment": "cash-head", "hq_card": None,  # hq_card: owner = card's target head
                "cpbc_baseline": "none", "roas_baseline": "none", "rerun": None,
                "data_gap": "data-head",  # DF-ASK 23 Dec (datafix.py): a head is holding its report for this fix
                "data_block": "data-head"}  # SW-DATABLOCK 21 Dec: truth gate blocked on data -> Data head now  # rerun: owner = the head named
PRIORITY = ["data_gap", "data_block", "builder_stale", "kill_line", "test_booking", "leads_pace", "cpbc_band", "roas_band",
            "payment", "hq_card", "rerun"]
EXPIRE_H = 24
# SW-RERUN (15 Dec): one wake per head per ET hour is the real ceiling (event task claims by hour; the builder refreshes
# hourly). Defaults allow 16 a head (7 AM-11 PM). The live swarm_control row overrides these.
DEFAULT_CAPS = {"ads-head": 16, "show-head": 16, "close-head": 16, "data-head": 16, "total": 64, "est_tokens_per_run": 150000, "token_cap_day": 9600000}
RERUN_BEHIND_H = 2   # behind goal but nothing blocked: run again in 2 hours
RERUN_FIRST_H, RERUN_LAST_H = 8, 22  # ET hours a rerun may be asked for (inclusive); daily runs cover 6:41-8 AM
HEAD_GOALS = {  # (verdict key path, test that is True when BEHIND goal, label) - the heads' own goals (swarm plan, 14 Dec)
    "ads-head": [(("account", "cpbc_7d"), lambda x: x is None or x > 250, "7d CPBC over $250"),
                 (("roas", "behind"), lambda x: bool(x), "cash ROAS behind 3x pace"),
                 (("volume", "cash_7d"), lambda x: x is None or x < swarm.CASH_GOAL_7D,
                  f"7d cash under ${swarm.CASH_GOAL_7D:,.0f}")],
    # SW-VOLKPI (Andy 19 Dec): Show and Close are behind on totals (showed calls, cash), never on a rate alone.
    "show-head": [(("showed_7d",), lambda x: x is None or x < swarm.SHOWED_GOAL_7D,
                   f"7d showed calls under {swarm.SHOWED_GOAL_7D}")],
    "close-head": [(("cash_30d",), lambda x: x is None or x < swarm.CASH_GOAL,
                    f"30d cash from held calls under ${swarm.CASH_GOAL:,.0f}")],
    "data-head": [(("health",), lambda x: x is None or x < 90, "data health under 90")],
}
RAISE_CAP = 1.30
KILL = 700
SYNC_MAX_H = 26
APPROVAL_PREFIX = ("cmsg_", "card:", "andy:", "louis:", "test:")


def control(rows):
    """Newest swarm_control row (key 'swarm') wins, by createdAt (the table's own
    insert time; changed_at is a typed field and can be wrong); missing = off."""
    rows = [r for r in rows if r.get("key") == "swarm"]
    if not rows:
        return {"mode": "off"}
    return max(rows, key=lambda r: str(r.get("createdAt") or r.get("changed_at") or ""))


def _caps(ctl):
    def cap(col, key):  # the table returns an empty column as null
        return DEFAULT_CAPS[key] if ctl.get(col) is None else ctl[col]
    return {"ads-head": cap("cap_ads_head", "ads-head"), "show-head": cap("cap_show_head", "show-head"),
            "close-head": cap("cap_close_head", "close-head"), "data-head": cap("cap_data_head", "data-head"),
            "total": cap("cap_total", "total"), "est": cap("est_tokens_per_run", "est_tokens_per_run"),
            "tokens": cap("token_cap_day", "token_cap_day")}


def _parse(ts):
    return dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))


def dispatch(events, dispatch_rows, ctl_rows, now=None, include_test=False, project="bg-marketing"):
    """SW-DISPATCH/SW-COST/SW-KILL: which head event tasks to fire now, and one record per handled event."""
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(ET).date()
    ctl = control(ctl_rows)
    caps = _caps(ctl)
    done = {r.get("event_key") for r in dispatch_rows}
    woke_today = {}
    for r in dispatch_rows:
        if str(r.get("event_key", "")).startswith("test:"):
            continue  # e2e test wakes never use up a head's caps
        if r.get("outcome") == "woke" and r.get("at") and _parse(r["at"]).astimezone(ET).date() == today:
            # One wake = one head per ET hour. A row without run_ref (a dispatcher that dropped the column, 15 Dec:
            # two cards in one wake counted as two and capped the Data head) falls back to owner + ET hour, never
            # to event_key.
            woke_today[r.get("run_ref") or f"{r.get('owner')}:{_parse(r['at']).astimezone(ET).strftime('%Y-%m-%dT%H')}"] = r.get("owner")
    per_head = {}
    for owner in woke_today.values():
        per_head[owner] = per_head.get(owner, 0) + 1
    total = sum(per_head.values())
    pending = {}
    records = []
    for e in events:
        key, owner = e.get("event_key"), e.get("owner")
        owner = HEAD_FALLBACK.get(owner, owner)
        if not key or key in done or owner in (None, "none") or (e.get("test") and not include_test):
            continue
        if e.get("created_at") and _parse(e["created_at"]) > now:
            continue  # SW-RERUN: a rerun asked for a later hour waits (no record, so it stays pending)
        done.add(key)
        if ctl.get("mode") != "on":
            records.append({"event_key": key, "owner": owner, "outcome": "skipped_off"})
        elif e.get("created_at") and now - _parse(e["created_at"]) > dt.timedelta(hours=EXPIRE_H):
            records.append({"event_key": key, "owner": owner, "outcome": "expired"})
        elif owner not in HEAD_TRIGGERS:
            records.append({"event_key": key, "owner": owner, "outcome": "queued_no_head"})
        else:
            pending.setdefault(owner, []).append(e)
    wakes = []
    for owner in sorted(pending, key=lambda h: min(_rank(e) for e in pending[h])):
        evs = sorted(pending[owner], key=_rank)
        run_ref = ("test:" if all(e.get("test") for e in evs) else "") + f"{owner}:{now.astimezone(ET).strftime('%Y-%m-%dT%H')}"
        if run_ref in woke_today:
            continue  # already woken this ET hour: no record, so the 5-min poll brings these back next hour
        room = (per_head.get(owner, 0) < caps.get(owner, 0) and total < caps["total"]
                and (total + 1) * caps["est"] <= caps["tokens"])
        outcome = "woke" if room else "capped"
        if room:
            per_head[owner] = per_head.get(owner, 0) + 1
            total += 1
            wakes.append({"head": owner, "trigger_id": PROJECT_HEAD_TRIGGERS[project][owner], "run_ref": run_ref,
                          "events": [{k: e.get(k) for k in ("event_key", "signal", "summary", "payload")} for e in evs]})
        records += [{"event_key": e["event_key"], "owner": owner, "outcome": outcome, "run_ref": run_ref} for e in evs]
    return {"mode": ctl.get("mode"), "wakes": wakes, "records": records,
            "wakes_today": total, "token_estimate_today": total * caps["est"]}


def _rank(e):
    s = e.get("signal")
    return PRIORITY.index(s) if s in PRIORITY else len(PRIORITY)


def auto_recheck(before, reads, today):
    """Executor's own AH-AUTO-700 re-check: '' when OK, else the refusal. reads = {"sync_h", "windows": [{"spend",
    "bookings", "callix_bookings"}, ...], "unknown_matches", "record"} from its own Meta insights + tracker + Callix read
    (14d and since 15 Oct); record = the numbers of the Data head's stamped ads record. AH-TRUTH (14 Dec): the tracker alone never proves 0 bookings; a window breaches only when Callix
    also reads 0 for that id (a missing Callix count refuses), and no unknown-source booking traces to it."""
    sync = reads.get("sync_h")
    if sync is None or sync >= SYNC_MAX_H:
        return "auto-pause re-check: tracker sync unknown or 26h+ old"
    if "ACTIVE" not in (before.get("status"), before.get("effective_status")):
        return "auto-pause re-check: object is not ACTIVE"
    rec = reads.get("record") or {}
    if rec.get("date") != today:
        return "auto-pause re-check: no Data head record for today (AH-TRUTH)"
    if not (rec.get("health") or 0) >= truth_gate.HEALTH_MIN:
        return f"auto-pause re-check: data health {rec.get('health')} under {truth_gate.HEALTH_MIN} (AH-TRUTH)"
    sets = [s for s in rec.get("sets") or [] if s.get("callix_bookings_14d") is not None]
    callix = sum(s["callix_bookings_14d"] for s in sets)
    if callix and sum(s.get("bookings_14d") or 0 for s in sets) / callix < truth_gate.COVER_MIN:
        return "auto-pause re-check: tracker credits too few of Callix's 14d bookings (AH-TRUTH)"
    if rec.get("unknown_traced") is not True or reads.get("unknown_matches", 1) != 0:
        return "auto-pause re-check: unknown-source bookings not traced away from this id"
    zero = [w for w in reads.get("windows", []) if w.get("spend", 0) >= KILL and w.get("bookings", 1) == 0]
    if not zero:
        return "auto-pause re-check: no $700 / 0-booking breach in the executor's own read"
    if not any(w.get("callix_bookings", 1) == 0 for w in zero):
        return "auto-pause re-check: Callix has a booking (or no count) for this id; tracker 0 is not proof (AH-TRUTH)"
    return ""


def exec_check(req, before, today=None, ctl_rows=None, reads=None):
    """SW-EXEC/SW-KILL mirror of the n8n Validate + Guard nodes. Returns (ok, reason or post)."""
    today = today or dt.datetime.now(ET).date().isoformat()
    if ctl_rows is not None and control(ctl_rows).get("mode") != "on":
        return False, "kill switch off"
    action, approval = req.get("action"), str(req.get("approval") or "")
    dry = bool(req.get("dry_run") or req.get("test"))
    if action not in ("pause", "resume", "budget", "draft"):
        return False, f"unknown action {action}"
    if not req.get("head"):
        return False, "head required"
    ids = [str(i) for i in req.get("ids") or []]
    if action != "draft" and not (1 <= len(ids) <= 10 and all(re.fullmatch(r"\d{15,20}", i) for i in ids)):
        return False, "1-10 numeric Meta ids required"
    has_approval = approval.startswith(APPROVAL_PREFIX)
    if action == "pause" and not (req.get("rule") == "AH-AUTO-700" and req.get("verdict_date") == today) \
            and not has_approval:
        return False, "pause needs AH-AUTO-700 with today's verdict_date, or an approval ref"
    if action in ("resume", "budget", "draft") and not has_approval:
        return False, f"{action} needs Andy's approval ref"
    if action == "draft" and not (re.fullmatch(r"\d{15,20}", str(req.get("adset_id") or "")) and req.get("name")
                                  and re.fullmatch(r"\d{10,20}", str(req.get("creative_id") or ""))):
        return False, "draft needs adset_id, creative_id, name"
    if not dry and action != "pause":
        return False, f"production writes are AH-AUTO-700 pauses only; {action} is dry_run only"
    if not dry and approval:
        return False, "approval refs are not accepted in production"
    if str(before.get("account_id")) != ACCOUNT:
        return False, f"not BG account {ACCOUNT}"
    if action == "pause":
        if not has_approval:  # AH-AUTO-700: the executor re-checks from its OWN reads (audit 14 Dec)
            why = auto_recheck(before, reads or {}, today)
            if why:
                return False, why
        return True, {"status": "PAUSED"}
    if action == "resume":
        return True, {"status": "ACTIVE"}
    if action == "budget":
        old = before.get("daily_budget")
        if old is None:
            return False, "no daily_budget on this object"
        new = round(float(req.get("daily_budget_usd") or 0) * 100)
        if new < 500:
            return False, "daily_budget_usd (>= 5) required"
        if new > int(int(old) * RAISE_CAP):
            return False, "raise over 30%"
        return True, {"daily_budget": str(new)}
    return True, {"status": "PAUSED", "adset_id": str(req.get("adset_id")), "creative_id": str(req.get("creative_id"))}


def hq_event(gid, name, now=None):
    """SW-SENTINEL hq_card: Swarm HQ is private to Andy, so n8n can't poll it. The head that creates an "[X→Y] ..." card
    pushes this row into swarm_events itself. Returns None when the name has no known target head."""
    m = re.match(r"^\[(\w+)\u2192(\w+)\]", name or "")
    owner = m and HQ_LABEL_OWNER.get(m.group(2))
    if not owner:
        return None
    now = now or dt.datetime.now(dt.timezone.utc)
    return {"event_key": f"hq:{gid}", "signal": "hq_card", "owner": owner, "created_at": now.isoformat(),
            "summary": "Swarm HQ card waiting: " + name[:120], "payload": json.dumps({"gid": str(gid), "from": m.group(1)}),
            "test": False}


def _dig(v, path):
    for k in path:
        v = v.get(k) if isinstance(v, dict) else None
    return v


def rerun_reasons(head, v):
    """SW-RERUN: (blocked, behind) reasons from a head's verdict. blocked = work this run could not finish."""
    v = v if isinstance(v, dict) else {}
    blocked = []
    if v.get("held"):
        blocked.append(f"{len(v['held'])} move(s) held")
    if (v.get("truth_gate") or {}).get("blocked"):
        blocked.append("truth gate blocked")
    if head == "data-head":
        own = [f for f in v.get("fixes") or [] if isinstance(f, dict) and f.get("owner") == "data-head"]
        if own:
            blocked.append(f"{len(own)} data fix(es) open")
    behind = [label for path, test, label in HEAD_GOALS.get(head, []) if test(_dig(v, path))]
    return blocked, behind


def rerun_event(head, why, now=None, hours=1, blocked=""):
    """SW-RERUN row: wake <head> at the ET hour `hours` from now (:01), or None outside RERUN_FIRST_H-RERUN_LAST_H."""
    if head not in EVENT_KEYS.values():
        return None
    now = now or dt.datetime.now(dt.timezone.utc)
    at = (now.astimezone(ET).replace(minute=1, second=0, microsecond=0) + dt.timedelta(hours=hours))
    if at.date() != now.astimezone(ET).date() or not (RERUN_FIRST_H <= at.hour <= RERUN_LAST_H):
        return None
    return {"event_key": f"rerun:{head}:{at.strftime('%Y-%m-%dT%H')}", "signal": "rerun", "owner": head,
            "created_at": at.astimezone(dt.timezone.utc).isoformat(), "summary": f"Run again: {why}"[:200],
            "payload": json.dumps({"why": why, "blocked": blocked, "asked_at": now.isoformat()}), "test": False}


def rerun_check(head, verdict, now=None, prev_blocked=None):
    """SW-RERUN: the row a head pushes at the end of a run, or None (nothing to improve, or outside hours).
    prev_blocked = payload "blocked" of the rerun event that woke this run: the same blocks again mean the head can't
    clear them itself (they wait on Andy or another head), so it backs off to RERUN_BEHIND_H instead of hourly."""
    blocked, behind = rerun_reasons(head, verdict)
    if blocked:
        b = "; ".join(blocked)
        return rerun_event(head, "; ".join(blocked + behind), now, RERUN_BEHIND_H if b == prev_blocked else 1, b)
    if behind:
        return rerun_event(head, "; ".join(behind), now, RERUN_BEHIND_H)
    return None


def main(argv):
    if len(argv) >= 4 and argv[1] in ("rerun-check", "rerun-event"):
        if argv[1] == "rerun-check":
            prev = None
            if "--prev" in argv:
                i = argv.index("--prev")
                prev = argv[i + 1] if i + 1 < len(argv) else ""
                argv = argv[:i] + argv[i + 2:]
            now = _parse(argv[4]) if len(argv) > 4 else None
            row = rerun_check(argv[2], json.load(open(argv[3])), now, prev)
        else:
            row = rerun_event(argv[2], argv[3], _parse(argv[4]) if len(argv) > 4 else None)
        print(json.dumps(row))
        return 0 if row else 1
    if len(argv) >= 4 and argv[1] == "hq-event":
        row = hq_event(argv[2], argv[3])
        print(json.dumps(row))
        return 0 if row else 1
    if len(argv) < 2 or argv[1] not in ("dispatch", "exec-check"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    load = lambda p: json.load(open(p))  # noqa: E731
    if argv[1] == "dispatch" and len(argv) >= 5:
        test = "--include-test" in argv
        rest = [a for a in argv[5:] if a != "--include-test"]
        project = "bg-marketing"
        if "--project" in rest:
            i = rest.index("--project")
            project = rest[i + 1] if i + 1 < len(rest) else ""
            del rest[i:i + 2]
        if project not in PROJECT_HEAD_TRIGGERS:
            print(f"unknown --project {project!r}; known: {sorted(PROJECT_HEAD_TRIGGERS)}", file=sys.stderr)
            return 2
        now = _parse(rest[0]) if rest else None
        print(json.dumps(dispatch(load(argv[2]), load(argv[3]), load(argv[4]), now, include_test=test, project=project),
                         indent=1))
        return 0
    if argv[1] == "exec-check" and len(argv) >= 4:
        before = load(argv[3])
        ok, out = exec_check(load(argv[2]), before, argv[4] if len(argv) > 4 else None, before.get("control") or [],
                             before.get("reads"))
        print(json.dumps({"ok": ok, "result": out}))
        return 0 if ok else 1
    print(__doc__.split("Usage:")[1].strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

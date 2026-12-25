#!/usr/bin/env python3
"""Show head rule engine: the daily show-rate agent acts only on what this file decides (Andy 14 Dec 2026: build the
other heads; Ads and Show "have to work together to get cost per booked call under 250 while keeping show rate above
60%"). Show rate is the tracker's (per-booking Call Outcome), counted by ads_math.show_rate (SR-2, Andy 14 Dec 03:53Z:
cancels count as no-shows, "we paid for the bookings but didnt take it").

  SH-RATE     show rate on calls dated in the 7 days before the run date: showed / (showed + no-show + cancelled);
              unknown left out. Plus the 7 days before that for the trend.
  SH-CANCEL   (Andy 14 Dec 03:53Z "have to fix cancels too") 7d cancel rate is a Show head KPI and lever; over
              CANCEL_MAX = flag + research (who cancelled and why: 1-5 Dec cancels were all ours, Jay 32 / Nathan 9,
              mostly long-dated bookings). Fixes are drafts for Andy; the head never changes calendars itself.
  SH-BACKOUT  (Andy 14 Dec 15:40Z: "the people that texted that they were out, we cancel those guys. We have to track
              that too and try and minimize that"; a move "is just a reschedule ... counted differently") backed-out
              rate = lead-decided cancels that were not moved (out + time clash, BO-* in n8n irU4rRi1CSwNNRJq) / DFY
              bookings, by ET booking week, from the builder's show record "backed_out". KPI = the last 4 settled weeks
              pooled (a booking week settles 7 days after it ends, once most of its calls are past); over BACKOUT_MAX = flag with the top reasons. Missing or stale data = flag for the Data head
              (DH-BACKOUT), never a guess. Fixes are drafts for Andy (lead messages, page and calendar changes).
  SH-SET      an ad set with 30+ decided calls (SW-SAMPLE) in the last 14 days and show rate under 50% = a [Show→Ads] card: judge
              that set on cost per showed call, not CPBC alone.
  SH-VOLUME   (SW-VOLKPI, Andy 19 Dec: "always optimize for total output volume, not % vanity metrics") the main KPI
              is showed_7d = showed calls dated in the 7 days before the run (goal swarm.SHOWED_GOAL_7D, Andy yes 19 Dec), then cash_7d
              (builder input "cash_7d"; missing = None and a flag for the Data head, never a guess). show_rate_7d stays
              as explanation. SW-STUCK judges showed_7d on the windows ending 2 and 1 days ago plus today's.
  SH-UNKNOWN  past calls with no outcome are listed for marking (never counted as no-shows).
  SH-ANDY     one proposal card to Andy only when the 7-day show rate is under 60% on 30+ decided calls (SW-SAMPLE) and no
              Show head card is pending. The head never messages leads or changes reminders itself.
  SH-TRUTH    (truth_gate.py, Andy 14 Dec 03:43Z: never decide on a tracker missing half the bookings) no SH-SET card and
              no SH-ANDY card while the gate is blocked (TG-HEALTH, TG-FRESH), while over UNKNOWN_MAX of the 14-day
              past calls have no outcome, or (SH-SET only) while under SET_ATTR_MIN of 14-day calls carry an ad set.
              Held items are listed in "held"; the run hands the gap to the Data head instead.
  SH-PM       (Andy 15 Dec 2026: "daily, it should analyze the calls that showed and didn't show, and why, and maybe
              break it down by ad set") every run writes runs/<date>/postmortem.json on YESTERDAY's ET calls, one row
              per booking on that day (Calendly + GHL + tracker): outcome, set, hours booked ahead, replied after
              booking, reminders, cause_code, cause and evidence. `postmortem` lints it and prints the breakdown by
              outcome, set, cause, lead-time band, reply and cancel source. Hook H2 blocks the run's wrap-up until it
              passes (verdict.postmortem_required). Cancel source follows Andy's 15 Dec correction: the team clicking
              cancel because the lead asked or can't make it is a LEAD cancel (lead_asked / lead_conflict), never
              "our side"; only team_dq, lead_silent_released and our_error are ours to own.
  SW-*        joint goal, hand-off cards, answers and run card: swarm.py.

Usage: show_head.py check <inputs.json> [verdict.json]
       show_head.py postmortem <postmortem.json> [summary.json]
"""
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ads_math  # noqa: E402
import swarm  # noqa: E402
import truth_gate  # noqa: E402

SET_MIN_DECIDED = swarm.MIN_SAMPLE["show_set_decided_14d"]  # SW-SAMPLE (was 5 until 19 Dec)
SET_FLOOR = 0.50
ANDY_MIN_DECIDED = swarm.MIN_SAMPLE["show_decided_7d"]  # SW-SAMPLE (was 10 until 19 Dec)
UNKNOWN_MAX = 0.20   # estimate (14 Dec)
CANCEL_MAX = 0.15    # estimate (14 Dec): no agreed target yet; Andy to set
SET_ATTR_MIN = 0.80  # estimate (14 Dec): same bar as TG-COVER
BACKOUT_MAX = 0.05   # ESTIMATE (14 Dec), Andy to set. First live read 16 Nov-7 Dec: 12 of 175 (6.9%)
BACKOUT_LAG_DAYS = 7  # a booking week counts once it ended a week ago (later cancels of its calls are in)
BACKOUT_WEEKS = 4
BACKOUT_MIN_BOOKINGS = 20
RUNS_DIR = "/mnt/project-files/swarm/show-head/runs"

# SH-PM vocabulary (15 Dec 2026). cause_code says why a call did not happen; cancel_source says who drove a cancel.
PM_OUTCOMES = ("showed", "no-show", "cancelled", "moved", "pending")
PM_REMINDERS = ("all_delivered", "some_failed", "none_sent", "dnd")
PM_CAUSES = ("silent_after_booking", "not_fit", "under_5k", "time_mixup", "closer_late", "lead_conflict",
             "lead_asked", "price", "forgot", "tech", "unknown")
PM_CANCEL_SOURCES = {"lead_asked": "lead", "lead_conflict": "lead", "lead_silent_released": "ours",
                     "team_dq": "ours", "our_error": "ours"}
PM_LEAD_BANDS = ((24, "0-24h"), (48, "24-48h"), (72, "48-72h"), (float("inf"), "72h+"))


def window(calls, start, end):
    """Calls with start <= call_date < end."""
    return [c for c in calls if start <= dt.date.fromisoformat(c["call_date"]) < end]


def decided(calls):
    return [c for c in calls if ads_math.outcome_class(c.get("outcome")) in ("showed", "noshow", "cancelled")]


def backout(inp):
    """SH-BACKOUT: pooled rate over the last BACKOUT_WEEKS settled ET booking weeks (ended BACKOUT_LAG_DAYS ago)."""
    bo = inp.get("backed_out") or {}
    day = dt.date.fromisoformat(inp["date"])
    cutoff = (day - dt.timedelta(days=day.weekday() + BACKOUT_LAG_DAYS)).isoformat()
    done = sorted((w for w in bo.get("weeks", []) if w.get("week", "") < cutoff), key=lambda w: w["week"])
    last = done[-BACKOUT_WEEKS:]
    n = sum(int(w.get("bookings") or 0) for w in last)
    b = sum(int(w.get("backed_out") or 0) for w in last)
    hi = b + sum(int(w.get("unknown") or 0) + int(w.get("released_no_reply") or 0) for w in last)
    reasons = {}
    for w in last:
        for k, v in (w.get("reasons") or {}).items():
            reasons[k] = reasons.get(k, 0) + int(v or 0)
    clash = sum(int(w.get("clash") or 0) for w in last)
    if clash:
        reasons["time_clash"] = clash
    return {"ok": bool(bo.get("ok")), "ghl_pending": bo.get("ghl_pending"), "weeks": [w["week"] for w in last], "bookings": n, "backed_out": b,
            "rate": round(b / n, 4) if n else None, "rate_upper": round(hi / n, 4) if n else None,
            "moved": sum(int(w.get("moved") or 0) for w in last),
            "last_week": ({"week": last[-1]["week"], "rate": last[-1].get("rate"), "backed_out": last[-1].get("backed_out"),
                           "bookings": last[-1].get("bookings")} if last else None),
            "reasons": dict(sorted(reasons.items(), key=lambda kv: -kv[1]))}


def showed(calls):
    return sum(1 for c in calls if ads_math.outcome_class(c.get("outcome")) == "showed")


def showed_history(calls, day, back=(2, 1)):
    """SH-VOLUME: showed calls in the 7-day windows ending `k` days before `day`, oldest first."""
    return [showed(window(calls, day - dt.timedelta(days=7 + k), day - dt.timedelta(days=k))) for k in back]


def _card_keys(run_dir):
    try:
        with open(os.path.join(run_dir, "verdict.json")) as f:
            return [c.get("key") for c in json.load(f).get("hq_cards") or []]
    except (OSError, ValueError, AttributeError):
        return None


def joint_asked(inp, key):
    """SW-JOINT: an earlier run already asked for this week's card; once answered it is no longer in open_cards."""
    return inp.get("_head") == "show" and any(key in k for k in swarm.volume_history(RUNS_DIR, inp["date"], _card_keys, 7))


def decide(inp):
    day = dt.date.fromisoformat(inp["date"])
    calls = inp.get("calls", [])
    last7 = window(calls, day - dt.timedelta(days=7), day)
    prev7 = window(calls, day - dt.timedelta(days=14), day - dt.timedelta(days=7))
    last14 = window(calls, day - dt.timedelta(days=14), day)
    rate = ads_math.show_rate([c.get("outcome") for c in last7])
    prior = ads_math.show_rate([c.get("outcome") for c in prev7])
    flags, wanted, per_set = [], [], {}

    for c in last14:
        per_set.setdefault(c.get("set") or "unknown", []).append(c.get("outcome"))
    week = swarm.week_key(inp["date"])
    tg = truth_gate.gate(inp, truth_gate.HEAD_CHECKS["show"])
    n_unknown = sum(1 for c in last14 if ads_math.outcome_class(c.get("outcome")) == "unknown")
    n_known = len(decided(last14))
    unknown_share = n_unknown / (n_known + n_unknown) if (n_known + n_unknown) else 0.0
    live = [c for c in last14 if ads_math.outcome_class(c.get("outcome")) != "cancelled"]
    set_share = (sum(1 for c in live if (c.get("set") or "unknown") != "unknown") / len(live)) if live else 0.0
    hold = list(tg["reasons"])
    if unknown_share > UNKNOWN_MAX:
        hold.append(f"SH-TRUTH: {n_unknown} of {n_known + n_unknown} past calls (14d) have no outcome")
    set_hold = hold + ([f"SH-TRUTH: only {set_share:.0%} of 14d calls carry an ad set"] if set_share < SET_ATTR_MIN else [])
    held = []
    for name, outs in sorted(per_set.items()):
        n = len(decided([{"outcome": o} for o in outs]))
        r = ads_math.show_rate(outs)
        if name != "unknown" and n >= SET_MIN_DECIDED and r is not None and r < SET_FLOOR:
            key = f"show-{name}-{week}"
            if set_hold:
                held.append({"rule": "SH-SET", "set": name, "held_because": set_hold})
                continue
            wanted.append({"key": key, "section": "ads-head", "from": "show-head", "to": "ads-head",
                           "name": swarm.card_name("show-head", "ads-head", key,
                                                   f"{name} shows {r:.0%} on {n} decided calls (14d); judge it on "
                                                   "cost per showed call")})
    if n_unknown:
        flags.append(f"SH-UNKNOWN: {n_unknown} past calls in 14d have no outcome; mark them")
    showed_7d, cash_7d = showed(last7), inp.get("cash_7d")
    if showed_7d < swarm.SHOWED_GOAL_7D:
        flags.append(f"SH-VOLUME: {showed_7d} showed calls in 7d, goal {swarm.SHOWED_GOAL_7D}")
    if cash_7d is None:
        flags.append("SH-VOLUME: no cash_7d in the show inputs; the builder adds it (Data head), no guess")
    if rate is not None and rate < swarm.SHOW_GOAL:
        flags.append(f"SH-RATE: 7d show rate {rate:.0%} under 60% (explanation only; graded on showed calls)")
    if rate is None:
        flags.append("SH-RATE: no decided calls in the last 7 days")
    cancel = ads_math.cancel_rate([c.get("outcome") for c in last7])
    if cancel is not None and cancel > CANCEL_MAX:
        flags.append(f"SH-CANCEL: 7d cancel rate {cancel:.0%} over {CANCEL_MAX:.0%}; find who cancelled and why")

    bk = backout(inp)
    if not bk["ok"]:
        flags.append("SH-BACKOUT: no fresh backed-out data (DH-BACKOUT); Data head fixes it, no guess")
    elif bk["rate"] is not None and bk["bookings"] >= BACKOUT_MIN_BOOKINGS and bk["rate"] > BACKOUT_MAX:
        top = ", ".join(f"{k} {v}" for k, v in list(bk["reasons"].items())[:3] if v)
        flags.append(f"SH-BACKOUT: {bk['backed_out']} of {bk['bookings']} bookings backed out ({bk['rate']:.0%}, "
                     f"{len(bk['weeks'])}wk) over {BACKOUT_MAX:.0%} (target is an estimate, Andy to set); top reasons: {top or 'none tagged'}"
                     + (f"; reasons partial, {bk['ghl_pending']} cancels' GHL texts not read yet" if bk.get("ghl_pending") else ""))

    cpbc = inp.get("ads_cpbc_7d")
    joint = swarm.joint_card(inp["date"], showed_7d, cpbc, rate)
    if joint and hold:
        # Review 14 Dec: the joint card reads tracker CPBC; on untrusted data it is held like every other move.
        held.append({"rule": "SW-JOINT", "key": joint["key"], "held_because": hold})
    elif joint and not joint_asked(inp, joint["key"]):
        wanted.append(joint)
    n7 = len(decided(last7))
    andy = (rate is not None and rate < swarm.SHOW_GOAL and n7 >= ANDY_MIN_DECIDED
            and not inp.get("pending_card"))
    if andy and hold:
        held.append({"rule": "SH-ANDY", "held_because": hold})
        andy = False
    wanted += truth_gate.data_card("show-head", inp["date"], hold, held, [], swarm.week_key, swarm.card_name)
    cards = swarm.new_cards(wanted, inp.get("open_cards", []))
    if held:
        flags.append(f"SH-TRUTH: {len(held)} move(s) held until the data is verified; handed to the Data head")
    return {
        "date": inp["date"], "head": "show-head", "inputs_stamp": inp.get("_stamp"),
        "showed_7d": showed_7d, "showed_prior_7d": showed(prev7), "cash_7d": cash_7d,
        "show_rate_7d": None if rate is None else round(rate, 4), "decided_7d": n7,
        "show_rate_prior_7d": None if prior is None else round(prior, 4),
        "cancel_rate_7d": None if cancel is None else round(cancel, 4),
        "backed_out_rate_4w": bk["rate"] if bk["ok"] else None, "backed_out": bk,
        "joint_ok": swarm.joint_ok(showed_7d), "ads_cpbc_7d": cpbc,
        "per_set_14d": {k: {"decided": len(decided([{"outcome": o} for o in v])),
                            "show_rate": ads_math.show_rate(v)} for k, v in sorted(per_set.items())},
        "truth_gate": tg, "held": held, "data_first": truth_gate.data_first("show-head", hold, held),
        "unknown_share_14d": round(unknown_share, 4),
        "set_attribution_14d": round(set_share, 4),
        "hq_cards": cards, "must_answer": [str(c["gid"]) for c in inp.get("inbound", [])],
        "run_card": f"[Show run {inp['date']}]", "flags": flags,
        "research_required": swarm.stuck("show-head", showed_history(calls, day), inp.get("changes", []), inp["date"],
                                         current=showed_7d),
        "memory_pages": [swarm.MEMORY["show-head"], swarm.MEMORY["shared"]],
        **swarm.onboarding("show-head"),
        "card_allowed": andy, "card_question": "[Show head] Approve this show-rate fix?" if andy else None,
        "postmortem_required": True, "postmortem_day": (day - dt.timedelta(days=1)).isoformat(),
        "postmortem_path": os.path.join(RUNS_DIR, inp["date"], "postmortem.json"),
    }


def _band(hours):
    return next(name for top, name in PM_LEAD_BANDS if hours < top)


def pm_problems(pm, want_day=None):
    """SH-PM: what is missing or wrong in a postmortem (empty list = it passes)."""
    if not isinstance(pm, dict) or not isinstance(pm.get("calls"), list):
        return ["postmortem must be {\"day\": \"YYYY-MM-DD\", \"calls\": [...]}"]
    out = []
    if want_day and pm.get("day") != want_day:
        out.append(f"day must be yesterday ET ({want_day}), got {pm.get('day')!r}")
    if not pm["calls"] and not str(pm.get("none_reason") or "").strip():
        out.append("no calls listed: list every DFY booking dated that day (if there truly were none, say why in "
                   "\"none_reason\")")
    for i, c in enumerate(pm["calls"]):
        who = f"call {i + 1} ({c.get('lead', '?') if isinstance(c, dict) else '?'})"
        if not isinstance(c, dict):
            out.append(f"{who}: not an object")
            continue
        o = c.get("outcome")
        if o not in PM_OUTCOMES:
            out.append(f"{who}: outcome must be one of {PM_OUTCOMES}")
        if not str(c.get("set") or "").strip():
            out.append(f"{who}: set missing (use 'unknown' or 'brought_back' when there is no ad)")
        h = c.get("booked_hours_ahead")
        if not isinstance(h, (int, float)) or isinstance(h, bool) or h < 0:
            out.append(f"{who}: booked_hours_ahead must be a number >= 0 (Calendly created_at to start_time)")
        if not isinstance(c.get("replied_after_booking"), bool):
            out.append(f"{who}: replied_after_booking must be true/false (read the GHL thread)")
        if c.get("reminders") not in PM_REMINDERS:
            out.append(f"{who}: reminders must be one of {PM_REMINDERS}")
        if not str(c.get("evidence") or "").strip():
            out.append(f"{who}: evidence missing (Calendly event / GHL conversation / payment id)")
        if o in ("no-show", "cancelled"):
            if c.get("cause_code") not in PM_CAUSES:
                out.append(f"{who}: cause_code must be one of {PM_CAUSES}")
            if len(str(c.get("cause") or "").strip()) < 10:
                out.append(f"{who}: cause must say why in a sentence")
        if o == "cancelled" and c.get("cancel_source") not in PM_CANCEL_SOURCES:
            out.append(f"{who}: cancel_source must be one of {tuple(PM_CANCEL_SOURCES)} (team clicking cancel because "
                       "the lead asked or can't make it = lead_asked / lead_conflict)")
    return out


def pm_summary(pm):
    """SH-PM breakdown: outcome counts, SR-2 show rate, show rate of held calls, and splits by set, cause, lead-time
    band, reply after booking and cancel owner. A moved call counts as cancelled in every rate (SR-2, head
    rules section 4); pending calls are listed, never counted."""
    calls = [c for c in pm.get("calls", []) if isinstance(c, dict)]
    count = {o: sum(c.get("outcome") == o for c in calls) for o in PM_OUTCOMES}
    s, n, x = count["showed"], count["no-show"], count["cancelled"] + count["moved"]

    def split(key):
        groups = {}
        for c in calls:
            if c.get("outcome") in ("showed", "no-show", "cancelled", "moved"):
                g = groups.setdefault(str(key(c)), {"showed": 0, "no-show": 0, "cancelled": 0})
                g["cancelled" if c["outcome"] == "moved" else c["outcome"]] += 1
        for g in groups.values():
            held = g["showed"] + g["no-show"]
            g["show_rate"] = round(g["showed"] / (held + g["cancelled"]), 4)
            g["held_show_rate"] = None if held == 0 else round(g["showed"] / held, 4)
        return dict(sorted(groups.items()))

    missed = [c for c in calls if c.get("outcome") in ("no-show", "cancelled")]
    owner = {"lead": 0, "ours": 0}
    for c in calls:
        if c.get("outcome") == "cancelled" and c.get("cancel_source") in PM_CANCEL_SOURCES:
            owner[PM_CANCEL_SOURCES[c["cancel_source"]]] += 1
    flags = []
    silent = [str(c.get("lead") or "?") for c in calls if c.get("outcome") == "no-show" and c.get("replied_after_booking") is False]
    if silent:
        flags.append(f"SH-PM-SILENT: {len(silent)} no-show(s) never replied after booking ({', '.join(silent)}): "
                     "confirm-or-release is the lever")
    ours = [str(c.get("lead") or "?") for c in missed if c.get("cause_code") in ("time_mixup", "closer_late")
            or c.get("cancel_source") == "our_error"]
    if ours:
        flags.append(f"SH-PM-OURS: {len(ours)} miss(es) were our own error ({', '.join(ours)})")
    far = [str(c.get("lead") or "?") for c in missed if isinstance(c.get("booked_hours_ahead"), (int, float))
           and c["booked_hours_ahead"] >= 72]
    if far:
        flags.append(f"SH-PM-WINDOW: {len(far)} miss(es) booked 72h+ ahead ({', '.join(far)})")
    nofit = [str(c.get("lead") or "?") for c in missed if c.get("cause_code") in ("not_fit", "under_5k")]
    if nofit:
        flags.append(f"SH-PM-FIT: {len(nofit)} miss(es) should not have been on the calendar ({', '.join(nofit)})")
    if count["pending"]:
        flags.append(f"SH-PM-PENDING: {count['pending']} call(s) still pending: mark them (a payment that day = showed)")
    return {
        "day": pm.get("day"), "counts": count,
        "show_rate": None if s + n + x == 0 else round(s / (s + n + x), 4),
        "held_show_rate": None if s + n == 0 else round(s / (s + n), 4),
        "by_set": split(lambda c: c.get("set")), "by_cause": split(lambda c: c.get("cause_code") or c["outcome"]),
        "by_lead_time": split(lambda c: _band(c["booked_hours_ahead"])
                              if isinstance(c.get("booked_hours_ahead"), (int, float)) else "unknown"),
        "by_reply": split(lambda c: "replied" if c.get("replied_after_booking") else "silent"),
        "cancels_by_owner": owner, "flags": flags, "problems": pm_problems(pm),
    }


def main(argv):
    if len(argv) < 3 or argv[1] not in ("check", "postmortem"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    with open(argv[2]) as f:
        data = json.load(f)
    pm = argv[1] == "postmortem"
    if pm and (not isinstance(data, dict) or not isinstance(data.get("calls"), list)):
        print(pm_problems(data)[0])
        return 1
    result = pm_summary(data) if pm else decide(data)
    out = json.dumps(result, indent=1)
    if len(argv) > 3:
        with open(argv[3], "w") as f:
            f.write(out + "\n")
    print(out)
    return 1 if pm and result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

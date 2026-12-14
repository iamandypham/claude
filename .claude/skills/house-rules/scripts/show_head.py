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
  SH-SET      an ad set with 5+ decided calls in the last 14 days and show rate under 50% = a [Show→Ads] card: judge
              that set on cost per showed call, not CPBC alone.
  SH-UNKNOWN  past calls with no outcome are listed for marking (never counted as no-shows).
  SH-ANDY     one proposal card to Andy only when the 7-day show rate is under 60% on 10+ decided calls and no
              Show head card is pending. The head never messages leads or changes reminders itself.
  SH-TRUTH    (truth_gate.py, Andy 14 Dec 03:43Z: never decide on a tracker missing half the bookings) no SH-SET card and
              no SH-ANDY card while the gate is blocked (TG-HEALTH, TG-FRESH), while over UNKNOWN_MAX of the 14-day
              past calls have no outcome, or (SH-SET only) while under SET_ATTR_MIN of 14-day calls carry an ad set.
              Held items are listed in "held"; the run hands the gap to the Data head instead.
  SW-*        joint goal, hand-off cards, answers and run card: swarm.py.

Usage: show_head.py check <inputs.json> [verdict.json]
"""
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ads_math  # noqa: E402
import swarm  # noqa: E402
import truth_gate  # noqa: E402

SET_MIN_DECIDED = 5
SET_FLOOR = 0.50
ANDY_MIN_DECIDED = 10
UNKNOWN_MAX = 0.20   # estimate (14 Dec)
CANCEL_MAX = 0.15    # estimate (14 Dec): no agreed target yet; Andy to set
SET_ATTR_MIN = 0.80  # estimate (14 Dec): same bar as TG-COVER
BACKOUT_MAX = 0.05   # ESTIMATE (14 Dec), Andy to set. First live read 16 Nov-7 Dec: 12 of 175 (6.9%)
BACKOUT_LAG_DAYS = 7  # a booking week counts once it ended a week ago (later cancels of its calls are in)
BACKOUT_WEEKS = 4
BACKOUT_MIN_BOOKINGS = 20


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
    unknown = [c for c in window(calls, day - dt.timedelta(days=14), day)
               if ads_math.outcome_class(c.get("outcome")) == "unknown"]
    if unknown:
        flags.append(f"SH-UNKNOWN: {len(unknown)} past calls in 14d have no outcome; mark them")
    if rate is not None and rate < swarm.SHOW_GOAL:
        flags.append(f"SH-RATE: 7d show rate {rate:.0%} under 60%")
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
    joint = swarm.joint_card(inp["date"], cpbc, rate)
    if joint and hold:
        # Review 14 Dec: the joint card reads tracker CPBC; on untrusted data it is held like every other move.
        held.append({"rule": "SW-JOINT", "key": joint["key"], "held_because": hold})
    elif joint:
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
        "show_rate_7d": None if rate is None else round(rate, 4), "decided_7d": n7,
        "show_rate_prior_7d": None if prior is None else round(prior, 4),
        "cancel_rate_7d": None if cancel is None else round(cancel, 4),
        "backed_out_rate_4w": bk["rate"] if bk["ok"] else None, "backed_out": bk,
        "joint_ok": swarm.joint_ok(cpbc, rate), "ads_cpbc_7d": cpbc,
        "per_set_14d": {k: {"decided": len(decided([{"outcome": o} for o in v])),
                            "show_rate": ads_math.show_rate(v)} for k, v in sorted(per_set.items())},
        "truth_gate": tg, "held": held, "data_first": truth_gate.data_first("show-head", hold, held),
        "unknown_share_14d": round(unknown_share, 4),
        "set_attribution_14d": round(set_share, 4),
        "hq_cards": cards, "must_answer": [str(c["gid"]) for c in inp.get("inbound", [])],
        "run_card": f"[Show run {inp['date']}]", "flags": flags,
        "research_required": swarm.stuck("show-head", inp.get("kpi_history", []), inp.get("changes", []), inp["date"]),
        "memory_pages": [swarm.MEMORY["show-head"], swarm.MEMORY["shared"]],
        **swarm.onboarding("show-head"),
        "card_allowed": andy, "card_question": "[Show head] Approve this show-rate fix?" if andy else None,
    }


def main(argv):
    if len(argv) < 3 or argv[1] != "check":
        print(__doc__.split("Usage:")[1].strip())
        return 2
    with open(argv[2]) as f:
        out = json.dumps(decide(json.load(f)), indent=1)
    if len(argv) > 3:
        with open(argv[3], "w") as f:
            f.write(out + "\n")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

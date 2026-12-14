#!/usr/bin/env python3
"""Show head rule engine: the daily show-rate agent acts only on what this file decides (Andy 14 Dec 2026: build the
other heads; Ads and Show "have to work together to get cost per booked call under 250 while keeping show rate above
60%"). Show rate is the tracker's (per-booking Call Outcome), counted by ads_math.show_rate (SHOW rule SR-1).

  SH-RATE     show rate on calls dated in the 7 days before the run date (decided calls only; cancelled and unknown
              left out), plus the 7 days before that for the trend.
  SH-SET      an ad set with 5+ decided calls in the last 14 days and show rate under 50% = a [Show→Ads] card: judge
              that set on cost per showed call, not CPBC alone.
  SH-UNKNOWN  past calls with no outcome are listed for marking (never counted as no-shows).
  SH-ANDY     one proposal card to Andy only when the 7-day show rate is under 60% on 10+ decided calls and no
              Show head card is pending. The head never messages leads or changes reminders itself.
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

SET_MIN_DECIDED = 5
SET_FLOOR = 0.50
ANDY_MIN_DECIDED = 10


def window(calls, start, end):
    """Calls with start <= call_date < end."""
    return [c for c in calls if start <= dt.date.fromisoformat(c["call_date"]) < end]


def decided(calls):
    return [c for c in calls if ads_math.outcome_class(c.get("outcome")) in ("showed", "noshow")]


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
    for name, outs in sorted(per_set.items()):
        n = len(decided([{"outcome": o} for o in outs]))
        r = ads_math.show_rate(outs)
        if name != "unknown" and n >= SET_MIN_DECIDED and r is not None and r < SET_FLOOR:
            key = f"show-{name}-{week}"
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

    cpbc = inp.get("ads_cpbc_7d")
    joint = swarm.joint_card(inp["date"], cpbc, rate)
    if joint:
        wanted.append(joint)
    cards = swarm.new_cards(wanted, inp.get("open_cards", []))
    n7 = len(decided(last7))
    andy = (rate is not None and rate < swarm.SHOW_GOAL and n7 >= ANDY_MIN_DECIDED
            and not inp.get("pending_card"))
    return {
        "date": inp["date"], "head": "show-head", "inputs_stamp": inp.get("_stamp"),
        "show_rate_7d": None if rate is None else round(rate, 4), "decided_7d": n7,
        "show_rate_prior_7d": None if prior is None else round(prior, 4),
        "joint_ok": swarm.joint_ok(cpbc, rate), "ads_cpbc_7d": cpbc,
        "per_set_14d": {k: {"decided": len(decided([{"outcome": o} for o in v])),
                            "show_rate": ads_math.show_rate(v)} for k, v in sorted(per_set.items())},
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

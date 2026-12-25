#!/usr/bin/env python3
"""Close head rule engine: the daily close-rate agent acts only on what this file decides (coordinator brief 14 Dec
2026: close rate is the biggest cash-ROAS lever, ~6-7% now; 14% roughly doubles ROAS; Goals Board target 20%).
Evidence behind each rule: close-rate deep dive 9 Dec, closer ranking 9 Dec, Callix rubric 9 Dec, Dec closable read
10 Dec, close model 11 Dec (Slite TqOE5IJ19cmWUV, wHkZGoi410V6wz).

  CH-PAID     a call is "paid" only from payments (Callix list_payments / Whop / Stripe): net high-ticket cash of
              PAID_MIN ($2K) or more by that prospect after the call. Callix call stage never counts (late payers stay
              no_close; avatar audit 3 Dec).
  CH-RATE     close rate on held calls dated in the WINDOW days before the run date, overall, per closer and per lead
              tier ("clean" = none of the 4 red flags of close-model-dec11, "flagged" = any, "ungraded" = no grade), plus the 30 days before.
  CH-GRADE    shared grade (review 14 Dec): cash per booked call (cash from calls in the window / booked calls in the
              window) and cash per held call; implied cash ROAS = show x close x cash per deal / CPBC, now and at the
              14% and 20% marks.
  CH-VOLUME   (SW-VOLKPI, Andy 19 Dec: "less calls at higher close rate does not always equal higher cash") the main
              KPI is cash_30d = cash from held calls dated in the WINDOW (goal swarm.CASH_GOAL), then showed_30d = held
              calls in the window. close_rate_30d stays as explanation. SW-STUCK judges cash_30d on the windows ending
              2 and 1 days ago plus today's.
  CH-COVER    recorded share of held calls per closer (14 days). A closer under COVER_MIN with 3+ held calls = a
              [Close→Data] card: those calls are invisible to grading (Jay's notetaker missed 83 meetings).
  CH-NEAR     near-miss = closable (showed, trading fit, money stated before price; timing is an objection, CH-CLOSABLE), unpaid, call within
              NEAR_DAYS, not marked final no, and the person paid no $2K+ on any call (unpaid_fit). Listed with its stopper. Re-close messages
              are never sent by the head: they go in the sales team's 9:55 AM ET reminder (CH-REMIND).
  CH-LEVERS   per closer, on closable calls in the window (20+, SW-SAMPLE): rate of each lever from the deep dive and Dec read:
              objection isolated, pitch tied to discovery, link or deposit live on the call, decider on the call, and
              shown written agreement on $20K+/mo operator calls. A lever under LEVER_MIN = a coaching DRAFT for the
              morning ask (Andy/Louis decide what reaches the closer; nothing is said on a closer's behalf).
  CH-RUBRIC   Callix "Closer behaviours before payment (v1)" / pre-price framework score averaged per closer (graded
              calls only); under RUBRIC_MIN on 20+ graded calls joins that closer's coaching draft.
  CH-DECIDER  decider absent on 30%+ of closable unpaid calls (20+) = a [Close→Show] card: confirm the decider
              attends at confirmation (Show owns pre-call messages).
  CH-FIT      qualified share (graded held calls with no red flag) under the 70% KPI on 30+ held calls = a [Close→Ads] card.
  CH-DECIDE   open decisions 7+ days old = MORNING ASK lines (the $1K deposit was decided 19 Dec: rule RIF-DEPOSIT).
  CH-INPUT    every call must say showed (true/false) and every call with cash of $2K+ must carry a payment_id
              (Callix / Whop / Stripe); otherwise check() refuses the input (audit 14 Dec: a missing field inflated
              held calls; a hand-typed cash number is not a payment). Kept with the stamped inputs as a second check.
  CH-TRUTH    calls come from the n8n builder's stamped "close" record (truth layer, hook H4: data_head.py fetch close,
              data_head.py inputs with context, then check). The head adds judgment only: "grades" {call_id: ledger
              keys} and "rubric_score" {call_id: 0-100} are merged into the calls here; a grade for a call_id not in
              the record is skipped, and builder fields (BUILDER_CALL_KEYS) in a grade are ignored, so the builder
              always wins (only a builder closer of "unknown" may be named by the head, from the calendar host).
  CH-REPRATE  (dreaming 246, 17 Dec) rep_rates(): per-closer close/PIF rate over every held call by unique person,
              never a graded subset; text always states "x of N people".
  CH-MATCH    (AH-TRUTH, 14 Dec) a held call whose payment lookup is missing (cash None) or whose prospect didn't
              match Callix (prospect_matched false) is UNKNOWN, not unpaid: it is left out of the close rate and the
              near-miss list (a payer must never get a re-close draft). Over UNMATCHED_MAX of 30d held calls unknown,
              or builder cash freshness not "verified", or truth_gate blocked (TG-HEALTH, TG-FRESH) = no card to Andy.
  CH-PARTIAL  coaching drafts only for a closer with recorded_share >= COVER_MIN (14d); CH-FIT counts recorded calls
              only and needs overall recorded share >= COVER_MIN. Otherwise the item is held and the [Close→Data]
              cover card carries the gap.
  CH-RULES    (Andy 19 Dec: "remove more humans from the loop ... we have to share the changes with the sales team and
              make sure we keep them accountable") rule_checks(): every rule in "Sales rules in force" (inp["rules"],
              from /mnt/project-files/sales/rules-in-force/rules.json) is checked on every held call dated on or after
              its start. Per closer: checked (held calls with a grade for the rule), ungraded, applied (trigger quoted),
              run (closer did it, quoted), missed (applied, not run; listed with quote + [mm:ss]), deposits_taken and
              deposit_dollars (ONLY when the grade says money went on a card AND the builder record holds a payment for
              that call, each payment id once; a transcript claim with no record is claimed_no_record), malformed
              (a grade the code can't read: counted, never a crash), applied_calls in date order (kill number),
              money_call_booked, cash_from_applied (volume first). A trigger or run with no quote does not count
              (unquoted). Counts are facts, never coaching and never a rate grade (SW-SAMPLE untouched).
  CH-RULES-AUDIENCE  rules_in_force is dry_run and audience "operations" in code (Andy 21 Dec: "not put in sales
              team, but just put it into operations for us"): per-closer counts go to Andy (Asana) and #operations
              (hidden from the sales team), never #sales-team or the 8 AM brief / 8:20 scorecard / 10 AM sheet. A rule past its review date = a MORNING ASK with its kill number (R5).
  CH-SEND     sends_allowed is always false: the Close head never messages leads or clients and never sends coaching
              or commitments to closers itself (hook H2 blocks send tools in close-head runs).
  CH-REMIND   (Andy 24 Dec 2026: "in the future just automate a reminder to sales team channel at 9:55 ET") re-close
              texts never ask Andy or Louis for a yes: each near-miss in reminder_queue becomes a row in the n8n table
              sales_followup_reminders, posted to #sales-team Mon-Fri 9:55 AM ET by n8n xou9RgprQYiIc1Ge; the closer
              sends it. Nothing is queued while the data is held (a payer must never be on the list; CH-TRACK keeps each one until paid, no or dated). Price, terms and
              who we take on still go to Andy or Louis. card_allowed is always false (replaces CH-ANDY).
  CH-TRACK    (Andy 24 Dec 2026, card "Make all five": "tracks each unpaid lead until they pay, say no or have a date")
              track() reads the whole reminder table, newest row per lead, and says who is paid, who said no, who has a
              date ahead and who needs a next step (posted on an earlier day, past due, blocked, cancelled, or stopped
              with no reason). Nobody ages out: reminder_queue also holds every unpaid fit call older than NEAR_DAYS. A
              "stopped" note must hold "paid" + the payment id, or "no: <their words>". Leads with a warning sign come after the clean ones; their next step is the partner on a
              call. Fathom-keyed rows are unpaid leads; the rest (missed or moved demos) are counted apart. The run card
              carries the printed "Unpaid leads:" line (hook H2).
  SW-*        joint cards, answers, run card, research, memory, onboarding, projections: swarm.py.

Usage: close_head.py check <inputs.json> [verdict.json]
       close_head.py track <reminder-rows.json> <YYYY-MM-DD> [flagged-lead-keys.json]
"""
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import swarm  # noqa: E402
import truth_gate  # noqa: E402

PAID_MIN = 2000.0
WINDOW = 30
NEAR_DAYS = 21
COVER_DAYS = 14
COVER_MIN = 0.90
LEVER_MIN = 0.80  # estimate (no measured base): review after 30 days of grading against cash (HR tunes)
LEVER_N = swarm.MIN_SAMPLE["close_closer_calls"]  # SW-SAMPLE (was 5 until 19 Dec)
RUBRIC_MIN = 50.0  # estimate (no measured base): review after 30 days of grading against cash (HR tunes)
DECIDER_MAX = 0.30
FIT_MIN_HELD = swarm.MIN_SAMPLE["close_fit_held"]  # SW-SAMPLE (was 10 until 19 Dec)
DECIDE_DAYS = 7
MARKS = (0.14, 0.20)
RECLOSE_RATE = 0.10  # estimate: share of near-misses a dated re-close turns into cash; no measured base yet
UNMATCHED_MAX = 0.10  # estimate (14 Dec)
LEVERS = ("objection_isolated", "pitch_tied_to_discovery", "link_live", "decider_on_call")
OPERATOR_LEVER = "shown_agreement"  # only on $20K+/mo operator calls
# Fields the n8n builder owns in each call of the stamped close record (CH-TRUTH): a grade can never change these.
BUILDER_CALL_KEYS = frozenset({"call_id", "call_date", "showed", "closer", "recorded", "callix_call_id", "cash",
                               "payment_id", "payment_ids", "followup_recorded", "prospect_matched", "rubric_score",
                               "recorded_via", "fathom_recording_id", "payer"})  # CR-FATHOM (16 Dec): Fathom-only calls count


def merge_judgment(inp):
    """CH-TRUTH: calls with the head's grades and rubric scores merged by call_id (a new list; the input is unchanged)."""
    calls = inp.get("calls", [])
    grades, rubric = inp.get("grades") or {}, inp.get("rubric_score") or {}
    if not grades and not rubric:
        return calls
    # A ledger grade for a call no longer in the record (aged past 60 days, tracker edit) is skipped, not an error.
    out = []
    for c in calls:
        m = dict(c)
        g = grades.get(c.get("call_id")) or {}
        # builder fields always win: a ledger file repeats call_id/call_date/closer/showed, those keys are ignored;
        # the one exception is closer on a call the builder could not attribute (no matched recording -> "unknown"),
        # which the head may fill from the calendar host (CH-COVER needs a name to count missed recordings).
        m.update({k: v for k, v in g.items() if k not in BUILDER_CALL_KEYS})
        if c.get("closer") in (None, "", "unknown") and isinstance(g.get("closer"), str) and g["closer"].strip():
            m["closer"] = g["closer"].strip()
        if c.get("call_id") in rubric:
            m["rubric_score"] = rubric[c["call_id"]]
        out.append(m)
    return out


def d(s):
    return dt.date.fromisoformat(s)


def in_window(c, start, end):
    return start <= d(c["call_date"]) < end


def is_paid(c):
    return float(c.get("cash") or 0.0) >= PAID_MIN


def matched(c):
    """CH-MATCH: the payment lookup ran and the prospect matched; otherwise paid/unpaid is unknown."""
    return c.get("cash") is not None and c.get("prospect_matched") is not False


def validate(calls):
    """CH-INPUT: problems that make the input unusable; [] = ok."""
    probs = []
    for i, c in enumerate(calls):
        if not isinstance(c.get("showed"), bool):
            probs.append(f"call {c.get('call_id', i)}: 'showed' must be true or false")
        if float(c.get("cash") or 0.0) >= PAID_MIN and not c.get("payment_id"):
            probs.append(f"call {c.get('call_id', i)}: cash ${float(c['cash']):,.0f} has no payment_id")
    return probs


def held(calls):
    return [c for c in calls if c.get("showed") is True]


def rate(calls):
    h = [c for c in held(calls) if matched(c)]
    return None if not h else round(sum(is_paid(c) for c in h) / len(h), 4)


def rep_rates(calls):
    """CH-REPRATE (dreaming 246; Andy 16 Dec: "I don't think Jay's close rate is higher than mine and Louis's."):
    close and PIF rate per closer over EVERY held call, counted by unique person (person_id, else prospect_id, else
    call_id), never a graded or rubric subset. A person counts once per closer; closed = any held call of theirs paid
    ($2K+); pif = any paid call marked pif. unknown = people whose every held call has no payment lookup (CH-MATCH);
    they stay in the denominator and are named in text, so a rate never hides its base."""
    people = {}
    for c in held(calls):
        who = c.get("person_id") or c.get("prospect_id") or c.get("call_id")
        p = people.setdefault(c.get("closer") or "unknown", {}).setdefault(who, {"paid": False, "pif": False,
                                                                                 "known": False})
        p["paid"] |= is_paid(c)
        p["pif"] |= bool(is_paid(c) and c.get("pif"))
        p["known"] |= matched(c)
    out = {}
    for closer, ps in sorted(people.items()):
        n = len(ps)
        closed = sum(p["paid"] for p in ps.values())
        pif = sum(p["pif"] for p in ps.values())
        unknown = sum(not p["known"] and not p["paid"] for p in ps.values())
        text = f"{round(100 * closed / n)}% ({closed} of {n} people, all held calls)"
        if unknown:
            text += f"; {unknown} with no payment lookup"
        out[closer] = {"held_people": n, "closed": closed, "pif": pif, "unknown": unknown,
                       "close_rate": round(closed / n, 4), "pif_rate": round(pif / n, 4), "text": text}
    return out


def tier(c):
    if c.get("red_flags") is None:
        return "ungraded"
    return "flagged" if c.get("red_flags") else "clean"


def closable(c):
    """CH-CLOSABLE (dreaming 239; Andy 15 Dec: "'want to start later' does not mean they're not closable, that's an
    objection"): held + fit + able to pay. Timing, partner and trust are objections (the stopper), never
    disqualifiers, so wants_now is not read here."""
    return bool(c.get("showed") is True and c.get("fit") and c.get("money_stated"))


def unpaid_fit(c):
    """CH-NEAR / CH-TRACK: belongs on the re-close list. "payer" (builder) = this person paid $2K+ on any call; a record
    without it can't rule out a payment on a later call, so a followed-up call stays off."""
    return closable(c) and matched(c) and not is_paid(c) and not c.get("final_no") \
        and not c.get("payer", c.get("followup_recorded"))


def stopper(c):
    if float(c.get("cash") or 0.0) > 0:  # on the list = under PAID_MIN
        return f"deposit ${float(c['cash']):,.0f} paid, balance open"
    return c.get("stopper") or "unknown"


def by(calls, key):
    out = {}
    for c in calls:
        out.setdefault(key(c), []).append(c)
    return dict(sorted(out.items()))


def implied_roas(show, close, cash_per_deal, cpbc):
    if not show or close is None or not cash_per_deal or not cpbc:
        return None
    return round(show * close * cash_per_deal / cpbc, 2)


def projection_reclose(n, cash_per_deal):
    deals = n * RECLOSE_RATE
    basis = ""
    if cash_per_deal is None:
        cash_per_deal = swarm.KPIS["close-head"]["cash_per_deal"][0]
        basis = f"; no deal in {WINDOW} days, so cash per deal is the ${cash_per_deal:,.0f} goal"
    return {"metric": "cash from near-misses", "short": f"+{deals:.1f} deals / ~${deals * cash_per_deal:,.0f} in 7 days",
            "long": f"+{deals * 1.5:.1f} deals / ~${deals * 1.5 * cash_per_deal:,.0f} in 30 days", "horizon_days": 30,
            "confidence": "low",
            "because": f"{n} closable calls said yes to the fit but never paid; a dated re-close usually recovers some "
                       f"(estimate {RECLOSE_RATE:.0%}, no measured base yet){basis}"}


def projection_coach(closer, now, because, held_30d):
    lift = 0.02
    return {"metric": f"close rate ({closer})", "short": f"{now}; close rate flat in 7 days (coaching lag)",
            "long": f"+{lift:.0%} close rate over 30 days (~{held_30d * lift:.1f} more deals)", "horizon_days": 30,
            "confidence": "low",
            "because": because}


def cash_of(calls):
    return round(sum(float(c.get("cash") or 0.0) for c in held(calls)), 2)


def cash_history(calls, day, back=(2, 1)):
    """CH-VOLUME: cash from held calls in the WINDOW-day windows ending `k` days before `day`, oldest first."""
    return [cash_of([c for c in calls if in_window(c, day - dt.timedelta(days=WINDOW + k), day - dt.timedelta(days=k))])
            for k in back]


RULES_AUDIENCE = "operations"  # CH-RULES-AUDIENCE: Andy 21 Dec "not put in sales team, but just put it into operations for us"
RULE_COUNTS = ("checked", "ungraded", "malformed", "applied", "run", "missed", "unquoted", "deposits_taken",
               "deposit_dollars", "claimed_no_record", "money_call_booked", "cash_from_applied")


def _quoted(g, key):
    q = g.get(key)
    return isinstance(q, str) and bool(q.strip())


def _num(x):
    """A grade number or 0.0; anything that is not a plain number (e.g. "$1,000") is 0.0, never a crash."""
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else 0.0


def _rule_ok(r):
    try:
        d(r["start"])
        return isinstance(r.get("id"), str) and bool(r["id"])
    except (KeyError, TypeError, ValueError):
        return False


def rule_checks(calls, rules, day):
    """CH-RULES: per rule, per closer counts on held calls dated start..day (inclusive), plus the misses list and the
    applied calls in date order (the kill number reads the first N). A deposit is TAKEN only when the grade says money
    went on a card on the call AND the builder's record holds a payment for that call (payment_ids, truth layer); the
    amount is the transcript's, each payment id counts once. A grade the code can't read is "malformed", never a crash."""
    out, bad_rules = {}, []
    for r in rules or []:
        if not isinstance(r, dict) or not _rule_ok(r):
            bad_rules.append(str(r.get("id") if isinstance(r, dict) else r)[:40])
            continue
        rid, start = r["id"], d(r["start"])
        per, misses, applied_calls, used_pay = {}, [], [], set()
        for c in sorted(held(calls), key=lambda x: (x["call_date"], str(x.get("call_id")))):
            cd = d(c["call_date"])
            if cd < start or cd > day:
                continue
            row = per.setdefault(c.get("closer") or "unknown", {k: 0 for k in RULE_COUNTS})
            g = ((c.get("rules") or {}).get(rid)) if isinstance(c.get("rules"), dict) else None
            if g is None:
                row["ungraded"] += 1
                continue
            if not isinstance(g, dict) or not isinstance(g.get("triggered"), bool):
                row["malformed"] += 1
                continue
            row["checked"] += 1
            if not g["triggered"]:
                continue
            if not _quoted(g, "trigger_quote"):
                row["unquoted"] += 1
                continue
            row["applied"] += 1
            row["cash_from_applied"] += _num(c.get("cash"))
            did = g.get("run") is True and _quoted(g, "run_quote")
            if g.get("run") is True and not did:
                row["unquoted"] += 1
            if did:
                row["run"] += 1
            else:
                row["missed"] += 1
                misses.append({"rule": rid, "call_id": c.get("call_id"), "call_date": c["call_date"],
                               "closer": c.get("closer") or "unknown", "trigger_quote": g.get("trigger_quote"),
                               "trigger_ts": g.get("trigger_ts"), "what_happened": g.get("note")})
            claimed = g.get("deposit_claimed") is True or _num(g.get("deposit_cash")) > 0
            pays = [p for p in (c.get("payment_ids") or ([c["payment_id"]] if c.get("payment_id") else []))
                    if isinstance(p, str) and p not in used_pay]
            took = claimed and bool(pays)
            if took:
                used_pay.add(pays[0])
                row["deposits_taken"] += 1
                row["deposit_dollars"] += _num(g.get("deposit_cash"))
            elif claimed:
                row["claimed_no_record"] += 1
            if g.get("money_call") is True:
                row["money_call_booked"] += 1
            applied_calls.append({"call_date": c["call_date"], "call_id": c.get("call_id"), "run": did, "deposit": took})
        total = {k: sum(v[k] for v in per.values()) for k in RULE_COUNTS}
        for v in list(per.values()) + [total]:
            v["deposit_dollars"] = round(v["deposit_dollars"], 2)
            v["cash_from_applied"] = round(v["cash_from_applied"], 2)
        review = r.get("review") if isinstance(r.get("review"), dict) else {}
        try:
            due = bool(review.get("date")) and day >= d(review["date"])
        except (TypeError, ValueError):
            due = False
        misses.sort(key=lambda m: m["call_date"], reverse=True)
        out[rid] = {"name": r.get("name"), "start": r["start"], "per_closer": dict(sorted(per.items())), "total": total,
                    "misses": misses, "applied_calls": applied_calls, "review_due": due, "review": review}
    return {"dry_run": True, "audience": RULES_AUDIENCE, "rules": out, "bad_rules": bad_rules}

def decide(inp):
    day = d(inp["date"])
    calls = merge_judgment(inp)
    probs = validate(calls)
    if probs:
        raise ValueError("CH-INPUT: " + "; ".join(probs[:10]))
    win = [c for c in calls if in_window(c, day - dt.timedelta(days=WINDOW), day)]
    prev = [c for c in calls if in_window(c, day - dt.timedelta(days=2 * WINDOW), day - dt.timedelta(days=WINDOW))]
    cover = [c for c in calls if in_window(c, day - dt.timedelta(days=COVER_DAYS), day)]
    hw = held(win)
    close = rate(win)
    flags, wanted, coaching, asks, moves = [], [], {}, [], []
    week = swarm.week_key(inp["date"])

    # CH-GRADE
    cash = sum(float(c.get("cash") or 0.0) for c in hw)
    deals = sum(is_paid(c) for c in hw)
    booked = inp.get("booked_30d")
    show = inp.get("show_rate_30d")
    cpd = (cash / deals) if deals else inp.get("cash_per_deal_fallback")
    grade = {"cash_window": round(cash, 2), "deals": deals, "held": len(hw), "booked": booked,
             "cash_per_booked_call": round(cash / booked, 2) if booked else None,
             "cash_per_held_call": round(cash / len(hw), 2) if hw else None,
             "cash_per_deal": None if cpd is None else round(cpd, 2),
             "implied_roas_now": implied_roas(show, close, cpd, inp.get("cpbc_30d")),
             "implied_roas_at": {f"{m:.0%}": implied_roas(show, m, cpd, inp.get("cpbc_30d")) for m in MARKS}}

    # CH-COVER
    coverage = {}
    for name, cs in by(held(cover), lambda c: c.get("closer") or "unknown").items():
        share = sum(bool(c.get("recorded")) for c in cs) / len(cs)
        coverage[name] = {"held": len(cs), "recorded_share": round(share, 4)}
        if name == "unknown":  # no recording and no calendar host named: not a closer, so a flag, not a card
            if cs:
                flags.append(f"CH-COVER: {len(cs)} held calls (14d) have no recording and no closer; name the calendar "
                             "host as a grade {call_id: {\"closer\": ...}} so missed recordings count against a closer")
            continue
        if len(cs) >= 3 and share < COVER_MIN:
            key = f"cover-{name.lower()}-{week}"
            wanted.append({"key": key, "section": "joint", "from": "close-head", "to": "data-head",
                           "name": swarm.card_name("close-head", "data-head", key,
                                                   f"{name}: {share:.0%} of {len(cs)} held calls recorded (14d); "
                                                   "fix capture so these calls can be graded")})

    # CH-NEAR
    near = []
    for c in calls:
        age = (day - d(c["call_date"])).days
        if 0 <= age <= NEAR_DAYS and unpaid_fit(c):
            near.append({"call_id": c.get("call_id"), "call_date": c["call_date"], "closer": c.get("closer"),
                         "stopper": stopper(c), "followup_dated": bool(c.get("followup_dated"))})
    # CH-TRACK: an unpaid good-fit call of any age goes on the list, not only the last NEAR_DAYS (18 were lost, 24 Dec)
    older = [{"call_id": c.get("call_id"), "call_date": c["call_date"], "closer": c.get("closer"), "stopper": stopper(c)}
             for c in calls if (day - d(c["call_date"])).days > NEAR_DAYS and unpaid_fit(c)]
    near.sort(key=lambda x: x["call_date"], reverse=True)
    older.sort(key=lambda x: x["call_date"], reverse=True)
    if near:
        moves.append({"move": "re-close drafts", "gated": False, "n": len(near),
                      "projection": projection_reclose(len(near), cpd)})

    # CH-LEVERS + CH-RUBRIC (coaching drafts, never sent by the head)
    levers, first = {}, {}  # first: a closer's first weak spot = (rate now, why) for the forecast
    evidence = "{} separated buyers from non-buyers in the 9 Dec deep dive and 10 Dec read"
    for name, cs in by([c for c in hw if closable(c)], lambda c: c.get("closer") or "unknown").items():
        row = {"closable": len(cs)}
        for lv in LEVERS:
            seen = [c for c in cs if c.get(lv) is not None]
            row[lv] = None if not seen else round(sum(bool(c[lv]) for c in seen) / len(seen), 4)
            if len(seen) >= LEVER_N and row[lv] < LEVER_MIN:
                coaching.setdefault(name, []).append(f"{lv} {row[lv]:.0%} on {len(seen)} closable calls")
                first.setdefault(name, (f"{row[lv]:.0%} lever rate", evidence.format(lv)))
        ops = [c for c in cs if c.get("operator_20k") and c.get(OPERATOR_LEVER) is not None]
        row[OPERATOR_LEVER] = None if not ops else round(sum(bool(c[OPERATOR_LEVER]) for c in ops) / len(ops), 4)
        if len(ops) >= LEVER_N and row[OPERATOR_LEVER] < LEVER_MIN:  # SW-SAMPLE (was any 1 call)
            coaching.setdefault(name, []).append(f"{OPERATOR_LEVER} {row[OPERATOR_LEVER]:.0%} on {len(ops)} $20K+ operator calls")
            first.setdefault(name, (f"{row[OPERATOR_LEVER]:.0%} lever rate", evidence.format(OPERATOR_LEVER)))
        levers[name] = row
    rubric = {}
    for name, cs in by(hw, lambda c: c.get("closer") or "unknown").items():
        g = [float(c["rubric_score"]) for c in cs if c.get("rubric_score") is not None]
        rubric[name] = {"graded": len(g), "avg": round(sum(g) / len(g), 1) if g else None}
        if len(g) >= LEVER_N and sum(g) / len(g) < RUBRIC_MIN:
            coaching.setdefault(name, []).append(f"pre-price rubric avg {sum(g) / len(g):.0f}/100 on {len(g)} calls")
            first.setdefault(name, (f"pre-price score {sum(g) / len(g):.0f}/100",
                                    f"the score is under {RUBRIC_MIN:.0f}/100; the lift is an estimate, no measured base yet"))
    held_moves = []
    for name in list(coaching):
        cov = coverage.get(name)
        if cov is None or cov["recorded_share"] < COVER_MIN:
            why = (f"only {cov['recorded_share']:.0%} of {cov['held']} held calls recorded (14d); coaching on a partial "
                   "sample") if cov else "no 14d recording coverage for this closer; coaching on an unknown sample"
            held_moves.append({"rule": "CH-PARTIAL", "closer": name, "held_because": [why]})
            del coaching[name]
    for name, items in sorted(coaching.items()):
        held_n = len([c for c in hw if (c.get("closer") or "unknown") == name])
        asks.append(f"Coaching draft for {name} (Andy or Louis decides if and how it reaches them): " + "; ".join(items))
        moves.append({"move": f"coaching draft {name}", "gated": True,
                      "projection": projection_coach(name, *first[name], held_n)})

    # CH-DECIDER
    lost = [c for c in hw if matched(c) and closable(c) and not is_paid(c) and c.get("decider_on_call") is not None]
    absent = [c for c in lost if not c["decider_on_call"]]
    if len(lost) >= swarm.MIN_SAMPLE["close_decider_lost"] and len(absent) / len(lost) >= DECIDER_MAX:
        key = f"decider-{week}"
        wanted.append({"key": key, "section": "show-head", "from": "close-head", "to": "show-head",
                       "name": swarm.card_name("close-head", "show-head", key,
                                               f"decider absent on {len(absent)}/{len(lost)} closable unpaid calls (30d); "
                                               "confirm the decider attends at confirmation")})

    # CH-FIT
    qualified = None
    rec = [c for c in hw if c.get("recorded")]
    rec_share = len(rec) / len(hw) if hw else 0.0
    graded = [c for c in rec if tier(c) != "ungraded"]
    if graded:
        qualified = round(sum(tier(c) == "clean" for c in graded) / len(graded), 4)
        if len(graded) >= FIT_MIN_HELD and qualified < swarm.KPIS["close-head"]["qualified_share"][0] \
                and rec_share < COVER_MIN:
            held_moves.append({"rule": "CH-PARTIAL", "closer": "all",
                               "held_because": [f"CH-FIT on {rec_share:.0%} recorded held calls (need {COVER_MIN:.0%})"]})
        elif len(graded) >= FIT_MIN_HELD and qualified < swarm.KPIS["close-head"]["qualified_share"][0]:
            key = f"fit-{week}"
            wanted.append({"key": key, "section": "ads-head", "from": "close-head", "to": "ads-head",
                           "name": swarm.card_name("close-head", "ads-head", key,
                                                   f"only {qualified:.0%} of {len(graded)} graded held calls had no red flag (goal "
                                                   "70%); which ads bring flagged leads?")})

    # CH-DECIDE
    for od in inp.get("open_decisions", []):
        if (day - d(od["since"])).days >= DECIDE_DAYS:
            asks.append(f"Decision open since {od['since']}: {od['what']} (owner {od.get('owner', 'Andy+Louis')})")

    # CH-RULES (dry run, Andy only)
    rif = rule_checks(calls, inp.get("rules"), day)
    if rif["bad_rules"]:
        flags.append(f"CH-RULES: rules skipped, unreadable id/start: {', '.join(rif['bad_rules'])}")
    for rid, rr in rif["rules"].items():
        if rr["review_due"]:
            asks.append(f"Rule review due ({rid}, since {rr['start']}): kill number {rr['review'].get('kill_number')}; "
                        f"applied {rr['total']['applied']}, run {rr['total']['run']}, deposits {rr['total']['deposits_taken']}")
    cash_30d = cash_of(win)
    if cash_30d < swarm.CASH_GOAL:
        flags.append(f"CH-VOLUME: ${cash_30d:,.0f} cash from {len(hw)} held calls in {WINDOW}d, goal ${swarm.CASH_GOAL:,.0f}")
    if close is None:
        flags.append("CH-RATE: no held calls in the window")
    elif close < swarm.KPIS["close-head"]["close_rate_held"][0]:
        flags.append(f"CH-RATE: {WINDOW}d close rate {close:.1%} by payments, under 20% (explanation only; graded on cash)")
    unknown_pay = [c for c in hw if c.get("cash") is None]
    if unknown_pay:
        flags.append(f"CH-PAID: {len(unknown_pay)} held calls have no payment lookup; check list_payments before trusting the rate")

    tg = truth_gate.gate(inp, truth_gate.HEAD_CHECKS["close"])
    unmatched = [c for c in hw if not matched(c)]
    unmatched_share = len(unmatched) / len(hw) if hw else 0.0
    hold = list(tg["reasons"])
    if (inp.get("freshness") or {}).get("cash") != "verified":
        hold.append(f"CH-MATCH: builder cash is {(inp.get('freshness') or {}).get('cash', 'missing')}, not verified")
    if unmatched_share > UNMATCHED_MAX:
        hold.append(f"CH-MATCH: {len(unmatched)} of {len(hw)} held calls (30d) have no payment match")
    if (near or older) and hold:
        held_moves.append({"rule": "CH-REMIND", "held_because": hold})
    if hold:  # review 14 Dec: hand-offs to other heads (fit, decider) are moves too; only Data-bound cards go out
        for card in [w for w in wanted if w.get("to") != "data-head"]:
            wanted.remove(card)
            held_moves.append({"rule": "CH-HANDOFF", "key": card["key"], "held_because": hold})
    if unmatched:
        flags.append(f"CH-MATCH: {len(unmatched)} held calls (30d) left out of the close rate (payment unknown)")
    wanted += truth_gate.data_card("close-head", inp["date"], hold, held_moves, [], swarm.week_key, swarm.card_name)
    cards = swarm.new_cards(wanted, inp.get("open_cards", []))
    if held_moves:
        flags.append(f"CH-TRUTH: {len(held_moves)} move(s) held until the data is verified; handed to the Data head")
    return {
        "date": inp["date"], "head": "close-head", "inputs_stamp": inp.get("_stamp"),
        "cash_30d": cash_30d, "cash_prior_30d": cash_of(prev), "showed_30d": len(hw), "showed_prior_30d": len(held(prev)),
        "close_rate_30d": close, "close_rate_prior_30d": rate(prev), "held_30d": len(hw),
        "close_by_closer": {k: {"held": len(held(v)), "close": rate(v)} for k, v in by(win, lambda c: c.get("closer") or "unknown").items()},
        "close_by_tier": {k: {"held": len(held(v)), "close": rate(v)} for k, v in by(win, tier).items()},
        "qualified_share": qualified, "grade": grade, "coverage_14d": coverage, "levers": levers, "rubric": rubric,
        "truth_gate": tg, "held": held_moves, "unmatched_30d": len(unmatched),
        "data_first": truth_gate.data_first("close-head", hold, held_moves),
        "near_misses": near, "reminder_queue": [] if hold else near + older, "rules_in_force": rif, "moves": moves, "morning_asks": asks, "sends_allowed": False,
        "hq_cards": cards, "must_answer": [str(c["gid"]) for c in inp.get("inbound", [])],
        "run_card": f"[Close run {inp['date']}]", "flags": flags,
        "research_required": swarm.stuck("close-head", cash_history(calls, day), inp.get("changes", []), inp["date"],
                                         current=cash_30d),
        "memory_pages": [swarm.MEMORY["close-head"], swarm.MEMORY["shared"]],
        **swarm.onboarding("close-head"),
        "card_allowed": False, "card_question": None,
    }


def lead_key(row):
    """One lead per Fathom call, as the 9:55 AM reminder counts them."""
    m = re.search(r"fathom\.video/calls/(\d+)", str(row.get("call_url") or "")) \
        or re.match(r"fathom-(\d+)$", str(row.get("lead_key") or "").strip(), re.I)
    return "fathom-" + m.group(1) if m else str(row.get("lead_key") or "").strip()


def deposit_only(note):
    """CH-PAID on a "paid" note: the first amount is under PAID_MIN, or it says deposit with no amount."""
    if note.startswith("paid in full"):
        return False
    m = re.search(r"\$\s?(\d[\d,]*(?:\.\d+)?)(k\b)?", note)
    if not m:
        return "deposit" in note
    return float(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1) < PAID_MIN


SILENCE = re.compile(
    r"\bghost|\bsilen(?:t|ce)\b|\bwent (?:quiet|cold|dark)\b|\bno[- ]show|\bmoney until\b"
    r"|\bunre(?:sponsive|achable)\b|\bleft (?:\w+ )?on read\b|\bignor(?:ed|es|ing)\b|\bno (?:word|reaction)\b"
    r"|^(?:reply|answer|response)\b(?!(?: was)?:? ?\")|\bstopped (?:reply|answer|respond)"
    r"|\b(?:no|never|(?<!do )not|(?:did|does|has|have|is|was|wo|ca)n'?t) (?:\w+ ){0,2}"
    r"(?:repl|answer|respon(?!sib)|pick\w* up|hear\w* back|(?:call|text|wrote|get|got)\w* back)")


def said_no(note):
    """CH-TRACK: a "no: <their words>" note, with no silence wording outside the quoted words."""
    m = re.match(r"no:\s*(\S.{4,}|(?:stop|nah|nope|pass)\W*$)", re.sub("[\u201c\u201d]", '"', note).replace("\u2019", "'"))
    return bool(m) and not SILENCE.search(re.sub(r'"[^"]*"', '""', m.group(1)))


def lead_state(row, today):
    """CH-TRACK: (state, why) of a lead's deciding row; state is paid, no, dated or next."""
    st, note = str(row.get("status") or "").strip().lower(), str(row.get("note") or "").strip().lower()
    if st == "stopped":  # silence is not a no, and "paid" needs its payment
        if re.match(r"paid\b", note) and re.search(r"\b(?:pay|pi|ch|py)_\w{6}|\bx57\w{8}|payment_id\s*\w{6}|\brow \d", note):
            if deposit_only(note):
                return "next", 'deposit paid, balance open: no sales text, add a "cancelled" row with note "call YYYY-MM-DD"'
            return "paid", ""
        if said_no(note):
            return "no", ""
        return "next", 'stopped without proof: note "paid: <payment id>" or "no: <their words>"'
    call = re.match(r"call (\d{4}-\d{2}-\d{2})", note)
    if call and call.group(1) >= today:
        return "dated", "call " + call.group(1)
    due = str(row.get("due_date") or "")
    dated = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", due))
    if st == "queued" and dated and due >= today:
        return "dated", due
    if st == "posted" and str(row.get("posted_on") or "") >= today:
        return "dated", "text went to the closer today"
    return "next", {"posted": "text was posted, no answer recorded", "queued": "its date has passed"}.get(st, st or "no status")


def track(rows, today, flagged=()):
    """CH-TRACK: every tracked lead once, with a state; "next" lists clean leads first, then oldest row first."""
    newest, final, unproved = {}, {}, {}
    # a call_id row with no link and a later row with the Fathom link are one lead
    link = {str(r.get("lead_key") or "").strip(): lead_key(r) for r in rows
            if str(r.get("lead_key") or "").strip() and lead_key(r).startswith("fathom-")}
    for r in rows:
        k = link.get(lead_key(r), lead_key(r))
        if not k or "zztest" in (str(r.get("lead_key")) + str(r.get("who"))).lower():  # a test row can carry a call link
            continue
        if str(r.get("status") or "").strip().lower() == "stopped":
            stops = final if lead_state(r, today)[0] in ("paid", "no") else unproved
            if k not in stops or int(r["id"]) > int(stops[k]["id"]):
                stops[k] = r  # a proven paid or no is final
        if k not in newest or int(r["id"]) > int(newest[k]["id"]):
            newest[k] = r
    flagged = {link.get(k, k) for k in flagged}
    leads = []
    for k, r in newest.items():
        if k in unproved and str(r.get("status") or "").strip().lower() == "queued":
            r = unproved[k]  # the 9:55 AM reminder never posts a lead with a stopped row, so this text has no date
        state, why = lead_state(final.get(k, r), today)
        leads.append({"lead_key": k, "state": state, "why": why, "flagged": k in flagged, "row": int(newest[k]["id"]),
                      "unpaid_lead": bool(re.match(r"fathom-|[0-9a-f]{12}$", k))})  # hex = call_id, no recording
    mine = [x for x in leads if x["unpaid_lead"]]
    n = {s: sum(x["state"] == s for x in mine) for s in ("paid", "no", "dated", "next")}
    line = (f"Unpaid leads: {len(mine)} tracked, {n['paid']} paid, {n['no']} said no, {n['dated'] + n['next']} open: "
            f"{n['dated']} have a text or call dated, {n['next']} need a next step")
    todo = sorted((x for x in leads if x["state"] == "next"), key=lambda x: (not x["unpaid_lead"], x["flagged"], x["row"]))
    return {"line": line, "counts": n, "next": todo, "other_rows": len(leads) - len(mine), "leads": leads}


def main(argv):
    if len(argv) in (4, 5) and argv[1] == "track":
        with open(argv[2]) as f:
            rows = json.load(f)
        flagged = []
        if len(argv) == 5:
            with open(argv[4]) as f:
                flagged = json.load(f)
        t = track(rows["rows"] if isinstance(rows, dict) else rows, d(argv[3]).isoformat(), flagged)
        print(t["line"])
        for x in t["next"]:
            print(f"  {x['lead_key']} (row {x['row']}{', partner first' if x['flagged'] else ''}): {x['why']}")
        print(f"Other rows (missed or moved demos): {t['other_rows']}")
        return 0
    if len(argv) < 3 or argv[1] != "check":
        print(__doc__.split("Usage:")[1].strip())
        return 2
    with open(argv[2]) as f:
        try:
            out = json.dumps(decide(json.load(f)), indent=1)
        except ValueError as e:
            print(e)
            return 1
    if len(argv) > 3:
        with open(argv[3], "w") as f:
            f.write(out + "\n")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

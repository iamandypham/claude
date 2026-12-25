#!/usr/bin/env python3
"""Ads head rule engine: the daily CPBC agent acts only on what this file decides (Andy 14 Dec 2026: "Write all of
it into code so that it actually has to follow it."). Ad Rules v1 (binding, Andy 22 Nov) plus his later rulings.

  AH-R5-700      (R5) any ad or set at $700+ spend with 0 bookings (14-day or lifetime window) = pause.
  AH-R5-QUALITY  (R5) 4+ held calls with 0 qualified = pause.
  AH-R7-TEST     (R5/R7) a test is judged at $1,500 spend or 5 bookings: CPBC over $576 = pause;
                 5+ bookings by $1,500 plus one $5K+ show = graduate (hand-off); 3-4 bookings at $1,500 = one
                 extension to $2,100 (hand-off), over $2,100 without graduating = pause.
  AH-R5-SCALE    (R5) a scale set over $576 CPBC on the trailing 14 days = step down 20% (budget move, so a
                 change-day hand-off); the 3rd straight read over = pause.
  AH-AUTO-700    STANDING RULE (Andy 14 Dec 01:52Z: "auto pausing at $700 with no booking as long as its verified and
                 attribution is correct"): an AH-R5-700 breach is paused WITHOUT a card when every check passes:
                 tracker synced under 26h ago; Meta read today says ACTIVE and gives the spend; tracker bookings 0
                 AND Callix bookings 0 for that id in the same window (Callix count present); every unknown-source
                 booking in the window traced (landing URL / Callix journey) and none to this id; the ad's url_tags
                 checked correct by a Meta GET; not on the exceptions list (decisions.md); attribution healthy (no
                 SPEND10, UNKNOWN20, MISSING or HEALTH flag). Any day, change days included. Each pause is read back,
                 logged and posted with its undo. Any check failing = the normal card (or hand-off on change days).
  AH-FATIGUE     an ad in a scale set with 7d frequency 3+ or 7d CPBC at 1.5x+ its 30d CPBC (3+ bookings in 30d) =
                 fatigue swap hand-off (a fresh concept replaces it in the same set). A swap is not a test, so R10
                 allows it (Jeremy 14 Dec: keep R10, keep refreshing creative).
  AH-SCALE-UP    (offense, review 14 Dec; massive action 14 Dec SW-ACT-SCALE) a set with 5+ bookings in 14 days, 14d CPBC
                 at or under $250 and a $5K+ show = propose +30% (house cap 30%/day, ads_math.raise_ok) every run while its
                 3-day CPBC (cpbc_3d, when given) also holds at or under $250; one step per 24h from the last applied
                 raise (last_raise_date); none 23 Dec-1 Jan (swarm.scale_step). A tap-gated budget hand-off, held by
                 AH-TRUTH like any cut. No $5K+ show source (DH-5K) = AH-SCALE-BLOCKED-5K flag, no step.
                 Builder could not read Meta budget changes (last_raise_read false) = AH-SCALE-BLOCKED-READ flag, no step.
  AH-RANK        every row with 14d cash gets cash ROAS and cost per $5K+ show; the verdict ranks rows by cash ROAS
                 (Andy's rule: judge on cash and $5K+ shows, not CPBC alone).
  AH-TEST-VELOCITY under 5 new creatives launched in the last 7 days = hand the change day a test pack (inside R10 the
                 hand-off is a question for Andy).
  AH-R7-5K       a test with 5+ bookings at CPBC under $576 but no $5K+ show yet = flagged for the change day
                 (no rule yet says graduate or pause; Andy to rule).
  AH-R10         (R10) 14 Dec-1 Jan tests are paused: a live test is a hand-off question, never a card
                 (open conflict: tests ran 10 Dec; Andy has not ruled).
  AH-APPROACH    $450-699 spend with 0 bookings = watch (no action).
  AH-ACCOUNT     account CPBC = tracker spend / tracker bookings, one number (CPBC-ALL); the tracker decides,
                 Callix only cross-checks (R1). Over $576 = alarm.
  AH-VERIFY-*    Callix vs tracker: SPEND10 / CPBC10 (gap over 10%), CASH (unlinked payment or Callix cash
                 above tracker cash), UNKNOWN20 (unknown-source bookings over 20%), HEALTH (new warning).
                 A flag never changes the headline: it stays the tracker number.
  AH-ALARM-LEADS 2 of the last 3 days under 5 Meta leads; AH-ALARM-LEADS-DROP the last 3 days under half the 3 days
                 before (needs 6 days of leads_daily). Leads here = the builder's count of Meta-sourced tracker rows by lead
                 date. Andy 15 Dec ("why is the ads head not doing anything about the no leads"): the alarm used to be a
                 flag only, so the run said it and moved on. Now it is its own card, verdict.alarm_card, allowed whatever
                 holds the pause card (AH-TRUTH, R10, Mon/Thu, a pending pause card): a lead drop is a question for Andy,
                 never a Meta change. One a day; none while an earlier alarm card is unanswered (input alarm_pending).
                 It also hands the change day a "diagnose" line.
  AH-MONTHU      (R6) Mon/Thu are change days: the head only reads, writes hand-offs and its scoreboard row;
                 no card, no pause (the 8:47 AM ET change-day task owns the day).
  SW-*           Swarm HQ run card, answers to HQ cards, KPIs, cash ROAS, stuck/research and Slite memory: swarm.py.
  AH-DATA        (Data head, Andy 14 Dec: "make sure all decisions are being made on correct inputs") inputs must be the
                 n8n builder's stamped record (data_head.py inputs: "_stamp" = sha256 of its numbers_json) with
                 freshness spend, bookings and Meta status "verified"; otherwise AH-DATA-UNVERIFIED is flagged and no
                 auto-pause runs (breaches go on the normal card). The verdict carries inputs_stamp for hook H4.
  AH-TRUTH       (truth_gate.py, Andy 14 Dec 03:43Z: "if the tracker is missing half the bookings, they should never be
                 making decisions on that") no card, pause, auto-pause or data-based change-day hand-off while the
                 sources disagree (TG-HEALTH, TG-FRESH, TG-COVER, TG-ACCOUNT, TG-UNKNOWN); when they agree, a row
                 still moves only if its own tracker and Callix booking counts agree (TG-ROW). Blocked moves go to
                 "held" with reasons and one [Ads→Data] reconcile card per week; nothing goes to Andy.
  AH-DATA-BOOKID (audit 14 Dec: SCALE tracker 8 vs Callix 33 bookings 14d drove pause cards on sets Callix put at
                 $174-$244 CPBC) a set/ad whose tracker 14d bookings are under 70% of Callix's (Callix 3+), or 3+ under
                 at $500+ 14d spend, is "conflicted": no pause, step-down, raise, extension, graduation or fatigue swap
                 on it; it is listed in book_conflicts with both numbers (on the card if there is one) and the Data head
                 finds which count is right (DH-BOOK-ID).
  AH-ONECARD     at most one card a day, only for a pause breach, never while a card is pending; the card text
                 and its pause targets come from here, and a pause runs only for those ids after Andy's tap.

  AH-VOLUME   (SW-VOLKPI, Andy 19 Dec: "always optimize for total output volume, not % vanity metrics") the verdict's
              "volume" block is what the head is graded on: cash_7d (tracker, house cash rule), then showed_7d
              (builder input "showed_7d"; missing = None + flag for the Data head), then bookings_7d (tracker).
              CPBC stays in "account" as context. SW-STUCK judges cash_7d on this head's earlier runs' inputs.
Usage:
  ads_head.py check <inputs.json> [verdict.json]   print (and write) the verdict
  ads_head.py gate <verdict.json> card|pause|alarm|budget [target_id ...]   exit 0 only if allowed
"""
import datetime as dt
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import swarm  # noqa: E402
import truth_gate  # noqa: E402

RUNS_DIR = "/mnt/project-files/ads/ads-head/runs"
KILL_ZERO = 700.0
APPROACH_FROM = 450.0
TEST_JUDGE_SPEND = swarm.MIN_SAMPLE["ads_test_spend"]
TEST_JUDGE_BOOKINGS = swarm.MIN_SAMPLE["ads_test_bookings"]
TEST_EXTENSION = 2100.0
CAP = 576.0
BREAK_EVEN = 454.0
Q4_LINE = 400.0
TARGET = 250.0
SCALE_UP_BOOKINGS = swarm.MIN_SAMPLE["ads_scale_bookings"]  # SW-SAMPLE (was 5 until 19 Dec, Jeremy)
TESTS_PER_WEEK = 5
QUALITY_HELD = 4
SCALE_OFF_READS = 3
GAP = 0.10
UNKNOWN_SHARE = 0.20
LEADS_MIN = 5
LEADS_DROP = 0.5
ALARM_QUESTION = "[Ads head] Meta leads are falling. Start a lead-drop check today?"
ALARM_OPTIONS = ["Start the check now", "Watch one more day", "Known cause, leave it"]
R10_FROM, R10_TO = dt.date(2026, 12, 14), dt.date(2027, 1, 1)
CHANGE_DAYS = (0, 3)  # Monday, Thursday


def cpbc(spend, bookings):
    return math.inf if bookings <= 0 else spend / bookings


def band(value):
    if value <= TARGET:
        return "target"
    if value < Q4_LINE:
        return "under-q4-line"
    if value <= BREAK_EVEN:
        return "under-break-even"
    return "under-cap" if value <= CAP else "over-cap"


def gap(a, b):
    if a == b:
        return 0.0
    if not a or math.isinf(a) or math.isinf(b):
        return math.inf
    return abs(b - a) / abs(a)


BOOK_ID_SHARE = 0.70
BOOK_ID_GAP = 2
BOOK_ID_SPEND = 500.0


def book_conflict(row):
    """AH-DATA-BOOKID: tracker and Callix disagree on this id's 14d bookings."""
    cx, bk = row.get("callix_bookings_14d"), row.get("bookings_14d", 0) or 0
    if cx is None:
        return False
    return (cx >= 3 and bk < BOOK_ID_SHARE * cx) or (cx - bk > BOOK_ID_GAP and (row.get("spend_14d") or 0) >= BOOK_ID_SPEND)


def zero_booking_breach(row):
    for window in ("14d", "life"):
        spend, bk = row.get("spend_" + window), row.get("bookings_" + window)
        if spend is not None and bk is not None and bk == 0 and spend >= KILL_ZERO:
            return window, spend
    return None


ATTRIBUTION_FLAGS = {"AH-DATA-BOOKID", "AH-VERIFY-SPEND10", "AH-VERIFY-UNKNOWN20", "AH-VERIFY-MISSING", "AH-VERIFY-HEALTH"}


SYNC_MAX_H = 26
FATIGUE_FREQ = 3.0
FATIGUE_DRIFT = 1.5


def lead_alarm(leads):
    """AH-ALARM-LEADS: (rule, why) or None. leads = Meta leads per day, oldest first."""
    leads = [int(n) for n in leads or []]
    last3, prior = leads[-3:], leads[-6:-3]
    shown = ", ".join(map(str, last3))
    if sum(1 for n in last3 if n < LEADS_MIN) >= 2:
        return "AH-ALARM-LEADS", f"2 of the last 3 days under {LEADS_MIN} Meta leads ({shown})"
    if len(prior) == 3 and sum(prior) > 0 and sum(last3) < LEADS_DROP * sum(prior):
        return "AH-ALARM-LEADS-DROP", (f"Meta leads {sum(last3)} in the last 3 days vs {sum(prior)} in the 3 before "
                                       f"({', '.join(map(str, prior))} then {shown})")
    return None


def data_verified(inp):
    """AH-DATA: stamped by the n8n builder and fresh (spend <26h, bookings <6h, Meta read this run)."""
    fresh = inp.get("freshness") or {}
    return bool(inp.get("_stamp")) and all(fresh.get(k) == "verified" for k in truth_gate.FRESH_KEYS)


def auto_700_ok(row, date, attribution_ok, inp):
    """AH-AUTO-700 gate: (ok, reason). Every check must pass; otherwise the breach goes on the normal card."""
    z = zero_booking_breach(row)
    if not z:
        return False, "no $700/0 breach"
    window = z[0]
    if not data_verified(inp):
        return False, "inputs not stamped by the n8n builder or not fresh (AH-DATA-UNVERIFIED)"
    synced = inp.get("tracker", {}).get("synced_hours_ago")
    if synced is None or synced >= SYNC_MAX_H:
        return False, "tracker sync older than 26h or unknown"
    if not inp.get("unknown_traced") or row.get("unknown_matches", 0):
        return False, "unknown-source bookings not all traced, or one traces to this id"
    if row.get("url_tags_ok") is not True:
        return False, "url_tags not checked correct by a Meta GET"
    if str(row["id"]) in {str(x) for x in inp.get("exceptions", [])}:
        return False, "on the exceptions list (decisions.md)"
    if row.get("meta_read") != date or row.get("meta_status") != "ACTIVE":
        return False, "no live Meta read today showing ACTIVE"
    if row.get("callix_bookings_" + window) is None:
        return False, "no Callix booking count for this id"
    if row.get("callix_bookings_" + window) != 0:
        return False, f"Callix shows {row['callix_bookings_' + window]} booking(s); tracker says 0"
    if not attribution_ok:
        return False, "attribution flags open (spend, unknown source, missing Callix or health)"
    return True, f"Meta ACTIVE today, ${z[1]:,.0f} spend, 0 bookings in tracker and Callix ({window}), attribution OK"


# AH-TRUTH: the booking window each data-based rule reads (TG-ROW checks tracker vs Callix on it).
DATA_RULES = {"AH-R5-700": None, "AH-R5-QUALITY": "14d", "AH-R7-TEST": "life", "AH-R7-5K": "life",
              "AH-R5-SCALE": "14d", "AH-SCALE-UP": "14d", "AH-FATIGUE": "30d"}


def truth_filter(inp, rows, breaches, auto, handoff):
    """AH-TRUTH: move blocked items out of breaches / auto / handoff into held. Returns (gate, held)."""
    tg = truth_gate.gate(inp)
    by_id = {str(r["id"]): r for r in rows}
    held = []

    def why_held(item):
        if item.get("rule") not in DATA_RULES:
            return None
        if tg["blocked"]:
            return tg["reasons"]
        row = by_id.get(item["id"], {})
        window = DATA_RULES[item["rule"]]
        if window is None:
            z = zero_booking_breach(row)
            window = z[0] if z else "14d"
        ok, why = truth_gate.row_ok(row, window, strict=item["rule"] == "AH-R5-700")
        return None if ok else [why]

    for bucket in (breaches, auto, handoff):
        for item in list(bucket):
            why = why_held(item)
            if why:
                bucket.remove(item)
                held.append(dict(item, held_because=why))
    # Review 14 Dec: no other ask (AH-R10 etc.) may put a held id, or an ad of a held set, in front of Andy.
    held_ids = {str(h["id"]) for h in held}
    for bucket in (breaches, auto, handoff):
        for item in list(bucket):
            sid = str(by_id.get(str(item.get("id")), {}).get("set_id") or item.get("set_id") or "")
            if str(item.get("id")) in held_ids or sid in held_ids:
                bucket.remove(item)
                held.append(dict(item, held_because=["TG-ROW: id or its set is held this run"]))
    return tg, held


def judge_test(row):
    """Return (rule, action, why) for a test row, or None."""
    spend, bk = row.get("spend_life", 0.0), row.get("bookings_life", 0)
    if spend < TEST_JUDGE_SPEND and bk < TEST_JUDGE_BOOKINGS:
        return None
    if bk >= TEST_JUDGE_BOOKINGS and row.get("five_k_shows", 0) >= 1 and cpbc(spend, bk) <= CAP:
        return ("AH-R7-TEST", "graduate", f"{bk} bookings at ${spend:,.0f} with a $5K+ show")
    if bk >= TEST_JUDGE_BOOKINGS and cpbc(spend, bk) <= CAP and not row.get("five_k_shows", 0):
        return ("AH-R7-5K", "ask", f"{bk} bookings at ${spend:,.0f}, CPBC under $576, no $5K+ show yet")
    if 3 <= bk <= 4 and spend <= TEST_EXTENSION:
        return ("AH-R7-TEST", "extend", f"{bk} bookings at ${spend:,.0f}: one extension to $2,100")
    if cpbc(spend, bk) > CAP:
        return ("AH-R7-TEST", "pause", f"CPBC ${cpbc(spend, bk):,.0f} over $576 at ${spend:,.0f}")
    if bk < TEST_JUDGE_BOOKINGS and spend > TEST_EXTENSION:
        return ("AH-R7-TEST", "pause", f"{bk} bookings at ${spend:,.0f}: past the $2,100 extension")
    return None


def decide(inp):
    inp = dict(inp, **{k: {n: x for n, x in (inp.get(k) or {}).items() if x is not None} for k in ("tracker", "callix")})
    day = dt.date.fromisoformat(inp["date"])
    change_day = day.weekday() in CHANGE_DAYS
    r10 = R10_FROM <= day <= R10_TO
    breaches, handoff, approaching, flags, conflicts = [], [], [], [], []

    def add(rule, row, action, why):
        item = {"rule": rule, "id": str(row["id"]), "name": row.get("name", ""), "action": action, "why": why}
        if rule != "AH-R10" and book_conflict(row):  # AH-DATA-BOOKID: no id-level move on a conflicted count
            conflicts.append(dict(item, rule="AH-DATA-BOOKID", blocked_rule=rule, blocked_action=action,
                                  tracker_bookings_14d=row.get("bookings_14d", 0),
                                  callix_bookings_14d=row.get("callix_bookings_14d")))
        (breaches if action == "pause" else handoff).append(item)  # truth_filter / AH-DATA-BOOKID below move held ones

    blocked_raise_read = []  # AH-SCALE-BLOCKED-READ: builder could not read Meta budget changes (DH-RAISE)
    blocked_5k = []  # SW-ACT-SCALE: proven-CPBC sets with no $5K+ show recorded (DH-5K: tracker col Q blank)
    rows = [dict(r, kind="set") for r in inp.get("sets", [])] + [dict(r, kind="ad") for r in inp.get("ads", [])]
    for row in rows:
        if row.get("status", "ACTIVE") != "ACTIVE":
            continue
        z = zero_booking_breach(row)
        if z:
            add("AH-R5-700", row, "pause", f"${z[1]:,.0f} spend, no booking ({z[0]})")
            continue
        if row.get("held_calls", 0) >= QUALITY_HELD and row.get("qualified", 0) == 0:
            add("AH-R5-QUALITY", row, "pause", f"{row['held_calls']} held calls, 0 qualified")
            continue
        if row["kind"] == "ad" and row.get("role") == "scale":
            f7, c7, c30 = row.get("frequency_7d"), row.get("cpbc_7d"), row.get("cpbc_30d")
            if c7 is None:  # the builder's null = 0 bookings in 7d: the cost so far is the spend
                c7 = row.get("spend_7d")
            tired = (f7 is not None and f7 >= FATIGUE_FREQ) or (
                c7 is not None and c30 and row.get("bookings_30d", 0) >= 3 and c7 >= FATIGUE_DRIFT * c30)
            if tired:
                add("AH-FATIGUE", row, "fatigue_swap", f"frequency {f7} / 7d CPBC {row.get('cpbc_7d')} on "
                    f"${row.get('spend_7d') or 0:,.0f} vs 30d {c30}: swap in a fresh "
                    "concept (allowed inside R10)")
                handoff[-1]["projection"] = swarm.projection("fatigue_swap", row)
        if row.get("role") == "test":
            if r10 and row["kind"] == "set":
                add("AH-R10", row, "ask", "test live inside the 14 Dec-1 Jan test pause; Andy to rule")
            j = judge_test(row)
            if j:
                add(j[0], row, j[1], j[2])
                continue
        if row["kind"] == "set" and row.get("role") != "test":
            step = swarm.scale_step(row, day, row.get("daily_budget"))  # SW-ACT-SCALE: +30% every run while it holds
            if step:
                add("AH-SCALE-UP", row, "raise_30", step["because"] + ": +30% (house cap 30%/day)")
                handoff[-1]["projection"] = swarm.projection("raise_30", row)
                if step.get("new_budget"):
                    handoff[-1]["new_budget"] = step["new_budget"]
                continue
            if (row.get("bookings_14d", 0) >= SCALE_UP_BOOKINGS
                    and cpbc(row.get("spend_14d", 0.0), row.get("bookings_14d", 0)) <= TARGET):
                if not (row.get("five_k_shows_14d", row.get("five_k_shows", 0)) or 0):
                    blocked_5k.append(str(row["id"]))
                if row.get("last_raise_read") is False:
                    blocked_raise_read.append(str(row["id"]))
                continue  # proven but held (no $5K+ show, 3-day CPBC over $250, raised <24h ago, Christmas): no step
        if row.get("role") == "scale" and row["kind"] == "set":
            bk = row.get("bookings_14d", 0)
            c = cpbc(row.get("spend_14d") or 0.0, max(bk, 1))  # 0 bookings: the cost so far is the spend
            if c > CAP:
                reads = row.get("reads_over", 0) + 1
                if reads >= SCALE_OFF_READS:
                    add("AH-R5-SCALE", row, "pause", f"14d CPBC ${c:,.0f} over $576 on {bk} booked, read {reads} in a row")
                else:
                    add("AH-R5-SCALE", row, "step_down_20", f"14d CPBC ${c:,.0f} over $576 on {bk} booked, read {reads}")
                continue
        for window in ("14d", "life"):
            spend, bk = row.get("spend_" + window), row.get("bookings_" + window)
            if spend is not None and bk == 0 and APPROACH_FROM <= spend < KILL_ZERO:
                approaching.append({"rule": "AH-APPROACH", "id": str(row["id"]), "name": row.get("name", ""),
                                    "spend": spend, "window": window})
                break

    ranking = []
    for row in rows:
        if row.get("status", "ACTIVE") == "ACTIVE" and row.get("cash_14d") is not None and row.get("spend_14d"):
            shows = row.get("five_k_shows_14d", row.get("five_k_shows", 0))
            ranking.append({"id": str(row["id"]), "name": row.get("name", ""), "kind": row["kind"],
                            "cash_roas_14d": round(row["cash_14d"] / row["spend_14d"], 2),
                            "cost_per_5k_show": None if not shows else round(row["spend_14d"] / shows, 2)})
    ranking.sort(key=lambda r: -r["cash_roas_14d"])
    tests_7d = inp.get("tests_launched_7d")
    if tests_7d is not None and tests_7d < TESTS_PER_WEEK:
        handoff.append({"rule": "AH-TEST-VELOCITY", "id": "", "name": "test pack",
                        "action": "ask" if r10 else "test_pack",
                        "projection": swarm.projection("test_pack", n=TESTS_PER_WEEK - tests_7d),
                        "why": f"{tests_7d} new creatives in 7 days, goal {TESTS_PER_WEEK}+"
                               + ("; tests are paused 14 Dec-1 Jan (R10): Andy to rule" if r10 else "")})

    t, c = inp.get("tracker", {}), inp.get("callix", {})
    account = cpbc(t.get("spend_7d", 0.0), t.get("bookings_7d", 0))
    if account > CAP and t.get("spend_7d"):
        flags.append("AH-ACCOUNT: 7d CPBC over $576")
    if c:
        c_cpbc = cpbc(c.get("spend_7d", 0.0), c.get("unique_bookers_7d", 0))
        if gap(t.get("spend_7d", 0.0), c.get("spend_7d", 0.0)) > GAP:
            flags.append("AH-VERIFY-SPEND10: Callix spend differs from tracker by over 10%")
        if "unique_bookers_7d" not in c:
            flags.append("AH-VERIFY-MISSING: no booking count from Callix; numbers unverified")
        elif gap(account, c_cpbc) > GAP:
            flags.append("AH-VERIFY-CPBC10: Callix CPBC differs from tracker by over 10%")
        if c.get("unlinked_payments", 0) > 0 or c.get("cash_7d", 0.0) > t.get("cash_7d", 0.0):
            flags.append("AH-VERIFY-CASH: Callix has cash the tracker lacks or an unlinked payment")
        if c.get("new_health_warnings", 0) > 0:
            flags.append("AH-VERIFY-HEALTH: new Callix health warning")
    else:
        c_cpbc = None
        flags.append("AH-VERIFY-MISSING: no Callix read; numbers unverified")
    if t.get("bookings_7d") and t.get("unknown_bookings_7d", 0) / t["bookings_7d"] > UNKNOWN_SHARE:
        flags.append("AH-VERIFY-UNKNOWN20: over 20% of bookings have no source")
    leads = inp.get("leads_daily") or []
    if len(leads) < 6:
        flags.append(f"AH-VOLUME: {len(leads)} of 6 days in leads_daily, so the lead drop alarm can't run (Data head)")
    alarm = lead_alarm(leads)
    if alarm:
        flags.append(f"{alarm[0]}: {alarm[1]}")
    if conflicts:
        flags.append(f"AH-DATA-BOOKID: {len(conflicts)} decision(s) held, tracker vs Callix bookings disagree per id")
    if not data_verified(inp):
        flags.append("AH-DATA-UNVERIFIED: inputs not the builder's stamped record, or spend/bookings/Meta not fresh")

    attribution_ok = not any(f.split(":")[0] in ATTRIBUTION_FLAGS for f in flags)
    auto = []
    by_id = {str(r["id"]): r for r in rows}
    for b in list(breaches):
        if b["rule"] == "AH-R5-700":
            ok, why = auto_700_ok(by_id[b["id"]], inp["date"], attribution_ok, inp)
            if ok:
                auto.append(dict(b, action="auto_pause", checks=why,
                                 projection=swarm.projection("auto_pause", by_id[b["id"]])))
                breaches.remove(b)
            else:
                b["auto_blocked"] = why
    if blocked_raise_read:
        flags.append(f"AH-SCALE-BLOCKED-READ: scale-up held for {len(blocked_raise_read)} proven set(s): the builder could "
                     "not read Meta budget changes, so the 24h raise guard can't be checked (DH-RAISE); say so on the run card")
    if blocked_5k:
        flags.append(f"AH-SCALE-BLOCKED-5K: scale-up blocked: no $5K+ show source for {len(blocked_5k)} set(s) at <= $250 "
                     "CPBC (tracker col Q blank, DH-5K); say so on the run card")
    tg, held = truth_filter(inp, rows, breaches, auto, handoff)
    booked_ids = {c["id"] for c in conflicts}  # AH-DATA-BOOKID: whatever the gate let through on a conflicted id is held too
    for bucket in (breaches, auto, handoff):
        for item in list(bucket):
            if item["id"] in booked_ids and item.get("rule") != "AH-R10":
                bucket.remove(item)
                held.append(dict(item, held_because=["AH-DATA-BOOKID: tracker vs Callix bookings 14d disagree"]))
    hq_cards = truth_gate.data_card("ads-head", inp["date"], tg["reasons"], held, inp.get("open_cards", []),
                                    swarm.week_key, swarm.card_name)
    if held:
        flags.append(f"AH-TRUTH: {len(held)} move(s) held until tracker and Callix agree; handed to the Data head")
    alarm_card = None
    if alarm:  # AH-ALARM-LEADS: after the truth gate on purpose; a lead drop is never held
        handoff.append({"rule": alarm[0], "id": "", "name": "lead volume", "action": "diagnose", "why": alarm[1]})
        if "alarm_pending" not in inp:
            flags.append("AH-ALARM-LEADS: context.json has no alarm_pending; no new card if an earlier alarm card is unanswered")
        if not inp.get("alarm_pending"):
            alarm_card = {"rule": alarm[0], "question": ALARM_QUESTION, "options": ALARM_OPTIONS, "recommended": 0,
                          "lines": [alarm[1] + f" [{alarm[0]}]",
                                    "No pause or budget change comes from this card; it starts a check of why."]}
    pending = bool(inp.get("pending_card"))
    card_allowed = bool(breaches) and not change_day and not pending
    card = None
    if card_allowed:
        lines = [f"{b['name'] or b['id']} ({b['id']}): {b['why']} [{b['rule']}]" for b in breaches] + [
            f"Held {c['blocked_action'].replace('_', ' ')} on {c['name'] or c['id']} ({c['id']}): tracker {c['tracker_bookings_14d']} vs Callix "
            f"{c['callix_bookings_14d']} bookings 14d; the Data head checks which is right [AH-DATA-BOOKID]"
            for c in conflicts]
        card = {"question": f"[Ads head] Pause {len(breaches)} per Ad Rules v1?",
                "targets": [b["id"] for b in breaches], "lines": lines}
    if change_day:
        handoff += [dict(b, action="pause (change day)") for b in breaches]
    roas = None
    if "spend_mtd" in t:  # SW-CASH: reconcile tracker cash with Callix (and Whop/Stripe) before pace uses it
        cash = swarm.cash_mtd(t.get("cash_mtd", 0.0), (inp.get("callix") or {}).get("cash_mtd"), inp.get("other_cash_mtd"))
        # DH-MONTHCASH: both cash_mtd values are DFY deals closed this month + first purchases from ads (Andy 14 Dec 04:18Z); backend cash is shown, never counted.
        roas = {**swarm.roas_status(cash["cash"], t["spend_mtd"]), "cash": cash,
                "backend_cash_mtd": (inp.get("callix") or {}).get("backend_cash_mtd")}
        if cash["reconcile"] and cash["source"] != "tracker":
            flags.append(f"AH-CASH-RECONCILE: {cash['source']} shows ${cash['gap']:,.0f} more cash than the tracker MTD")
        elif cash["reconcile"]:
            flags.append("AH-CASH-RECONCILE: another source shows 10%+ less cash than the tracker MTD")
    volume = {"cash_7d": t.get("cash_7d"), "showed_7d": inp.get("showed_7d"), "bookings_7d": t.get("bookings_7d"),
              "window": t.get("window"), "source": "tracker (cash: DFY closes + ad first purchases)"}
    for k in ("cash_7d", "showed_7d", "bookings_7d"):
        if volume[k] is None:
            flags.append(f"AH-VOLUME: no {k} in the ads inputs; the builder adds it (Data head), no guess")
    if volume["cash_7d"] is not None and volume["cash_7d"] < swarm.CASH_GOAL_7D:
        flags.append(f"AH-VOLUME: ${volume['cash_7d']:,.0f} cash in 7d vs ${swarm.CASH_GOAL_7D:,.0f} weekly pace")
    hist = inp.get("volume_history")
    if hist is None:  # live builder inputs only (they carry _head); tests pass volume_history
        hist = swarm.volume_history(RUNS_DIR, inp["date"], _run_cash) if inp.get("_head") in ("ads", "ads-head") else []
    research = swarm.stuck("ads-head", hist, inp.get("changes", []), inp["date"],
                           current=volume["cash_7d"])  # SW-STUCK-NOW on cash (AH-VOLUME)
    return {
        "date": inp["date"], "weekday": day.strftime("%a"), "change_day": change_day, "r10_window": r10,
        "card_allowed": card_allowed, "card": card, "alarm_card": alarm_card, "pending_card": pending,
        "head": "ads-head", "run_card": f"[Ads run {inp['date']}]", "inputs_stamp": inp.get("_stamp"),
        "must_answer": [str(c["gid"]) for c in inp.get("inbound", [])],
        "research_required": research, "roas": roas, "memory_pages": [swarm.MEMORY["ads-head"], swarm.MEMORY["shared"]],
        **swarm.onboarding("ads-head"),
        "truth_gate": tg, "held": held, "hq_cards": hq_cards,
        "data_first": truth_gate.data_first("ads-head", tg["reasons"], held),
        "breaches": breaches, "book_conflicts": conflicts, "auto_pause": auto, "handoff": handoff, "ranking": ranking, "approaching": approaching, "flags": flags,
        "volume": volume,
        "account": {"cpbc_7d": None if math.isinf(account) else round(account, 2), "band": band(account),
                    "callix_cpbc_7d": None if c_cpbc is None or math.isinf(c_cpbc) else round(c_cpbc, 2)},
    }


def _run_cash(run_dir):
    """AH-VOLUME: cash_7d of an earlier run, from its verdict volume block, else its stamped inputs' tracker."""
    for name, get in (("verdict.json", lambda v: (v.get("volume") or {}).get("cash_7d")),
                      ("inputs.json", lambda v: (v.get("tracker") or {}).get("cash_7d"))):
        try:
            with open(os.path.join(run_dir, name)) as f:
                val = get(json.load(f))
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return float(val)
    return None


def gate(verdict, action, targets):
    """Return None if allowed, else the reason."""
    if action == "budget":
        return "AH-ONECARD: the Ads head never changes budgets; budget moves are change-day hand-offs"
    if action == "alarm":  # AH-ALARM-LEADS: its own card, whatever holds the pause card; never a Meta change
        return None if verdict.get("alarm_card") else "AH-ALARM-LEADS: today's verdict has no lead alarm card"
    if action not in ("card", "pause"):
        return f"unknown action {action}"
    if (verdict.get("truth_gate") or {}).get("blocked"):
        return "AH-TRUTH: tracker and Callix disagree (" + "; ".join(verdict["truth_gate"]["reasons"]) + "); no move"
    if verdict.get("change_day"):
        return "AH-MONTHU: change day; write the hand-off instead"
    if not verdict.get("card_allowed"):
        return "AH-ONECARD: today's verdict allows no card (no pause breach, or a card is pending)"
    allowed = set((verdict.get("card") or {}).get("targets", []))
    extra = [t for t in targets if str(t) not in allowed]
    if action == "pause" and (not targets or extra):
        return f"AH-ONECARD: pause only the verdict's targets {sorted(allowed)}; not allowed: {extra or 'none given'}"
    return None


def main(argv):
    if len(argv) < 3 or argv[1] not in ("check", "gate"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    with open(argv[2]) as f:
        data = json.load(f)
    if argv[1] == "check":
        out = json.dumps(decide(data), indent=1)
        if len(argv) > 3:
            with open(argv[3], "w") as f:
                f.write(out + "\n")
        print(out)
        return 0
    if len(argv) < 4:
        print("gate needs an action: card, pause, alarm or budget")
        return 2
    reason = gate(data, argv[3], argv[4:])
    print(reason or "allowed")
    return 1 if reason else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

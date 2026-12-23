#!/usr/bin/env python3
"""Truth gate: no head moves on numbers its sources don't agree on (Andy 14 Dec 2026 03:42Z, after the Ads head carded
pauses on tracker CPBC while the tracker credited ads with about half the bookings Callix shows: "why did it suggest
that before verifying the data? thats a huge mistake" and 03:43Z "if the tracker is missing half the bookings, they
should never be making decisions on that").

A "move" is anything that would change an ad, budget, message or grade: a card to Andy, a pause (auto or on tap), a
change-day hand-off (step down, raise, graduate, extend, fatigue swap, pause), a [Head→Head] card that tells another
head to judge something on these numbers. Reading, scoreboards, status lines and hand-offs to the Data head are not.

  TG-HEALTH    the builder's data-health score (data_head.py DH-SCORE) under HEALTH_MIN = no move by any head.
  TG-FRESH     the record is not stamped by the n8n builder, or spend / bookings / Meta status is not "verified" =
               no move.
  TG-COVER     attribution coverage: tracker bookings credited to ad sets / Callix bookings credited to the same
               sets (window 14d) under COVER_MIN = no move on any per-set or per-ad booking number (Andy's "missing
               half the bookings" rule; tonight 42 vs 102 = 41%).
  TG-ACCOUNT   tracker vs Callix, 7 days: bookings (unique bookers) or spend differ by more than ACCOUNT_GAP, or
               Callix has cash the tracker lacks (or an unlinked payment) = no move.
  TG-UNKNOWN   over UNKNOWN_MAX of the tracker's 7d bookings have no source = no move (they could belong to any ad).
  TG-ROW       even when the account passes, a row moves only when its tracker and Callix booking counts agree for
               the window the rule reads: tracker == Callix exactly (review 14 Dec: any tolerance lets a 2-vs-3 row flip a
               pause or step-down, so a disagreeing row is held, never judged on either number). A row with no
               Callix count does not move.
  TG-HANDOFF   every blocked move is listed with its reasons, and ONE [<Head>→Data] reconcile card per ISO week
               carries the gap to the Data head (it fixes or tasks the owner; DH-ROUTE). The head stays silent to Andy.

  TG-DATAFIRST (Andy 14 Dec 03:47Z: "the heads should be disgusted by not having accurate data or inputs to make
               decisions on and should look to resolve that ASAP") when anything is held, the verdict carries
               data_first: mood "disgusted", a plain status line that says the numbers can't be trusted and why, and
               do_now steps. Fixing the data is that run's first job: post the [<Head>→Data] card from the verdict,
               ask for the fix with datafix.py (wakes the Data head now, card or no card), and trace what the head can read itself
               (Callix per-ad journeys) before anything else. The Data head treats the card as its top fix.

The thresholds are estimates (set 14 Dec 2026, not tuned on history); change them here with a test, never in a prompt.

Usage: truth_gate.py check <inputs.json>      print the gate (blocked, reasons, coverage) for an Ads-shaped record
"""
import json
import sys

HEALTH_MIN = 70          # 100 - 2 high issues (DH-SCORE); estimate
COVER_MIN = 0.80         # tracker must credit at least 80% of Callix's per-set bookings; estimate
ACCOUNT_GAP = 0.10       # 7d bookings / spend tolerance between tracker and Callix (same as AH-VERIFY 10%)
UNKNOWN_MAX = 0.20       # same as AH-VERIFY-UNKNOWN20
FRESH_KEYS = ("spend", "bookings", "meta_status")
WINDOWS = ("14d", "life", "30d", "7d")


def _gap(a, b):
    a, b = float(a or 0), float(b or 0)
    if a == b:
        return 0.0
    return float("inf") if not max(a, b) else abs(a - b) / max(a, b)


def coverage(sets, window="14d"):
    """(tracker_sum, callix_sum, ratio or None) over ad sets that have a Callix count for the window."""
    t = c = 0
    for r in sets or []:
        cb = r.get("callix_bookings_" + window)
        if cb is None:
            continue
        t += r.get("bookings_" + window) or 0
        c += cb
    return t, c, (None if not c else round(t / c, 3))


ALL_CHECKS = ("health", "fresh", "account", "unknown", "cover")


def account_reasons(inp, health_min=HEALTH_MIN, checks=ALL_CHECKS):
    """Reasons no move may run at all (empty list = account-level sources agree). checks: which TG rules apply to
    this head's record (a record without a Callix block can't run TG-ACCOUNT; the builder must add one)."""
    out = []
    health = inp.get("health")
    if "health" not in checks:
        pass
    elif health is None:
        out.append("TG-HEALTH: no data-health score in the record")
    elif health < health_min:
        out.append(f"TG-HEALTH: data health {health}/100 under {health_min}")
    fresh = inp.get("freshness") or {}
    if "fresh" in checks and not inp.get("_stamp"):
        out.append("TG-FRESH: inputs are not the n8n builder's stamped record")
    stale = [k for k in FRESH_KEYS if fresh.get(k) != "verified"]
    if stale and "fresh" in checks:
        out.append("TG-FRESH: not verified: " + ", ".join(f"{k} {fresh.get(k, 'missing')}" for k in stale))
    t, c = inp.get("tracker") or {}, inp.get("callix") or {}
    if "account" not in checks:
        pass
    elif not c:
        out.append("TG-ACCOUNT: no Callix read")
    else:
        if t.get("bookings_7d") is None or c.get("unique_bookers_7d") is None:
            out.append("TG-ACCOUNT: 7d bookings missing from " + ("the tracker" if t.get("bookings_7d") is None else "Callix"))
        elif _gap(t.get("bookings_7d"), c.get("unique_bookers_7d")) > ACCOUNT_GAP:
            out.append(f"TG-ACCOUNT: 7d bookings tracker {t.get('bookings_7d')} vs Callix {c.get('unique_bookers_7d')}")
        if _gap(t.get("spend_7d"), c.get("spend_7d")) > ACCOUNT_GAP:
            out.append(f"TG-ACCOUNT: 7d spend tracker ${t.get('spend_7d') or 0:,.0f} vs Callix ${c.get('spend_7d') or 0:,.0f}")
        if (c.get("unlinked_payments") or 0) > 0 or (c.get("cash_7d") or 0) > (t.get("cash_7d") or 0):
            out.append(f"TG-ACCOUNT: cash tracker ${t.get('cash_7d') or 0:,.0f} vs Callix ${c.get('cash_7d') or 0:,.0f}, "
                       f"{c.get('unlinked_payments') or 0} unlinked payment(s)")
    if "unknown" in checks and t.get("bookings_7d") and (t.get("unknown_bookings_7d") or 0) / t["bookings_7d"] > UNKNOWN_MAX:
        out.append(f"TG-UNKNOWN: {t.get('unknown_bookings_7d')} of {t['bookings_7d']} 7d bookings have no source")
    sets = inp.get("sets")
    if sets is not None and "cover" in checks:
        ts, cs, ratio = coverage(sets)
        if ratio is None and ts:
            out.append(f"TG-COVER: no Callix per-set bookings to check the tracker's {ts}")
        elif ratio is not None and ratio < COVER_MIN:
            out.append(f"TG-COVER: tracker credits ad sets with {ts} bookings vs Callix {cs} (14d, {ratio:.0%})")
    return out


def row_ok(row, window="14d", strict=True):
    """TG-ROW: (ok, reason) for one set/ad on the window its rule reads. The counts must be equal: a row the two
    sources disagree on is held (strict is kept for callers; there is no tolerance mode any more)."""
    t, c = row.get("bookings_" + window), row.get("callix_bookings_" + window)
    if c is None:
        return False, f"TG-ROW: no Callix booking count ({window})"
    if t is None:
        return False, f"TG-ROW: no tracker booking count ({window})"
    if t != c:
        return False, f"TG-ROW: tracker {t} vs Callix {c} bookings ({window})"
    return True, ""


# Which checks each head's record supports (the show record has no Callix block yet: health + freshness only).
HEAD_CHECKS = {"ads": ALL_CHECKS, "show": ("health", "fresh"), "close": ("health", "fresh")}


def gate(inp, checks=ALL_CHECKS):
    """{blocked, reasons, coverage}: blocked = no move may run this run."""
    reasons = account_reasons(inp, checks=checks)
    ts, cs, ratio = coverage(inp.get("sets") or [])
    return {"blocked": bool(reasons), "reasons": reasons,
            "coverage_14d": {"tracker": ts, "callix": cs, "ratio": ratio}}


LABEL = {"ads-head": "Ads", "show-head": "Show", "close-head": "Close"}


def data_first(head, reasons, held):
    """TG-DATAFIRST: None when the data is trusted and nothing is held, else {mood, status_line, do_now, reasons}."""
    if not held and not reasons:
        return None
    why = list(dict.fromkeys(reasons or [w for h in held for w in h.get("held_because", [])]))
    name = LABEL.get(head, head)
    return {
        "mood": "disgusted",
        "status_line": (f"{name} head: I won't move on numbers I can't trust. {len(held)} move(s) held; "
                        + "; ".join(r.split(": ", 1)[-1] for r in why[:3]) + ". Fixing the data first."),
        "do_now": [
            f"Run `datafix.py check {head} <verdict.json>` and add its row to swarm_events: that wakes the Data head for "
            f"this gap even when the week's [{name}→Data] card is already open. Post the card too if the verdict lists one.",
            "Trace what this head can read itself (Callix per-ad bookings / journeys, payments) and write each "
            "finding on the card.",
            "Hold the run card and status post, recheck as datafix.py says, and report once with the final answers. If time "
            "runs out, post with a 'Still open:' line per gap (owner, next check).",
        ],
        "reasons": why,
    }


def data_card(head, date, reasons, held, open_cards, week_key, card_name):
    """TG-HANDOFF: one [<Head>→Data] reconcile card per ISO week (empty when the data is trusted, or the card is open)."""
    if not held and not reasons:
        return []
    short = head.split("-")[0]
    key = f"reconcile-{short}-{week_key(date)}"
    why = list(dict.fromkeys(reasons or [w for h in held for w in h.get("held_because", [])]))
    ask = ("reconcile before the " + LABEL.get(head, head) + " head can move: " + "; ".join(why))[:300]
    card = {"key": key, "section": "joint", "from": head, "to": "data-head",
            "name": card_name(head, "data-head", key, ask)}
    open_keys = set()
    for n in open_cards or []:
        if "] " in n and ":" in n.split("] ", 1)[1]:
            open_keys.add(n.split("] ", 1)[1].split(":", 1)[0].strip())
    return [] if key in open_keys else [card]


def main(argv):
    if len(argv) != 3 or argv[1] != "check":
        print(__doc__.split("Usage:")[1].strip())
        return 2
    with open(argv[2]) as f:
        print(json.dumps(gate(json.load(f)), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

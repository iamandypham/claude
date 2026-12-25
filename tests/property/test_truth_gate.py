"""Property tests for the truth gate (house-rules/scripts/truth_gate.py) and AH-TRUTH / SH-TRUTH / CH-MATCH in the heads.
Andy 14 Dec 2026 03:42Z "why did it suggest that before verifying the data?" and 03:43Z "if the tracker is missing half
the bookings, they should never be making decisions on that". Rule ids: TG-HEALTH, TG-FRESH, TG-COVER, TG-ACCOUNT,
TG-UNKNOWN, TG-ROW, TG-HANDOFF, TG-DATAFIRST, AH-TRUTH.

The replay fixture is the live Ads record of 13 Dec 10:39 PM ET that carded pauses of GEO-CA10, GEO-US09R and US09R R1
on tracker CPBC while Callix showed 9, 16 and 14 bookings where the tracker had 1, 5 and 4.
"""
import copy
import datetime as dt
import json
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
import ads_head as ah  # noqa: E402
import show_head as sh  # noqa: E402
import truth_gate as tg  # noqa: E402

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "swarm", "ads-2026-12-13-carded.json")
CARDED = ["120252537331900295", "120252490154920295", "120252490159370295"]  # GEO-CA10, GEO-US09R, US09R R1
FRESH = {"spend": "verified", "bookings": "verified", "cash": "verified", "meta_status": "verified"}


def dec13():
    with open(FIXTURE) as f:
        return json.load(f)


def clean_account(inp):
    """Account-level sources made to agree (health 100, totals equal, no unknowns) - per-set gaps left as they were."""
    inp = copy.deepcopy(inp)
    inp.update(health=100, freshness=dict(FRESH))
    inp["tracker"].update(bookings_7d=43, spend_7d=12451.45, unknown_bookings_7d=0, cash_7d=11500)
    inp["callix"].update(unlinked_payments=0)
    return inp


class Replay(unittest.TestCase):
    def test_dec13_run_cards_nothing(self):
        v = ah.decide(dec13())
        self.assertIsNone(v["card"])
        self.assertFalse(v["card_allowed"] or v["breaches"] or v["auto_pause"])
        held = {h["id"] for h in v["held"]}
        self.assertTrue(set(CARDED) <= held)
        self.assertTrue(v["truth_gate"]["blocked"])
        self.assertEqual(v["truth_gate"]["coverage_14d"], {"tracker": 42, "callix": 102, "ratio": 0.412})
        self.assertIsNotNone(ah.gate(v, "card", []))
        self.assertIsNotNone(ah.gate(v, "pause", CARDED))

    def test_dec13_no_change_day_moves_either(self):
        """Audit 14 Dec: the change-day watchlist got a SCALE step-down and the 3 pauses from tracker per-set numbers."""
        inp = dec13()
        inp["date"] = "2026-12-14"  # Monday change day
        v = ah.decide(inp)
        data_rules = set(ah.DATA_RULES)
        self.assertFalse([h for h in v["handoff"] if h["rule"] in data_rules])
        self.assertIn("120252453499850295", {h["id"] for h in v["held"]})  # SCALE step-down held

    def test_dec13_hands_off_to_data_head_disgusted(self):
        v = ah.decide(dec13())
        self.assertEqual([c["to"] for c in v["hq_cards"]], ["data-head"])
        self.assertTrue(v["hq_cards"][0]["name"].startswith("[Ads→Data] reconcile-ads-"))
        self.assertEqual(v["data_first"]["mood"], "disgusted")
        self.assertTrue(v["data_first"]["do_now"])

    def test_totals_agree_but_per_set_gap_still_blocks(self):
        """Coordinator 14 Dec: account totals agree, per-set credit doesn't (SCALE 8 vs 33): TG-COVER still blocks."""
        v = ah.decide(clean_account(dec13()))
        self.assertTrue(any(r.startswith("TG-COVER") for r in v["truth_gate"]["reasons"]))
        self.assertIsNone(v["card"])
        self.assertTrue(set(CARDED) <= {h["id"] for h in v["held"]})

    def test_coverage_fixed_but_row_gap_blocks_that_row(self):
        """TG-ROW: even with coverage passing, CA10 (tracker 1 vs Callix 9) can't move."""
        inp = clean_account(dec13())
        for r in inp["sets"] + inp["ads"]:
            if r["id"] != CARDED[0] and r.get("callix_bookings_14d") is not None:
                r["bookings_14d"], r["bookings_life"] = r["callix_bookings_14d"], r["callix_bookings_life"]
        v = ah.decide(inp)
        self.assertFalse(v["truth_gate"]["blocked"])
        self.assertIn(CARDED[0], {h["id"] for h in v["held"]})
        self.assertNotIn(CARDED[0], (v["card"] or {}).get("targets", []))

    def test_show_head_dec13_no_card_at_health_25(self):
        inp = {"date": "2026-12-13", "health": 25, "freshness": FRESH, "_stamp": "a" * 64,
               "calls": [{"call_date": "2026-12-%02d" % (6 + i % 7), "outcome": "no-show" if i % 2 else "showed",
                          "set": "NOFILM-T2"} for i in range(40)]}
        self.assertTrue(sh.decide(dict(inp, health=100))["card_allowed"])
        v = sh.decide(inp)
        self.assertFalse(v["card_allowed"])
        self.assertEqual(v["data_first"]["mood"], "disgusted")


row = st.fixed_dictionaries({"id": st.integers(10**14, 10**18).map(str), "role": st.sampled_from(["scale", "test"]),
                             "spend_14d": st.floats(0, 9000), "spend_life": st.floats(0, 9000),
                             "bookings_14d": st.integers(0, 30), "bookings_life": st.integers(0, 30),
                             "callix_bookings_14d": st.integers(0, 40), "callix_bookings_life": st.integers(0, 40),
                             "held_calls": st.integers(0, 8), "qualified": st.integers(0, 8)})


def world(rows, **kw):
    t = sum(r["bookings_14d"] for r in rows)
    base = {"date": "2026-12-15", "health": 100, "freshness": dict(FRESH), "_stamp": "a" * 64, "sets": rows,
            "ads": [], "tracker": {"spend_7d": 1000, "bookings_7d": max(t, 1)},
            "callix": {"spend_7d": 1000, "unique_bookers_7d": max(t, 1)}}
    base.update(kw)
    return base


class Properties(unittest.TestCase):
    @settings(max_examples=150)
    @given(st.lists(row, min_size=1, max_size=8), st.integers(0, 69))
    def test_low_health_never_moves(self, rows, health):
        v = ah.decide(world(rows, health=health))
        self.assertFalse(v["card"] or v["breaches"] or v["auto_pause"])
        self.assertFalse([h for h in v["handoff"] if h["rule"] in ah.DATA_RULES])

    @settings(max_examples=200)
    @given(st.lists(row, min_size=1, max_size=8))
    def test_under_80pct_coverage_never_moves(self, rows):
        t = sum(r["bookings_14d"] for r in rows)
        c = sum(r["callix_bookings_14d"] for r in rows)
        v = ah.decide(world(rows))
        if c and t / c < tg.COVER_MIN:
            self.assertFalse(v["card"] or v["breaches"] or v["auto_pause"])

    @settings(max_examples=200)
    @given(st.lists(row, min_size=1, max_size=8))
    def test_every_moved_row_agrees_with_callix(self, rows):
        v = ah.decide(world(rows))
        by = {r["id"]: r for r in rows}
        for b in v["breaches"] + v["auto_pause"] + [h for h in v["handoff"] if h["rule"] in ah.DATA_RULES]:
            r = by[b["id"]]
            self.assertTrue(tg.row_ok(r, "14d")[0] or tg.row_ok(r, "life")[0], b)

    def test_missing_callix_count_never_moves(self):
        self.assertFalse(tg.row_ok({"bookings_14d": 0})[0])

    def test_data_card_once_per_week(self):
        v = ah.decide(dec13())
        name = v["hq_cards"][0]["name"]
        inp = dec13()
        inp["open_cards"] = [name]
        self.assertEqual(ah.decide(inp)["hq_cards"], [])

    def test_nothing_held_no_data_first(self):
        v = ah.decide(world([{"id": "1", "role": "scale", "spend_14d": 100, "bookings_14d": 2,
                              "callix_bookings_14d": 2}]))
        self.assertIsNone(v["data_first"])
        self.assertEqual(v["hq_cards"], [])



class ReviewFixes(unittest.TestCase):
    """Opus review of PR 62 (14 Dec): no tolerance on a row, strict cash, missing 7d counts, held cross-head cards."""

    @given(st.integers(0, 50), st.integers(0, 50))
    def test_any_row_disagreement_holds(self, a, b):
        self.assertEqual(tg.row_ok({"bookings_14d": a, "callix_bookings_14d": b})[0], a == b)

    def test_two_vs_three_test_set_never_pauses(self):
        """Reviewer case: test set $1,600, tracker 2 vs Callix 3 carded an AH-R7-TEST pause under the old 1-booking slack."""
        r = {"id": "111111111111111", "role": "test", "spend_14d": 1600, "spend_life": 1600, "bookings_14d": 2,
             "bookings_life": 2, "callix_bookings_14d": 3, "callix_bookings_life": 3}
        ok = {**r, "id": "222222222222222", "role": "scale", "bookings_14d": 20, "bookings_life": 20,
              "callix_bookings_14d": 20, "callix_bookings_life": 20}  # coverage passes, so TG-ROW has to hold the row
        v = ah.decide(world([r, ok]))
        self.assertFalse(v["card"] or v["breaches"] or v["auto_pause"])
        self.assertIn("TG-ROW: tracker 2 vs Callix 3", str([h["held_because"] for h in v["held"] if h["id"] == r["id"]]))

    def test_any_callix_cash_over_tracker_blocks(self):
        inp = world([], tracker={"spend_7d": 1000, "bookings_7d": 5, "cash_7d": 1000},
                    callix={"spend_7d": 1000, "unique_bookers_7d": 5, "cash_7d": 1050})
        self.assertTrue(any(r.startswith("TG-ACCOUNT: cash") for r in tg.gate(inp)["reasons"]))

    def test_missing_7d_bookings_blocks(self):
        inp = world([], tracker={"spend_7d": 1000}, callix={"spend_7d": 1000})
        self.assertTrue(any("7d bookings missing" in r for r in tg.gate(inp)["reasons"]))

    def test_show_joint_card_held_on_bad_data(self):
        inp = {"date": "2026-12-13", "health": 25, "freshness": FRESH, "_stamp": "a" * 64, "ads_cpbc_7d": 900,
               "calls": [{"call_date": "2026-12-%02d" % (6 + i % 7), "outcome": "showed", "set": "SCALE"}
                         for i in range(12)]}
        v = sh.decide(inp)
        self.assertTrue(all(c["to"] == "data-head" for c in v["hq_cards"]), v["hq_cards"])
        self.assertIn("SW-JOINT", [h["rule"] for h in v["held"]])

    def test_r10_ask_on_held_id_is_held(self):
        """Change day: AH-R10 asks must not put a held id (CA10, US09R) in front of Andy as a pause question."""
        inp = dec13()
        inp["date"] = "2026-12-14"
        v = ah.decide(inp)
        held = {h["id"] for h in v["held"]}
        self.assertFalse([h for h in v["handoff"] if h["id"] in held], v["handoff"])

if __name__ == "__main__":
    unittest.main()

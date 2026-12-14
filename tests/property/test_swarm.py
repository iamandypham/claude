"""Property tests for the agent swarm (house-rules/scripts/swarm.py, show_head.py; Andy 14 Dec 2026).
Rule ids: SW-JOINT, SW-CARD, SW-KPI, SW-ROAS, SW-STUCK, SH-RATE, SH-SET, SH-UNKNOWN, SH-ANDY.
"""
import datetime as dt
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
import show_head  # noqa: E402
import swarm  # noqa: E402

cpbc = st.one_of(st.none(), st.floats(min_value=0, max_value=2000, allow_nan=False))
rate = st.one_of(st.none(), st.floats(min_value=0, max_value=1, allow_nan=False))
DAY = dt.date(2026, 12, 15)
outcome = st.sampled_from(["showed", "noshow", "cancelled", "", "closer_miss", "rescheduled", None])
call = st.fixed_dictionaries({"call_date": st.integers(1, 20).map(lambda d: (DAY - dt.timedelta(days=d)).isoformat()),
                              "outcome": outcome, "set": st.sampled_from(["SCALE", "USPLQ-A", "GEO-CA10", None])})


class Joint(unittest.TestCase):
    @given(cpbc, rate)
    def test_joint_ok_only_when_both_met(self, c, r):
        ok = c is not None and r is not None and c <= 250 and r >= 0.60
        self.assertEqual(swarm.joint_ok(c, r), ok)
        self.assertEqual(swarm.joint_card("2026-12-15", c, r) is None, ok)

    @given(st.lists(st.sampled_from(["a", "b", "c"]), max_size=6), st.lists(st.sampled_from(["a", "b", "c"]), max_size=3))
    def test_one_open_card_per_key(self, wanted, open_):
        cards = swarm.new_cards([{"key": k} for k in wanted], [f"[Ads→Show] {k}: x" for k in open_])
        keys = [c["key"] for c in cards]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertFalse(set(keys) & set(open_))
        self.assertEqual(set(keys), set(wanted) - set(open_))


class Roas(unittest.TestCase):
    @given(st.floats(min_value=0, max_value=1e6), st.floats(min_value=1, max_value=1e6))
    def test_roas_behind_and_gap(self, cash, spend):
        r = swarm.roas_status(cash, spend)
        self.assertEqual(r["behind"], cash / spend < 3.0)
        self.assertAlmostEqual(r["cash_needed_for_3x"], round(max(0.0, 3 * spend - cash), 2), places=2)

    def test_14_dec_baseline(self):
        self.assertEqual(swarm.roas_status(18000, 19921.72)["roas_mtd"], 0.9)


class Stuck(unittest.TestCase):
    @given(st.lists(st.floats(min_value=0, max_value=1000), max_size=6))
    def test_three_misses_means_research(self, hist):
        missed = len(hist) >= 3 and all(v > 250 for v in hist[-3:])
        self.assertEqual(bool(swarm.stuck("ads-head", hist)), missed)

    @given(st.floats(0, 1), st.floats(0, 1), st.integers(0, 20))
    def test_change_that_did_not_work(self, before, after, age):
        c = {"date": (DAY - dt.timedelta(days=age)).isoformat(), "before": before, "after": after}
        r = swarm.stuck("show-head", [], [c], DAY.isoformat())
        self.assertEqual(bool(r), age >= 7 and not after > before)

    def test_no_move(self):
        self.assertTrue(swarm.stuck("show-head", [], has_move=False))

    def test_every_head_has_main_kpi(self):
        for head, k in swarm.KPIS.items():
            self.assertTrue(k, head)
        self.assertEqual(swarm.KPIS["ads-head"]["cpbc"], (250.0, False))
        self.assertEqual(swarm.KPIS["show-head"]["show_rate"], (0.60, True))


class ShowHead(unittest.TestCase):
    @settings(max_examples=150)
    @given(st.lists(call, max_size=40), cpbc, st.booleans())
    def test_verdict(self, calls, c, pending):
        v = show_head.decide({"date": DAY.isoformat(), "calls": calls, "ads_cpbc_7d": c, "pending_card": pending})
        last7 = [x for x in calls if DAY - dt.timedelta(days=7) <= dt.date.fromisoformat(x["call_date"]) < DAY]
        s = sum(x["outcome"] in ("showed", "closer_miss") for x in last7)
        n = sum(x["outcome"] == "noshow" for x in last7)
        self.assertEqual(v["show_rate_7d"], None if s + n == 0 else round(s / (s + n), 4))
        self.assertEqual(v["card_allowed"], v["show_rate_7d"] is not None and s / (s + n) < 0.60 and s + n >= 10
                         and not pending)
        self.assertEqual(any(k["key"].startswith("joint-") for k in v["hq_cards"]),
                         not swarm.joint_ok(c, None if s + n == 0 else s / (s + n)))
        for k in v["hq_cards"]:
            if k["key"].startswith("show-"):
                st_ = v["per_set_14d"][k["key"].split("-", 1)[1].rsplit("-2026", 1)[0]]
                self.assertTrue(st_["decided"] >= 5 and st_["show_rate"] < 0.5)

    def test_unknown_never_noshow(self):
        calls = [{"call_date": "2026-12-14", "outcome": "", "set": "SCALE"}] * 5
        v = show_head.decide({"date": DAY.isoformat(), "calls": calls})
        self.assertIsNone(v["show_rate_7d"])
        self.assertTrue(any(f.startswith("SH-UNKNOWN") for f in v["flags"]))


if __name__ == "__main__":
    unittest.main()

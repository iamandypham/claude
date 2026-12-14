"""Property tests for the Mon/Wed/Fri swarm head review (house-rules/scripts/head_review.py; Andy 14 Dec 2026).
Rule ids: HR-WHEN, HR-GRADE, HR-KPI, HR-MOVES, HR-RELY, HR-DATA, HR-PICK, HR-CHANGE, HR-CARD.
"""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest

from hypothesis import given, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
import head_review as hr  # noqa: E402

TODAY = "2026-12-18"
vals = st.lists(st.one_of(st.none(), st.floats(min_value=0, max_value=1000, allow_nan=False)), max_size=8)


class When(unittest.TestCase):
    def test_mon_wed_fri_only(self):
        days = {d: hr.review_day(f"2026-12-{d:02d}") for d in range(14, 21)}
        self.assertEqual([d for d, ok in days.items() if ok], [14, 16, 18])


class Kpi(unittest.TestCase):
    @given(vals, st.floats(min_value=1, max_value=500), st.booleans())
    def test_bounded_and_none_flags(self, v, target, up):
        part, flags = hr.kpi_part(v, target, up)
        self.assertTrue(0 <= part <= 1)
        self.assertEqual(flags == ["no KPI read"], all(x is None for x in v))

    @given(st.floats(min_value=0, max_value=1000, allow_nan=False), st.floats(min_value=0.1, max_value=500))
    def test_meeting_target_flat_scores_085(self, extra, target):
        self.assertAlmostEqual(hr.kpi_part([target + extra, target + extra], target, True)[0], 0.85)
        self.assertAlmostEqual(hr.kpi_part([max(0, target - extra)] * 2, target, False)[0], 0.85)

    def test_trend_direction(self):
        self.assertGreater(hr.kpi_part([400, 300], 250, False)[0], hr.kpi_part([300, 400], 250, False)[0])
        self.assertGreater(hr.kpi_part([0.4, 0.5], 0.6, True)[0], hr.kpi_part([0.5, 0.4], 0.6, True)[0])


row = st.fixed_dictionaries({"head": st.just("ads-head"), "date": st.integers(0, 20).map(
    lambda d: (dt.date(2026, 12, 18) - dt.timedelta(days=d)).isoformat()), "horizon_days": st.integers(1, 14),
    "acted": st.one_of(st.none(), st.booleans()), "worked": st.one_of(st.none(), st.booleans())})


class Moves(unittest.TestCase):
    @given(st.lists(row, max_size=12))
    def test_bounded_and_early_is_neutral(self, rows):
        part, flags = hr.moves_part(rows, TODAY)
        self.assertTrue(0 <= part <= 1)
        if not any(r["acted"] is not None for r in rows):
            self.assertIn("too early: acted", flags)

    def test_unjudged_inside_horizon(self):
        rows = [{"head": "x", "date": TODAY, "horizon_days": 7, "acted": True, "worked": False}] * 5
        part, flags = hr.moves_part(rows, TODAY)
        self.assertIn("too early: worked", flags)  # same-day moves are not failures yet (SW-PROJECT)
        self.assertEqual(part, 0.75)

    def test_rule_rows_read_action_name_why_and_card_not_doubled(self):
        v = {"breaches": [{"rule": "AH-R7", "id": "1", "name": "GEO-CA10", "action": "pause", "why": "CPBC $1,562"}],
             "card": {"lines": ["GEO-CA10: CPBC $1,562 [AH-R7]"]}}
        self.assertEqual(hr.moves_in(v), ["pause GEO-CA10: CPBC $1,562"])
        self.assertEqual(hr.moves_in({"card": {"lines": ["x line"]}}), ["x line"])

    def test_sync_is_idempotent(self):
        runs = {"close-head": {"2026-12-13": {"moves": [{"move": "re-close drafts"}], "hq_cards": [{"name": "[C→D] k: x"}]}}}
        new = hr.sync([], runs)
        self.assertEqual(len(new), 2)
        self.assertEqual(hr.sync(new, runs), [])


class Rely(unittest.TestCase):
    @given(st.sets(st.integers(0, 6), min_size=1), st.integers(0, 5))
    def test_bounded_missing_and_refusals_lower(self, days, refusals):
        dates = sorted((dt.date(2026, 12, 18) - dt.timedelta(days=d)).isoformat() for d in days)
        a, _ = hr.reliability_part(dates, "daily", TODAY, [])
        b, flags = hr.reliability_part(dates, "daily", TODAY, [{}] * refusals)
        self.assertTrue(0 <= b <= a <= 1)
        self.assertEqual(any("missed" in f for f in flags), max(days) + 1 > len(days))

    def test_no_run_is_zero(self):
        self.assertEqual(hr.reliability_part([], "daily", TODAY, [])[0], 0.0)


class Data(unittest.TestCase):
    def test_gaps_counted(self):
        v = {"head": "data-head", "verified": False, "flags": ["AH-VERIFY-CASH: x", "CH-RATE: y"],
             "data_first": {"do_now": ["fix cash"]}}
        self.assertEqual(hr.data_gaps(v), 3)


def verdicts(spec):
    return {h: {f"2026-12-{d}": {"head": h, "health": k, "account": {"cpbc_7d": k}, "show_rate_7d": k,
                                 "close_rate_30d": k} for d, k in days} for h, days in spec.items()}


class Pick(unittest.TestCase):
    @given(st.dictionaries(st.sampled_from(list(hr.HEADS)), st.lists(
        st.tuples(st.integers(12, 18), st.floats(min_value=0, max_value=500)), max_size=4), min_size=1))
    def test_weakest_is_lowest_scored(self, spec):
        heads = hr.grade(TODAY, verdicts(spec), [], [])
        p = hr.pick(heads)
        scored = {h: v for h, v in heads.items() if v.get("score") is not None}
        pool = {h: v for h, v in scored.items() if v["runs"] >= 2} or scored
        self.assertEqual(heads[p["weakest"]]["score"], min(v["score"] for v in pool.values()))

    def test_not_due_head_has_no_score(self):
        heads = hr.grade("2026-12-16", {}, [], [])
        self.assertIsNone(heads["creative"]["score"])
        self.assertNotEqual(hr.pick(heads)["weakest"], "creative")

    def test_recent_change_gets_time_unless_worse(self):
        heads = {"ads-head": {"score": 10, "kpi": 0.1, "runs": 3, "kpi_latest": 300},
                 "show-head": {"score": 50, "kpi": 0.5, "runs": 3, "kpi_latest": 0.5}}
        lc = {"head": "ads-head", "date": "2026-12-16", "horizon_days": 7, "kpi_at_review": 320}
        self.assertEqual(hr.pick(heads, lc, TODAY)["weakest"], "show-head")
        lc["kpi_at_review"] = 280  # CPBC got worse since the change
        self.assertEqual(hr.pick(heads, lc, TODAY)["weakest"], "ads-head")


class Change(unittest.TestCase):
    @given(st.sampled_from(["raise the budget 30%", "pause at $700/0", "R10 override", "launch 3 ads",
                            "bid cap", "new kill rule"]), st.sampled_from(["a.md", "x/close_head.py", "doctrine.md"]))
    def test_money_or_ads_is_always_a_proposal(self, text, target):
        self.assertEqual(hr.classify(target, text), "propose")

    def test_only_lines_in_decide(self):
        change = "Out:\n- fix the spend gap last\nIn:\n- fix unknown-source bookings first\n"
        self.assertEqual(hr.classify("/x/data-head-prompt.md", change), "apply")
        self.assertEqual(hr.classify("/x/data-head-prompt.md", change + "- then pause the set\n"), "propose")
        self.assertEqual(hr.classify("/x/a.md", "In:\n- raise budget\nOut:\n- read GHL\n"), "propose")

    def test_code_is_pr_and_prompt_is_apply(self):
        self.assertEqual(hr.classify(".claude/skills/house-rules/scripts/show_head.py", "count cancels"), "pr")
        self.assertEqual(hr.classify("/mnt/project-files/swarm/show-head/show-head-prompt.md", "read GHL first"), "apply")


GOOD = """## Scores
data-head 59, ads-head 67
## Weakest head
data-head: health 25/100
## Change
Target: /mnt/project-files/swarm/data-head/data-head-prompt.md
Change: apply
Backup: {backup}
Read Callix payments before the tracker cash cell.
## Projection
short: health 25 -> 50 in 7 days; long: 80 in 30 days, because cash conflict is the main deduction.
## Verified against
verdict files and the tracker, Callix payments
## Next review
Wed 16 Dec
"""


class Card(unittest.TestCase):
    def scores(self):
        return {"weakest": "data-head", "heads": {"data-head": {"score": 59}, "ads-head": {"score": 67},
                                                  "creative": {"score": None}}}

    def test_good_card_passes(self):
        with tempfile.NamedTemporaryFile(suffix=".md") as b:
            self.assertEqual(hr.lint(GOOD.format(backup=b.name), self.scores()), [])

    def test_wrong_weakest_missing_backup_and_money(self):
        self.assertTrue(any("must name" in p for p in hr.lint(GOOD.replace("data-head: health", "ads: x"), self.scores())))
        self.assertTrue(any("Backup" in p for p in hr.lint(GOOD.format(backup="/nope/x.md"), self.scores())))
        money = GOOD.format(backup="/tmp").replace("Read Callix", "Raise budget when Callix")
        self.assertTrue(any("HR-CHANGE says 'propose'" in p for p in hr.lint(money, self.scores())))

    def test_cli_grade_writes_scores(self):
        out = tempfile.mktemp(suffix=".json")
        self.assertEqual(hr.main(["x", "grade", TODAY, out, "/nonexist", "/nonexist"]), 0)
        with open(out) as f:
            self.assertIn("weakest", json.load(f))


if __name__ == "__main__":
    unittest.main()

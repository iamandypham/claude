"""Property tests for the Mon/Wed/Fri swarm head review (house-rules/scripts/head_review.py; Andy 14 Dec 2026).
Rule ids: HR-WHEN, HR-GRADE, HR-KPI, HR-MOVES, HR-RELY, HR-DATA, HR-PICK, HR-CHANGE, HR-CARD, HR-BRIEF, HR-FOLLOW.
"""
import contextlib
import datetime as dt
import io
import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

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
    return {h: {f"2026-12-{d}": {"head": h, "health": k, "account": {"cpbc_7d": k}, "volume": {"cash_7d": k}, "showed_7d": k,
                                 "cash_30d": k} for d, k in days} for h, days in spec.items()}


class Volume(unittest.TestCase):
    """HR-VOLUME (Andy 19 Dec 2026: "always optimize for total output volume, not % vanity metrics" ... "less calls at
    higher close rate does not always equal higher cash")."""

    def test_graded_on_totals(self):
        self.assertEqual(hr.HEADS["show-head"][1], "showed_7d")
        self.assertEqual(hr.HEADS["close-head"][1], "cash_30d")
        for head in ("show-head", "close-head"):
            self.assertNotIn("rate", hr.HEADS[head][1])
        self.assertEqual(hr.HEADS["ads-head"][1], "volume.cash_7d")
        self.assertTrue(hr.HEADS["ads-head"][3])  # more cash is better

    @given(st.floats(0.0, 1.0), st.floats(0.0, 1.0))
    def test_rate_never_changes_the_kpi_part(self, r1, r2):
        """Same showed calls and cash, any show/close rate: same KPI part."""
        def runs(r):
            return {"show-head": {"2026-12-17": {"head": "show-head", "showed_7d": 20, "show_rate_7d": r},
                                  "2026-12-18": {"head": "show-head", "showed_7d": 25, "show_rate_7d": r}},
                    "close-head": {"2026-12-17": {"head": "close-head", "cash_30d": 40000, "close_rate_30d": r},
                                   "2026-12-18": {"head": "close-head", "cash_30d": 50000, "close_rate_30d": r}}}
        a, b = hr.grade(TODAY, runs(r1), [], []), hr.grade(TODAY, runs(r2), [], [])
        for head in ("show-head", "close-head"):
            self.assertEqual(a[head]["kpi"], b[head]["kpi"])

    def test_fewer_calls_at_higher_rate_scores_lower(self):
        more = {"show-head": {"2026-12-18": {"showed_7d": 30, "show_rate_7d": 0.40}}}
        fewer = {"show-head": {"2026-12-18": {"showed_7d": 15, "show_rate_7d": 0.80}}}
        self.assertGreater(hr.grade(TODAY, more, [], [])["show-head"]["kpi"],
                           hr.grade(TODAY, fewer, [], [])["show-head"]["kpi"])

    def test_legacy_ads_reads_stamped_inputs(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "2026-12-18"))
            json.dump({"head": "ads-head", "account": {"cpbc_7d": 200}},
                      open(os.path.join(d, "2026-12-18", "verdict.json"), "w"))
            json.dump({"tracker": {"cash_7d": 14500}}, open(os.path.join(d, "2026-12-18", "inputs.json"), "w"))
            runs = hr.load_runs(d, TODAY)
            self.assertEqual(hr.kpi_value(runs["2026-12-18"], "volume.cash_7d"), 14500.0)
        self.assertEqual(hr.kpi_value({"volume": {"cash_7d": 3}, "_legacy_inputs": {"tracker": {"cash_7d": 9}}},
                                      "volume.cash_7d"), 3.0)

    def test_legacy_verdicts_still_read(self):
        self.assertEqual(hr.kpi_value({"show_rate_7d": 0.5, "decided_7d": 30}, "showed_7d"), 15.0)
        self.assertEqual(hr.kpi_value({"grade": {"cash_window": 57000.0}}, "cash_30d"), 57000.0)
        self.assertIsNone(hr.kpi_value({"show_rate_7d": None, "decided_7d": 0}, "showed_7d"))
        self.assertEqual(hr.kpi_value({"showed_7d": 9, "show_rate_7d": 0.5, "decided_7d": 30}, "showed_7d"), 9.0)

    def test_rate_kept_as_context(self):
        g = hr.grade(TODAY, {"close-head": {"2026-12-18": {"cash_30d": 1000, "close_rate_30d": 0.3}}}, [], [])
        self.assertEqual(g["close-head"]["context"], {"close_rate_30d": 0.3})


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
        # HR-VOLUME: the Ads KPI is cash in 7 days, more is better.
        heads = {"ads-head": {"score": 10, "kpi": 0.1, "runs": 3, "kpi_latest": 14500},
                 "show-head": {"score": 50, "kpi": 0.5, "runs": 3, "kpi_latest": 20}}
        lc = {"head": "ads-head", "date": "2026-12-16", "horizon_days": 7, "kpi_at_review": 9000}
        self.assertEqual(hr.pick(heads, lc, TODAY)["weakest"], "show-head")
        lc["kpi_at_review"] = 20000  # cash fell since the change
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


class Freeze(unittest.TestCase):
    """HR-FREEZE + HR-WORKED (Andy 24 Dec 2026, card "Make the five agent changes and stop new building until 11 January?")."""
    def test_review_only_grades_until_11_jan(self):
        for day, froze in (("2026-12-25", True), ("2027-01-08", True), ("2027-01-11", False)):
            sc = {**Card.scores(self), "date": day}
            with tempfile.NamedTemporaryFile() as b:
                got = any("HR-FREEZE" in p for p in hr.lint(GOOD.format(backup=b.name), sc))
            self.assertEqual(got, froze, day)
        sc = {**Card.scores(self), "date": "2026-12-25"}
        change = GOOD[GOOD.index("## Change"):]
        change = change[:change.index("\n## ", 5)]
        none = GOOD.replace(change, "## Change\nChange: none\nFrozen until 2027-01-11\n")
        self.assertEqual(hr.lint(none, sc), [])
        fix = GOOD.replace(change, "## Change\nBreakage: Data run 2026-12-25 crashed on a missing file\n")
        self.assertEqual([p for p in hr.lint(fix, sc) if "HR-FREEZE" in p], [])
        both = none.replace("Change: none\n", "Change: none\nBreakage: Data run 2026-12-25 crashed on a missing file\n")
        self.assertEqual(hr.lint(both, sc), [])
        idea = GOOD.replace(change, "## Change\nBreakage: the head could do 3 better moves a week\n")
        self.assertTrue([p for p in hr.lint(idea, sc) if "HR-FREEZE" in p])

    def test_changed_prompt_is_found(self):
        d = tempfile.mkdtemp()
        p, m = os.path.join(d, "a.md"), os.path.join(d, "frozen.json")
        with open(p, "w") as f:
            f.write("rules")
        with open(m, "w") as f:
            json.dump({p: hashlib.sha256(b"rules").hexdigest()}, f)
        self.assertEqual(hr.main(["x", "frozen", m]), 0)
        with open(p, "a") as f:
            f.write(" edited")
        self.assertEqual(hr.main(["x", "frozen", m]), 1)
        self.assertEqual(hr.main(["x", "frozen", m + ".gone"]), 1)
        self.assertEqual(hr.changed_files({"repo:kit/swarm/head-rules.md": "0"}), ["repo:kit/swarm/head-rules.md"])

    def test_worked_needs_a_result_and_its_row(self):
        for e, ok in (("tracker row 412: booking from S2", True), ("showed 23 Dec, row 398", True), ("CPBC fell to $241", False),
                      ("booked more", False), ("", False), (None, False), ("payment_id abc12345", True), ("no showed call yet, tracker row 12", False)):
            self.assertEqual(hr.proof_ok({"evidence": e}), ok, e)
        self.assertTrue(hr.proof_ok({"evidence": "payment jd71abc4k2m9q8w7e6r5t4y3u2i1o0pz"}) and hr.proof_ok({"evidence": "booking, row A884"}))
        for day, ok in (("2026-12-23", True), ("2026-12-10", False)):  # a payment before the move doesn't prove it
            self.assertEqual(hr.proof_ok({"date": "2026-12-20", "evidence": f"payment pay_abc123 on {day}"}), ok)


if __name__ == "__main__":
    unittest.main()


def _scores(**parts):
    base = {"score": 50.0, "kpi": 0.5, "moves": 0.4, "reliability": 1.0, "data": 0.0, "kpi_latest": 0.36,
            "kpi_target": 0.6, "flags": []}
    base.update(parts)
    return {"heads": {"show-head": base, "creative": {"score": None}}}


class Brief(unittest.TestCase):
    """HR-BRIEF: each scored head gets the items that cost it points, from its own files."""
    VERDICT = {"data_first": {"do_now": ["Post the reconcile card"]},
               "flags": ["SH-TRUTH: 5 move(s) held", "SH-LOW: fine"]}
    LEDGER = [{"head": "show-head", "date": "2026-12-15", "move": "[Show→Data] reconcile", "acted": None},
              {"head": "show-head", "date": "2026-12-18", "move": "[Show→Ads] brandnew", "acted": None},  # too new to chase
              {"head": "close-head", "date": "2026-12-16", "move": "[Close→Show] decider absent", "acted": False},
              {"head": "close-head", "date": "2026-12-16", "move": "[Close→Show] answered", "acted": True},
              {"head": "close-head", "date": "2026-12-01", "move": "[Close→Show] stale", "acted": None}]

    def test_items_from_gaps_moves_handoffs_kpi_and_change(self):
        b = hr.brief(TODAY, _scores(), {"show-head": {TODAY: self.VERDICT}}, self.LEDGER,
                     [{"head": "show-head", "date": TODAY, "target": "swarm/show-head/show-head-prompt.md"}])
        self.assertEqual(set(b), {"show-head"})  # not-due heads get no brief
        kinds = [i["kind"] for i in b["show-head"]["items"]]
        self.assertEqual(kinds, ["data", "data", "chase", "answer", "kpi", "change"])
        texts = " ".join(i["text"] for i in b["show-head"]["items"])
        self.assertNotIn("brandnew", texts)
        self.assertNotIn("answered", texts)
        self.assertNotIn("stale", texts)
        self.assertEqual(b["show-head"]["lowest"], "data")
        self.assertEqual(len({i["id"] for i in b["show-head"]["items"]}), len(kinds))

    @given(st.lists(st.text(min_size=1, max_size=30), max_size=6))
    def test_gap_items_match_the_data_part(self, flags):
        v = {"flags": [f"TRUTH {f}" for f in flags]}
        b = hr.brief(TODAY, _scores(kpi=1.0), {"show-head": {TODAY: v}}, [], [])
        n = sum(1 for i in b["show-head"]["items"] if i["kind"] == "data")
        self.assertEqual(n, len({f"TRUTH {f}".strip()[:400] for f in flags}))
        self.assertLessEqual(n, hr.data_gaps(v))

    @given(st.lists(st.text(min_size=1, max_size=30), max_size=6))
    def test_event_payload_carries_only_this_heads_brief(self, flags):
        v = {"flags": [f"TRUTH {f}" for f in flags]}
        b = hr.brief(TODAY, _scores(), {"show-head": {TODAY: v}}, self.LEDGER, [])["show-head"]
        now = dt.datetime(2026, 12, 18, 14, 30, tzinfo=dt.timezone.utc)  # 9:30 AM ET
        row = hr.brief_event("show-head", TODAY, b, "x.briefs.json", now)
        self.assertEqual(row["event_key"], "hr-brief:show-head:2026-12-18T10")
        payload = json.loads(row["payload"])
        self.assertEqual(payload["blocked"], "hr-brief")
        self.assertIn("x.briefs.json", payload["why"])
        self.assertEqual(payload["brief"], {"date": TODAY, "heads": {"show-head": b}})
        self.assertTrue(hr.follow_check("show-head", {}, payload["brief"], TODAY))  # usable as the briefs file
        late = dt.datetime(2026, 12, 19, 4, 30, tzinfo=dt.timezone.utc)  # 11:30 PM ET
        self.assertIsNone(hr.brief_event("show-head", TODAY, b, "x.briefs.json", late))

    def test_brief_command_writes_the_file_and_prints_the_same_brief(self):
        with tempfile.TemporaryDirectory() as d:
            scores = os.path.join(d, "scores.json")
            with open(scores, "w") as f:
                json.dump(_scores(), f)
            path = os.path.join(d, "{date}.briefs.json")
            row = {"event_key": "rerun:show-head:x", "payload": json.dumps({"why": "w", "blocked": "hr-brief"})}
            out = io.StringIO()
            with mock.patch.object(hr, "BRIEFS_PATH", path), mock.patch.object(hr, "all_runs", return_value={}), \
                    mock.patch("sentinel.rerun_event", return_value=row), contextlib.redirect_stdout(out):
                self.assertEqual(hr.main(["head_review.py", "brief", TODAY, scores, os.path.join(d, "none"),
                                          os.path.join(d, "none")]), 0)
            with open(path.format(date=TODAY)) as f:
                saved = json.load(f)
            printed = [json.loads(line) for line in out.getvalue().splitlines() if line.startswith("{")]
            self.assertEqual(set(saved), {"date", "heads"})
            self.assertEqual(len(printed), 1)
            self.assertEqual(json.loads(printed[0]["payload"])["brief"], saved)


class Follow(unittest.TestCase):
    """HR-FOLLOW: a head run says done/held/cant with a note on every item of the newest brief."""
    BRIEFS = {"date": "2026-12-16", "heads": {"ads-head": {"items": [{"id": "a1", "kind": "data", "text": "x"},
                                                                       {"id": "b2", "kind": "answer", "text": "y"}]}}}

    def test_every_item_needs_status_and_note(self):
        self.assertTrue(hr.follow_check("ads-head", {}, self.BRIEFS, "2026-12-16"))
        fu = {"review": "2026-12-16", "items": {"a1": {"status": "done", "note": "card 1221 comment"}}}
        self.assertTrue(hr.follow_check("ads-head", {"hr_followup": fu}, self.BRIEFS, "2026-12-16"))
        fu["items"]["b2"] = {"status": "held", "note": ""}
        self.assertTrue(hr.follow_check("ads-head", {"hr_followup": fu}, self.BRIEFS, "2026-12-16"))
        fu["items"]["b2"] = {"status": "maybe", "note": "waits on Andy's tap"}
        self.assertTrue(hr.follow_check("ads-head", {"hr_followup": fu}, self.BRIEFS, "2026-12-16"))
        fu["items"]["b2"]["status"] = "held"
        self.assertEqual(hr.follow_check("ads-head", {"hr_followup": fu}, self.BRIEFS, "2026-12-16"), [])
        fu["review"] = "2026-12-14"
        self.assertTrue(hr.follow_check("ads-head", {"hr_followup": fu}, self.BRIEFS, "2026-12-16"))

    def test_no_brief_old_brief_or_other_head_passes(self):
        self.assertEqual(hr.follow_check("ads-head", {}, None), [])
        self.assertEqual(hr.follow_check("show-head", {}, self.BRIEFS, "2026-12-16"), [])
        self.assertEqual(hr.follow_check("ads-head", {}, self.BRIEFS, "2026-12-20"), [])
        self.assertTrue(hr.follow_check("ads-head", {}, self.BRIEFS, "2026-12-19"))

    def test_newest_brief_not_after_today(self):
        with tempfile.TemporaryDirectory() as d:
            for day in ("2026-12-14", "2026-12-16", "2026-12-18"):
                with open(os.path.join(d, f"{day}.briefs.json"), "w") as f:
                    json.dump({"date": day, "heads": {}}, f)
            self.assertEqual(hr.newest_briefs("2026-12-17", d)["date"], "2026-12-16")
            self.assertIsNone(hr.newest_briefs("2026-12-13", d))

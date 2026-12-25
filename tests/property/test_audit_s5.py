"""Regression tests for the 25 Dec 2026 audit: swarm.py, datafix.py, data_head.py (swarm heads)."""
import datetime as dt
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from hypothesis import given, strategies as st

import ads_math  # noqa: E402
import data_head as dh  # noqa: E402
import datafix as df  # noqa: E402
import project_rules  # noqa: E402
import swarm  # noqa: E402
import truth_gate as tg  # noqa: E402

T0 = dt.datetime(2026, 12, 23, 12, 24, tzinfo=dt.timezone.utc)  # 7:24 AM ET
RT = ("120", "RT-OLD", "TG-ROW: tracker 5 vs Callix 4 bookings (life)")
US = ("121", "US guarantee", "TG-ROW: tracker 14 vs Callix 15 bookings (30d)")


def verdict(*rows, reasons=()):
    held = [{"id": i, "name": n, "held_because": [w]} for i, n, w in rows]
    return {"date": "2026-12-23", "head": "ads-head", "inputs_stamp": "a" * 64, "held": held,
            "truth_gate": {"blocked": bool(reasons), "reasons": list(reasons)},
            "data_first": tg.data_first("ads-head", list(reasons), held)}


def later(m, t=T0):
    return t + dt.timedelta(minutes=m)


class Moves(unittest.TestCase):
    def card(self, html):
        return project_rules.card_text({"name": "[Ads run x]", "html_notes": html}, "[Ads run x]")

    def test_move_may_start_with_a_set_name(self):
        for html in ("<strong>Next move:</strong> SCALE: swap the tired hook for the Marcus one",
                     "<strong>Next move:</strong> USPLQ-A needs a new hook <strong>Duties:</strong><li>a</li><li>b</li>",
                     "<strong>Next move:</strong> <strong>Swap the hook:</strong> use the Marcus one"):
            self.assertIsNone(swarm.moves_problem(self.card(html)), html)
        self.assertIsNone(swarm.moves_problem("**Next move:**\nSCALE: swap the tired hook\nDUTIES:\n- a\n- b"))

    def test_a_set_name_does_not_hide_later_moves(self):
        self.assertIn("not 3", swarm.moves_problem(
            "Next move:\n1. Swap hook\nSCALE is over goal\n2. Raise budget\n3. Pause GEO") or "")

    def test_a_heading_is_still_not_a_move(self):
        for head in ("Duties:", "DUTIES (2):", "MORNING ASK:", "## Duties", "Research:"):
            self.assertIn("SW-ACT-ONE", swarm.moves_problem(f"Next move:\n{head}\n- card answered today") or "", head)

    def test_bullets_under_another_heading_are_not_moves(self):
        for head in ("Cards answered: 2", "DRAFTS (2)", "MORNING ASK - Andy", "Duties done"):
            self.assertIsNone(swarm.moves_problem(f"Next move: swap the hook\n{head}\n- one\n- two"), head)

    def test_notes_between_numbered_moves_do_not_hide_them(self):
        for note in ("Why: CPBC is up", "Target: CPBC", "Target: CPBC\nmore on it", "SCALE: over goal"):
            self.assertIn("not 2", swarm.moves_problem(f"Next move:\n1. Swap hook\n{note}\n2. Raise budget") or "", note)

    def test_moves_listed_on_one_line_are_counted(self):
        text = "Next moves: swap the hook, raise SCALE 30%, launch five tests"
        self.assertIn("not 3", swarm.moves_problem(text) or "")
        self.assertIsNone(swarm.moves_problem(text, {"data_first": {"do_now": ["a", "b", "c"]}}))
        self.assertIsNone(swarm.moves_problem("Next move: swap the hook, the tired one, for Marcus"))
        self.assertIsNone(swarm.moves_problem("Next moves: No move because the change has 4 days, not 14"))

    def test_no_move_needs_a_reason_after_next_move(self):
        for bad in ("Next move: nothing worth doing today", "Next move: none today, will wait and see",
                    "No next move today, all quiet here.", "Next move: no move today, all quiet"):
            self.assertIn("SW-ACT-ONE", swarm.moves_problem(bad) or "", bad)
        for good in ("Next move: none because the 18 Dec change has 4 of its 14 days",
                     "No next move because the 18 Dec change has 4 of its 14 days",
                     "Research changed it: no\nNext move: swap the tired hook"):
            self.assertIsNone(swarm.moves_problem(good), good)


class Totals(unittest.TestCase):
    CUT = "projection: show rate short 36% -> 50% long 55%, {} because we release silent bookers"

    def test_every_rate_wording_needs_totals(self):
        for w in ("show %", "close %", "cancel %", "show-up rate", "show up rate", "closing rate", "cost per booked call"):
            self.assertIsNotNone(swarm.volume_problem(f"projection: {w} short 36 long 50 because x"), w)
            self.assertIsNone(swarm.volume_problem(
                f"projection: {w} short 36 long 50, showed calls +3/week, cash $12K -> $15K because x"), w)
        self.assertIsNone(swarm.volume_problem("projection: bookings short +2 long +8 because we show 20% more ads"))

    def test_plus_zero_is_not_more_showed_calls(self):
        for flat in ("+0 showed calls/week", "showed calls +0/week", "0 more showed calls", "+0.0 showed calls"):
            self.assertIsNotNone(swarm.volume_problem(self.CUT.format(flat + ", cash $12K -> $12K")), flat)
        for up in ("+0.5 showed calls/week", "+10 showed calls/week", "10 more showed calls"):
            self.assertIsNone(swarm.volume_problem(self.CUT.format(up + ", cash $12K -> $12K")), up)

    @given(st.integers(0, 60), st.integers(0, 60))
    def test_showed_calls_a_to_b_counts_when_it_rises(self, a, b):
        p = swarm.volume_problem(self.CUT.format(f"showed calls {a} -> {b}/week, cash $12K -> $12K"))
        self.assertEqual(p is None, b > a)

    def test_cash_rise_per_week_counts(self):
        for cash, up in (("$12K/week -> $18K/week", True), ("+$6K/week, was $12K", True), ("$12K/week -> $12K/week", False),
                         ("+$0/week", False)):
            self.assertEqual(swarm.volume_problem(self.CUT.format(f"14 showed calls, cash {cash}")) is None, up, cash)

    def test_build_word_in_the_question_is_not_the_build_id(self):
        line = ("research: how do closers build trust before the call and lift show rate? -> opener · changed: yes · "
                "build ab12cd34 · projection: {} because x")
        self.assertIsNone(swarm.volume_problem(line.format("bookings short +3/week long +12")))
        self.assertIsNotNone(swarm.volume_problem(line.format("show rate short 36% long 50%")))
        self.assertIsNotNone(swarm.volume_problem(line.replace("ab12cd34", "").format("show rate short 36% long 50%")))


class Judge(unittest.TestCase):
    def test_nothing_to_compare_is_not_a_failure(self):
        ch = [{"date": "2026-12-01", "volume_before": {"cash": 10000}, "volume_after": {"cash": 50000}}]
        self.assertEqual(swarm.volume_verdict({"cash": 10000}, {"cash": 50000}), "unknown")
        self.assertEqual(swarm.stuck("show-head", [], ch, "2026-12-25"), [])
        self.assertEqual(swarm.volume_verdict({"showed": 5}, {"showed": 5}), "same")

    def test_a_skipped_sample_check_is_named(self):
        ch = {"date": "2026-12-01", "before": 0.5, "after": 0.4}
        self.assertIn("n_after", swarm.stuck("show-head", [], [ch], "2026-12-15")[0])
        self.assertNotIn("NOT checked", swarm.stuck("show-head", [], [dict(ch, n_after=60)], "2026-12-15")[0])

    def test_a_raise_names_the_brakes_that_did_not_run(self):
        row = {"bookings_14d": 12, "spend_14d": 2400.0, "five_k_shows_14d": 1}
        self.assertIn("NOT checked, not in the record: 3-day CPBC and days live", swarm.scale_step(row, "2026-12-15")["because"])
        full = swarm.scale_step(dict(row, cpbc_3d=200.0, age_days=20), "2026-12-15")
        self.assertNotIn("NOT checked", full["because"])

    @given(st.integers(100, 500000))
    def test_suggested_raise_never_breaks_the_cap(self, cents):
        row = {"bookings_14d": 12, "spend_14d": 2400.0, "five_k_shows_14d": 1}
        new = swarm.scale_step(row, "2026-12-15", cents / 100)["new_budget"]
        self.assertTrue(ads_math.raise_ok(cents / 100, new))
        self.assertGreater(new, cents / 100 * 1.3 - 0.0101)

    def test_raise_of_odd_cents(self):
        row = {"bookings_14d": 12, "spend_14d": 2400.0, "five_k_shows_14d": 1}
        self.assertEqual(swarm.scale_step(row, "2026-12-15", 371.29)["new_budget"], 482.67)
        self.assertEqual(swarm.scale_step(row, "2026-12-15", 219.70)["new_budget"], 285.61)

    def test_no_move_run_can_score_ten(self):
        self.assertEqual(swarm.slite_use_score(swarm.must_read("ads-head"), "ads-head", 0, 0, 0, True), 10.0)
        self.assertEqual(swarm.slite_use_score(swarm.must_read("ads-head"), "ads-head", 1, 0, 0, True), 7.0)

    def test_pause_saving_uses_the_daily_budget(self):
        self.assertIn("-$140/day", swarm.projection("auto_pause", {"spend_14d": 700, "daily_budget": 140})["short"])
        self.assertIn("-$50/day", swarm.projection("auto_pause", {"spend_14d": 700, "daily_budget": None})["short"])


class DraftPost(unittest.TestCase):
    GOOD = "Draft https://docs.google.com/document/d/x Card: https://app.asana.com/0/1200000000000001/1200000000000002"

    def test_phone_numbers_without_dashes_are_refused(self):
        for n in ("+17045550199", "7045550199", "(704)555-0199", "(704) 555-0199", "https://wa.me/17045550199"):
            self.assertFalse(swarm.draft_post_ok(f"{self.GOOD} call {n}"), n)

    def test_long_ids_are_not_phone_numbers(self):
        self.assertTrue(swarm.draft_post_ok(self.GOOD + " ad 120252453499850295, spend $1,200"))
        self.assertTrue(swarm.draft_post_ok(self.GOOD.replace("d/x", "d/a-7045550199-b")))

    def test_code_artifact_link_counts(self):
        self.assertTrue(swarm.draft_post_ok(self.GOOD.replace("docs.google.com/document/d/x", "claude.ai/code/artifact/abc")))


class DataHead(unittest.TestCase):
    def go(self, issues=(), **kw):
        return dh.decide(dict({"date": "2026-12-14", "issues": list(issues)}, **kw))

    def test_notetaker_warning_goes_to_the_person_named(self):
        for text, owner in (("Notetaker can't get into Louis Band's meetings", "louis"),
                            ("Notetaker can't get into Jay's and Louis's meetings", "louis"),
                            ("Notetaker can't get into Sam Example's meetings", "andy")):
            self.assertEqual([t["owner"] for t in self.go(callix_health=[text])["tasks"]], [owner])
        for text in ("Notetaker turned away from Jay's last 83 meetings", "Notetaker can\u2019t get into Jay's meetings"):
            v = self.go(callix_health=[text])
            self.assertEqual((v["tasks"], len(v["waived"])), ([], 1))

    def test_stopped_calendly_feed_is_a_fix(self):
        v = self.go(callix_health=["Calendly webhook has stopped firing"])
        self.assertEqual((len(v["fixes"]), v["tasks"]), (1, []))
        self.assertEqual(self.go(callix_health=['"Intro" from Calendly isn\'t mapped'])["tasks"][0]["owner"], "andy")

    def test_inputs_for_another_head_or_build_are_refused(self):
        nj = json.dumps({"date": "2026-12-14"})
        rec = {"head": "ads", "stamp": dh.stamp_of(nj), "built_at": "2026-12-14T12:11:00Z", "numbers_json": nj}
        good = dh.make_inputs(rec)
        self.assertEqual(dh.check_inputs(good, rec), [])
        for bad in (dict(good, _head="x"), dict(good, _built_at="2099"), {k: v for k, v in good.items() if k != "_head"}):
            self.assertTrue(dh.check_inputs(bad, rec))

    def test_empty_builder_counts_as_down(self):
        def fetch(body):
            with mock.patch.dict(os.environ, {"SWARM_INPUTS_URL": "https://example.com/x"}):
                return dh.fetch("data", opener=lambda req, timeout: io.BytesIO(json.dumps(body).encode()))
        self.assertEqual(fetch({"stamp": "a"})["stamp"], "a")
        with self.assertRaisesRegex(ValueError, "no record yet"):
            fetch({"error": "no record yet for head data"})
        self.assertFalse(dh.live_problems({"inputs_stamp": "a"}, "data", lambda h: fetch({"error": "no record yet"}))[1])

    def test_a_new_count_is_the_same_task(self):
        pending = lambda n: [{"rule": "DH-PENDING", "severity": "medium", "text": f"{n} past call(s) with no outcome in the tracker."}]
        card = self.go(pending(2))["hq_cards"][0]["name"]
        self.assertEqual(self.go(pending(3), open_cards=[card])["hq_cards"], [])
        two = self.go(callix_health=[f'"{n} Min Call" from Calendly isn\'t mapped' for n in (15, 30)])
        self.assertEqual(len(two["hq_cards"]), 2)  # two event types stay two tasks


class DataFix(unittest.TestCase):
    def test_gap_back_after_a_clean_check_wakes_again(self):
        a, s = df.step("ads-head", verdict(RT), now=T0)
        _, s = df.step("ads-head", verdict(), s, now=later(21))
        b, s = df.step("ads-head", verdict(RT), s, now=later(126))
        self.assertEqual((b["do"], b["row"]["owner"]), ("ask", "data-head"))
        self.assertNotEqual(a["row"]["event_key"], b["row"]["event_key"])
        self.assertEqual(df.step("ads-head", verdict(RT), s, now=later(130))[0]["do"], "wait")

    def test_second_wake_waits_for_the_hour_once_a_run_was_woken(self):
        t = T0.replace(minute=2)
        a, s = df.step("ads-head", verdict(RT), now=t)
        rows = [{"event_key": a["row"]["event_key"], "outcome": "woke", "at": later(3, t).isoformat()}]
        b, s = df.step("ads-head", verdict(RT), s, rows, now=later(50, t))
        self.assertNotIn("row", b)
        c, _ = df.step("ads-head", verdict(RT), s, rows, now=later(50 + b["recheck_min"], t))
        self.assertEqual(c["row"]["event_key"], a["row"]["event_key"] + ":again")  # sent in the new hour, before the deadline
        rows[0]["outcome"] = "capped"  # no Data run was started: the hour is still free
        self.assertIn("row", df.step("ads-head", verdict(RT), s, rows, now=later(50, t))[0])

    def test_two_lines_on_one_gap_do_not_cover_another(self):
        action = {"do": "post", "final": False, "open": [{"id": i, "name": n, "why": w} for i, n, w in (RT, US)]}
        line = "Still open: {} · owner: Jay · next check: noon ET\n"
        both = line.format("RT-OLD tracker 5 vs 4") + line.format("RT-OLD is one booking off")
        self.assertIn("US guarantee", df.report_problem(action, both) or "")
        for name in ("US Guarantee", "121"):
            self.assertIsNone(df.report_problem(action, line.format("RT-OLD 5 vs 4") + line.format(name + " 14 vs 15")))
        action["open"][1]["name"] = "US & CA"
        self.assertIsNone(df.report_problem(action, "<li>" + line.format("RT-OLD 5 vs 4") + line.format("US &amp; CA 14 vs 15")))


class Answer(unittest.TestCase):
    EVENT = df.step("ads-head", verdict(RT), now=T0)[0]["row"]

    def refused(self, why):
        try:
            df.answer(self.EVENT, "unresolved", why, "Data head", "9 AM ET")
        except ValueError as e:
            return "already approved" in str(e)
        return False

    def test_waiting_to_publish_in_other_words(self):
        for why in ("Andy hasn't published the fix", "waiting for Louis's sign-off", "sign-off from Andy is missing",
                    "Andy has to say ok to the fix", "waits on Andy's yes", "Andy hasn\u2019t signed off", "until Andy taps go",
                    "awaiting Andy's go", "asking Andy for an ok"):
            self.assertTrue(self.refused(why), why)
        for why in ("asked Andy, he is ok with noon", "Andy published it, the vendor feed is down", "3 calls, Jay marks them"):
            self.assertFalse(self.refused(why), why)

    def test_an_unrelated_account_gap_does_not_block_fixed(self):
        stale, truth = "TG-FRESH: not verified: bookings stale", "SH-TRUTH: 5 of 20 past calls (14d) have no outcome"
        event = df.step("show-head", verdict(reasons=[stale]), now=T0)[0]["row"]
        rec = {"stamp": "b" * 64, "built_at": "now"}
        for ev, live, ok in ((event, [truth], True), (event, [stale], False),
                             (event, ["TG-FRESH: not verified: bookings missing"], False), (self.EVENT, [truth], False)):
            with mock.patch.object(df, "live_verdict", lambda head, fetch=None: (verdict(reasons=live), rec)):
                if ok:
                    self.assertTrue(df.answer(ev, "fixed", "resynced")["note"].startswith("fixed:"))
                else:
                    with self.assertRaisesRegex(ValueError, "still open"):
                        df.answer(ev, "fixed", "resynced")

    def test_a_flag_is_not_an_owner(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "ev.json")
            with open(path, "w") as f:
                json.dump(self.EVENT, f)
            run = lambda *a: df.main(["datafix.py", "answer", path, "unresolved", "3 calls have no outcome", *a])
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(run("--owner", "--next", "9 AM ET"), 1)
                self.assertEqual(run("--owner", "Jay", "--next", "9 AM ET"), 0)

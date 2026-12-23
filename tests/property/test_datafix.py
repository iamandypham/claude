"""Property tests for datafix.py (DF-*): a head stuck on data wakes the Data head, waits, then reports finals.
Andy 23 Dec 2026: "make it so that the heads that get stuck on data wake the data head and have it fix it before
continuing so the morning reports have finals instead of just holds"."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
import datafix as df  # noqa: E402
import sentinel  # noqa: E402
import truth_gate as tg  # noqa: E402

T0 = dt.datetime(2026, 12, 23, 12, 24, tzinfo=dt.timezone.utc)  # 7:24 AM ET
RT = ("120", "RT-OLD", "TG-ROW: tracker 5 vs Callix 4 bookings (life)")
US = ("121", "US guarantee", "TG-ROW: tracker 14 vs Callix 15 bookings (30d)")


def verdict(*rows, reasons=()):
    held = [{"id": i, "name": n, "held_because": [w]} for i, n, w in rows]
    return {"date": "2026-12-23", "head": "ads-head", "inputs_stamp": "a" * 64, "held": held,
            "truth_gate": {"blocked": bool(reasons), "reasons": list(reasons)},
            "data_first": tg.data_first("ads-head", list(reasons), held)}


def later(m):
    return T0 + dt.timedelta(minutes=m)


def said(key, note, m=20):
    return [{"event_key": key, "outcome": "handled", "at": later(m).isoformat(), "note": note}]


class Wake(unittest.TestCase):
    def test_replay_23_dec_card_already_open_still_wakes(self):
        """7:23 AM: the week's card was open since 10:09 PM, so no card and no wake. Now the new gap wakes the Data head."""
        v = verdict(RT, US)
        self.assertEqual(tg.data_card("ads-head", v["date"], [], v["held"], ["[Ads→Data] reconcile-ads-2026-W52: x"],
                                      lambda d: "2026-W52", lambda *a: "x"), [])
        a, _ = df.step("ads-head", v, now=T0)
        self.assertEqual(a["do"], "ask")
        self.assertEqual((a["row"]["owner"], a["row"]["signal"]), ("data-head", "data_gap"))
        self.assertEqual(sentinel.SIGNAL_OWNER["data_gap"], "data-head")
        self.assertEqual(sentinel.PRIORITY[0], "data_gap")
        out = sentinel.dispatch([a["row"]], [], [{"key": "swarm", "mode": "on"}], now=later(3), project="bg-clone")
        self.assertEqual([w["head"] for w in out["wakes"]], ["data-head"])

    def test_one_gap_fixed_leaves_only_the_other(self):
        a, s = df.step("ads-head", verdict(RT), now=T0)
        b, s = df.step("ads-head", verdict(RT, US), s, now=later(5))
        self.assertEqual(b["do"], "ask")  # the new gap gets its own wake
        self.assertNotEqual(a["row"]["event_key"], b["row"]["event_key"])
        self.assertEqual([g["id"] for g in json.loads(b["row"]["payload"])["gaps"]], ["121"])
        self.assertEqual(a["deadline"], b["deadline"])  # and can't push the report back

    def test_count_move_is_the_same_gap(self):
        _, s = df.step("ads-head", verdict(RT), now=T0)
        moved = ("120", "RT-OLD", "TG-ROW: tracker 6 vs Callix 5 bookings (life)")
        self.assertEqual(df.step("ads-head", verdict(moved), s, now=later(9))[0]["do"], "wait")
        other = ("120", "RT-OLD", "TG-ROW: tracker 6 vs Callix 5 bookings (14d)")
        self.assertNotEqual(df.gaps(verdict(RT))[0]["key"], df.gaps(verdict(other))[0]["key"])

    def test_derived_holds_are_not_gaps(self):
        v = verdict(RT, ("120", "RT-OLD", "TG-ROW: id or its set is held this run"))
        self.assertEqual(len(df.gaps(v)), 1)

    def test_second_wake_once_when_nobody_answers(self):
        a, s = df.step("ads-head", verdict(RT), now=T0)
        b, s = df.step("ads-head", verdict(RT), s, now=later(40))
        self.assertEqual(b["row"]["event_key"], a["row"]["event_key"] + ":again")
        self.assertNotIn("row", df.step("ads-head", verdict(RT), s, now=later(50))[0])
        c, _ = df.step("ads-head", verdict(RT), s, said(b["row"]["event_key"], "unresolved: x · owner: Jay · next check: noon", 52), later(53))
        self.assertEqual(c["do"], "post")  # an answer to the second wake counts


    def test_second_wake_waits_for_a_new_hour(self):
        """The Data head runs once per ET hour, so a second wake in the same hour would be lost."""
        early = T0.replace(minute=2)
        _, s = df.step("ads-head", verdict(RT), now=early)
        self.assertNotIn("row", df.step("ads-head", verdict(RT), s, now=early + dt.timedelta(minutes=31))[0])
        self.assertIn("row", df.step("ads-head", verdict(RT), s, now=early + dt.timedelta(minutes=46))[0])

    def test_recording_coverage_is_never_waited_for(self):
        why = "CH-FIT on 45% recorded held calls"
        held = [{"rule": "CH-PARTIAL", "closer": "all", "held_because": [why]}]
        v = {"date": "2026-12-23", "held": held, "data_first": tg.data_first("close-head", [], held)}
        self.assertEqual(df.gaps(v), [])
        a, _ = df.step("close-head", v, now=T0)
        self.assertEqual((a["do"], a["final"], a["open"][0]["why"]), ("post", False, why))  # no wait, but named
        v["data_first"] = {"reasons": ["TG-HEALTH: health 60", "CH-MATCH: 12% unknown"]}
        v["truth_gate"] = {"reasons": ["TG-HEALTH: health 60"]}
        self.assertEqual({g["why"][:7] for g in df.gaps(v)}, {"TG-HEAL", "CH-MATC"})


class Wait(unittest.TestCase):
    def test_new_gaps_after_the_deadline_wake_but_never_hold(self):
        _, s = df.step("ads-head", verdict(RT), now=T0)
        a, s = df.step("ads-head", verdict(RT, US), s, now=later(61))
        self.assertEqual((a["do"], a["row"]["owner"], len(a["open"])), ("post", "data-head", 2))
        b, s = df.step("ads-head", verdict(RT, US), s, now=later(70))
        self.assertEqual(b["do"], "post")
        self.assertNotIn("row", b)
        c, s = df.step("ads-head", verdict(RT, US), s, now=later(181))  # hours later: asked again, nothing held
        self.assertEqual(c["do"], "post")
        self.assertIn("row", c)

    def test_fixed_means_final(self):
        _, s = df.step("ads-head", verdict(RT), now=T0)
        a, _ = df.step("ads-head", verdict(), s, now=later(24))
        self.assertEqual((a["do"], a["final"]), ("post", True))

    def test_an_early_event_run_leaves_the_morning_its_own_wait(self):
        for ask_min in (-175, -95):
            _, s = df.step("ads-head", verdict(RT), now=later(ask_min))
            self.assertEqual(df.step("ads-head", verdict(RT, US), s, now=T0)[0]["do"], "ask")
        _, s = df.step("ads-head", verdict(RT), now=later(-70))
        _, s = df.step("ads-head", verdict(), s, now=later(-50))   # fixed, so that report went out
        a, _ = df.step("ads-head", verdict(US), s, now=T0)
        self.assertEqual((a["do"], a["deadline"]), ("ask", later(60).isoformat()))

    def test_unresolved_ends_the_wait_and_is_named(self):
        a, s = df.step("ads-head", verdict(RT), now=T0)
        b, _ = df.step("ads-head", verdict(RT), s, said(a["row"]["event_key"], "unresolved: needs Jay"), later(21))
        self.assertEqual((b["do"], b["final"], len(b["open"])), ("post", False, 1))
        self.assertIn("still open", df.report_problem(b, "All good"))
        twice = "Still open: tracker 5 vs Callix 4 · owner: Jay · next check: 10 AM ET"
        two = dict(b, open=b["open"] * 2)
        self.assertIsNotNone(df.report_problem(two, twice + "\n" + twice))
        self.assertIsNotNone(df.report_problem(b, "Still open: things · owner: ? · next check: ?"))
        self.assertIsNone(df.report_problem(b, "<li><strong>Still open:</strong> 5 vs 4 · owner: Jay · next check: 10 AM ET</li>"))
        self.assertIsNotNone(df.report_problem(b, "Morning. I'm holding everything, still open.", need_lines=False))
        for start in ("$1,200 in Callix vs $0", "** tracker 5 vs 4", "\u201cold opt-ins\u201d 5 vs 4"):
            self.assertIsNone(df.report_problem(b, f"Still open: {start} · owner: Jay · next check: noon ET"))
        good = "Still open: tracker 5 vs Callix 4 on the old opt-ins ads · owner: Jay · next check: 10 AM ET"
        self.assertIsNone(df.report_problem(b, good))
        self.assertIsNone(df.report_problem(b, "Still open: one booking.", need_lines=False))

    def test_marked_fixed_but_still_held(self):
        a, s = df.step("ads-head", verdict(RT), now=T0)
        rows = said(a["row"]["event_key"], "fixed: row 710", 20)
        self.assertEqual(df.step("ads-head", verdict(RT), s, rows, later(22))[0]["do"], "wait")
        b, _ = df.step("ads-head", verdict(RT), s, rows, later(36))
        self.assertEqual((b["do"], b["final"]), ("post", False))

    @given(st.lists(st.tuples(st.sampled_from(["120", "121", "122"]), st.integers(0, 9), st.integers(0, 9)), min_size=1,
                    max_size=6), st.lists(st.integers(1, 20), min_size=1, max_size=12))
    @settings(max_examples=150, deadline=None)
    def test_wait_always_ends_and_never_posts_early(self, rows, gaps_between):
        """Whatever gaps appear, the report goes out by 60 min after the first ask, and before that only with an answer."""
        state, t, first = None, 0, None
        for i, step in enumerate(gaps_between + [60, 60]):
            r = rows[i % len(rows)]
            v = verdict((r[0], "x", f"TG-ROW: tracker {r[1]} vs Callix {r[2]} bookings (14d)"))
            a, state = df.step("ads-head", v, state, now=later(t))
            first = t if first is None else first
            if t < 60:
                self.assertIn(a["do"], ("ask", "wait"))
                self.assertIsNotNone(df.report_problem(a, "x"))
                self.assertLessEqual(df._ts(a["deadline"]), later(60))
            elif t < 90:
                self.assertEqual((a["do"], a["final"]), ("post", False))
            t += step

    @given(st.lists(st.text(max_size=20), max_size=4))
    @settings(max_examples=50, deadline=None)
    def test_clean_verdict_is_always_final(self, junk):
        a, _ = df.step("ads-head", {"date": "2026-12-23", "data_first": None, "flags": junk}, now=T0)
        self.assertTrue(a["final"])


class Answer(unittest.TestCase):
    def setUp(self):
        self.event = df.step("ads-head", verdict(RT), now=T0)[0]["row"]
        real = df.live_verdict
        self.addCleanup(lambda: setattr(df, "live_verdict", real))

    def live(self, v):
        df.live_verdict = lambda head, fetch=None: (v, {"stamp": "b" * 64, "built_at": "now"})

    def test_fixed_needs_the_live_record_to_agree(self):
        self.live(verdict(RT))
        with self.assertRaisesRegex(ValueError, "still open"):
            df.answer(self.event, "fixed", "row 710")
        self.live(verdict(US))  # another gap doesn't block this answer
        row = df.answer(self.event, "fixed", "row 710", now=later(20))
        self.assertTrue(df.ANSWER.match(row["note"]))
        self.assertEqual((row["event_key"], row["outcome"]), (self.event["event_key"], "handled"))

    def test_a_bigger_failure_cannot_hide_the_gap(self):
        block = "TG-HEALTH: data health 10 under 70"
        self.live(verdict(("120", "RT-OLD", block), reasons=[block]))
        with self.assertRaisesRegex(ValueError, "still open"):
            df.answer(self.event, "fixed", "x")

    def test_waiting_on_andy_to_publish_is_refused(self):
        """23 Dec: the tested fix sat overnight on 'publishing waits on Andy's card'."""
        for why in ("publishing waits on Andy's card", "Andy has not approved the fix", "waits on Andy's yes"):
            with self.assertRaisesRegex(ValueError, "already approved"):
                df.answer(self.event, "unresolved", why, "Andy", "9 AM ET")
        self.assertIn("unresolved:", df.answer(self.event, "unresolved", "needs Andy's yes to pause a live flow", "Andy", "9 AM ET",
                                               "pause")["note"])
        with self.assertRaises(ValueError):
            df.answer(self.event, "unresolved", "3 calls have no outcome")  # no owner, no next check
        self.assertIn("owner: Jay", df.answer(self.event, "unresolved", "3 calls have no outcome", "Jay", "noon ET")["note"])


class Files(unittest.TestCase):
    def test_check_keeps_state_per_day(self):
        d = os.path.join(tempfile.mkdtemp(), "runs", "2026-12-23")
        os.makedirs(d)
        path = os.path.join(d, "verdict.json")
        with open(path, "w") as f:
            json.dump(verdict(RT), f)
        out, sys.stdout = sys.stdout, open(os.devnull, "w")
        try:
            self.assertEqual(df.main(["datafix.py", "check", "ads-head", path]), 0)
        finally:
            sys.stdout.close()
            sys.stdout = out
        self.assertEqual(len(df.load_state(df.state_path(path, "2026-12-23"))["asks"]), 1)
        self.assertEqual(df.load_state("/nonexistent"), {"asks": []})
        self.assertIsNotNone(df._ts("2026-12-23T08:00:00").tzinfo)


if __name__ == "__main__":
    unittest.main()

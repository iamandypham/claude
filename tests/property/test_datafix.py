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
        b, s = df.step("ads-head", verdict(RT), s, now=later(31))
        self.assertEqual(b["row"]["event_key"], a["row"]["event_key"] + ":again")
        self.assertNotIn("row", df.step("ads-head", verdict(RT), s, now=later(41))[0])
        c, _ = df.step("ads-head", verdict(RT), s, said(b["row"]["event_key"], "unresolved: x · owner: Jay · next check: noon", 42), later(43))
        self.assertEqual(c["do"], "post")  # an answer to the second wake counts


class Wait(unittest.TestCase):
    def test_fixed_means_final(self):
        _, s = df.step("ads-head", verdict(RT), now=T0)
        a, _ = df.step("ads-head", verdict(), s, now=later(24))
        self.assertEqual((a["do"], a["final"]), ("post", True))

    def test_unresolved_ends_the_wait_and_is_named(self):
        a, s = df.step("ads-head", verdict(RT), now=T0)
        b, _ = df.step("ads-head", verdict(RT), s, said(a["row"]["event_key"], "unresolved: needs Jay"), later(21))
        self.assertEqual((b["do"], b["final"], len(b["open"])), ("post", False, 1))
        self.assertIn("still open", df.report_problem(b, "All good"))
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
            elif t < 180 and a["do"] == "post":
                self.assertFalse(a["final"])
            t += step

    @given(st.lists(st.text(max_size=20), max_size=4))
    @settings(max_examples=50, deadline=None)
    def test_clean_verdict_is_always_final(self, junk):
        a, _ = df.step("ads-head", {"date": "2026-12-23", "data_first": None, "flags": junk}, now=T0)
        self.assertTrue(a["final"])


class Answer(unittest.TestCase):
    def setUp(self):
        self.event = df.step("ads-head", verdict(RT), now=T0)[0]["row"]
        self.real = df.live_gaps
        self.addCleanup(lambda: setattr(df, "live_gaps", self.real))

    def live(self, found):
        df.live_gaps = lambda head, fetch=None: (found, {"stamp": "b" * 64, "built_at": "now"})

    def test_fixed_needs_the_live_record_to_agree(self):
        self.live(df.gaps(verdict(RT)))
        with self.assertRaisesRegex(ValueError, "still open"):
            df.answer(self.event, "fixed", "row 710")
        self.live(df.gaps(verdict(US)))  # another gap doesn't block this answer
        row = df.answer(self.event, "fixed", "row 710", now=later(20))
        self.assertTrue(df.ANSWER.match(row["note"]))
        self.assertEqual((row["event_key"], row["outcome"]), (self.event["event_key"], "handled"))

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


if __name__ == "__main__":
    unittest.main()

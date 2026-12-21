"""Tracker sync 'Held call keeps show' (n8n GQvBxNetZZm9cLi0), HELD-SHOW-1221.

Show head, 21 Dec 2026: "a held demo loses its show when the follow-up is made by moving the event". The closer moves the
same Calendly event to book the follow-up; the sync then wrote the new date and 'pending', so the show was lost.
"""
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import n8n_node  # noqa: E402

WF = "GQvBxNetZZm9cLi0"
TAB = "Tracker (per booking)"
NOW = 1797886800000  # 21 Dec 2026, 4:00 PM ET
EM = "zztest@example.com"
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")


def row(call, outcome="pending", moves=0, note="", email=EM):
    r = [email + "|+1 555-000-0000"] + [""] * 25
    r[6], r[7], r[8], r[9], r[25] = "2026-12-17", call, str(moves), outcome, note
    return r


def recording(day, mins, email=EM):
    return {"recording_start_time": day + "T18:00:00Z", "recording_end_time": "%sT18:%02d:00Z" % (day, mins),
            "calendar_invitees": [{"email": email}]}


def write(a1, *cells):
    return {"range": "'%s'!%s" % (TAB, a1), "values": [list(cells)]}


def run(rows, meetings=(), data=(), dry=False):
    nodes = {"Config": [{"tab": TAB, "now": NOW}], "Sheet rows": [{"values": rows}],
             "Fathom meetings": [{"items": list(meetings)}]}
    inp = {"body": {"data": [] if dry else list(data)}, "changes": [], "dry_run": dry}
    if dry:
        inp["planned"] = list(data)
    out = n8n_node.run(n8n_node.code(WF, "Held call keeps show"), nodes, input_items=[inp], now_ms=NOW)[0]
    out = out.get("json", out)
    target = out["planned"] if dry else out["body"]["data"]
    return {d["range"].split("!")[1]: d["values"][0] for d in target}, out


MOVE = write("H27:J27", "2026-12-22", 1, "pending")


@needs_node
class HeldCallKeepsShow(unittest.TestCase):
    def test_held_call_moved_as_follow_up_stays_showed(self):
        w, out = run([row("2026-12-21")], [recording("2026-12-21", 45)], [MOVE])
        self.assertEqual(w["J27"], ["showed"])
        self.assertNotIn("H27:J27", w)
        self.assertIn("held 2026-12-21, follow-up moved to 2026-12-22", w["Z27"][0])
        self.assertEqual(len(out["held_shows"]), 1)

    def test_logged_show_is_never_moved(self):
        self.assertEqual(run([row("2026-12-18", "showed")], [], [MOVE])[0], {})

    def test_call_not_held_still_moves(self):
        for meetings in ([], [recording("2026-12-21", 11)], [recording("2026-12-21", 45, "other@example.com")]):
            w, _ = run([row("2026-12-21")], meetings, [MOVE])
            self.assertEqual(w["H27:J27"], ["2026-12-22", 1, "pending"])
            self.assertIn("moved from 2026-12-21", w["Z27"][0])

    def test_early_move_gets_no_note(self):
        self.assertEqual(run([row("2026-12-23")], [], [MOVE])[0], {"H27:J27": ["2026-12-22", 1, "pending"]})

    def test_late_recording_restores_date_and_show(self):
        note = "x | moved from 2026-12-21 (auto, n8n)"
        w, _ = run([row("2026-12-22", moves=1, note=note)], [recording("2026-12-21", 45)])
        self.assertEqual(w["H27:J27"], ["2026-12-21", 1, "showed"])
        self.assertTrue(w["Z27"][0].startswith(note))

    def test_cancel_of_held_call_reads_showed(self):
        rec = [recording("2026-12-21", 45)]
        self.assertEqual(run([row("2026-12-21")], rec, [write("J27", "cancelled")])[0]["J27"], ["showed"])
        self.assertEqual(run([row("2026-12-21", "cancelled")], rec)[0]["J27"], ["showed"])
        self.assertEqual(run([row("2026-12-21")], [], [write("J27", "cancelled")])[0], {"J27": ["cancelled"]})

    def test_no_show_is_left_alone_and_notes_are_kept(self):
        self.assertEqual(run([row("2026-12-21", "no-show")], [recording("2026-12-21", 45)])[0], {})
        w, _ = run([row("2026-12-21", note="old")], [], [MOVE, write("Z27", "old | cash matched")])
        self.assertTrue(w["Z27"][0].startswith("old | cash matched | moved from"))

    def test_dry_run_only_plans(self):
        w, out = run([row("2026-12-21")], [recording("2026-12-21", 45)], [MOVE], dry=True)
        self.assertEqual(w["J27"], ["showed"])
        self.assertEqual(out["body"]["data"], [])

    @given(st.sampled_from(["pending", "cancelled", "no-show", "showed"]), st.integers(0, 59), st.integers(17, 24),
           st.sampled_from([None, MOVE, write("J27", "cancelled"), write("J27", "no-show")]))
    @settings(max_examples=80, deadline=None)
    def test_show_needs_a_recording_and_second_run_is_stable(self, outcome, mins, day, planned):
        call = "2026-12-%02d" % day
        meetings = [recording(call, mins)] if day <= 21 else []
        other = write("C99", "Meta direct")
        w, _ = run([row(call, outcome)], meetings, [other] + ([planned] if planned else []))
        self.assertEqual(w["C99"], ["Meta direct"])
        if "J27" in w and w["J27"] == ["showed"]:
            self.assertGreaterEqual(mins, 12)
            again, _ = run([row(call, "showed")], meetings, [other] + ([planned] if planned == MOVE else []))
            self.assertEqual(again, {"C99": ["Meta direct"]})


if __name__ == "__main__":
    unittest.main()

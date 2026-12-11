#!/usr/bin/env python3
"""Tests for project_rules.py (Andy 9 Dec: rules that can't be skipped)."""
import json, os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from project_rules import check, transcript

ANDY = '<message from="human" trust="principal" author="Andy">do it</message>'
ROUTINE = "This thread is one scheduled run of the routine below."
REPORT = ("mcp__hearthbot__message_coordinator", {"text": "Archive report ... Lessons: none. Board: none."})
LOGROW = ("mcp__Slite__append-blocks", {"noteId": "K4", "sliteml": "2026-12-09 · changed X · why · Andy"})
EDIT = ("mcp__Slite__modify-block", {"noteId": "abc", "sliteml": "new text"})
RES = ("mcp__hearthbot__set_thread_resolved", {"resolved": True})


class P(unittest.TestCase):
    def blocked(self, tool, inp, uses=(), text="", **kw):
        return check(tool, inp, list(uses), text, **kw)

    def test_p2_send_later(self):
        t = "mcp__claude-code-remote__send_later"
        self.assertIn("P2", self.blocked(t, {"initiation": "own_followup", "message": "check stats"}))
        self.assertIn("P2", self.blocked(t, {"initiation": "own_initiative"}))
        self.assertIsNone(self.blocked(t, {"initiation": "human_request"}))

    def test_p3_trigger(self):
        t = "mcp__claude-code-remote__create_trigger"
        self.assertIn("P3", self.blocked(t, {"prompt": "claim_routine_run ..."}))
        self.assertIn("P3", self.blocked(t, {"create_new_session_on_fire": True, "prompt": "do x"}))
        self.assertIsNone(self.blocked(t, {"create_new_session_on_fire": True,
                                           "prompt": "STEP 0 claim_routine_run action claim"}))

    def test_p5_report_needed(self):
        self.assertIn("P5", self.blocked(*RES, text=ANDY))
        self.assertIn("P5", self.blocked(*RES, uses=[("mcp__hearthbot__message_coordinator", {"text": "done"})]))
        self.assertIsNone(self.blocked(*RES, uses=[REPORT]))
        self.assertIsNone(self.blocked(*RES, text=ROUTINE))
        self.assertIsNone(self.blocked("mcp__hearthbot__set_thread_resolved", {"resolved": False}))

    def test_k1_change_log(self):
        self.assertIn("K1", self.blocked(*RES, uses=[EDIT, REPORT]))
        self.assertIn("K1", self.blocked(*RES, uses=[EDIT], text=ROUTINE))
        self.assertIsNone(self.blocked(*RES, uses=[EDIT, LOGROW, REPORT]))
        self.assertIsNone(self.blocked(*RES, uses=[LOGROW], text=ROUTINE))

    def test_k3_find_before_create(self):
        t = "mcp__Slite__create-note"
        self.assertIn("K3", self.blocked(t, {"title": "Audit: booking flow 2026-12-12"}))
        self.assertIn("K3", self.blocked(t, {"title": "X"}, uses=[("mcp__Slite__get-note", {"noteId": "other"})]))
        self.assertIsNone(self.blocked(t, {"title": "X"}, uses=[("mcp__Slite__search-notes", {"query": "booking"})]))
        self.assertIsNone(self.blocked(t, {"title": "X"}, uses=[("mcp__Slite__get-note", {"noteId": "gwzuXC0mBhvPGA"})]))
        self.assertIsNone(self.blocked(t, {"title": "KB Change Log — 2027-01"}))

    def test_a1_outbound(self):
        for t in ("mcp__Project_Blue__send_message", "mcp__Gmail__send_message", "mcp__Gmail__reply"):
            self.assertIn("A1", self.blocked(t, {"to": "x"}, text=ROUTINE))
            self.assertIsNone(self.blocked(t, {"to": "x"}, text=ANDY))
        ghl = "mcp__GoHighLevel__execute_operation"
        self.assertIn("A1", self.blocked(ghl, {"operation": "conversations.send-a-new-message"}))
        self.assertIsNone(self.blocked(ghl, {"operation": "contacts.get-contact"}))
        self.assertIsNone(self.blocked("mcp__Gmail__create_draft", {}))

    def test_k2_negative_claim(self):
        t = "mcp__hearthbot__post_message"
        self.assertIn("K2", self.blocked(t, {"text": "PLAN-T1 has 0 bookings, turn it off."}))
        self.assertIn("K2", self.blocked(t, {"text": "The bot app is not created yet."}))
        self.assertIsNone(self.blocked(t, {"text": "PLAN-T1 has 0 bookings (checked Callix journeys for unknown-ad bookings)."}))
        self.assertIsNone(self.blocked(t, {"text": "The bot is not created yet (unchecked)."}))
        self.assertIsNone(self.blocked(t, {"text": "SCALE cut to $576, read-back done."}))

    def test_m1_parallel_browsers(self):
        bad = [
            ("mcp__hearthbot__post_message", {"text": "Waiting on the shared browser, then I'll finish."}),
            ("mcp__hearthbot__post_message", {"text": "Browser 1 is busy with the Callix thread."}),
            ("mcp__hearthbot__post_message", {"text": "This is queued behind the browser for ~20 min."}),
            ("mcp__hearthbot__message_coordinator", {"text": "Which browser is free? I need a browser slot."}),
            ("mcp__hearthbot__message_coordinator", {"text": "Done, handing Browser 1 back to the coordinator."}),
            ("mcp__hearthbot__message_thread", {"thread_id": "x", "text": "Chrome is in use by me until 1 PM."}),
            ("mcp__hearthbot__update_progress_checklist", {"text": "Run\n\n○ Wait for a free browser"}),
            ("mcp__hearthbot__request_decision", {"question": "Take the shared Chrome now?", "options": []}),
            ("mcp__hearthbot__edit_message", {"text": "One thread drives Chrome at a time, so this waits."}),
        ]
        for tool, inp in bad:
            self.assertIn("M1", self.blocked(tool, inp), inp)
        ok = [
            "Opened my own Chrome window on the Mac and checked the GHL page.",
            "The browser test passed; screenshot attached.",
            "Waiting on Andy's go before the send.",
            "Closed my browser window when done.",
        ]
        for text in ok:
            self.assertIsNone(self.blocked("mcp__hearthbot__post_message", {"text": text}), text)

    def test_c1_commit(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, "tools"))
        open(os.path.join(d, "tools", "check.sh"), "w").write("echo x")
        fail = lambda *a, **k: subprocess.CompletedProcess(a, 1, "FAIL: lint\n", "")
        ok = lambda *a, **k: subprocess.CompletedProcess(a, 0, "", "")
        self.assertIn("C1", self.blocked("Bash", {"command": f'git -C {d} commit -m x'}, run=fail))
        self.assertIn("C1", self.blocked("Bash", {"command": 'git add . && git commit -m x'}, run=fail, cwd=d))
        self.assertIsNone(self.blocked("Bash", {"command": "git commit -m x"}, run=ok, cwd=d))
        self.assertIsNone(self.blocked("Bash", {"command": "git status"}, run=fail, cwd=d))

    def test_transcript_parse(self):
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        f.write(json.dumps({"message": {"content": [{"type": "tool_use", "name": "X", "input": {"a": 1}}]}}) + "\n")
        f.write(json.dumps({"message": {"content": ANDY}}) + "\n"); f.close()
        uses, text = transcript(f.name)
        self.assertEqual(uses, [("X", {"a": 1})])
        self.assertIn('from="human" trust="principal"', text)

    def test_fail_open_cli(self):
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "project_rules.py")],
                           input="not json", capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()

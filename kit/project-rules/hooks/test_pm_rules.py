#!/usr/bin/env python3
"""Tests for pm_rules.py. Run: python3 test_pm_rules.py -q"""
import json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from pm_rules import DEFAULTS, check, load_config, card_ids, own_usage, turn_uses

# Fixed settings, so editing pm_rules.json for your project doesn't break these tests.
CFG = dict(DEFAULTS, kb=dict(DEFAULTS["kb"], write_tools=["mcp__Slite__append-blocks", "mcp__Slite__modify-block"],
                             log_tool="mcp__Slite__append-blocks", create_tool="mcp__Slite__create-note",
                             create_exempt_title="KB Change Log", search_tools=["mcp__Slite__search-notes"]),
           gates=[{"id": "G1", "write": "__update_workflow$", "read": "__get_workflow_details$", "message": "back up first"}],
           banned_phrases=[{"id": "B1", "regex": r"\bshared browser\b", "message": "rewrite it"}])
THREAD = "You are a Thread Session created by this project"
ROUTINE = "This thread is one scheduled run of the routine below."
REPORT = ("mcp__hearthbot__message_coordinator", {"text": "Archive report. Lessons: none. Board: none."})
LOGROW = ("mcp__Slite__append-blocks", {"noteId": "K", "sliteml": "2026-12-13 · changed X · why · owner"})
EDIT = ("mcp__Slite__modify-block", {"noteId": "abc", "sliteml": "new text"})
WRAP = ("mcp__hearthbot__post_message", {"text": "Done. Nothing needed, resolving."})
RES = ("mcp__hearthbot__set_thread_resolved", {"resolved": True})


def jsonl(*objs):
    f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
    for o in objs:
        f.write(json.dumps(o) + "\n")
    f.close()
    return f.name


def write(path, body):
    with open(path, "w") as f:
        f.write(body)


class T(unittest.TestCase):
    def test_live_config_loads(self):
        live = load_config(os.path.join(HERE, "pm_rules.json"))
        self.assertIsNone(check("mcp__hearthbot__post_message", {"text": "Hello."}, [], "", cfg=live, person=True))

    def c(self, tool, inp, uses=(), text="", **kw):
        return check(tool, inp, list(uses), text, cfg=CFG, **kw)

    def test_p2_send_later(self):
        t = "mcp__claude-code-remote__send_later"
        self.assertIn("P2:", self.c(t, {"initiation": "own_followup"}))
        self.assertIn("P2b", self.c(t, {"initiation": "human_request"}))
        self.assertIn("281,325", self.c(t, {"initiation": "human_request"}, usage=281325))
        self.assertIsNone(self.c(t, {"initiation": "human_schedule"}, usage=90000))

    def test_p3_trigger(self):
        t = "mcp__claude-code-remote__create_trigger"
        self.assertIn("P3", self.c(t, {"prompt": "x"}))
        self.assertIsNone(self.c(t, {"prompt": "x", "create_new_session_on_fire": True}))
        cfg = dict(CFG, routine_guard="claim_routine_run")
        self.assertIn("P3", check(t, {"prompt": "x", "create_new_session_on_fire": True}, [], "", cfg=cfg))

    def test_p5_k1_resolve(self):
        self.assertIn("P5", self.c(*RES, [WRAP]))
        self.assertIsNone(self.c(*RES, [WRAP, REPORT]))
        self.assertIn("K1", self.c(*RES, [EDIT, WRAP, REPORT]))
        self.assertIsNone(self.c(*RES, [EDIT, LOGROW, WRAP, REPORT]))
        self.assertIsNone(self.c(*RES, [WRAP], text=ROUTINE))  # routine runs skip the report
        self.assertIsNone(self.c("mcp__hearthbot__set_thread_resolved", {"resolved": True, "thread_id": "cmsg_x"}))

    def test_w1_wrapup(self):
        self.assertIn("W1", self.c(*RES, [("mcp__hearthbot__post_message", {"text": "Here it is."}), REPORT]))

    def test_w2_promised_check(self):
        promise = ("mcp__hearthbot__post_message", {"text": "I check again at 6:05 PM ET."})
        work = ("Bash", {"command": "curl x"})
        r = self.c("mcp__hearthbot__no_reply_needed", {}, [promise, work], turn=[work])
        self.assertIn("W2", r)
        self.assertIsNone(self.c("mcp__hearthbot__no_reply_needed", {}, [promise], turn=[]))

    def test_k2_checked_claims(self):
        t = "mcp__hearthbot__post_message"
        self.assertIn("K2", self.c(t, {"text": "The workflow is not live yet."}))
        self.assertIsNone(self.c(t, {"text": "The workflow is not live yet (checked the n8n list)."}))
        self.assertIsNone(self.c(t, {"text": "0 bookings today, unchecked."}))

    def test_k3_find_before_create(self):
        t = "mcp__Slite__create-note"
        self.assertIn("K3", self.c(t, {"title": "New SOP"}))
        self.assertIsNone(self.c(t, {"title": "New SOP"}, [("mcp__Slite__search-notes", {"query": "sop"})]))
        self.assertIsNone(self.c(t, {"title": "KB Change Log - 2026-12"}))

    def test_a1_outbound(self):
        t = "mcp__Gmail__send_message"
        self.assertIn("A1", self.c(t, {"to": "x"}, text=ROUTINE))
        self.assertIsNone(self.c(t, {"to": "x"}, person=True))

    def test_d1_cards(self):
        cards = ["cmsg_A1"]
        self.assertIn("D1", self.c(*RES, [WRAP, REPORT], text=THREAD, cards=cards))
        rep = ("mcp__hearthbot__message_coordinator", {"text": "Lessons: none. Board: none. Cards: cmsg_A1"})
        self.assertIsNone(self.c(*RES, [WRAP, rep], text=THREAD, cards=cards))
        relay = '<relay from="thread">report Cards: cmsg_B2</relay>'
        self.assertIn("D1", self.c("mcp__hearthbot__no_reply_needed", {}, [], text=relay))
        done = ("mcp__hearthbot__set_thread_resolved", {"resolved": True, "thread_id": "cmsg_B2"})
        self.assertIsNone(self.c("mcp__hearthbot__no_reply_needed", {}, [done], text=relay))

    def test_gate_and_banned_phrase(self):
        t = "mcp__n8n-abc123__update_workflow"
        self.assertIn("G1", self.c(t, {"workflowId": "w"}))
        self.assertIsNone(self.c(t, {"workflowId": "w"}, [("mcp__n8n-abc123__get_workflow_details", {})]))
        self.assertIn("B1", self.c("mcp__hearthbot__post_message", {"text": "waiting on the shared browser"}))

    def test_c1_commit_runs_check(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "tools"))
        write(os.path.join(d, "tools", "check.sh"), "echo broken; exit 1\n")
        r = self.c("Bash", {"command": f"git -C {d} commit -m x"})
        self.assertIn("C1", r)
        write(os.path.join(d, "tools", "check.sh"), "exit 0\n")
        self.assertIsNone(self.c("Bash", {"command": f"git -C {d} commit -m x"}))

    def test_transcript_readers(self):
        gs = "mcp__claude-code-remote__get_session"
        p = jsonl({"message": {"content": [{"type": "tool_use", "id": "s", "name": gs, "input": {}}]}},
                  {"message": {"content": [{"type": "tool_result", "tool_use_id": "s", "content": '{"used_tokens":120000}'}]}},
                  {"message": {"content": [{"type": "tool_use", "id": "d", "name": "mcp__hearthbot__request_decision", "input": {}}]}},
                  {"message": {"content": [{"type": "tool_result", "tool_use_id": "d", "content": "posted cmsg_CARD1"}]}},
                  {"type": "user", "message": {"content": "<wake reason=\"mention\">hi</wake>"}},
                  {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "b", "name": "Bash", "input": {}}]}})
        self.assertEqual(own_usage(p), 120000)
        self.assertEqual(card_ids(p), ["cmsg_CARD1"])
        self.assertEqual([n for n, _ in turn_uses(p)], ["Bash"])

    def test_hook_fails_open_and_blocks(self):
        hook = os.path.join(HERE, "pm_rules.py")
        bad = subprocess.run([sys.executable, hook], input="not json", capture_output=True, text=True)
        self.assertEqual(bad.returncode, 1)  # says it crashed, blocks nothing
        p = jsonl({"x": 1})
        ev = json.dumps({"tool_name": "mcp__claude-code-remote__send_later", "tool_input": {"initiation": "own"},
                         "transcript_path": p})
        r = subprocess.run([sys.executable, hook], input=ev, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("P2", r.stderr)


if __name__ == "__main__":
    unittest.main()

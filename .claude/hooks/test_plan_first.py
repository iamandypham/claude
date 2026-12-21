#!/usr/bin/env python3
"""Tests for plan_first.py (PF1). Run: python3 .claude/hooks/test_plan_first.py -q"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["PLAN_FIRST_WAIT"] = "0.5"
import plan_first as pf  # noqa: E402

POST = "mcp__hearthbot__post_message"
WRITE = "mcp__Slite__create-note"
NORMAL = "**Plan (normal)**\nGoal: more shows\n**Why this way:** it worked in Oct\nSteps: 1. x\nDone when: tested"


def load(path):
    with open(path) as f:
        return json.load(f)


def wake(text, mid="cmsg_1"):
    return ('<wake reason="mention" current-time="x"><message trigger="true" from="human" trust="principal" author="A" '
            'id="%s">%s</message></wake>' % (mid, text))


class PF1(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        os.environ["PLAN_FIRST_DIR"] = self.d.name
        self.t = os.path.join(self.d.name, "t.jsonl")

    def tearDown(self):
        self.d.cleanup()
        os.environ.pop("PLAN_FIRST_DIR")

    def ask(self, text, mid="cmsg_1"):
        return pf.on_prompt("s", wake(text, mid))

    def call(self, tool, inp=None, **kw):
        return pf.on_tool(dict({"session_id": "s", "tool_name": tool, "tool_input": inp or {}, "transcript_path": self.t}, **kw))

    def say(self, *rows):
        with open(self.t, "w") as f:
            for role, text in rows:
                f.write(json.dumps({"type": role, "message": {"role": role, "content": [{"type": "text", "text": text}]}}) + "\n")

    def test_thread_blocks_change_until_plan_posted_then_runs(self):
        self.assertIn("Never wait for approval", self.ask("build me a page"))
        self.assertIsNone(self.call("mcp__Slite__search-notes"))
        self.assertIsNone(self.call("WebSearch"))
        self.assertIn("PF1", self.call(WRITE))
        self.call(POST, {"text": "On it, checking."})
        self.assertIn("PF1", self.call(WRITE))
        self.call(POST, {"text": NORMAL})
        self.assertIsNone(self.call(WRITE))

    def test_new_task_needs_new_plan_but_yes_stop_question_do_not(self):
        self.ask("build me a page")
        self.call(POST, {"text": NORMAL})
        for n, t in enumerate(["yes do all of it", "stop", "Pause that ad now", "why is that?", "thanks"]):
            self.assertEqual(self.ask(t, "k%d" % n), "", t)
            self.assertIsNone(self.call(WRITE), t)
        self.assertTrue(self.ask("Now write the email for Nathan", "n1"))
        self.assertIn("PF1", self.call(WRITE))
        self.call(POST, {"text": "**Plan (quick)** Draft the email. Why: he asked today."})
        self.assertIsNone(self.call(WRITE))

    def test_same_message_relayed_again_is_not_a_new_ask(self):
        self.ask("build me a page")
        self.call(POST, {"text": NORMAL})
        again = '<relay from="coordinator"><cited id="cmsg_1" author="user" name="K">build me a page</cited></relay>'
        self.assertEqual(pf.on_prompt("s", again), "")
        self.assertIsNone(self.call(WRITE))

    def test_bots_and_notifications_are_not_asks(self):
        for p in ["<task-notification>build it</task-notification>", "[SYSTEM NOTIFICATION - NOT USER INPUT]\nmake a page"]:
            self.assertEqual(pf.on_prompt("b", p), "", p)

    def test_thread_started_by_the_coordinator_alone_is_gated(self):
        spawn = '<relay from="coordinator" session="x" reason="spawn"><note>Cut the runs</note></relay>'
        real = ('<session-context nonce="a">\nBelow is context\n</session-context nonce="a">\n\n<wake reason="spawn">\n  <message '
                'trigger="true" from="system" trust="principal" role="initiator">You are a Thread Session</message>\n</wake>\n\n')
        for n, p in enumerate([spawn, real, real + spawn, "<coordinator-relay>\n" + spawn + "</coordinator-relay>",
                               '<wake reason="mention"><message trigger="true" from="system" trust="principal" role="initiator">'
                               'x</message>' + spawn + "</wake>"]):
            s = "sp%d" % n
            self.assertIn("mcp__hearthbot__post_message", pf.on_prompt(s, p))
            self.assertIn("post it with", self.call(WRITE, session_id=s))
            self.call(POST, {"text": NORMAL}, session_id=s)
            self.assertIsNone(self.call(WRITE, session_id=s))
            note = '<relay from="coordinator" session="x"><note>Now also fix the page</note></relay>'
            self.assertEqual(pf.on_prompt(s, note), "")  # same goal, no new words from a person
            self.assertIsNone(self.call(WRITE, session_id=s))

    def test_scheduled_run_shows_plan_as_text(self):
        prompt = "This is " + pf.ROUTINE_MARK + " X. Update the sheet."
        self.assertIn("scheduled run", pf.on_prompt("s", prompt))
        self.say(("user", prompt), ("assistant", "Reading."))
        self.assertIn("PF1", self.call(WRITE))
        self.say(("user", prompt), ("assistant", "**Plan (quick)** Fill the row. Why: daily job."))
        self.assertIsNone(self.call(WRITE))

    def test_run_can_show_its_plan_in_a_tool_call_when_its_text_is_lost(self):
        prompt = "This thread is " + pf.ROUTINE_MARK + " below. Update the sheet."
        plan = "Plan (quick) Fill the row. Why: daily job."
        show = "python3 /x/.claude/hooks/plan_first.py show <<'PLAN'\n" + plan + "\nPLAN"
        for n, (tool, inp) in enumerate([("mcp__hearthbot__update_progress_checklist", {"text": plan + "\n\n\u2731 Fill it"}),
                                         ("Bash", {"command": show}), (POST, {"text": plan})]):
            s = "r%d" % n
            self.assertIn("update_progress_checklist", pf.on_prompt(s, prompt))
            self.say(("user", prompt), ("assistant", "I'm filling in the row."))  # what is left of a lost plan
            self.assertIn("update_progress_checklist", self.call(WRITE, session_id=s))
            self.call("mcp__hearthbot__update_progress_checklist", {"text": "Fill the row\n\n\u2731 Fill it"}, session_id=s)
            self.assertIn("PF1", self.call(WRITE, session_id=s))
            self.assertIsNone(self.call(tool, inp, session_id=s))
            self.assertIsNone(self.call(WRITE, session_id=s), tool)

    def test_thread_plan_must_be_a_message(self):
        self.ask("build me a page")
        self.call("mcp__hearthbot__update_progress_checklist", {"text": NORMAL})
        self.assertIn("post it with", self.call(WRITE))

    def test_plain_session_old_plan_does_not_count(self):
        pf.on_prompt("s", "fix the header")
        self.say(("user", "build x"), ("assistant", "Plan (quick) x. Why: y"), ("user", "fix the header"))
        self.assertIn("PF1", self.call("Edit", {"file_path": "/home/user/r/a.py"}))
        self.say(("user", "fix the header"), ("assistant", "Plan (quick) fix it. Why: broken"))
        self.assertIsNone(self.call("Edit", {"file_path": "/home/user/r/a.py"}))

    def test_plan_that_reaches_the_transcript_late_still_counts(self):
        pf.on_prompt("s", "fix the header")
        self.say(("user", "fix the header"))
        late = threading.Timer(0.2, self.say, [("user", "fix the header"), ("assistant", "Plan (quick) fix it. Why: broken")])
        late.start()
        self.assertIsNone(self.call("Edit", {"file_path": "/home/user/r/a.py"}))
        late.join()

    def test_unreadable_transcript_fails_open(self):
        pf.on_prompt("s", "fix the header")
        self.assertIsNone(self.call("Edit", {"file_path": "/home/user/r/a.py"}))

    def test_helpers_not_gated(self):
        self.ask("build me a page")
        self.assertIsNone(self.call(WRITE, agent_id="a1"))

    def test_plan_parts(self):
        self.assertIsNone(pf.plan_gap(NORMAL))
        self.assertIn("steps", pf.plan_gap("Plan (normal)\nGoal: a\nWhy: b\nDone when: c"))
        self.assertIn("copying", pf.plan_gap(NORMAL.replace("normal", "big")))
        self.assertIsNone(pf.plan_gap(NORMAL.replace("normal", "big") + "\nChecked: a\nCopying: b\nCould go wrong: c"))
        self.assertTrue(pf.plan_gap("The plan is to go"))

    def test_what_counts_as_a_change(self):
        yes = [WRITE, "mcp__Slite__append-blocks", "mcp__n8n-aed53206__publish_workflow", "mcp__Gmail__send_message",
               "mcp__Google_Sheets__update_values", "mcp__Claude_Docs__batch", "mcp__Asana__create_tasks",
               "mcp__Typeform__forms-public_create_form", "mcp__remote-devices__device_commit_files",
               "mcp__Project_Blue__send_message", "mcp__claude-artifacts__publish_files", "mcp__n8n__operate"]
        no = ["mcp__Slite__get-note", "mcp__hearthbot__react", "mcp__memory__memory_write", "mcp__Jeremy_AI__send_message",
              "mcp__Jeremy_AI-c50d9027__send_message", "mcp__n8n__claim_routine_run", "mcp__Callix__list_payments", "Read",
              "mcp__claude-code-remote__send_later", "mcp__Whop__get_account", "mcp__Typeform__forms-public_get_form",
              "mcp__Gmail__search_threads", "mcp__remote-devices__device_list_dir", "Agent", "mcp__Slite__ask-slite"]
        self.assertEqual([t for t in yes if not pf.changes_something(t, {})], [])
        self.assertEqual([t for t in no if pf.changes_something(t, {})], [])
        b = lambda c: pf.changes_something("Bash", {"command": c})
        self.assertTrue(b("cd x && git commit -m y"))
        self.assertTrue(b("gh api -X PUT repos/a/b/pulls/1/merge"))
        self.assertFalse(b("git status; gh api repos/a/b/pulls"))
        self.assertFalse(b("cat > n.md <<'E'\ngit push\nE"))
        self.assertFalse(pf.changes_something("Write", {"file_path": "/tmp/a/scratchpad/x.py"}))

    def test_install_merges_and_is_idempotent(self):
        c = os.path.join(self.d.name, ".claude")
        os.makedirs(c)
        with open(os.path.join(c, "settings.json"), "w") as f:
            json.dump({"model": "x", "hooks": {"PreToolUse": [{"matcher": "A", "hooks": []}]}}, f)
        self.assertIn("installed", pf.install(self.d.name))
        cfg = load(os.path.join(c, "settings.json"))
        self.assertEqual((cfg["model"], len(cfg["hooks"]["PreToolUse"])), ("x", 2))
        self.assertIn("already", pf.install(self.d.name))
        self.assertTrue(os.path.exists(os.path.join(c, "plan_first.py")))

    def test_wired_in_repo_settings_and_runs_as_a_process(self):
        cfg = load(os.path.join(HERE, "..", "settings.json"))["hooks"]
        for ev in ("PreToolUse", "UserPromptSubmit"):
            self.assertIn("plan_first.py", json.dumps(cfg[ev]))
        run = lambda ev: subprocess.run([sys.executable, os.path.join(HERE, "plan_first.py")], input=json.dumps(ev),
                                        capture_output=True, text=True, env=os.environ)
        r = run({"hook_event_name": "UserPromptSubmit", "session_id": "p", "prompt": wake("build a page")})
        self.assertIn("PLAN FIRST", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])
        r = run({"hook_event_name": "PreToolUse", "session_id": "p", "tool_name": WRITE, "tool_input": {}})
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()

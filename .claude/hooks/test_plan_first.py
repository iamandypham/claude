#!/usr/bin/env python3
"""Tests for plan_first.py (PF1). Run: python3 .claude/hooks/test_plan_first.py -q"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

os.environ["HOOK_CRASH_LOG"] = os.devnull  # tests break rules on purpose; that isn't news for a live session

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["PLAN_FIRST_WAIT"] = "0.5"
import plan_first as pf  # noqa: E402

POST = "mcp__hearthbot__post_message"
WRITE = "mcp__Slite__create-note"
PLAN = """**Plan**
**Goal:** more people show up to calls. A failure is more cancels.
**Options:**
1. A better reminder text. Wins if people forget.
2. A call from the closer an hour before. Wins if people don't trust us yet.
3. Unusual: ask them to pick a new time first. Wins if they were never going to come.
Picked: 1, with the question from 3
**Why this way:** the reminder is the only step every booker sees
**Research** (where I look, and what it has to answer)
1. Tracker tab "Per booking", last 60 days: which hour do no-shows book in?
2. The texts sent before 20 calls that showed and 20 that didn't: what differs?
3. Calendly's reminder docs: how late can a reminder go out?
4. Reddit r/sales, search "no show": what do reps say works?
5. Our cancel replies in GHL since October: what reason do people give?
**Creative angles:**
1. Dentists, who lose money on every empty chair. How: search "dental no-show reminder trial". Adapt: their timing.
2. Airlines. How: read how check-in opens 24 hours before. Adapt: a "check in for your call" step.
3. People who came back after missing a call. How: Fathom search "sorry I missed". Adapt: use their reason.
**References:**
1. Our October reminder. Winner: 61% showed. Take: the first line.
2. Our November reminder, which flopped. Take: what it left out.
3. A dentist chain's text. Winner: Aspen Dental, a big name. Take: the confirm question.
**Steps:**
1. Read the sources, write what they say, check each has a link
2. Write the reminder
   * Research says: keep it short
3. Test it on a test contact
**Judge:** a consultant on "copy", started after this plan, sees the text before the test
**Quality checks:** the text names the time and the closer
**Could go wrong:** it sends twice, so check the log first
**Done when:** one real reminder is read back"""
SHORT_ONES = ["Plan (quick) Draft the email. Why: he asked today.",
              "**Plan (normal)**\nGoal: more shows\n**Why this way:** it worked\nSteps: 1. x\nDone when: tested",
              "**Plan (big)**\nGoal: a\nWhy: b\nSteps: 1. x\nDone when: c\nChecked: a\nCopying: b\nCould go wrong: c"]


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
        self.call(POST, {"text": PLAN})
        self.assertIsNone(self.call(WRITE))

    def test_new_task_needs_new_plan_but_yes_stop_question_do_not(self):
        self.ask("build me a page")
        self.call(POST, {"text": PLAN})
        for n, t in enumerate(["yes do all of it", "stop", "Pause that ad now", "why is that?", "thanks"]):
            self.assertEqual(self.ask(t, "k%d" % n), "", t)
            self.assertIsNone(self.call(WRITE), t)
        self.assertTrue(self.ask("Now write the email for Nathan", "n1"))
        self.assertIn("PF1", self.call(WRITE))
        self.call(POST, {"text": PLAN})
        self.assertIsNone(self.call(WRITE))

    def test_same_message_relayed_again_is_not_a_new_ask(self):
        self.ask("build me a page")
        self.call(POST, {"text": PLAN})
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
            self.call(POST, {"text": PLAN}, session_id=s)
            self.assertIsNone(self.call(WRITE, session_id=s))
            note = '<relay from="coordinator" session="x"><note>Now also fix the page</note></relay>'
            self.assertEqual(pf.on_prompt(s, note), "")  # same goal, no new words from a person
            self.assertIsNone(self.call(WRITE, session_id=s))

    def test_wakes_the_prompt_hook_never_saw_are_read_from_the_transcript(self):
        # 24 Dec, both projects: three wakes queued as the thread opened, the hook fired for the last one only
        last = '<wake reason="thread-computer-status"><system-note>status=not_linked</system-note></wake>'
        spawn = ('<session-context nonce="a">\nx\n</session-context nonce="a">\n\n<wake reason="spawn"><message trigger="true" from="system" '
                 'trust="principal" role="initiator">x</message></wake>\n<relay from="coordinator" session="x" reason="spawn"><note>Cut the runs</note></relay>')
        asks = [[spawn], [spawn, wake("audit the repo", "cmsg_q")], [wake("audit the repo", "cmsg_q")]]
        pr = json.dumps({"type": "pr-link", "url": "x"}) + "\n"
        for n, queued in enumerate(asks):
            rows = [("user", q) for q in queued] + [("user", last)]
            for kept in ("before", "after", "pr-link only", "no file"):  # when the rows reach the transcript, if they ever do
                s = "q%d%s" % (n, kept)
                ev = {"session_id": s, "transcript_path": self.t, "tool_name": WRITE, "tool_input": {}}
                self.say(*(rows if kept == "before" else []))
                if kept == "pr-link only":
                    with open(self.t, "w") as f:
                        f.write(pr)
                if kept == "no file":
                    os.remove(self.t)
                self.assertIn("post_message", pf.waiting(ev) + pf.on_prompt(s, last), s)
                if kept == "after":
                    self.say(*rows)
                pf.waiting(ev)
                self.assertIn("post it with", pf.on_tool(ev), s)
                self.call(POST, {"text": PLAN}, session_id=s)
                self.assertEqual(pf.waiting(ev), "")
                self.assertIsNone(pf.on_tool(ev), s)  # asked once, not again for the same wakes
                self.assertEqual(pf.on_prompt(s, last.replace("not_linked", "linked")), "")  # the computer was linked later
        self.say(("user", spawn), ("user", last))
        pf.save("old", {"need": False, "thread": True})  # a thread already running when this shipped
        self.assertEqual(pf.waiting({"session_id": "old", "transcript_path": self.t}), "")
        self.assertFalse(pf.load("old")["need"])

    def test_scheduled_run_shows_plan_as_text(self):
        prompt = "This is " + pf.ROUTINE_MARK + " X. Update the sheet."
        self.assertIn("scheduled run", pf.on_prompt("s", prompt))
        self.say(("user", prompt), ("assistant", "Reading."))
        self.assertIn("PF1", self.call(WRITE))
        self.say(("user", prompt), ("assistant", PLAN))
        self.assertIsNone(self.call(WRITE))

    def test_run_can_show_its_plan_in_a_tool_call_when_its_text_is_lost(self):
        prompt = "This thread is " + pf.ROUTINE_MARK + " below. Update the sheet."
        plan = PLAN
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
        self.call("mcp__hearthbot__update_progress_checklist", {"text": PLAN})
        self.assertIn("post it with", self.call(WRITE))

    def test_plain_session_old_plan_does_not_count(self):
        pf.on_prompt("s", "fix the header")
        self.say(("user", "build x"), ("assistant", PLAN), ("user", "fix the header"))
        self.assertIn("PF1", self.call("Edit", {"file_path": "/home/user/r/a.py"}))
        self.say(("user", "fix the header"), ("assistant", PLAN))
        self.assertIsNone(self.call("Edit", {"file_path": "/home/user/r/a.py"}))

    def test_waiting_for_a_late_plan_reads_an_unchanged_transcript_once(self):
        pf.on_prompt("s", "fix the header")
        self.say(("user", "fix the header"))
        with mock.patch.object(pf, "said_since_ask", wraps=pf.said_since_ask) as read:
            self.assertIn("PF1", self.call("Edit", {"file_path": "/home/user/r/a.py"}))
        self.assertEqual(read.call_count, 1)

    def test_plan_that_reaches_the_transcript_late_still_counts(self):
        pf.on_prompt("s", "fix the header")
        self.say(("user", "fix the header"))
        late = threading.Timer(0.2, self.say, [("user", "fix the header"), ("assistant", PLAN)])
        late.start()
        self.assertIsNone(self.call("Edit", {"file_path": "/home/user/r/a.py"}))
        late.join()

    def test_unreadable_transcript_fails_open(self):
        pf.on_prompt("s", "fix the header")
        self.assertIsNone(self.call("Edit", {"file_path": "/home/user/r/a.py"}))

    def test_helpers_not_gated(self):
        self.ask("build me a page")
        self.assertIsNone(self.call(WRITE, agent_id="a1"))

    def test_full_plan_passes_and_the_old_short_ones_do_not(self):
        self.assertIsNone(pf.plan_gap(PLAN))
        self.assertIsNone(pf.plan_gap("Study done.\n\n" + PLAN.replace("**Plan**", "**Plan (normal)**, as asked")))
        self.assertIsNone(pf.plan_gap(PLAN.replace("**Research** (", "## Research (").replace("**Steps:**", "### Steps")))
        for old in SHORT_ONES:
            self.assertIn("research:", pf.plan_gap(old))
        self.assertIn("no plan found", pf.plan_gap("The plan is to go"))

    def test_every_section_is_needed(self):
        for name in pf.SECTIONS:
            cut = re.sub(r"(?ims)^\*\*%s\b.*?(?=^\*\*|\Z)" % name, "", PLAN)
            self.assertIn("missing: " + name + ":", pf.plan_gap(cut))

    def test_vague_items_do_not_count(self):
        for a, b, want in [("which hour do no-shows book in?", "look at it", "research has 4 of the 5"),
                           ("How: search", "Search", "creative angles has 2 of the 3"),
                           ("Take: the first line.", "It's good.", "references has 2 of the 3"),
                           ("Winner: 61% showed.", "It looks nice.", "Winner:"),
                           ("3. Test it on a test contact\n", "", "steps has 2 of the 3"),
                           ("3. Unusual: ask them to pick a new time first. Wins if they were never going to come.\n", "",
                            "options has 2 of the 3"),
                           ("Unusual: ask", "Ask", "Unusual:"), ("Picked: 1", "So 1", "Picked:"),
                           ("Reddit r/sales, search", "A sales blog, search", "where real people talk"),
                           ("a consultant on \"copy\", started after this plan, sees the text before the test", "none", "because")]:
            self.assertIn(want, pf.plan_gap(PLAN.replace(a, b)))

    def test_small_job_can_skip_the_judge_with_a_reason(self):
        self.assertIsNone(pf.plan_gap(re.sub(r"(?m)^\*\*Judge:.*$", "**Judge:** none, because it is one typo", PLAN)))

    def test_judge_step_names_the_tool_or_explains_it_without_the_repo(self):
        self.assertIn(pf.CONSULT, self.ask("design a page"))
        keep, pf.CONSULT = pf.CONSULT, "/nowhere/consultant.py"
        try:
            told = pf.on_prompt("s9", wake("design a page", "z"))
        finally:
            pf.CONSULT = keep
        self.assertIn("never your plan", told)
        self.assertNotIn("/nowhere", told)

    def test_making_rules_name_the_research_tool_or_explain_it_without_the_repo(self):
        text = pf.on_prompt("mk", wake("build a page"))
        for part in ("MAKING THE FINISHED THING", "20 sources, 6 of them social", "3 real rough versions", "research.py"):
            self.assertIn(part, text)
        real, pf.RESEARCH = pf.RESEARCH, "/nowhere/research.py"
        self.addCleanup(setattr, pf, "RESEARCH", real)
        text = pf.on_prompt("mk2", wake("build a page"))
        self.assertNotIn("research.py", text)
        self.assertIn("6 of them social posts", text)

    def test_hand_over_asks_once_for_the_source_check(self):
        run = lambda name="", ev="PreToolUse", **inp: pf.hand_over({"session_id": "ho", "hook_event_name": ev, "tool_name": name, "tool_input": inp})
        mk = lambda name, **inp: pf.note_making({"session_id": "ho", "tool_name": name, "tool_input": inp})
        pf.on_prompt("ho", "write the report")
        self.assertIsNone(run(ev="Stop"))  # nothing made
        mk("Write", file_path="/x/progress.md")
        self.assertIsNone(run(ev="Stop"))
        with tempfile.TemporaryDirectory() as d:
            os.environ["RESEARCH_PASSES"] = os.path.join(d, "passes.jsonl")
            self.addCleanup(os.environ.pop, "RESEARCH_PASSES", None)
            f = os.path.join(d, "report.md")

            def put(text):
                with open(f, "w") as h:
                    h.write(text)
            put("hi")
            pf.note_making({"session_id": "ho", "tool_name": "Bash", "cwd": d, "tool_input": {"command": "cat > report.md <<'E'\nhi\nE"}})
            self.assertIn("research.py check " + f, run(ev="Stop"))
            mk("Bash", command="python3 a/research.py check %s; true" % f)  # ran it, didn't pass
            self.assertIn("last time", run(ev="Stop"))
            self.assertIsNone(run(ev="Stop"))  # twice at most
            pf.on_prompt("ho", "now make the page")
            made = lambda: pf.note_making({"session_id": "ho", "tool_name": "Write", "cwd": d, "tool_input": {"file_path": "report.md"}})
            made()
            with open(os.environ["RESEARCH_PASSES"], "w") as p:
                p.write(json.dumps({f: hashlib.sha256(b"hi").hexdigest()}) + "\n")
            self.assertNotIn("research.py check", run(ev="Stop"))
            self.assertIsNone(run(ev="Stop"))
            pf.on_prompt("ho", "fix the page")
            made()
            put("changed after the pass")
            self.assertIn("research.py check", run(ev="Stop"))

    def test_hand_over_in_a_thread_waits_for_the_file(self):
        pf.on_prompt("hot", wake("write the report"))
        pf.note_making({"session_id": "hot", "tool_name": "Write", "tool_input": {"file_path": "/mnt/project-files/a/report.md"}})
        ev = {"session_id": "hot", "hook_event_name": "PreToolUse", "tool_name": POST, "tool_input": {"text": "halfway"}}
        self.assertIsNone(pf.hand_over({"session_id": "hot", "hook_event_name": "Stop"}))
        self.assertIsNone(pf.hand_over(ev))
        ev["tool_input"]["attached_outputs"] = [{"kind": "file", "ref": "/mnt/project-files/a/report.md"}]
        self.assertIn("HO1", pf.hand_over(ev))
        self.assertIsNone(pf.hand_over(ev))
        pf.on_prompt("hot2", wake("write the report"))  # built by a script, first seen when it is attached
        ev = dict(ev, session_id="hot2", tool_input={"text": "x", "attached_outputs": [{"kind": "file", "ref": "/mnt/project-files/a/report.docx"}]})
        self.assertIn("HO1", pf.hand_over(ev))
        with tempfile.TemporaryDirectory() as d:  # notes written along the way aren't what is handed over (24 Dec, first live use)
            for n in ("notes.md", "report.md"):
                with open(os.path.join(d, n), "w") as f:
                    f.write(n)
            pf.on_prompt("hot3", wake("write the report"))
            pf.note_making({"session_id": "hot3", "tool_name": "Write", "cwd": d, "tool_input": {"file_path": "notes.md"}})
            ev = dict(ev, session_id="hot3", tool_input={"text": "x", "attached_outputs": [{"kind": "file", "ref": os.path.join(d, "report.md")}]})
            said = pf.hand_over(ev)
            self.assertIn("report.md", said)
            self.assertNotIn("notes.md", said)

    def test_a_compacted_conversation_is_not_a_new_ask(self):
        """24 Dec: the summary put in front of Claude after compaction closed the gate again, hours into the work."""
        text = "This session is being continued from a previous conversation that ran out of context. The user asked to build and fix it."
        self.assertEqual(pf.asks(text), [])
        self.assertEqual(pf.asks("[Image: original 1440x3733, displayed at 771x2000. Multiply coordinates by 1.87 to map to original image.]"), [])

    def test_table_rows_count_as_items(self):
        start, end = PLAN.index("1. Tracker"), PLAN.index("**Creative")
        table = "| Where | Question |\n|---|---|\n| tab A | x? |\n| tab B | y? |\n| tab C | z? |\n| X posts | w? |\n| tab D | v? |\n"
        self.assertIsNone(pf.plan_gap(PLAN[:start] + table + PLAN[end:]))

    def test_what_claude_is_told_passes_on_the_owners_words(self):
        told = self.ask("write the contract")
        self.assertLess(len(told.encode()), 7700)  # sent with every task: to add a line, cut one
        for part in ["no short version", "agency space", "REA tools", "athletes", "How:", "Take:"]:
            self.assertIn(part, told)
        blocked = self.call(WRITE)
        self.assertIn(pf.TEMPLATE, blocked)
        self.call(POST, {"text": SHORT_ONES[0]})
        self.assertIn("too thin", self.call(WRITE))

    def test_plain_question_as_first_message_can_be_answered(self):
        self.ask("what's our show rate?")
        self.assertIsNone(self.call("mcp__Google_Sheets__get_values"))
        self.assertIsNone(self.call(POST, {"text": "61% this month."}))
        self.assertIsNone(self.call("mcp__hearthbot__set_thread_resolved", {"resolved": True}))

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

    def test_calls_sent_together_cannot_undo_a_posted_plan(self):
        self.ask("build me a page")
        held = pf.alone("s")  # another call's hook is busy with this session's state
        if held is None:
            self.skipTest("no file locks here")
        ev = {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": POST, "tool_input": {"text": PLAN}, "transcript_path": self.t}
        p = subprocess.Popen([sys.executable, os.path.join(HERE, "plan_first.py")], stdin=subprocess.PIPE, text=True, env=os.environ)
        p.stdin.write(json.dumps(ev))
        p.stdin.close()
        with self.assertRaises(subprocess.TimeoutExpired):
            p.wait(1)
        pf.save("s", dict(pf.load("s"), read=1))
        held.close()
        self.assertEqual(p.wait(10), 0)
        self.assertEqual((pf.load("s")["need"], pf.load("s")["read"]), (False, 1))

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

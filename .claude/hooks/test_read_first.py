#!/usr/bin/env python3
"""Tests for read_first.py (RD1). The first case replays 22 Dec 2026: card read, context compressed twice, ask sent."""
import datetime, json, os, subprocess, sys, tempfile, unittest
import os

os.environ["HOOK_CRASH_LOG"] = os.devnull  # tests break rules on purpose; that isn't news for a live session
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import read_first as rf
import session_log

NOW = datetime.datetime(2026, 12, 22, 12, 52, tzinfo=datetime.timezone.utc)
CARD = "1221711356966725"
HBP, COMMENT = "mcp__hearthbot__post_message", "mcp__Asana__add_comment"
LONG = "summary " * 40
ASK = "MORNING ASK: can the setter offer the 9 open slots by hand? Same decision as card %s." % CARD
BODY = json.dumps({"data": {"gid": CARD, "name": "[Show→Andy] DRAFT rebook", "comments": [
    {"text": "Two updates for this ask, nothing sent."},
    {"text": "Part of this is already moving. In today's sales meeting Nathan said he'd work the recent no-show list "
             "today and Andy said \"sounds good\"."}]}})


def ev(name, inp=None, result="ok", error=False, mins=5):
    return {"name": name, "input": inp or {}, "result": result, "error": error,
            "ts": (NOW - datetime.timedelta(minutes=mins)).isoformat().replace("+00:00", "Z")}


COMPACT = {"compact": True}
FATHOM = ev("mcp__Fathom_Your_Meeting_Intelligence_Layer__get_meeting_summary", {"recording_id": 1}, LONG)


def card(**kw):
    inp = {"task_id": CARD}
    inp.update(kw.pop("inp", {}))
    return ev("mcp__Asana__get_task", inp, kw.pop("result", BODY), **kw)


class RD1(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        os.environ["READ_FIRST_DIR"] = self.dir.name

    def tearDown(self):
        os.environ.pop("READ_FIRST_DIR", None)
        self.dir.cleanup()

    def go(self, events, tool=COMMENT, inp=None, session="s"):
        return rf.check(tool, inp or {"text": ASK}, events, session, NOW)

    def test_replay_22_dec(self):
        r = self.go([card(mins=10), FATHOM, COMPACT, COMPACT, ev("mcp__memory__memory_read")])
        self.assertIn(CARD, r); self.assertIn("Fathom", r)
        r = self.go([COMPACT, card(), FATHOM])
        self.assertIn("sounds good", r); self.assertIn("already moving", r)
        self.assertIsNone(self.go([COMPACT, card(), FATHOM]))  # shown once, then the choice is Claude's
        self.assertIn("sounds good", self.go([card(), FATHOM], session="other"))

    def test_weak_reads_do_not_count(self):
        self.assertIn(CARD, self.go([card(inp={"include_comments": False}), FATHOM]))
        self.assertIn(CARD, self.go([card(mins=61), FATHOM]))
        self.assertIn(CARD, self.go([card(inp={"comment_limit": 1}), FATHOM]))
        self.assertIn(CARD, self.go([card(result="Error: not found"), FATHOM]))
        self.assertIn(CARD, self.go([ev("mcp__Asana__get_tasks", {}, BODY), FATHOM]))
        self.assertIn(CARD, self.go([ev(COMMENT, {"task_id": CARD, "text": "x"}), FATHOM]))

    def test_outage_or_no_connector_cannot_freeze(self):
        for evs in ([card(error=True, result="timeout"), ev(FATHOM["name"], error=True, result=LONG)], []):
            s = "o%d" % len(evs)
            self.assertIn("Fathom", self.go(evs, session=s)); self.assertIn("RD1", self.go(evs, session=s))  # never by itself
            inp = {"text": ASK + " Unchecked: Asana and Fathom are down."}
            self.assertIsNone(self.go(evs, inp=inp, session=s))
            self.assertIn("RD1", self.go(evs, inp=inp, session=s + "first"))  # a first try is told what to open

    def test_each_failed_read_alone_blocks(self):
        r = self.go([card(), ev(FATHOM["name"], error=True, result=LONG)]); self.assertIn("Fathom", r); self.assertNotIn("open Asana", r)
        r = self.go([card(error=True), FATHOM]); self.assertIn("open Asana", r); self.assertNotIn("Fathom", r)
        for bad in (ev(FATHOM["name"], {}, "[]"), ev(FATHOM["name"], {}, LONG, mins=300)):
            self.assertIn("Fathom", self.go([card(), bad]))

    def test_ask_shapes(self):
        P = "mcp__hearthbot__post_message"
        for t in ({"update_type": "ready", "text": "Draft is done."}, {"update_type": "result", "text": "Done. Want me to send it?"},
                  {"update_type": "result", "text": "This waits on you."}):
            self.assertIsNotNone(rf.ask_text(P, t), t)
        for t in ("Nothing is waiting on you.", "Nothing here needs your approval.", "Done, nothing needed, resolving."):
            self.assertIsNone(rf.ask_text(P, {"update_type": "result", "text": t}), t)
        self.assertIsNotNone(rf.ask_text("mcp__Asana__update_tasks", {"tasks": [{"task": "1", "name": "[Show→Andy] x"}]}))
        self.assertIsNone(rf.ask_text("mcp__Asana__update_tasks", {"tasks": [{"task": "1", "completed": True}]}))
        self.assertIsNotNone(rf.ask_text("mcp__Asana__create_tasks", {"tasks": [{"name": "Pick a headline", "assignee": "me"}]}))

    def test_card_ids(self):
        for u in ("https://app.asana.com/0/1221449606297430/%s", "https://app.asana.com/0/0/%s/f",
                  "https://app.asana.com/1/1209693209392819/project/1221449606297430/task/%s?focus=true", "card %s"):
            self.assertEqual(rf.cards_in(u % CARD), [CARD], u)
        self.assertEqual(rf.cards_in("project 1221449606297430 section 1221449350690402"), [])
        self.assertIn(CARD, self.go([FATHOM], inp={"task_id": CARD, "text": "MORNING ASK: ok to start?"}))

    def test_wrapper_card_does_not_hide_its_sources(self):
        made = ev("mcp__Asana__create_tasks", {"tasks": [{"name": "[Show run]", "notes": "waits on card " + CARD}]},
                  '{"data":[{"gid":"1221750024650426","name":"[Show run]"}]}')
        t = {"update_type": "needs_you", "text": "One yes: card 1221750024650426"}
        self.assertIn(CARD, self.go([made], HBP, t))
        self.assertNotIn("open Asana", self.go([made, card()], HBP, t))

    def test_every_settled_line_gets_shown(self):
        body = json.dumps({"data": {"gid": CARD, "comments": [
            {"created_at": "2026-12-2%d" % (i % 2), "text": "Andy said yes to part %d." % i} for i in range(8)]}})
        a, b = self.go([card(result=body), FATHOM]), self.go([card(result=body), FATHOM])
        self.assertEqual((a + b).count("Andy said yes"), 8); self.assertIn("part 1", a); self.assertNotIn("part 6", a)
        self.assertIsNone(self.go([card(result=body), FATHOM]))
        self.assertIn("said yes", self.go([COMPACT, card(result=body), FATHOM]))  # compressed since: shown again

    def test_own_new_card_counts(self):
        made = ev("mcp__Asana__create_tasks", {}, '{"data":[{"gid":"1221750024650426"}]}')
        t = {"update_type": "needs_you", "text": "One yes: see [the card](https://app.asana.com/1/1209693209392819/project/"
             "1221449606297430/task/1221750024650426)"}
        self.assertIsNone(self.go([made, ev("mcp__memory__memory_read")], HBP, t))
        self.assertEqual(rf.cards_in(t["text"]), ["1221750024650426"])  # not the workspace or project id
        self.assertIn("1221750024650426", self.go([made, COMPACT], HBP, t))

    def test_links(self):
        t = {"update_type": "needs_you", "text": "OK to use https://businessgrowr.slite.com/app/docs/lYF31c5_Gh7nL9 and "
             "https://docs.google.com/document/d/1V3OHfSCswaSbFfy_KukYHQYBBQjtYYpikNc5qftrl1s/edit?"}
        look = ev("mcp__memory__memory_read")
        r = self.go([look, ev("mcp__Slite__search-notes", {}, "lYF31c5_Gh7nL9")], HBP, t)
        self.assertIn("lYF31c5_Gh7nL9", self.go([ev("mcp__Slite__append-blocks", {"noteId": "lYF31c5_Gh7nL9"})], HBP, t))
        self.assertIn("lYF31c5_Gh7nL9", r); self.assertIn("1V3OHfSCswaSbFfy", r)
        self.assertIsNone(self.go([ev("mcp__Slite__get-note", {"noteId": "lYF31c5_Gh7nL9"}),
                                   ev("mcp__Google_Docs__read_doc", {"id": "1V3OHfSCswaSbFfy_KukYHQYBBQjtYYpikNc5qftrl1s"})], HBP, t))

    def test_needs_an_earlier_answer_search(self):
        t = {"question": "Which headline should we use?", "options": [{"label": "A"}, {"label": "B"}]}
        self.assertIn("earlier answer", self.go([], "mcp__hearthbot__request_decision", t))
        self.assertIsNone(self.go([ev("mcp__memory__memory_list")], "mcp__hearthbot__request_decision", t))
        self.assertIsNone(self.go([ev("Bash", {"command": "cat /mnt/project-files/x.md"})], "mcp__hearthbot__request_decision", t))

    def test_not_an_ask(self):
        for tool, inp in ((HBP, {"update_type": "result", "text": "Done. Card %s closed. Nathan has it." % CARD}),
                          (HBP, {"update_type": "progress", "text": "On it."}),
                          (COMMENT, {"text": "[Claude] Closed %s" % CARD}),
                          ("mcp__Asana__create_tasks", {"tasks": [{"name": "[Show run 2026-12-22]", "notes": "Jay " + CARD}]}),
                          ("mcp__hearthbot__request_decision", {}), ("Bash", {"command": "ls"})):
            self.assertIsNone(self.go([], tool, inp))

    def test_owner_card_is_an_ask(self):
        t = {"tasks": [{"name": "[Show→Andy] DRAFT: Jay opens 28 Dec", "notes": "see %s" % CARD}]}
        self.assertIn(CARD, self.go([], "mcp__Asana__create_tasks", t))

    def test_settled_lines_read_comments_only(self):
        self.assertEqual(len(rf.settled_lines(BODY)), 2)
        self.assertEqual(rf.settled_lines(json.dumps({"data": {"notes": "Andy said yes", "comments": []}})), [])
        self.assertEqual(rf.settled_lines("not json"), [])

    def hook(self, data, **env):
        e = dict(os.environ, BG_SESSION_LOG_DIR=self.dir.name, **env)
        return subprocess.run([sys.executable, os.path.join(HERE, "read_first.py")], input=json.dumps(data),
                              capture_output=True, text=True, env=e)

    def rows(self, name, inp, result):
        return [{"message": {"content": [{"type": "tool_use", "id": name, "name": name, "input": inp}]}},
                {"message": {"content": [{"type": "tool_result", "tool_use_id": name, "content": [{"type": "text", "text": result}]}]}}]

    def test_end_to_end_with_transcript(self):
        path = os.path.join(self.dir.name, "t.jsonl")
        good = self.rows("mcp__Asana__get_task", {"task_id": CARD}, BODY) + self.rows(FATHOM["name"], {}, LONG)
        data = {"hook_event_name": "PreToolUse", "session_id": "e2e", "transcript_path": path, "tool_name": COMMENT,
                "tool_input": {"text": ASK}}
        with open(path, "w") as f:
            f.write("\n".join(json.dumps(r) for r in good + [{"type": "user", "isCompactSummary": True, "message": {"content": "s"}}]) + "\n")
        r = self.hook(data)
        self.assertEqual(r.returncode, 2); self.assertIn("compressed", r.stderr)
        self.assertEqual(self.hook(data, READ_FIRST="off").returncode, 0)
        with open(path, "a") as f:
            f.write("\n".join(json.dumps(r) for r in good) + "\n")
        r = self.hook(data)
        self.assertEqual(r.returncode, 2); self.assertIn("sounds good", r.stderr)
        self.assertEqual(self.hook(data).returncode, 0)
        r = self.hook({"hook_event_name": "SessionStart", "source": "compact", "session_id": "e2e", "transcript_path": path})
        self.assertIn(CARD, json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])

    def test_session_log_marks_compaction(self):
        self.assertTrue(session_log.rows({"hook_event_name": "SessionStart", "source": "compact"})[0]["isCompactSummary"])
        self.assertEqual(session_log.rows({"hook_event_name": "SessionStart", "source": "startup"}), [])
        log = lambda d: subprocess.run([sys.executable, os.path.join(HERE, "session_log.py")], input=json.dumps(dict(d, session_id="log")),
                                       text=True, env=dict(os.environ, BG_SESSION_LOG_DIR=self.dir.name))
        read = {"hook_event_name": "PostToolUse", "tool_name": "mcp__Asana__get_task", "tool_input": {"task_id": CARD}, "tool_response": BODY}
        log(read); log({"hook_event_name": "SessionStart", "source": "compact"})
        data = {"session_id": "log", "transcript_path": "/nope", "tool_name": COMMENT, "tool_input": {"text": ASK.replace("the setter", "we")}}
        r = self.hook(data); self.assertEqual(r.returncode, 2); self.assertIn("open Asana card", r.stderr)
        log(dict(read, tool_response=BODY.replace("Two updates", "Two updates " + "x" * 9000)))
        self.assertIn("sounds good", self.hook(data).stderr)

    def test_garbage_does_not_block_but_says_so(self):
        r = subprocess.run([sys.executable, os.path.join(HERE, "read_first.py")], input="{", capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("crashed", r.stderr)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Tests for guard_rules.py (MR1, EX1, KY1, KY2; dreaming 265-268) and H4 on new Asana cards (269)."""
import datetime as dt
import json
import os
import re
import sys
import tempfile
import unittest

os.environ["HOOK_CRASH_LOG"] = os.devnull  # tests break rules on purpose; that isn't news for a live session

os.environ["META_REJECT_STORE"] = "/nonexistent/log.jsonl"  # never the live log
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "skills", "house-rules", "scripts"))
import guard_rules as g  # noqa: E402
import key_peek  # noqa: E402
import meta_reject  # noqa: E402
import project_rules as pr  # noqa: E402
import test_project_rules  # noqa: E402  (module import, so its tests don't run twice)

ACT = "1378299650761988"
MAKE = "mcp__n8n-aed53206__create_workflow_from_code"
RUN = "mcp__n8n-aed53206__execute_workflow"
# the two shapes our real loaders use, a reader and a plain pause
HTTP = "node({ config: { parameters: { method: 'POST', url: 'https://graph.facebook.com/v23.0/act_%s/adcreatives' } } })" % ACT
GRAPH = "node({ type: 'n8n-nodes-base.facebookGraphApi', parameters: { httpRequestMethod: 'POST', node: 'act_%s', edge: 'ads' } })" % ACT
READ = "node({ parameters: { url: 'https://graph.facebook.com/v23.0/act_%s/ads?fields=status' } }) node({ parameters: { method: 'POST', url: 'https://graph.facebook.com/v23.0/52572205974964', body: 'status=PAUSED' } })" % ACT
LINES = [{"kind": k, "line": "You have a strategy.", "verdict": "pass", "why": "no result promised"} for k in meta_reject.KINDS]
CHECK = {"policy_url": "https://transparency.meta.com/policies/ad-standards/fraud-scams/", "ad": "Ad 1 v6", "lines": LINES,
         "policy_says": "No past results used to suggest future returns."}


class Reject(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.store = os.path.join(self.d, "log.jsonl")
        self.log("52572205974964", "2026-12-22T13:50:00-05:00")

    def cli(self, *a):
        out, sys.stdout = sys.stdout, open(os.devnull, "w")
        try:
            return meta_reject.main(["x", *a], self.store)
        finally:
            sys.stdout.close()
            sys.stdout = out

    def log(self, ad, at, *more):
        self.assertEqual(self.cli("log", "act_" + ACT, ad, "unknown", "--at", at, *more), 0)

    def passed(self, c=CHECK):
        p = os.path.join(self.d, "c.json")
        json.dump(c, open(p, "w"))
        return self.cli("check", "act_" + ACT, p)

    def go(self, tool, inp, uses=(), text="", known=None):
        return g.mr1(tool, inp, list(uses), text, known, self.store)

    def test_next_ad_waits_for_the_check(self):
        for code in (HTTP, GRAPH, json.dumps({"code": GRAPH})):
            self.assertIn("MR1", self.go(MAKE, {"code": code}))
        self.assertIsNone(self.go(MAKE, {"code": READ}))
        report = "node({ jsCode: \"get('https://graph.facebook.com/v23.0/act_%s/ads?fields=status'); req({ method: 'POST', url: hook })\" })" % ACT
        self.assertIsNone(self.go(MAKE, {"code": report}))
        self.assertIsNone(self.go(MAKE, {"code": GRAPH.replace(ACT, "2389616335178001")}))  # another account
        self.assertEqual(self.passed(), 0)
        self.assertIsNone(self.go(MAKE, {"code": HTTP}))
        self.log("99999999", dt.datetime.now(dt.timezone.utc).isoformat())  # rejected again after the check
        self.assertIn("99999999", self.go(MAKE, {"code": HTTP}))

    def test_an_old_rejection_read_again_does_not_reopen(self):
        self.passed()
        self.log("52572205974964", dt.datetime.now(dt.timezone.utc).isoformat())
        self.assertIsNone(self.go(MAKE, {"code": HTTP}))
        self.log("52572205974964", dt.datetime.now(dt.timezone.utc).isoformat(), "--again")
        self.assertIn("MR1", self.go(MAKE, {"code": HTTP}))

    def test_check_needs_every_kind_of_line(self):
        self.assertEqual(self.passed(dict(CHECK, lines=LINES[:1])), 1)
        self.assertEqual(self.passed(dict(CHECK, lines=LINES[:1], none=["screen", "text"])), 0)
        self.assertEqual(self.passed(dict(CHECK, policy_url="")), 1)
        self.assertEqual(self.passed(dict(CHECK, lines=[dict(x, why="") for x in LINES])), 1)

    def test_running_or_editing_a_known_builder(self):
        p = os.path.join(self.d, "t.jsonl")
        read = "mcp__n8n-aed53206__get_workflow_details"
        rows = [("a", MAKE, {"code": GRAPH}, '{"workflowId":"mWnGunkVyPtY6E7D","name":"x"}'),
                ("b", read, {"workflowId": "FSTcYIRyU54HOaTI"}, json.dumps({"id": "FSTcYIRyU54HOaTI", "nodes": [{"parameters": {
                    "httpRequestMethod": "POST", "node": "act_" + ACT, "edge": "ads"}}]})),
                ("c", read, {"workflowId": "readerreader1"}, json.dumps({"code": READ}))]
        with open(p, "w") as f:
            for u, n, i, out in rows:
                f.write(json.dumps({"message": {"content": [{"type": "tool_use", "id": u, "name": n, "input": i}]}}) + "\n")
                f.write(json.dumps({"message": {"content": [{"type": "tool_result", "tool_use_id": u, "content": [{"type": "text", "text": out}]}]}}) + "\n")
        known = g.known_flows(p, RUN)
        edit = "mcp__n8n-aed53206__update_workflow"
        for wid in ("mWnGunkVyPtY6E7D", "FSTcYIRyU54HOaTI"):
            self.assertIn("MR1", self.go(RUN, {"workflowId": wid}, known=known) or "", wid)
        self.assertIn("MR1", self.go(edit, {"workflowId": "FSTcYIRyU54HOaTI", "operations": [{"type": "setNodeParameter", "value": "v7.mp4"}]}, known=known))
        for op in ({"type": "removeNode", "nodeName": "Ad"}, {"type": "setNodeDisabled", "nodeName": "Ad", "disabled": True}):
            self.assertIsNone(self.go(edit, {"workflowId": "FSTcYIRyU54HOaTI", "operations": [op]}, known=known))
        self.assertIsNone(self.go(RUN, {"workflowId": "readerreader1"}, known=known))
        self.assertIsNone(self.go(RUN, {"workflowId": "neverseen0000"}, known=known))
        self.assertEqual(g.known_flows(p, "Bash"), {})

    def test_address_from_another_node(self):
        plan = "node({ parameters: { jsCode: \"return [{path:'act_%s/ads', creative_id: x}]\" } }) node({ parameters: { method: 'POST', url: '=https://graph.facebook.com/v23.0/{{ $json.path }}' } })" % ACT
        edge = "node({ parameters: { httpRequestMethod: 'POST', node: 'act_%s', edge: '={{ $json.edge }}', object_story_spec: 1 } })" % ACT
        self.assertIn("MR1", self.go(MAKE, {"code": plan}))
        self.assertIn("MR1", self.go(MAKE, {"code": edge}))
        pause = "node({ parameters: { url: 'https://graph.facebook.com/v23.0/act_%s/ads?fields=status' } }) node({ parameters: { method: 'POST', url: '=https://graph.facebook.com/v23.0/{{ $json.id }}', body: 'status=PAUSED' } })" % ACT
        self.assertIsNone(self.go(MAKE, {"code": pause}))
        self.assertIsNone(self.go(MAKE, {"code": pause.replace("/ads?fields=status", "/adcreatives?fields=id")}))

    def test_a_bad_log_line_is_skipped(self):
        with open(self.store, "a") as f:
            f.write('{"type":"rejec\n' + json.dumps({"type": "rejection", "account": ACT, "ad_id": "1", "at": "2026-12-23T10:00:00"}) + "\n5\n")
        self.assertIn("MR1", self.go(MAKE, {"code": HTTP}))

    def test_a_read_rejection_must_be_recorded(self):
        other = {"code": GRAPH.replace(ACT, "2389616335178001")}
        self.assertIn("DISAPPROVED", self.go(MAKE, other, text='"effective_status":"DISAPPROVED"'))
        done = ("Bash", {"command": "python3 .claude/skills/house-rules/scripts/meta_reject.py status"})
        self.assertIsNone(self.go(MAKE, other, [done], text='"effective_status":"DISAPPROVED"'))
        self.assertIsNone(self.go("Bash", {"command": "ls"}, text="DISAPPROVED"))

    def test_other_writers(self):
        self.assertIn("MR1", self.go("Bash", {"command": f"curl -X POST https://graph.facebook.com/v23.0/act_{ACT}/ads -d x=1"}))
        self.assertIsNone(self.go("Bash", {"command": f"curl https://graph.facebook.com/v23.0/act_{ACT}/ads"}))
        heredoc = f"python3 - <<'E'\nrequests.post('https://graph.facebook.com/v23.0/act_{ACT}/ads')\nE"
        self.assertIn("MR1", self.go("Bash", {"command": heredoc}))
        self.assertIsNone(self.go("Bash", {"command": heredoc.replace("python3 - <<", "cat > t.py <<")}))
        h = "mcp__Higgsfield__meta_ads_write"
        self.assertIn("MR1", self.go(h, {"card": "meta_ads", "action": "create", "args": {"account": "act_" + ACT}}))
        self.assertIsNone(self.go(h, {"card": "meta_ads", "action": "pause", "context": "after the launch", "args": {"account": "act_" + ACT}}))
        self.assertIsNone(self.go(h, {"card": "meta_audiences", "action": "create"}))
        self.assertIn("name the ad account", self.go(MAKE, {"code": "node({ method: 'POST', url: 'https://graph.facebook.com/v23.0/123/copies' })"}))


def card(question, *labels, context="", see_more=""):
    return {"question": question, "context": context, "see_more": see_more,
            "options": [{"label": x} if isinstance(x, str) else x for x in labels]}


class Examples(unittest.TestCase):
    GOOD = "Examples: Ridge, Huel, [Topstep](https://a.b/c.d,e). Jeremy: approved. Inbox: Primary 5 of 5."

    def go(self, q, text=""):
        return g.ex1(g.CARD, card(q, "Yes", "No", see_more=text))

    def test_email_and_ad_copy_cards(self):
        for q in ("Turn on Daniel's two abandoned-checkout emails now?", "Turn on Daniel's two plain checkout emails now?",
                  "Approve the January email to 35 leads?", "Turn the welcome emails on?"):
            self.assertIn("EX1", self.go(q), q)
            self.assertIsNone(self.go(q, self.GOOD), q)
        self.assertIn("EX1", self.go("Approve this ad copy?"))
        self.assertIn("EX1", self.go("Use this headline on the new ad?"))
        self.assertIsNone(self.go("Approve this ad copy?", "Examples: a1, b1 and c1. Jeremy: approved."))

    def test_each_part_counts(self):
        q = "Turn on the checkout emails?"
        self.assertIn("3 or more", self.go(q, "Examples: Ridge, Huel. Jeremy: approved. Inbox: Primary 5 of 5."))
        self.assertIn("Jeremy", self.go(q, "Examples: a1, b1, c1. Inbox: Primary 5 of 5."))
        self.assertIn("80%", self.go(q, "Examples: a1, b1, c1. Jeremy: approved. Inbox: Primary 1 of 5, Promotions 4 of 5."))
        self.assertIn("Primary N of M", self.go(q, "Examples: a1, b1, c1. Jeremy: approved. The inbox was Gmail's Promotions tab."))

    def test_wording_variants(self):
        q = "Turn on the checkout emails?"
        for t in ("Examples read (3):\n- Ridge\n- Huel\n- Topstep\nJeremy: 9/10. Inbox: Primary 5 of 5.",
                  "Examples: a1, b1, c1. Jeremy: approved, not salesy. The inbox test was Primary 5 of 5.",
                  "Examples: a1, b1, c1. Jeremy: approved. 5 of 5 in Primary.",
                  "Examples: a1, b1, c1. Jeremy: approved. Primary 1 of 5 before the fix, Primary 5 of 5 now.",
                  "Examples: Ridge, Huel, Topstep. Jeremy: rejected the first, approved this. Before: Primary 1 of 5. After: Primary 5 of 5."):
            self.assertIsNone(self.go(q, t), t)
        for t in ("Examples: a1, b1, c1. Jeremy: approved. Inbox: not Primary, 4 of 5 in Promotions.", "Examples: none, not done, skipped. Jeremy: approved. Inbox: Primary 5 of 5.",
                  "Examples: a1, b1, c1. Jeremy has not said anything. Inbox: Primary 5 of 5."):
            self.assertIn("EX1", self.go(q, t), t)
        for q in ("Ready to activate Daniel's checkout emails?", "Schedule the holiday email for Friday?", "Turn on the welcome sequence?",
                  "Send the newsletter now?", "Send this email to all 444 leads?"):
            self.assertIn("EX1", self.go(q) or "", q)

    def test_other_real_cards_pass(self):
        for q in ("Send me an email when the report is done?", "Use his work email for the login?", "Send the contract by email?",
                  "Turn on email notifications for new leads?", "Approve $50 a month for the email tool?", "Launch the new page on the email domain?",
                  "Run the inbox test on the checkout emails?", "Send the follow-up email to Mike?", "Enable email tracking on the page?", "Launch the email capture popup?",
                  "Approve the plan and email Louis?", "Publish the page with a new headline?", "Run the ad with the shorter script for 3 more days?", "Send Daniel a copy of every checkout-email reply?", "Who should answer replies to Daniel's checkout emails?",
                  "Keep both ads running now that the numbers match?", "Load the lighter Ad 1 into Meta now?",
                  "Send the Wednesday follow-up and hold the cold list?", "Send Dmytrii this reply about his new videos?",
                  "Turn off the old checkout emails?", "Pause the staircase static?"):
            self.assertIsNone(self.go(q), q)


class Doer(unittest.TestCase):
    ASK = "Create a new Callix key so Dmytrii's sales fill in hourly?"

    def test_the_real_card_is_blocked(self):
        c = card(self.ASK, {"label": "Yes, make the key", "consequence": "New sales show within the hour."}, "No, fill it by hand",
                 see_more="I'd make the key in the browser on the Mac mini and save it only in n8n.")
        self.assertIn("KY2", g.ky2(g.CARD, c))
        c["options"][0]["label"] = "Yes, OpenClaw makes the key"
        self.assertIn("KY2", g.ky2(g.CARD, c))  # the details still say Claude does it
        c["see_more"] = ""
        self.assertIsNone(g.ky2(g.CARD, c))

    def test_you_or_openclaw(self):
        self.assertIsNone(g.ky2(g.CARD, card(self.ASK, "You paste the key", "No, fill it by hand")))
        self.assertIn("KY2", g.ky2(g.CARD, card("How do we reconnect Stripe?", "Sign in again", "Leave it off")))
        self.assertIsNone(g.ky2(g.CARD, card("How do we reconnect Stripe?", "OpenClaw signs in", "Leave it off")))

    def test_more_wordings(self):
        for q, label in (("Create a new Callix key?", "Approve"), ("Create a new Callix key?", "Sure"), ("Fix the sales job?", "Get a new API key"),
                         ("Fix the sales job?", "Set up a new API key"), ("Fix the sales job?", "Log into Callix again")):
            self.assertIn("KY2", g.ky2(g.CARD, card(q, label, "No")) or "", label)
        self.assertIn("KY2", g.ky2(g.CARD, card("New key?", "You paste the key", see_more="Claude logs in to Callix and copies the token.")))
        self.assertIn("KY2", g.ky2(g.CARD, card("Fix it?", "Use the browser", see_more="Claude logs in to Callix and copies the token.")))
        self.assertIn("KY2", g.ky2(g.CARD, card("Fix it?", "Yes, reconnect it", see_more="I log in on the Mac mini and paste the token.")))
        for ok in (card("Reconnect it?", "Yes, OpenClaw signs in", see_more="I'll save it to Slite when done. I'll log the change."),
                   card("Reconnect it?", "Dmytrii signs in", "No")):
            self.assertIsNone(g.ky2(g.CARD, ok))
        self.assertIsNone(g.ky2(g.CARD, card("New key?", "You make the key", see_more="I can't create it, so you paste it.")))

    def test_other_cards_pass(self):
        for c in (card("Which page next?", "Add a sign-in page", "No"), card("Limit the client key sheet to named people?", "Yes, named people only", "Leave it open"),
                  card("Make key changes to the page?", "Yes, make key changes", "No"), card("Fix the login page?", "Yes, fix it", "No")):
            self.assertIsNone(g.ky2(g.CARD, c), c["question"])


class Keys(unittest.TestCase):
    SID = "k" * 44

    def setUp(self):
        self.old, g.REGISTRY_SHA = g.REGISTRY_SHA, g.hashlib.sha256(self.SID.encode()).hexdigest()

    def tearDown(self):
        g.REGISTRY_SHA = self.old

    def get(self, rng, sid=SID):
        return g.ky1("mcp__Google_Sheets__get_values", {"spreadsheetId": sid, "range": rng})

    def test_key_ranges(self):
        for r in ("_Registry", "'_Registry'", "_Registry!A1:Z99", "_Registry!48:48", "_Registry!E48", "_Registry!$C$2:$D", "_Registry!A2:F2",
                  "_Registry!U:V", "_Registry!R48C5", "_Registry!D:Z", "_Registry!1:48", "_Registry_HT!A:D", "Form Responses 1!D2", "_registry!e2"):
            self.assertIn("KY1", self.get(r) or "", r)
        for r in ("_Registry!A1:Z1", "_Registry!1:1", "_Registry!A:B", "_Registry!D2:D99", "_Registry!F2:T99", "_Registry!V:V", "_Registry_HT!D:F",
                  "★ Dashboard!A1:Z99", "Daniel"):
            self.assertIsNone(self.get(r), r)
        self.assertIsNone(self.get("_Registry", sid="z" * 44))

    def test_whole_file_reads(self):
        meta = "mcp__Google_Sheets__get_spreadsheet"
        self.assertIsNone(g.ky1(meta, {"spreadsheetId": self.SID, "fields": ["sheets.properties.title"]}))
        self.assertIn("KY1", g.ky1(meta, {"spreadsheetId": self.SID, "includeGridData": True}))
        self.assertIn("KY1", g.ky1(meta, {"spreadsheetId": self.SID, "fields": ["sheets.data.rowData"]}))
        self.assertIsNone(g.ky1(meta, {"spreadsheetId": self.SID, "includeGridData": True, "ranges": ["_Registry!A:B"]}))
        self.assertIn("KY1", g.ky1("mcp__Google_Drive__read_file_content", {"fileId": self.SID}))
        self.assertIn("KY1", g.ky1("Bash", {"command": f"curl https://docs.google.com/spreadsheets/d/{self.SID}/export?format=csv"}))
        self.assertIsNone(g.ky1("Bash", {"command": f"echo {self.SID}"}))
        self.assertIn("KY1", g.ky1("Bash", {"command": "curl https://docs.google.com/x/$(cat /mnt/project-files/ops/key-guard/sheet-id.txt)/pub?output=csv"}))
        path = "/mnt/project-files/ops/key-guard/sheet-id.txt"
        for real in (f"export A=1; ID=$(cat {path}); curl -L https://docs.google.com/spreadsheets/d/$ID/export",
                     f"python3 -c \"get(base + open('{path}').read() + '/export', params={{'format': 'csv'}})\"",
                     f"curl https://docs.google.com/spreadsheets/d/{self.SID}/edit?exportFormat=csv"):
            self.assertIn("KY1", g.ky1("Bash", {"command": real}) or "", real)
        for shell in (f"export META_REJECT_STORE=/tmp/x; python3 save.py $(cat {path})", f"export A={self.SID}; echo set"):
            self.assertIsNone(g.ky1("Bash", {"command": shell}), shell)

    def test_flow_runs(self):
        t = "mcp__n8n-aed53206__get_workflow_execution"
        self.assertIn("KY1", g.ky1(t, {"workflowId": "OqFDH4dfzWiYn8fz", "executionId": "1", "includeData": True, "nodeNames": ["Send"]}))
        self.assertIn("KY1", g.ky1(t, {"workflowId": "Jn1tWHGsSKm5EDYZ", "executionId": "1", "includeData": True}))
        self.assertIsNone(g.ky1(t, {"workflowId": "Jn1tWHGsSKm5EDYZ", "executionId": "1", "includeData": True, "nodeNames": ["Sum"]}))
        self.assertIn("KY1", g.ky1(t, {"workflowId": "Jn1tWHGsSKm5EDYZ", "executionId": "1", "includeData": True, "nodeNames": ["Read _Registry"]}))
        self.assertIsNone(g.ky1(t, {"workflowId": "OqFDH4dfzWiYn8fz", "executionId": "1"}))
        self.assertIsNone(g.ky1(t, {"workflowId": "other", "executionId": "1", "includeData": True}))

    def test_peek_never_prints_the_key(self):
        key = "pit-1234567890abcdef1234"
        self.assertEqual(key_peek.describe("E48", key), "E48: 24 characters, starts pit-")
        self.assertNotIn("hunter2", key_peek.describe("E48", "hunter2"))
        self.assertEqual(key_peek.main(["x", "A1:Z9"]), 2)


class ConnectorNames(unittest.TestCase):
    """N8N-NAMES (23 Dec 2026): the n8n connector is "n8n-<hex>" in BG Marketing and plain "n8n" in bg-clone. Same verdict for both."""
    NAMES = ("mcp__n8n-aed53206__", "mcp__n8n__")

    def both(self, tool, inp, uses=lambda p: [], text="", **kw):
        got = [pr.check(p + tool, inp, uses(p), text, **kw) for p in self.NAMES]
        self.assertEqual(got[0], got[1], tool)
        return got[1]

    def test_settings_send_both_names(self):
        with open(os.path.join(HERE, "..", "settings.json")) as f:
            rx = [m["matcher"] for m in json.load(f)["hooks"]["PreToolUse"] if "project_rules.py" in json.dumps(m)]
        for p in self.NAMES:
            for t in ("create_workflow_from_code", "update_workflow", "publish_workflow", "restore_workflow_version", "execute_workflow",
                      "test_workflow", "get_workflow_execution", "add_data_table_rows"):
                self.assertTrue(any(re.fullmatch(m, p + t) for m in rx), p + t)
            for t in ("search_workflows", "get_data_table_rows", "get_workflow_details", "claim_routine_run"):
                self.assertFalse(any(re.fullmatch(m, p + t) for m in rx), p + t)

    def test_blocks(self):
        callix = ("mcp__Callix_io__get_tracking_setup", {})
        self.assertIn("S1", self.both("create_workflow_from_code", {"code": HTTP}))
        self.assertIn("MR1", self.both("create_workflow_from_code", {"code": HTTP}, lambda p: [callix], "DISAPPROVED"))
        self.assertIn("T1", self.both("publish_workflow", {"workflowId": "x"}))
        self.assertIn("AK1", self.both("update_workflow", {"workflowId": "x"}, lambda p: [callix], said="the tracker is wrong"))
        self.assertIn("KY1", self.both("get_workflow_execution", {"workflowId": "OqFDH4dfzWiYn8fz", "includeData": True}))
        for p in self.NAMES:
            self.assertTrue(pr.DC1_TOOLS.match(p + "update_workflow") and pr.H10_ONLY.match(p + "add_data_table_rows"))

    def test_a_signal_read_counts_under_both_names(self):
        read = lambda p: [(p + "execute_workflow", {"workflowId": "a", "inputs": "adspixels stats"})]
        self.assertNotIn("S1", self.both("create_workflow_from_code", {"code": HTTP}, read) or "")
        # BG Marketing's bridge is also called "n8n": asking Grokbot about a pixel is still not a read
        self.assertFalse(pr.signal_checked([("mcp__n8n__ask_grokbot", {"question": "validate_pixel"})]))

    def test_bridge_tools_named_n8n_get_no_workflow_rule(self):
        # BG Marketing's bridge and Grokbot server is "n8n" too: only the listed n8n tool names may match
        rx = [pr.BUILD_TOOLS, pr.N8N_ANY, pr.N8N_RUN, pr.LIVE_WRITE, pr.DC1_TOOLS, pr.H10_ONLY, g.N8N_WRITE, g.N8N_START, g.N8N_READ]
        with open(os.path.join(HERE, "..", "settings.json")) as f:
            wired = [m["matcher"] for m in json.load(f)["hooks"]["PreToolUse"] if "project_rules.py" in json.dumps(m)]
        for t in ("send_to_claude_project", "answer_claude_bridge_request", "list_claude_bridge_requests", "get_claude_bridge_reply",
                  "claim_routine_run", "list_grokbot_jobs", "get_grokbot_reply", "kb_question", "research"):
            tool = "mcp__n8n__" + t
            self.assertFalse(any(r.match(tool) for r in rx) or any(re.fullmatch(m, tool) for m in wired), t)
            self.assertIsNone(pr.check(tool, {"task": "validate_pixel, publish_workflow, act_%s/ads" % ACT, "action": "claim"}, [], ""), t)

    def test_a_scheduled_run_does_its_normal_n8n_work(self):
        text = test_project_rules.ROUTINE
        self.assertIsNone(self.both("add_data_table_rows", {"dataTableId": pr.EVENTS_TABLE, "rows": [{"event_key": "x:1"}]}, text=text))
        self.assertIsNone(self.both("execute_workflow", {"workflowId": pr.STATUS_WF, "executionMode": "production", "inputs": {
            "webhookData": {"body": {"kind": "eod", "text": "Two ads stay on, one paused."}}}}, text=text))
        self.assertIsNone(self.both("execute_workflow", {"workflowId": "SZo0v2n9LVC5BxlH", "executionMode": "production"}, text=text))
        self.assertIsNone(self.both("get_workflow_execution", {"workflowId": "SZo0v2n9LVC5BxlH", "executionId": "1"}, text=text))


class Wiring(unittest.TestCase):
    def test_settings_send_the_tools_here(self):
        with open(os.path.join(HERE, "..", "settings.json")) as f:
            pre = json.load(f)["hooks"]["PreToolUse"]
        rx = [m["matcher"] for m in pre if "project_rules.py" in json.dumps(m)]
        for t in ("mcp__Google_Sheets__get_values", "mcp__Google_Sheets__get_spreadsheet", "mcp__Google_Drive__read_file_content",
                  "mcp__Google_Drive__download_file_content", "mcp__n8n-aed53206__get_workflow_execution", MAKE, RUN, g.CARD, "Bash",
                  "mcp__Higgsfield__meta_ads_write", "mcp__Asana__create_tasks"):
            self.assertTrue(any(re.fullmatch(m, t) for m in rx), t)

    def test_check_runs_the_guards(self):
        self.assertIn("KY2", pr.check(g.CARD, card("Reconnect it?", "Sign in again", "No"), [], ""))

    def test_one_broken_guard_leaves_the_rest(self):
        p3 = ("mcp__claude-code-remote__create_trigger", {"prompt": "x"})
        for name in ("mr1", "ex1", "ky1"):
            old = getattr(g, name)
            setattr(g, name, lambda *a, **k: 1 / 0)
            try:
                self.assertIn("KY2", pr.check(g.CARD, card("Reconnect it?", "Sign in again", "No"), [], ""))
                self.assertIn("P3", pr.check(*p3, [], ""))
            finally:
                setattr(g, name, old)
        old, g.check_guards = g.check_guards, lambda *a: 1 / 0
        try:
            self.assertIn("P3", pr.check(*p3, [], ""))
        finally:
            g.check_guards = old
        old, pr.guard_rules = pr.guard_rules, None
        try:
            self.assertIn("P3", pr.check(*p3, [], ""))
        finally:
            pr.guard_rules = old
        odd = card("Reconnect it?", {"label": "Sign in again", "notes": 5}, "No")
        self.assertIn("KY2", g.ky2(g.CARD, odd))

    def test_new_head_cards(self):
        H4Truth = test_project_rules.H4Truth
        dirs, rec, v = H4Truth().setup()
        kw = {"dirs": dirs, "fetcher": lambda _: {"stamp": rec["stamp"], "recent": [rec["stamp"]]}}
        go = lambda *names: pr.h4_new_cards("mcp__Asana__create_tasks", {"tasks": [
            {"name": n, "notes": "posted [Show→Ads] joint"} for n in names]}, [H4Truth.CLAIM], **kw)
        self.assertIn("TG-HANDOFF", go("[Ads→Show] pause-ca10: judge it"))
        self.assertIsNone(go(v["hq_cards"][0]["name"], "[Ads run 2026-12-15]", "[Ads→Andy] DRAFT two texts", "[Ads→Data] leads-pace: 0 rows"))
        self.assertIn("TG-HANDOFF", go("[Ads→Andy] DRAFT x", "[Ads -> Close] made-up: y"))

    def test_h4_reaches_create_tasks_through_check(self):
        old, pr.h4 = pr.h4, lambda *a, **k: "H4 ran"
        try:
            self.assertEqual(pr.check("mcp__Asana__create_tasks", {"tasks": [{"name": "[Ads→Show] x: y"}]}, [], ""), "H4 ran")
            self.assertIsNone(pr.check("mcp__Asana__create_project", {"name": "[Ads→Show] x: y"}, [], ""))
        finally:
            pr.h4 = old


if __name__ == "__main__":
    unittest.main()

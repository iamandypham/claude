"""Audit of 25 Dec 2026, batch H2: guard_rules.py, read_first.py, session_log.py, weekday_check.py and the hook wiring."""
import datetime as dt
import json
import os
import tempfile
import unittest
from unittest import mock

from property import ROOT

os.environ["HOOK_CRASH_LOG"] = os.devnull
import guard_rules as g  # noqa: E402
import project_rules as pr  # noqa: E402
import read_first as rf  # noqa: E402
from test_project_rules import hooked  # noqa: E402
import session_log  # noqa: E402
import weekday_check  # noqa: E402

ACT = "1378299650761988"
ADS = "https://graph.facebook.com/v23.0/act_%s/ads" % ACT
N8N = "mcp__n8n-aed53206__"
NODE = "node({ parameters: { method: 'POST', url: '%s' } })"
HIGGS = "mcp__Higgsfield__meta_ads_write"


class Wiring(unittest.TestCase):
    """B004: a rule only runs on the tools settings.json sends it."""

    def test_every_tool_a_rule_names_is_wired(self):
        sends = {"mcp__" + t for t in (
            "Project_Blue__send_message", "Project_Blue__send_group_message", "Project_Blue__enroll_contact_in_flow", "Project_Blue__start_facetime_call",
            "Gmail__send_message", "Gmail__reply", "Gmail__forward", "Slack__slack_send_message", "Slack__slack_schedule_message",
            "Whop__create_message", "Whop__send_notification", "Tony_Kajabi__send_dm")}
        for t in sends:
            self.assertTrue(pr.SEND_TOOLS.match(t), t)
        named = sends | pr.SLITE_WRITES | pr.MEMORY_WRITES | pr.MSG_TOOLS | pr.CARD_TOOLS | pr.GROKBOT_JOB | set(pr.HQ_TOOLS) | set(pr.ART_TOOLS)
        for t in named | {"Bash", "Edit", "Write", "mcp__claude-code-remote__fire_trigger", HIGGS, g.CARD}:
            self.assertTrue(hooked(t), t)

    def test_an_unattended_run_messages_nobody_but_the_team(self):
        for t in ("mcp__Whop__create_message", "mcp__Whop__send_notification", "mcp__Tony_Kajabi__send_dm"):
            self.assertIn("A1", pr.check(t, {"content": "hi"}, [], "") or "", t)
            self.assertIsNone(pr.check(t, {"content": "hi"}, [], "", said="send it"), t)
        self.assertIsNone(pr.check("mcp__Slack__slack_send_message", {"message": "Report is up."}, [], ""))
        close = [("mcp__n8n__claim_routine_run", {"routine_key": "close-head", "run_key": "2026-12-25"})]
        self.assertIn("CH-SEND", pr.check("mcp__Slack__slack_send_message", {"message": "x"}, close, "") or "")

    def test_only_handoff_names_are_checked_on_card_edits(self):
        with mock.patch.object(pr, "h4", return_value="H4") as h4:
            for t in ("mcp__Asana__update_tasks", "mcp__Asana__create_task_from_template"):
                self.assertEqual(pr.check(t, {"tasks": [{"name": "[Ads\u2192Show] x: y"}]}, [], ""), "H4", t)
                self.assertIsNone(pr.check(t, {"tasks": [{"name": "[Show\u2192Andy] DRAFT", "notes": "[Ads\u2192Show] quoted"}]}, [], ""), t)
        self.assertEqual(h4.call_count, 2)

    def test_saving_a_file_is_not_an_ad_change(self):
        ads = [("mcp__n8n__claim_routine_run", {"routine_key": "ads-head", "run_key": "2026-12-25"})]
        self.assertIn("H1", pr.check("Bash", {"command": "curl " + pr.EXEC_HOOK}, ads, "") or "")
        self.assertIsNone(pr.check("Write", {"file_path": "/mnt/project-files/notes.md", "content": pr.EXEC_HOOK}, ads, ""))

    def test_ban_wording_is_checked_in_rule_files_only(self):
        for path, blocked in (("/r/.claude/skills/x/SKILL.md", True), ("/r/CLAUDE.md", True), ("/r/app/save.py", False), ("/mnt/project-files/plan.md", False)):
            self.assertEqual("W3" in (pr.check("Write", {"file_path": path, "content": "Never say it."}, [], "") or ""), blocked, path)


class RejectedAds(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store = os.path.join(self.dir.name, "log.jsonl")
        with open(self.store, "w") as f:
            f.write(json.dumps({"type": "rejection", "account": ACT, "ad_id": "1", "policy": "x", "at": "2026-12-22T10:00:00-05:00"}))

    def go(self, tool, inp, uses=(), text="", known=None, store=None):
        return g.mr1(tool, inp, list(uses), text, known, store or self.store) or ""

    def bash(self, cmd):
        return self.go("Bash", {"command": cmd})

    def test_b001_text_that_runs_is_read(self):
        post = "requests.post('%s')" % ADS
        for cmd in ("curl -X POST %s -d @- <<'E'\n{\"name\": 1}\nE" % ADS, "bash <<'E'\ncurl %s -d x=1\nE" % ADS, "node - <<E\nfetch('%s', {method: 'POST'})\nE" % ADS,
                    "cat > /tmp/a.py <<'E'\n%s\nE\npython3 /tmp/a.py" % post, "cat <<'E' | python3 -\n%s\nE" % post,
                    "cat > a.sh <<'E' && ./a.sh\ncurl %s -d x=1\nE" % ADS, "tee a.py <<'E'\n%s\nE\npython3 -u a.py" % post, "cat > a.py <<'E'\n%s\nE\nuv run a.py" % post):
            self.assertIn("MR1", self.bash(cmd), cmd)

    def test_b001_text_that_is_only_saved_passes(self):
        body = "requests.post('%s')" % ADS
        for cmd in ("cat > a.py <<'E'\n%s\nE" % body, "cat > a.py <<'E'\n%s\nE\npython3 -m py_compile a.py" % body,
                    "git commit -F - <<'E'\nFix: curl %s -d x\nE" % ADS, "python3 build.py && cat > notes.md <<'E'\n%s\nE" % body):
            self.assertEqual(self.bash(cmd), "", cmd)

    def test_b024_the_usual_ways_to_post(self):
        for cmd in ("curl --form name=x " + ADS, "curl %s -F'name=x'" % ADS, "curl -sXPOST " + ADS, "curl --request POST " + ADS, "curl --request=POST " + ADS,
                    "curl %s -d'name=x'" % ADS, "python3 -c \"requests.request('POST', '%s')\"" % ADS, "node -e \"fetch('%s', {method: 'POST'})\"" % ADS,
                    "python3 -c \"urlopen(Request('%s', data=b'x'))\"" % ADS):
            self.assertIn("MR1", self.bash(cmd), cmd)

    def test_b024_reads_pass(self):
        for cmd in ("curl -G %s -d fields=id" % ADS, "curl -sG '%s' --data-urlencode 'fields=id'" % ADS, "curl -f " + ADS, "curl %s | awk -F, '{print $1}'" % ADS,
                    "curl '%s?fields=status'; curl https://graph.facebook.com/v23.0/5 -d status=PAUSED" % ADS):
            self.assertEqual(self.bash(cmd), "", cmd)
        self.assertIn("MR1", self.bash("curl -G %s -d fields=id; curl %s -d name=x" % (ADS, ADS)))

    def test_b146_slash_or_query_after_the_edge(self):
        for url in (ADS + "/", ADS + "?limit=1", ADS + "/?fields=id"):
            self.assertIn("MR1", self.bash("curl -X POST '%s'" % url), url)
            self.assertIn("MR1", self.go(N8N + "create_workflow_from_code", {"code": NODE % url}), url)

    def test_b025_a_rejection_read_after_the_status_check(self):
        cmd = {"command": "python3 meta_reject.py status"}
        status = json.dumps({"content": [{"type": "tool_use", "name": "Bash", "input": cmd}]})
        read = json.dumps({"content": [{"type": "tool_result", "content": "effective_status DISAPPROVED"}]})
        refused = json.dumps({"content": [{"type": "tool_result", "content": "MR1: this session read a DISAPPROVED ad"}]})
        ad = {"code": NODE % ADS.replace(ACT, "2389616335178001")}
        go = lambda *rows: self.go(N8N + "create_workflow_from_code", ad, [("Bash", cmd)], "\n".join(rows))
        self.assertIn("DISAPPROVED", go(status, read))
        self.assertIn("DISAPPROVED", go(status, read, refused))
        self.assertEqual(go(read, status), "")
        self.assertEqual(go(read, refused, status, refused), "")
        self.assertEqual(go(read, status, json.dumps({"content": [{"type": "text", "text": "Logged the DISAPPROVED ad."}]})), "")

    def test_b026_higgsfield_names_the_account(self):
        make = {"card": "meta_ads", "action": "create", "args": {"name": "x"}}
        self.assertIn("name the ad account", self.go(HIGGS, make))
        self.assertEqual(self.go(HIGGS, dict(make, context="New ad on act_2389616335178001")), "")
        self.assertEqual(self.go(HIGGS, make, store="/nonexistent"), "")  # nothing open

    def flow(self, *calls):
        path = os.path.join(self.dir.name, "t.jsonl")
        with open(path, "w") as f:
            for n, (name, inp, out) in enumerate(calls):
                f.write(json.dumps({"content": [{"type": "tool_use", "id": str(n), "name": N8N + name, "input": inp}]}) + "\n")
                f.write(json.dumps({"content": [dict({"type": "tool_result", "tool_use_id": str(n)}, **out)]}) + "\n")
        run = N8N + "execute_workflow"
        return self.go(run, {"workflowId": "w1"}, known=g.known_flows(path, run))

    def test_b150_a_new_full_read_replaces_the_old_flow(self):
        ad, clean = ("get_workflow_details", {"workflowId": "w1"}, {"content": NODE % ADS}), {"content": "node({ parameters: {} })"}
        self.assertIn("MR1", self.flow(ad))
        self.assertEqual(self.flow(ad, (*ad[:2], clean)), "")
        for name, inp, out in (("get_workflow_version", ad[1], clean), (*ad[:2], dict(clean, is_error=True)), (*ad[:2], {"content": "node({...[cut]"}),
                               (*ad[:2], {"content": "Output too large. Full output saved to: /x.txt"}),
                               ("get_workflow_details", {"workflowId": "w1", "detailLevel": "execution"}, clean)):
            self.assertIn("MR1", self.flow(ad, (name, inp, out)), out)

    def test_b150_a_read_asked_for_before_the_change_does_not_undo_it(self):
        read, edit = ({"type": "tool_use", "id": i, "name": N8N + n, "input": inp} for i, n, inp in (
            ("r", "get_workflow_details", {"workflowId": "w1"}), ("e", "update_workflow", {"workflowId": "w1", "code": NODE % ADS})))
        path = os.path.join(self.dir.name, "t.jsonl")
        with open(path, "w") as f:
            f.write(json.dumps({"content": [read]}) + "\n" + json.dumps({"content": [edit]}) + "\n")
            f.write(json.dumps({"content": [{"type": "tool_result", "tool_use_id": "r", "content": "node({ parameters: {} })"}]}) + "\n")
        run = N8N + "execute_workflow"
        self.assertIn("MR1", self.go(run, {"workflowId": "w1"}, known=g.known_flows(path, run)))


class Cards(unittest.TestCase):
    ALL = "Examples: Ridge, Huel, Topstep. Jeremy: approved. Inbox: Primary 5 of 5."

    def ex1(self, q, text=""):
        return g.ex1(g.CARD, {"question": q, "context": text, "options": [{"label": "Yes"}]}) or ""

    def test_b027_no_answer_is_no_verdict(self):
        for said in ("Jeremy: no answer since 22 Dec", "Jeremy: no reply after 2 asks", "Jeremy hasn't approved it yet", "Jeremy has not approved it"):
            self.assertIn("Jeremy", self.ex1("Approve the 3 welcome emails?", self.ALL.replace("Jeremy: approved", said)), said)
        for said in ("Jeremy: 9/10, not salesy", "Jeremy scored it 8.5/10, not perfect", "Jeremy approved it, not the old one", "Jeremy: not approved, too long"):
            self.assertEqual(self.ex1("Approve the 3 welcome emails?", self.ALL.replace("Jeremy: approved", said)), "", said)

    def test_b147_a_pause_word_skips_only_its_own_part(self):
        for q in ("Turn off the old checkout emails and turn on the new ones?", "Approve the welcome emails and pause the old one?",
                  "Pause the old ad and approve the new ad copy?"):
            self.assertIn("EX1", self.ex1(q), q)
        for q in ("Turn off the old checkout emails?", "Pause the welcome emails and the follow-ups?", "Stop the welcome emails and publish the page?",
                  "Pause the welcome emails and turn on the ads?"):
            self.assertEqual(self.ex1(q), "", q)

    def test_b148_any_examples_line_counts(self):
        self.assertEqual(self.ex1("Approve the 3 welcome emails?", "Example subject line: Your spot is open\n" + self.ALL), "")
        self.assertIn("3 or more", self.ex1("Approve the 3 welcome emails?", "Example subject line: Your spot is open\nJeremy: approved. Inbox: Primary 5 of 5."))

    def test_b028_the_option_says_who_does_the_key(self):
        go = lambda label, then: g.ky2(g.CARD, {"question": "Create a new Callix key?", "options": [{"label": label, "consequence": then}]}) or ""
        for then in ("You see new sales within the hour.", "This makes sales fill in hourly."):
            self.assertIn("KY2", go("Yes, make the key", then), then)
        for then in ("You paste the key.", "You'll need to sign in once.", "You open Whop and paste the key.", "You click the link and sign in.", "OpenClaw does it.", "Dmytrii makes it.", "Done by you."):
            self.assertEqual(go("Yes, make the key", then), "", then)


class ClientKeys(unittest.TestCase):
    SID = "k" * 44

    def setUp(self):
        old, g.REGISTRY_SHA = g.REGISTRY_SHA, g.hashlib.sha256(self.SID.encode()).hexdigest()
        self.addCleanup(setattr, g, "REGISTRY_SHA", old)

    def test_b029_any_fetch_of_the_sheet_is_blocked(self):
        for url in ("https://sheets.googleapis.com/v4/spreadsheets/%s?includeGridData=true", "https://docs.google.com/spreadsheets/d/%s/preview",
                    "https://docs.google.com/spreadsheets/d/%s/edit"):
            self.assertIn("KY1", g.ky1("Bash", {"command": "curl " + url % self.SID}) or "", url)
            self.assertIsNone(g.ky1("Bash", {"command": "curl " + url % ("z" * 44)}), url)
        self.assertIsNone(g.ky1("Bash", {"command": "echo " + self.SID}))

    def test_b149_the_whole_sheets_field_holds_cells(self):
        go = lambda *f: g.ky1("mcp__Google_Sheets__get_spreadsheet", {"spreadsheetId": self.SID, "fields": list(f)})
        self.assertIn("KY1", go("sheets") or "")
        self.assertIn("KY1", go("spreadsheetId,sheets") or "")
        self.assertIsNone(go("sheets.properties.title"))


class Asks(unittest.TestCase):
    def ask(self, text):
        return rf.ask_text("mcp__hearthbot__post_message", {"update_type": "result", "text": text})

    def test_b051_a_dot_inside_the_question(self):
        for t in ("Want me to send the $1.5k offer to Chris?", "Should I publish businessgrowr.com/apply now?", "Should I move the 9 a.m. call?"):
            self.assertTrue(self.ask(t), t)
        self.assertIsNone(self.ask("Here is what I can do. It is done, right?"))

    def test_b052_a_not_before_the_question(self):
        for t in ("The page isn't live yet, want me to publish it?", "I have not sent it - should I send it now?"):
            self.assertTrue(self.ask(t), t)
        self.assertIsNone(self.ask("Nothing is waiting on you."))

    def test_b053_only_a_read_that_worked_counts(self):
        def blocked(name, inp, error=False):
            with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, READ_FIRST_DIR=d):
                e = {"name": name, "input": inp, "result": "x", "error": error, "ts": None}
                return "earlier answer" in (rf.check("mcp__hearthbot__request_decision", {"question": "Which headline?"}, [e]) or "")
        self.assertTrue(blocked("mcp__memory__memory_read", {}, True))
        self.assertFalse(blocked("mcp__memory__memory_read", {}))
        for cmd, bad in (("cp a.png /mnt/project-files/x/", True), ("cat > /mnt/project-files/x.md <<E", True), ("cp a.md /mnt/project-files/ads/ads-head/runs/", True), ("grep -r headline /mnt/project-files/ads", False),
                         ("cat /mnt/project-files/x.md", False)):
            self.assertEqual(blocked("Bash", {"command": cmd}), bad, cmd)

    def test_b171_cards_given_to_andy_later_or_by_default(self):
        make, edit = "mcp__Asana__create_tasks", "mcp__Asana__update_tasks"
        self.assertTrue(rf.ask_text(make, {"default_assignee": "me", "tasks": [{"name": "Pick one"}]}))
        self.assertTrue(rf.ask_text(edit, {"tasks": [{"task": "1", "assignee": "me"}]}))
        self.assertIsNone(rf.ask_text(make, {"default_assignee": "me", "tasks": [{"name": "Pick one", "assignee": "jay@example.com"}]}))
        self.assertIsNone(rf.ask_text(edit, {"tasks": [{"task": "1", "assignee": None}]}))


class SessionLog(unittest.TestCase):
    def test_b172_big_flow_code_stays_whole(self):
        row = lambda tool: session_log.rows({"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": {"code": "x" * 90000 + "END"}})[0]
        self.assertIn("END", json.dumps(row(N8N + "create_workflow_from_code")))
        self.assertIn("END", json.dumps(row(N8N + "update_workflow")))
        self.assertNotIn("END", json.dumps(row("Write")))

    def test_b173_a_rejection_past_the_cut_is_kept(self):
        row = lambda out: json.dumps(session_log.rows({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_response": out})[1])
        for at in (5995, 8318):
            self.assertIn("DISAPPROVED", row("x" * at + "DISAPPROVED" + "y" * 5000))
        self.assertNotIn("DISAPPROVED", row("x" * 9000))


class Weekdays(unittest.TestCase):
    """Today is Friday 25 Dec 2026; 28 Dec is a Monday."""

    def found(self, text):
        return weekday_check.problems(text, dt.date(2026, 12, 25))

    def test_b055_everyday_styles_are_checked(self):
        for t in ("%s 12/28", "Dec 28 (%s)", "28 Dec is a %s", "%s (28 Dec)", "%s the 28th December", "%s 28th of December", "28 Dec 2026, %s", "%s 28 Dec"):
            self.assertEqual(len(self.found(t % "Tuesday")), 1, t)
            self.assertEqual(self.found(t % "Monday"), [], t)

    def test_b055_other_text_near_a_date_passes(self):
        for t in ("Tue 4/7 showed, Wed 3/5", "Fri 9/13 showed, Mon 10/14 booked", "Tue 3/15 (20%)", "On 28 Dec, Tuesday's numbers came in", "28 Dec sat with Jay", "26 and 27 Dec are Sat and Sun", "The cutoff for 28 Dec is Tuesday",
                  "13 Oct (Mon-Fri)", "Sent 28 Dec. Friday 3 calls"):
            self.assertEqual(self.found(t), [], t)

    def test_b056_lists_with_the_weekday_last(self):
        for t in ("28 Dec 2026, Monday\n29 Dec 2026, Tuesday", "28 Dec Mon, 29 Dec Tue", "28 Dec Mon 29 Dec Tue", "28 Dec, Tue 29 Dec"):
            self.assertEqual(self.found(t), [], t)
        self.assertEqual(len(self.found("28 Dec Tue, 29 Dec Wed")), 2)

    def test_b057_only_a_real_date_owns_the_weekday(self):
        for t in ("Email 2 is Tue 28 Dec", "Step 3 is Tue 28 Dec", "The call with all 12 leads is Tue 28 Dec"):
            self.assertEqual(len(self.found(t)), 1, t)

    def test_b175_may_the_verb(self):
        self.assertEqual(self.found("On Friday 3 may join late"), [])
        self.assertEqual(len(self.found("Friday 3 May")), 1)

    def test_b176_this_year_counts_when_the_nearest_is_far_off(self):
        self.assertEqual(self.found("Launched Fri 12 Jun"), [])
        self.assertIn("2027 is a Saturday, 12 Jun 2026 is a Friday", self.found("Launched Mon 12 Jun")[0])
        self.assertIn("write the year", self.found("Call on Thu 15 Jan")[0])  # three weeks away: most likely a wrong weekday
        self.assertEqual(self.found("Started Thu 15 Jan 2026"), [])

    def test_b177_a_date_that_does_not_exist(self):
        for t in ("Thu 31 Nov", "Tue 2026-02-30", "Sun 29 Feb 2026"):
            self.assertIn("no such date", " ".join(self.found(t)), t)
        self.assertEqual(self.found("Mon 29 Feb"), [])

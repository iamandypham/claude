"""Slop audit batch H1a (25 Dec 2026): bugs in the project rules hook and the kit's copy, one test per bug."""
import json
import os
import tempfile
import time
import unittest

os.environ["HOOK_CRASH_LOG"] = os.devnull
os.environ["META_REJECT_STORE"] = "/nonexistent/log.jsonl"
import pm_rules as kit  # noqa: E402
import project_rules as pr  # noqa: E402

READ = ("mcp__Callix__get_tracking_setup", {})
POST = "mcp__hearthbot__post_message"
RESOLVE = ("mcp__hearthbot__set_thread_resolved", {"resolved": True})
REPORT = ("mcp__hearthbot__message_coordinator", {"text": "Archive report. Slite read: none, test. Lessons: none. Board: none."})
HIGGS = "mcp__Higgsfield__meta_ads_write"
N8N = "mcp__n8n-aed53206__"
GHL = "mcp__GoHighLevel__execute_operation"
AD, SET, OTHER = "120252539278640295", "120252453499850295", "120252537331900111"
GRAPH = "https://graph.facebook.com/v21.0/"


def ask(tool, inp, uses=(), text="", **kw):
    return pr.check(tool, inp, list(uses), text, **kw) or ""


def history(case, *calls):
    """A transcript file of (tool, input, answer, is_error) calls."""
    f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
    case.addCleanup(os.unlink, f.name)
    f.write(json.dumps({"type": "user", "message": {"content": [{"type": "text", "text": "<wake reason='x'>go</wake>"}]}}) + "\n")
    for n, (tool, inp, answer, err) in enumerate(calls):
        f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{n}", "name": tool, "input": inp}]}}) + "\n")
        f.write(json.dumps({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": f"t{n}", "is_error": err, "content": [{"type": "text", "text": answer}]}]}}) + "\n")
    f.close()
    return f.name


class AdWrites(unittest.TestCase):
    def higgs(self, action, card="meta_ads", **args):
        return ask(HIGGS, {"card": card, "action": action, "args": args})

    def test_ad_name_or_copy_never_skips_the_tracking_check(self):  # B003
        for name in ("Newspaper static", "Stop losing leads", "Cap your risk", "Budget owners"):
            self.assertIn("S1", self.higgs("create", name=name, adset_id=SET, status="PAUSED"), name)

    def test_pause_delete_and_budget_only_updates_pass(self):  # B040
        for args in ({"status": "PAUSED"}, {"daily_budget": 5000}, {"bid_amount": 100, "bid_strategy": "COST_CAP"}):
            self.assertEqual(self.higgs("update", id=AD, **args), "", args)
        self.assertEqual(self.higgs("delete", id=AD), "")
        for args in ({"status": "ACTIVE"}, {"daily_budget": 5000, "status": "ACTIVE"}, {"status": "PAUSED", "creative": {"creative_id": "1"}}, {}):
            self.assertIn("S1", self.higgs("update", id=AD, **args), args)

    def test_grokbot_never_adds_ads_or_goes_live(self):  # B041
        for goal in ("Add 3 new creatives to the Meta campaign", "Go live with the Meta ads"):
            self.assertIn("R1", ask("mcp__n8n__operate", {"goal": goal}, [READ]), goal)
        self.assertEqual(ask("mcp__n8n__operate", {"goal": "Add yesterday's Meta ad spend to the sheet"}, [READ]), "")

    def test_switching_an_ad_on_needs_the_tracking_check(self):  # B042
        code = {"code": "node({parameters: {method: 'POST', url: '%s%s', body: {status: 'ACTIVE'}}})" % (GRAPH, AD)}
        for data in ("-d status=ACTIVE", "-dstatus=ACTIVE", "--data '{\"status\": \"ACTIVE\"}'"):
            self.assertIn("S1", ask("Bash", {"command": f"curl -X POST {GRAPH}{AD} {data}"}))
        self.assertIn("S1", ask(N8N + "create_workflow_from_code", code))
        self.assertIn("S1", ask(N8N + "execute_workflow", {"workflowId": "w1"}, [(N8N + "update_workflow", dict(code, workflowId="w1"))]))
        self.assertEqual(ask("Bash", {"command": f"curl -X POST {GRAPH}{AD} -d status=PAUSED"}), "")
        self.assertEqual(ask("Bash", {"command": f"curl '{GRAPH}{AD}?fields=status' | grep 'status: ACTIVE'"}), "")


class HeadRuns(unittest.TestCase):
    def claim(self, key="ads-head", bridge="n8n", **kw):
        return (f"mcp__{bridge}__claim_routine_run", dict(kw, action="claim", routine_key=key, run_key="2026-12-15"))

    def folder(self, inputs=None, **verdict):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "2026-12-15"))
        for name, body in (("verdict.json", json.dumps(verdict)), ("inputs.json", inputs)):
            if body is not None:
                with open(os.path.join(d, "2026-12-15", name), "w") as f:
                    f.write(body)
        return d

    def test_both_projects_connector_names_count_as_a_claim(self):  # B005
        for bridge in ("n8n", "BG_bridge"):
            card = ("mcp__hearthbot__request_decision", {"question": "x"})
            where = {"verdict_dir": "/nonexistent", "today": "2026-12-15"}
            self.assertIn("no verdict", pr.h1(*card, [self.claim(bridge=bridge)], **where))
            self.assertIn("no verdict", pr.h11(*card, [self.claim("client-ads-head", bridge)], **where))
            self.assertIn("no Ads verdict", pr.h1c(card[0], {"question": AD}, [self.claim("ad-change-day", bridge)], **where) or "")
            self.assertEqual(pr.head_of([self.claim("close-head", bridge)]), "close-head")
            self.assertTrue(pr.RESEARCH_TOOLS.match(f"mcp__{bridge}__research"))

    def h1(self, tool, inp, d="/nonexistent", *uses):
        return pr.h1(tool, inp, [self.claim(), *uses], verdict_dir=d, today="2026-12-15") or ""

    def test_direct_meta_write_without_an_ad_id_is_refused(self):  # B046
        for tool, inp in ((HIGGS, {"card": "meta_campaigns", "action": "create", "args": {"name": "x", "objective": "OUTCOME_SALES"}}),
                          ("Bash", {"command": f"curl -X POST {GRAPH}act_2389616335178001/campaigns -d name=x"}),
                          (N8N + "create_workflow_from_code", {"code": f"node({{method: 'POST', url: '{GRAPH}act_1/campaigns'}})"}),
                          (N8N + "execute_workflow", {"workflowId": pr.EXEC_WF, "inputs": {"action": "draft"}})):
            self.assertIn("H1", self.h1(tool, inp), inp)
        for tool, inp in (("Bash", {"command": f"curl '{GRAPH}act_2389616335178001/campaigns?fields=name'"}),
                          (N8N + "create_workflow_from_code", {"code": f"trigger({{httpMethod: 'POST'}}); node({{url: '{GRAPH}act_1/campaigns'}})"}),
                          ("Bash", {"command": f"curl -sSf '{GRAPH}act_1/insights?since=$(date -d yesterday +%F)' | cut -d' ' -f1"}),
                          ("Bash", {"command": f"python3 -c \"import requests; data = requests.get('{GRAPH}act_1/campaigns')\""}),
                          (N8N + "execute_workflow", {"workflowId": "a-reader"})):
            self.assertEqual(self.h1(tool, inp), "", inp)

    def test_a_listed_ad_can_only_be_paused(self):  # B047
        auto = self.folder(auto_pause=[{"id": AD}], change_day=True)
        carded = self.folder(card_allowed=True, card={"question": "Pause?", "targets": [AD]})
        card = ("mcp__hearthbot__request_decision", {"question": "Pause?"})
        for d in (auto, carded):
            for data in ("daily_budget=500000", "status=ACTIVE", "status=PAUSED -d daily_budget=9", "name=x", "name=pause"):
                self.assertIn("H1", self.h1("Bash", {"command": f"curl -X POST {GRAPH}{AD} -d {data}"}, d, card), data)
            self.assertIn("H1", self.h1(N8N + "execute_workflow", {"workflowId": "x", "inputs": {"ids": AD, "status": "ACTIVE"}}, d, card))
            self.assertIn("H1", self.h1(HIGGS, {"action": "create", "args": {"adset_id": AD, "status": "PAUSED"}}, d, card))
            for tool, inp in (("Bash", {"command": f"curl -X POST {GRAPH}{AD} -d status=PAUSED"}),
                              ("Bash", {"command": f"curl '{GRAPH}{AD}?fields=status,daily_budget'"}),
                              (HIGGS, {"card": "meta_ads", "action": "update", "args": {"id": AD, "status": "PAUSED"}}),
                              (N8N + "create_workflow_from_code", {"code": f"const ids = ['{AD}']; if (r.status === 'ACTIVE') node({{method: 'POST', "
                                                                   f"url: '{GRAPH}' + id, body: {{\"status\": \"PAUSED\"}}}})"})):
                self.assertEqual(self.h1(tool, inp, d, card), "", inp)

    def h9(self, *calls):
        uses, text = pr.transcript(history(self, *calls))
        return pr.h9(*RESOLVE, uses, text=text) or ""

    def test_only_this_runs_own_claim_can_switch_the_rules_off(self):  # B048
        tool, inp = self.claim()
        won, lost = (tool, inp, '{"ok":true,"claimed":true}', False), (tool, inp, '{"ok":true,"claimed":false}', False)
        stray = ("Read", {"file_path": "t.py"}, 'text=\'{"claimed": false}\'', False)
        check = (tool, dict(inp, action="check"), '{"claimed":false,"exists":false}', False)
        for calls in ([won], [won, stray], [won, lost], [check, won]):
            self.assertIn("H9", self.h9(*calls))
        self.assertEqual(self.h9(lost), "")
        self.assertIn("H9", self.h9((tool, inp, "n8n is down", True)))  # the run goes on without a claim

    def test_held_set_blocks_its_ads_when_inputs_cannot_be_read(self):  # B163
        write = ("Bash", {"command": f"curl -X POST {GRAPH}{AD} -d status=PAUSED"})
        good = json.dumps({"ads": [{"id": AD, "set_id": SET}]})
        for inputs, want in ((good, "AH-TRUTH"), (None, "no Ads verdict"), (good[:20], "no Ads verdict")):
            d = self.folder(inputs, held=[{"id": SET}], truth_gate={})
            self.assertIn(want, pr.h1c(*write, [self.claim("ad-change-day")], verdict_dir=d, today="2026-12-15") or "")
        d = self.folder(None, held=[], truth_gate={})
        self.assertIsNone(pr.h1c(*write, [self.claim("ad-change-day")], verdict_dir=d, today="2026-12-15"))


class Messages(unittest.TestCase):
    def both(self, *a, **kw):
        cfg = json.loads(json.dumps(kit.DEFAULTS))
        return [pr.check(*a, **kw) or "", kit.check(*a, cfg, **kw) or ""]

    def test_unchecked_missing_or_zero_claims_are_stopped(self):  # B037
        for t in ("0 leads today.", "No sales this week.", "The URL rule is missing.", "The tag hasn't been created.",
                  "The follow-up didn't run last night.", "Bookings are at zero.", "It hasn\u2019t run.", "The page isn\u2019t live."):
            for r in self.both(POST, {"text": t}, [], ""):
                self.assertIn("K2", r, t)
        for t in ("0 leads today (checked the tracker).", "I didn't send anything.", "I haven't published it.", "No lead names in here.", "All 12 posts are live.", "The clip starts at 0:05.", "No lead magnet or sales pitch here."):
            self.assertEqual(self.both(POST, {"text": t}, [], ""), ["", ""], t)

    def test_promised_check_times_are_recognised(self):  # B043
        work = ("Bash", {"command": "x"})
        for t in ("I check again at 6:05 PM ET", "I'll check it again at 6 PM ET", "I'll check again tomorrow at 9 AM", "I\u2019ll check at 6 p.m. ET",
                  "I will check the numbers again at 6 PM", "I'll look again at 6 ET", "Next check: 6 p.m."):
            for r in self.both("mcp__hearthbot__no_reply_needed", {}, [(POST, {"text": t}), work], "", turn=[work]):
                self.assertIn("W2", r, t)
        for t in ("I checked it at 6 PM.", "I read that the call was at 6 PM.", "Your call is at 6 PM.", "I look forward to our call at 6 PM."):
            self.assertEqual(self.both("mcp__hearthbot__no_reply_needed", {}, [(POST, {"text": t}), work], "", turn=[work]), ["", ""], t)

    def end(self, text, said=None):
        return ask(POST, {"text": text, "last_message": True}, said=said, thread=True, turn=[])

    def test_a_question_is_not_a_go(self):  # B044
        for said in ("OK so why is this one still not working?", "Good morning, can you look at why bookings fell?", "Good morning"):
            self.assertEqual(self.end("Because the form was off.", said), "", said)
        for said in ("OK", "good", "yes, apply it all"):
            self.assertIn("W1b", self.end("Done.", said), said)

    def test_when_run_describes_a_script(self):  # B158
        self.assertEqual(self.end("Every script prints usage when run with no arguments. Nothing needed, resolving."), "")
        for t in ("after the first run", "once the run", "after first live run", "once it runs", "after tomorrow's run"):
            self.assertIn("W1c", self.end(f"Still open: report {t}."), t)

    def test_browser_words_that_are_not_about_waiting_in_line(self):  # B156
        for t in ("The script has to wait for the browser to finish rendering.", "Click Open browser DevTools."):
            self.assertEqual(ask(POST, {"text": t}), "", t)
        for t in ("I wait for the browser.", "Waiting for the browser to free up.", "Waiting for the browser to be available.", "I need a free browser."):
            self.assertIn("M1", ask(POST, {"text": t}), t)

    def test_made_up_ban_in_batch_and_table_edits(self):  # B162
        ban = 'Do not say "guarantee".'
        for tool, inp in (("edit-document", {"edits": [{"op": "remove", "blockIds": ["a"]}, {"op": "insert", "sliteml": ban}]}),
                          ("update-table", {"setCells": [{"recordKey": "r", "columnKey": "c", "value": ban}]}),
                          ("update-table", {"addRows": [{"fields": {"c": ban}}]})):
            self.assertIn("W3", pr.w3("mcp__Slite__" + tool, inp, "") or "", inp)
            self.assertIsNone(pr.w3("mcp__Slite__" + tool, json.loads(json.dumps(inp).replace("Do not say", "We say")), ""))


class WhatCountsAsDone(unittest.TestCase):
    def test_refused_or_failed_calls_do_not_count(self):  # B039
        for mod in (pr, kit):
            for err, want in ((True, 0), (False, 1)):
                path = history(self, (*REPORT, "PreToolUse hook error: K5" if err else "sent", err))
                self.assertEqual((len(mod.transcript(path)[0]), len(mod.turn_uses(path))), (want, want))
            ran = history(self, ("Bash", {"command": "git push; false"}, "Exit code 1\npushed", True))
            self.assertEqual((len(mod.transcript(ran)[0]), len(mod.turn_uses(ran))), (1, 1))

    def test_a_failed_send_still_counts_as_a_person_messaged(self):  # B039, OB1 stays as strict
        send = ("mcp__Project_Blue__send_message", {"to": "+15555550100"})
        self.assertEqual(len(pr.transcript(history(self, (*send, "timed out", True)))[0]), 1)
        self.assertEqual(len(pr.transcript(history(self, (*send, "PreToolUse hook error: OB1", True)))[0]), 0)


class Deploys(unittest.TestCase):
    def test_long_env_prefix_is_read_fast(self):  # B038
        started = time.monotonic()
        pr.is_build("Bash", {"command": "A=\"x\" " * 40 + "ls"})
        self.assertLess(time.monotonic() - started, 1)

    def test_common_deploy_commands_are_builds(self):  # B038
        for c in ("netlify deploy --prod", "npx wrangler pages deploy dist", "NETLIFY_AUTH_TOKEN=x netlify deploy --prod", "npx -y netlify deploy --prod",
                  "vercel deploy --yes --prod", "cd /srv/python-site && netlify deploy --prod", "vercel --prod", "npx netlify-cli deploy --prod"):
            self.assertTrue(pr.is_build("Bash", {"command": c}), c)
        for c in ("python3 -c \"x = '''\nnetlify deploy --prod'''\"", "cat > d.sh <<E\nnetlify deploy\nE", "vercel ls", "npx -y prettier .", "vercel env ls; echo --prod"):
            self.assertFalse(pr.is_build("Bash", {"command": c}), c)


class LiveSystems(unittest.TestCase):
    def ak1(self, said, tool=N8N + "publish_workflow", **inp):
        return ask(tool, inp or {"workflowId": "x"}, [READ], said=said)

    def test_a_no_is_not_an_ask(self):  # B045
        for said in ("Don't publish that", "Don\u2019t publish that", "No, do not change anything yet", "I do not want this live yet", "stop, leave it as is", "Stop, don't publish that"):
            self.assertIn("AK1", self.ak1(said), said)
        for said in ("Don't touch the email, just change the date", "why don't you publish it", "yes", "stop", "Don't forget to publish it", "Fix it but do not send", "don't worry go ahead", "Leave it as is and publish it"):
            self.assertEqual(self.ak1(said), "", said)
        self.assertEqual(self.ak1("stop, leave it as is", N8N + "unpublish_workflow"), "")

    def test_reading_a_crm_workflow_is_not_a_change(self):  # B159
        said = "The window already works like that."
        self.assertEqual(self.ak1(said, GHL, operationId="get-workflow", reason="Check the workflow input"), "")
        self.assertIn("AK1", self.ak1(said, GHL, operationId="update-workflow"))

    def test_reading_lead_chats_is_not_sending(self):  # B157
        for inp in ({"operationId": "search-conversation", "reason": "find last message"},
                    {"operationId": "get-messages", "params": {"conversationId": "c", "lastMessageId": "m"}},
                    {"operationId": "search-conversation", "params": {"sortBy": "last_message_date"}}):
            self.assertEqual(ask(GHL, inp), "", inp)
        for op in ("send-a-new-message", "send-invoice", "conversations_send_message"):
            self.assertIn("A1", ask(GHL, {"operationId": op, "params": {"email": "x"}}), op)


class Discord(unittest.TestCase):
    URL = "https://discord.com/api/v10/channels/123/messages"

    def test_reads_and_written_files_are_not_posts(self):  # B160
        u = self.URL
        for c in (f"curl -s {u}; curl -sf {u}?limit=5", f"cat > t.json <<'E'\n-d {u} {u}\nE\nls"):
            self.assertEqual(ask("Bash", {"command": c}), "", c)
        for c in (f"curl -d a {u}; curl -d b {u}", f"curl -sd'a' {u}; curl {u} -d@b.json", f"cat > t.sh <<'E'\ncurl -d a {u}\ncurl -d b {u}\nE\nsh t.sh",
                  f"cat > /tmp/x/t.sh <<'E'\ncurl -d a {u}\ncurl -d b {u}\nE\ncd /tmp/x && sh t.sh"):
            self.assertIn("DC1", ask("Bash", {"command": c}), c)

    def test_long_text_inside_workflow_code(self):  # B161
        long = "x" * 2500
        for body in ('{"content": "%s"}', "{content: '%s'}", "{content: `%s`}", 'jsonBody: "{\\"content\\": \\"%s\\"}"'):
            code = self.URL + " " + body
            self.assertIn("DC1", ask(N8N + "create_workflow_from_code", {"code": code % long}, [READ]), body)
            self.assertIn("DC1", ask(N8N + "update_workflow", {"workflowId": "w", "operations": [{"type": "setNodeParameter", "value": code % long}]}, [READ]), body)
            self.assertEqual(ask(N8N + "create_workflow_from_code", {"code": code % "short" + long}, [READ]), "", body)
        prompt = self.URL + " {role: 'system', content: '%s'}" % long
        self.assertEqual(ask(N8N + "create_workflow_from_code", {"code": prompt}, [READ]), "")

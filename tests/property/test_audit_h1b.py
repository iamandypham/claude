"""Hook bugs from the 25 Dec 2026 audit (batch H1b), each run through project_rules.py's check() or the hook as a process."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

from property import ROOT

HOOK = os.path.join(ROOT, ".claude", "hooks", "project_rules.py")
KIT = os.path.join(ROOT, "kit", "project-rules", "hooks", "pm_rules.py")
import project_rules as pr  # noqa: E402

RESOLVE = "mcp__hearthbot__set_thread_resolved"
GHL = "mcp__GoHighLevel__execute_operation"
CARD = "mcp__hearthbot__request_decision"
SHARE = ("mcp__n8n__send_to_claude_project", {"to_project": "bg-clone", "task": "install"})
PUSH = ("Bash", {"command": "git push origin x"})
BG = 'Project: "BG Marketing"\n'
ROUTINE = "This thread is one scheduled run of the routine below."


def claim(key):
    return ("mcp__n8n__claim_routine_run", {"action": "claim", "routine_key": key, "run_key": "2026-12-15"})


def user(content, **kw):
    return dict({"type": "user", "message": {"role": "user", "content": content}}, **kw)


def used(name, inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t", "name": name, "input": inp}]}}


def hook(tool, inp, rows, cwd="/", script=HOOK):
    """(exit code, stderr) of the hook run as Claude Code runs it."""
    home = tempfile.mkdtemp()
    log = os.path.join(home, "t.jsonl")
    with open(log, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    env = dict(os.environ, HOME=home, HOOK_CRASH_LOG=os.devnull, META_REJECT_STORE="/nonexistent/x")
    env.pop("CLAUDE_PROJECT_DIR", None)
    r = subprocess.run([sys.executable, script], capture_output=True, text=True, env=env, input=json.dumps(
        {"tool_name": tool, "tool_input": inp, "transcript_path": log, "cwd": cwd, "session_id": "s"}))
    return r.returncode, r.stderr


class Closing(unittest.TestCase):
    def test_main_chat_can_close_the_cards_it_is_told_to_close(self):
        rows = [user('<wake reason="x"><relay from="thread">Report. Cards: cmsg_B2</relay></wake>')]
        self.assertIn("D1", hook("mcp__hearthbot__no_reply_needed", {}, rows)[1])
        self.assertEqual(hook(RESOLVE, {"resolved": True, "thread_id": "cmsg_B2"}, rows), (0, ""))
        self.assertIn("P5", hook(RESOLVE, {"resolved": True}, rows)[1])

    def test_reading_the_routine_sentence_does_not_make_a_scheduled_run(self):
        wake = user([{"type": "text", "text": '<wake reason="mention">hello</wake>'}])
        read = user([{"type": "tool_result", "tool_use_id": "t", "content": ROUTINE}])
        for quoted in (read, user(ROUTINE, isCompactSummary=True), user("<task-notification>" + ROUTINE), used("Bash", {"command": ROUTINE})):
            self.assertIn("P5", hook(RESOLVE, {"resolved": True}, [wake, quoted])[1])
        for real in (user([{"type": "text", "text": ROUTINE}]), user("<wake>" + ROUTINE + "</wake>"),
                     {"type": "attachment", "attachment": {"type": "prompt_snapshot", "systemPrompt": [ROUTINE]}}):
            self.assertEqual(hook(RESOLVE, {"resolved": True}, [real, wake]), (0, ""))

    def test_memory_change_is_shared_after_reading_the_routine_sentence(self):
        rows = [user("<wake>" + BG + "</wake>"), user([{"type": "tool_result", "tool_use_id": "t", "content": ROUTINE}]),
                used("mcp__memory__memory_write", {"path": "x"})]
        self.assertIn("CL1", hook(RESOLVE, {"resolved": True}, rows)[1])
        self.assertEqual(hook(RESOLVE, {"resolved": True}, [user(ROUTINE)] + rows), (0, ""))

    def test_main_chat_still_closes_cards_after_reading_the_thread_sentence(self):
        rows = [user('<wake><relay from="thread">Cards: cmsg_B2</relay></wake>'),
                user([{"type": "tool_result", "tool_use_id": "t", "content": "You are a Thread Session"}])]
        self.assertIn("D1", hook("mcp__hearthbot__no_reply_needed", {}, rows)[1])

    def test_head_memory_line_is_not_the_change_log(self):
        edit = ("mcp__Slite__modify-block", {"noteId": "abc", "sliteml": "new"})

        def row(page):
            return ("mcp__Slite__append-blocks", {"noteId": page, "sliteml": "2026-12-25 \u00b7 Show \u00b7 x"})
        inp = {"resolved": True}
        for page in ("2jcdqkQ8I8U4qm", pr.SHARED_MEMORY):
            self.assertIn("K1", pr.check(RESOLVE, inp, [edit, row(page)], ROUTINE) or "")
            self.assertIsNone(pr.check(RESOLVE, inp, [row(page)], ROUTINE))
        self.assertIsNone(pr.check(RESOLVE, inp, [edit, row("logpage")], ROUTINE))


class CloneShare(unittest.TestCase):
    def test_merge_command_counts_as_an_update(self):
        for cmd, hit in (("gh pr merge 12 --squash", True), ("gh pr view 12", False)):
            r = pr.cl1(RESOLVE, {"resolved": True}, [("Bash", {"command": cmd})], BG)
            self.assertEqual("CL1" in (r or ""), hit, cmd)

    def test_update_after_the_share_needs_another_share(self):
        self.assertIn("CL1", pr.cl1(RESOLVE, {"resolved": True}, [PUSH, SHARE, PUSH], BG) or "")
        for uses in ([PUSH, SHARE], [PUSH, SHARE, PUSH, SHARE]):
            self.assertIsNone(pr.cl1(RESOLVE, {"resolved": True}, uses, BG))


class CommitCheck(unittest.TestCase):
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp())
        for name, code in (("bad", 1), ("good one", 0)):
            os.makedirs(os.path.join(self.top, name, "tools"))
            os.makedirs(os.path.join(self.top, name, "sub"))
            subprocess.run(["git", "init", "-q", os.path.join(self.top, name)], check=True)
            with open(os.path.join(self.top, name, "tools", "check.sh"), "w") as f:
                f.write("exit %d\n" % code)
        self.bad, self.good = os.path.join(self.top, "bad"), os.path.join(self.top, "good one")

    def each(self, cmd, cwd, blocked):
        for script in (HOOK, KIT):
            code, err = hook("Bash", {"command": cmd}, [], cwd, script)
            self.assertEqual((code, "C1" in err), (2, True) if blocked else (0, False), (os.path.basename(script), cmd, err))

    def test_check_runs_for_every_way_of_committing(self):
        for cmd, cwd in ((f"cd {self.bad} && git commit -m x", self.top), ("cd bad; git add -A; git commit -m x", self.top),
                         (f'git -C "{self.bad}" commit -m x', self.top), ("git -c user.name=a commit -m x", self.bad),
                         ("git -c user.name='a b' --no-pager commit -m x", self.bad), ("git commit -m x", self.bad + "/sub"),
                         (f"git -C {self.top} status; cd {self.bad}; git commit -m x", self.top),
                         ("git -C bad commit -m x", self.top), ("(cd '../good one' && ls); git commit -m x", self.bad),
                         ("cat > f <<'E'\ncd '../good one'\nE\ngit commit -m x", self.bad),
                         (f'R={self.top}; W="$R/bad"; cd $W && git commit -m x', self.top),
                         (f'export R="{self.bad}"\ngit -C "${{R}}" commit -m x', self.top),
                         ('M="say \\"hi\\""; cd bad; git commit -m "$M"', self.top),
                         ('cd "$(git rev-parse --show-toplevel)" && git commit -m x', self.bad)):
            self.each(cmd, cwd, True)

    def test_a_passing_repo_and_other_git_commands_go_through(self):
        for cmd, cwd in (("git -C 'good one' commit -m x", self.top), ("cd '../good one' && git commit -m x", self.bad),
                         ("git -c a=b status", self.bad), ("git log --grep commit", self.bad), ("git commit -m x", self.top)):
            self.each(cmd, cwd, False)


class HeadRuns(unittest.TestCase):
    def ads(self, tool, question):
        """h4 on the 13 Dec Ads record, whose sources disagree, with leads falling to the alarm level."""
        import ads_head
        import data_head
        with open(os.path.join(ROOT, "tests", "fixtures", "swarm", "ads-2026-12-13-carded.json")) as f:
            nums = json.load(f)
        for k in ("_stamp", "pending_card", "exceptions", "open_cards", "inbound", "changes"):
            nums.pop(k, None)
        nums.update(date="2026-12-15", leads_daily=[5, 3, 1])
        body = json.dumps(nums)
        rec = {"head": "ads", "stamp": hashlib.sha256(body.encode()).hexdigest(), "numbers_json": body}
        inputs = data_head.make_inputs(rec, {"pending_card": False, "open_cards": []})
        v = ads_head.decide(inputs)
        self.assertIs(v["card_allowed"], False)
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "2026-12-15"))
        for name, obj in (("record", rec), ("inputs", inputs), ("verdict", v)):
            with open(os.path.join(d, "2026-12-15", name + ".json"), "w") as f:
                json.dump(obj, f)
        return pr.h4(tool, {"question": question or v["alarm_card"]["question"]}, [claim("ads-head")], dirs={"ads-head": d},
                     fetcher=lambda head: {"stamp": rec["stamp"], "recent": [rec["stamp"]]})

    def test_lead_alarm_card_passes_under_a_hold(self):
        self.assertIsNone(self.ads(CARD, None))
        self.assertIn("card_allowed false", self.ads(CARD, "[Ads head] Pause 3 per Ad Rules v1?"))
        self.assertIn("AH-TRUTH", self.ads("mcp__Higgsfield__meta_ads_write", None))

    def test_close_head_may_look_up_but_not_send(self):
        for key, rule in (("close-head", pr.h2), ("close-head-event", pr.h6)):
            for op in ("lookup-contact", "get-messages", "conversations.get-messages", "search-contacts-advanced"):
                self.assertIsNone(rule(GHL, {"operationId": op, "params": {"query": {"email": "a@b.co"}}}, [claim(key)]), op)
            for op in ("send-a-new-message", "conversations.sendMessage", "test-email-campaign", "add-an-outbound-message"):
                self.assertIn("CH-SEND", rule(GHL, {"operationId": op}, [claim(key)]) or "", op)
            self.assertIn("CH-SEND", rule(GHL, {"operation": "get", "operationId": "send-a-new-message"}, [claim(key)]) or "")
            self.assertIn("CH-SEND", rule(GHL, {"operationId": "send-invoice", "params": {"email": "a@b.co"}}, [claim(key)]) or "")

    def test_either_jeremy_connection_counts_as_asking(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "2026-12-15"))
        with open(os.path.join(d, "2026-12-15", "verdict.json"), "w") as f:
            json.dump({"run_card": "[Ads run]", "research_required": ["stuck"]}, f)

        def stuck(tool):
            return "ask Jeremy AI" in pr.h2(RESOLVE, {"resolved": True}, [claim("ads-head"), (tool, {}), ("WebSearch", {})], dirs={"ads-head": d})
        self.assertFalse(stuck("mcp__Jeremy_AI-c50d9027__send_message"))
        self.assertFalse(stuck("mcp__Jeremy_AI__send_message"))
        self.assertTrue(stuck("mcp__Jeremy_AI-c50d9027__persona_info"))

    def test_only_a_real_pause_lifts_the_data_fix_wait(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "2026-12-23"))
        why = "TG-ROW: tracker 5 vs Callix 4 bookings (life)"
        with open(os.path.join(d, "2026-12-23", "verdict.json"), "w") as f:
            json.dump({"date": "2026-12-23", "run_card": "[Ads run]", "held": [{"id": "1", "name": "RT", "held_because": [why]}],
                       "data_first": {"reasons": [why], "do_now": ["x"]}}, f)
        post = {"workflowId": pr.STATUS_WF, "inputs": {"webhookData": {"body": {"kind": "update", "text": "Paused one ad."}}}}

        def after(cmd):
            return pr.h10("mcp__n8n__execute_workflow", post, [claim("ads-head"), ("Bash", {"command": cmd})], dirs={"ads-head": d}, today="2026-12-23")
        url = "https://x.app.n8n.cloud/webhook/swarm-meta-exec"
        for cmd in ("grep -rn swarm-meta-exec .claude", "grep -rn 'swarm-meta-exec.*action: pause' .", "curl " + url):
            self.assertIn("DF-WAIT", after(cmd) or "", cmd)
        self.assertIsNone(after("curl -X POST " + url + " -d '{\"action\": \"pause\", \"id\": \"1\"}'"))


class DesignCheck(unittest.TestCase):
    def test_a_page_is_judged_by_the_name_it_is_served_under(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "page.txt")
        with open(path, "w") as f:
            f.write("<h1>x</h1>")
        for served, hit in (("index.html", True), ("notes.txt", False)):
            r = pr.tc1("mcp__claude-artifacts__publish_files", {"files": [{"as": served, "path": path}]}, critic_dir=d)
            self.assertEqual("TC1" in (r or ""), hit, served)

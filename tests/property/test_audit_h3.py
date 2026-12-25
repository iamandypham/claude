"""plan_first.py (PF1, HO1): the holes the 25 December audit found."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

from property import ROOT

HOOKS = os.path.join(ROOT, ".claude", "hooks")
os.environ["HOOK_CRASH_LOG"] = os.devnull
os.environ["PLAN_FIRST_WAIT"] = "0.1"
import plan_first as pf  # noqa: E402
import session_log  # noqa: E402

POST = "mcp__hearthbot__post_message"
CHECKLIST = "mcp__hearthbot__update_progress_checklist"
WRITE = "mcp__Slite__create-note"
PLAN = """**Plan**
**Goal:** more people show up
**Options:**
1. A better text
2. A call an hour before
3. Unusual: ask them to pick a new time
Picked: 1
**Why this way:** every booker sees it
**Research:**
1. Tracker: which hour do no-shows book in?
2. Old texts: what differs?
3. The docs: how late can it go out?
4. Reddit r/sales: what works?
5. Cancel replies: what reason?
**Creative angles:**
1. Dentists. How: search their trials
2. Airlines. How: read how check-in works
3. Gyms. How: ask an owner
**References:**
1. October text. Winner: 61% showed. Take: the first line
2. November text, a flop. Take: what it left out
3. A chain's text. Winner: a big name. Take: the question
**Steps:**
1. Read
2. Write
3. Test
**Judge:** a consultant on copy
**Quality checks:** it names the time
**Could go wrong:** it sends twice
**Done when:** one is read back"""


class Hook(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d, self.t = d.name, os.path.join(d.name, "t.jsonl")
        for k, v in (("PLAN_FIRST_DIR", os.path.join(self.d, "state")), ("BG_SESSION_LOG_DIR", os.path.join(self.d, "log")),
                     ("RESEARCH_PASSES", os.path.join(self.d, "passes.jsonl"))):
            os.environ[k] = v
            self.addCleanup(os.environ.pop, k, None)

    def ask(self, text, mid="m1"):
        return pf.on_prompt("s", '<wake reason="mention"><message from="human" trust="principal" id="%s">%s</message></wake>' % (mid, text))

    def call(self, tool, inp=None, **kw):
        return pf.on_tool(dict({"session_id": "s", "tool_name": tool, "tool_input": inp or {}, "transcript_path": self.t}, **kw))

    def rows(self, *rows):
        with open(self.t, "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")


def said(role, text, **kw):
    return dict({"type": role, "message": {"role": role, "content": [{"type": "text", "text": text}]}}, **kw)


class WhatOpensANewPlan(Hook):
    def gated(self, texts):
        out = []
        for t in texts:
            self.ask("build it", "a" + t)
            self.call(POST, {"text": PLAN})
            self.ask(t, "b" + t)
            if self.call(WRITE):
                out.append(t)
        return out

    def test_a_task_behind_a_short_reply_needs_a_plan(self):
        new = ["Ok now build me a landing page for the webinar", "Great, now write the email for the client",
               "Go through the sales calls and build a new script", "Good. Next: publish the new ad", "Ok can you build me a page?",
               "Thanks for the audit. Now build me a landing page", "Yes, now make me a page",
               "Great, now fix all the bugs", "Ok build both pages", "Great, now write them an email"]
        self.assertEqual(self.gated(new), new)

    def test_a_yes_a_stop_and_kind_words_keep_the_plan(self):
        self.assertEqual(self.gated(
            ["yes do all of it", "send it", "stop", "Pause that ad now", "undo the change", "ok run it", "ok now send it", "Great, publish it",
             "ok do 1 and 3", "go ahead and publish the page", "Yes publish the page", "Great plan", "thanks, the plan looks good",
             "Ok I'll check tomorrow", "ok stop the ads", "ok start", "ok do all the steps", "ok fix them all",
             "ok send them to the client"]), [])

    def test_common_task_words_need_a_plan(self):
        new = ["Rewrite the landing page headline", "Generate 5 new ads", "Schedule the email blast", "Reply to the leads in GHL"]
        self.assertEqual(self.gated(new), new)

    def test_only_a_question_keeps_the_plan(self):
        self.assertEqual(self.gated(["why do you think that?", "What do you need from me?", "Did you check it?", "what did you change?"]), [])
        new = ["What is our show rate? Can you fix it?", "can you build a page?", "When you're done, can you build the page?",
               "Do the audit, ok?", "How is it going? Build the page."]
        self.assertEqual(self.gated(new), new)


class WhatCountsAsAChange(unittest.TestCase):
    def test_connector_tools(self):
        yes = ["mcp__Netlify__netlify-project-services-updater", "mcp__Typeform__forms-public_patch_form", "mcp__n8n-aed53206__mutate_agent",
               "mcp__Tony_Kajabi__tag_contact", "mcp__Tony_Kajabi__untag_contact", "mcp__Callix__manage_webhooks"]
        no = ["mcp__PandaDoc__documents_share_links_get", "mcp__Typeform__forms-public_validate_patch", "mcp__Callix__list_tag_rules",
              "mcp__HYROS__hyros_get_tags", "mcp__Netlify__netlify-project-services-reader"]
        self.assertEqual([t for t in yes + no if pf.changes_something(t, {})], yes)

    def test_commands(self):
        yes = ["gh pr merge 5 --squash", "gh pr create -t x -b y", "gh api repos/a/b/issues -f title=x", "gh release create v1",
               "git --no-pager push", "git -c user.name=x commit -m y", "npx wrangler pages deploy dist",
               "gh api graphql -f query='mutation{x}'", "gh api repos/a/b/issues \\\n  -f title=x"]
        no = ["cat > n.md <<\"E\"\ngit push\nE", "gh pr view 5", "gh pr list", "git --no-pager log", "gh api repos/a/b | grep -F x",
              "gh api -X GET search/issues -f q=x", "gh api graphql -f query='query{x}'"]
        self.assertEqual([c for c in yes + no if pf.changes_something("Bash", {"command": c})], yes)

    def test_gohighlevel_is_judged_by_its_operation(self):
        ghl = lambda op, **kw: pf.changes_something("mcp__GoHighLevel__execute_operation", dict(kw, operationId=op))
        self.assertFalse(ghl("search-contacts-advanced", params={"sort": "dateAdded"}))
        self.assertFalse(ghl("get-contact", reason="read the address"))
        for op in ("get-blog-post", "fb-get-campaign", "fetchAvailableCategories", "download-message-transcription", "knowledge-base.list"):
            self.assertFalse(ghl(op), op)
        for op in ("cancel-scheduled-email-message", "cancel-scheduled-message", "send-a-new-message", "send-estimate", "updateQueue",
                   "patchChatWidget", "chat-widget.delete", "fb-delete-ad", "upsert-contact", "text2pay-invoice", "void-invoice", "disable-group"):
            self.assertTrue(ghl(op), op)


class ShowingThePlan(Hook):
    def test_layout_differences_do_not_refuse_a_full_plan(self):
        self.assertIsNone(pf.plan_gap(PLAN))
        self.assertIsNone(pf.plan_gap(PLAN.replace("1. A better text", "1. A better text\n   Why it could win: people forget.")))
        self.assertIsNone(pf.plan_gap("\n".join("**%s**" % x if x[:1].isdigit() else x for x in PLAN.split("\n"))))
        self.assertIsNone(pf.plan_gap("\n".join("  " + x for x in PLAN.split("\n")) + "\nResearch: started"))
        self.assertIn("missing: why:", pf.plan_gap(PLAN.replace("**Why this way:** every booker sees it", "   Why it wins: x")))

    def test_a_loaded_skill_does_not_hide_the_plan(self):
        pf.on_prompt("s", "fix the header")
        self.rows(said("user", "fix the header"), said("assistant", PLAN), said("user", "Base directory: /x\nBuild and check a page", isMeta=True))
        self.assertIsNone(self.call(WRITE))
        self.rows(said("user", "fix the header"), said("assistant", PLAN), said("user", "Build and check a page"))
        pf.on_prompt("s", "fix the footer")
        self.assertIn("PF1", self.call(WRITE))

    def test_usage_says_which_way_of_showing_counts(self):
        out = subprocess.run([sys.executable, os.path.join(HOOKS, "plan_first.py")], input="", capture_output=True, text=True).stdout
        self.assertIn("can't see a file or a pipe", out)

    def test_a_run_without_a_readable_transcript_is_still_gated(self):
        self.rows({"type": "pr-link", "url": "x"})
        pf.on_prompt("s", "This is " + pf.ROUTINE_MARK + " X. Update the sheet.")
        self.assertIn("update_progress_checklist", self.call(WRITE) or "")
        self.call(CHECKLIST, {"text": PLAN})
        self.assertIsNone(self.call(WRITE))

    def log(self, event, **kw):
        path = session_log.session_log_path("s")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a") as f:
            for r in session_log.rows(dict(kw, hook_event_name=event)):
                f.write(json.dumps(r) + "\n")

    def test_a_plan_message_that_was_refused_does_not_count(self):
        self.ask("build a page")
        self.log("UserPromptSubmit", prompt="build a page")
        self.assertIsNone(self.call(POST, {"text": PLAN}, tool_use_id="toolu_1"))
        self.assertIn("nobody got it", self.call(WRITE) or "")  # no PostToolUse for toolu_1: another hook refused it
        self.call(POST, {"text": PLAN}, tool_use_id="toolu_2")
        self.log("PostToolUse", tool_name=POST, tool_use_id="toolu_2", tool_input={"text": PLAN})
        self.assertIsNone(self.call(WRITE))
        self.assertIsNone(self.call(WRITE))

    def test_a_plan_message_that_lands_late_needs_no_second_post(self):
        self.ask("build a page")
        self.log("UserPromptSubmit", prompt="build a page")
        self.call(POST, {"text": PLAN}, tool_use_id="toolu_1")
        self.assertIn("just repeat this call", self.call(WRITE) or "")
        self.log("PostToolUse", tool_name=POST, tool_use_id="toolu_1", tool_input={"text": PLAN})
        self.assertIsNone(self.call(WRITE))


class HandingOver(Hook):
    def publish(self, tool, **inp):
        return pf.hand_over({"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": "mcp__claude-artifacts__" + tool, "tool_input": inp}) or ""

    def test_a_page_published_directly_gets_the_source_check(self):
        self.ask("write the report")
        self.assertIn("research.py check PAGE.html", self.publish("publish_version", content="<p>hi</p>"))
        self.ask("write the other report", "m2")
        with open(os.environ["RESEARCH_PASSES"], "w") as f:
            f.write(json.dumps({"x": hashlib.sha256(b"<p>hi</p>").hexdigest()}) + "\n")
        self.assertNotIn("research.py check", self.publish("publish_version", content="<p>hi</p>"))
        self.assertEqual(self.publish("publish_version", content="<p>hi</p>"), "")

    def test_published_files_get_the_source_check(self):
        page = os.path.join(self.d, "report.html")
        with open(page, "w") as f:
            f.write("hi")
        self.ask("write the report")
        self.assertIn("research.py check " + page, self.publish("publish_files", files=[{"as": "index.html", "path": page}]))

    def test_a_file_written_after_changing_folder_is_found(self):
        os.mkdir(os.path.join(self.d, "w"))
        for n, (cmd, want) in enumerate([("cd w && cat > r.md <<'E'\nhi\nE", "w/r.md"), ("cd 'w'; echo hi > r.md", "w/r.md"),
                                         ("cat > r.md", "r.md"), ("cd /srv/w && echo hi > /srv/r.md", "/srv/r.md")]):
            self.ask("write it", "f%d" % n)
            pf.note_making({"session_id": "s", "tool_name": "Bash", "cwd": self.d, "tool_input": {"command": cmd}})
            self.assertEqual(pf.load("s")["made"], [os.path.join(self.d, want)], cmd)

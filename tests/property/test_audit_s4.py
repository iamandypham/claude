"""Audit of 25 Dec 2026, batch S4: copy_rules.py and meta_reject.py gaps (B091-B093, B102, B103, B223-B232, B249, B250)."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from property import ROOT  # noqa: E402
import copy_rules as c  # noqa: E402
import meta_reject  # noqa: E402


def rules(problems):
    return {p.split(":")[0] for p in problems}


class OfferClaims(unittest.TestCase):
    def test_curly_apostrophes_read_like_straight_ones(self):
        """B091"""
        self.assertIn("OFFER-ADS", rules(c.ad_problems("we don\u2019t run ads")))
        self.assertIn("GUARANTEE-IMAGE-ONLY", rules(c.ad_problems("or you don\u2019t pay")))
        self.assertIn("LEAD-VOICE apology", rules(c.lead_followup_problems("that\u2019s on us")))
        self.assertEqual(c.ad_problems("we don\u2019t write your ads"), [])

    def test_ads_denial_with_a_platform_or_doesnt(self):
        """B092"""
        for t in ("we don't run Meta ads", "we don't run your facebook ads", "businessgrowr doesn't run ads", "BG does not run paid ads",
                  "we never run facebook or instagram ads"):
            self.assertIn("OFFER-ADS", rules(c.ad_problems(t)), t)
        for t in ("we run Meta ads", "BG runs facebook ads", "we don't run webinars"):
            self.assertEqual(c.ad_problems(t), [], t)

    def test_what_counts_as_a_negation(self):
        """B223"""
        for t in ("we don't just write your ads, we run the funnel", "we do not only write your ads", "If you do not reply we script"):
            self.assertIn("OFFER-FACT", rules(c.ad_problems(t)), t)
        for t in ("we can't write your ads", "we cannot write your ads", "we don't write your ads", "we will never have you film"):
            self.assertEqual(c.ad_problems(t), [], t)


class Placeholders(unittest.TestCase):
    def test_check_note_flagged_in_everything_sent(self):
        """B093"""
        t = "Source ad: x\nTerm source: call\nFee is [CHECK price] per month."
        for f in (c.message_problems, c.contract_problems, c.script_problems, c.client_script_problems):
            self.assertEqual(f(t), ["NO-CHECK: [CHECK price]"], f.__name__)
            self.assertEqual(f(t.replace("[CHECK price]", "the usual")), [], f.__name__)

    def test_check_mark_cue_is_not_a_placeholder(self):
        """B093: a screen cue in a script."""
        self.assertEqual(c.script_problems("[check mark appears]\nIt works."), [])

    def test_link_text_and_check_in_are_not_placeholders(self):
        """B093"""
        for t in ("see [Check the doc](https://example.com/a)", "[check-in] weekly"):
            self.assertEqual(c.message_problems(t), [], t)
        for t in ("[CHECK this link](https://example.com/a)", "[check price]", "[check in Callix]"):
            self.assertEqual(rules(c.message_problems(t)), {"NO-CHECK"}, t)


class LeadTexts(unittest.TestCase):
    def test_harmless_words_pass(self):
        """B224"""
        for t in ("we talked a month ago", "my contractor did it", "it syncs wirelessly"):
            self.assertEqual(c.lead_followup_problems(t), [], t)
        for t in ("15k a month", "send the wire", "it was wired", "the contracts"):
            self.assertTrue(c.lead_followup_problems(t), t)

    def test_link_capitals_pass(self):
        """B225"""
        for link in ("https://youtu.be/dQw4w9WgXcQ", "youtu.be/dQw4w9WgXcQ"):
            self.assertEqual(c.lead_followup_problems("watch this: " + link), [])
            self.assertIn("LEAD-VOICE", rules(c.lead_followup_problems("Watch this: " + link)))


class Reports(unittest.TestCase):
    def test_utc_offsets_and_dotted_pm(self):
        """B226"""
        for t in ("2026-12-24T14:05:00+00:00", "2026-12-24 14:05:00.123+00:00", "at 3 p.m. UTC", "3 pm UTC", "2026-12-24T14:05:00Z"):
            self.assertTrue(c.report_problems("runs " + t), t)
        for t in ("2026-12-24T09:05:00-05:00", "at 3 p.m. ET"):
            self.assertEqual(c.report_problems("runs " + t), [], t)


class SourceLines(unittest.TestCase):
    def test_blank_label_is_not_a_source(self):
        """B227"""
        refund = "Client gets a refund of $5,000.\nTerm source:"
        for t in (refund, refund + "\n\n2. Next clause", refund + "\n2. Next clause"):
            self.assertIn("CONTRACT-TERM", rules(c.contract_problems(t)), t)
        self.assertIn("COPY-SOURCE", rules(c.email_problems("Subject\nSources:\n\nhey")))
        self.assertIn("ANALOGY", rules(c.email_problems("Sources: x\nno stop loss\nAnalogy check:\n\nhey")))

    def test_filled_label_passes(self):
        """B227: on the line, or as a list right under it."""
        refund = "Client gets a refund of $5,000.\nTerm source:"
        for t in (refund + " call 12 Dec", refund + "\n- call 12 Dec"):
            self.assertEqual(c.contract_problems(t), [], t)
        for t in ("Sources: What we teach", "Sources:\n- What we teach", "Sources:\n1. What we teach"):
            self.assertEqual(c.email_problems(t), [], t)

    def test_text_in_the_email_heading_is_read(self):
        """B228"""
        t = "## E1%s\nTeaches: reach\nSources: x\nhi\n## E2\nTeaches: offer\nSources: x\nhi"
        self.assertEqual(rules(c.sequence_problems(t % ": Join our Discord, gurus [CHECK price]")),
                         {"E1 EMAIL-DISCORD", "E1 NO-GURUS", "E1 NO-CHECK"})
        self.assertEqual(c.sequence_problems(t % ": your first 100 members"), [])


class Sentences(unittest.TestCase):
    def test_decimal_point_does_not_end_a_sentence(self):
        """B229"""
        self.assertIn("FINANCE-WITH-PRICE", rules(c.message_problems("it's $4,997.00 upfront or on financing.")))
        long = " ".join(["word"] * 20)
        self.assertIn("SCRIPT-LONG (41 words)", rules(c.script_problems(f"{long} 3.5 {long}.")))
        self.assertEqual(c.message_problems("It's $4,997. Financing comes later."), [])

    def test_financial_is_not_financing(self):
        """B230"""
        self.assertEqual(c.script_problems("Trading is an investment and this is not financial advice."), [])
        for w in ("financing", "finance", "financed"):
            self.assertIn("FINANCE-WITH-PRICE", rules(c.script_problems(f"$5k with {w}.")), w)


class OfferedCheck(unittest.TestCase):
    def post(self, text, tool="mcp__hearthbot__post_message"):
        env = dict(os.environ, HOOK_CRASH_LOG=os.devnull, HOME=tempfile.gettempdir(), TASTE_CRITIC_DIR="/nonexistent")
        env.pop("CLAUDE_PROJECT_DIR", None)
        return subprocess.run([sys.executable, os.path.join(ROOT, ".claude", "hooks", "project_rules.py")], env=env, text=True,
                              input=json.dumps({"tool_name": tool, "tool_input": {"text": text}}), capture_output=True)

    def test_hook_blocks_a_post_that_offers_a_read(self):
        """B231"""
        for tool in ("mcp__hearthbot__post_message", "mcp__hearthbot__edit_message"):
            r = self.post("34 showed. Want me to pull each showed call from Callix and tag it by lead source?", tool)
            self.assertEqual((r.returncode, r.stderr[:13]), (2, "SOR-CHECK-G92"), r.stderr)
        r = self.post("34 showed, 12 from Nathan. Want me to send it to Nathan?")
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_should_i_and_shall_i(self):
        """B232"""
        for t in ("Shall I check Callix?", "12 no-shows. Should I pull each call from Callix?", "Should I pull it?", "Want me to pull it?"):
            self.assertTrue(c.offers_own_check(t), t)

    def test_asking_before_an_action_passes(self):
        """B231/B232: these need his go, so they must stay askable."""
        for t in ("Should I pull the ad?", "Want me to pull Daniel's ads down?", "Should I check with Nathan?", "Should I confirm Tuesday with him?",
                  "Should I check in with Nathan?", "Should I confirm the booking?", "Should I pull the ad until Monday?", "Should I pull the losing ads now?",
                  "Should I send it?", "I pulled it. Good to resolve?"):
            self.assertFalse(c.offers_own_check(t), t)

    def test_only_the_last_sentence_counts(self):
        """B231"""
        self.assertFalse(c.offers_own_check("You asked \"should I check it\" and I did. It is sent. Good to merge?"))
        for t in ("Done. Want me to check example.com?", "Want me to check in Callix?", "Want me to pull the ad stats?", "Want me to pull the posts from last week?"):
            self.assertTrue(c.offers_own_check(t), t)


class MetaRejections(unittest.TestCase):
    ACT = "act_1234567"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, self.store = d.name, os.path.join(d.name, "log.jsonl")

    def run_cli(self, *a, store=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = meta_reject.main(["x", *a], store or self.store)
        return rc, out.getvalue()

    def check(self, **kw):
        p = os.path.join(self.dir, "c.json")
        with open(p, "w") as f:
            json.dump(dict({"policy_url": "https://transparency.meta.com/policies/ad-standards/", "policy_says": "No past results as a promise.",
                            "ad": "v2", "none": ["screen", "text"],
                            "lines": [{"kind": "spoken", "line": "Hi.", "verdict": "pass", "why": "no promise"}]}, **kw), f)
        return self.run_cli("check", self.ACT, p)[0]

    def test_unreadable_log_is_not_zero_rejections(self):
        """B102"""
        with self.assertRaises(OSError):
            meta_reject.open_rejections(self.dir)
        rc, out = self.run_cli("status", store=self.dir)
        self.assertEqual((rc, out[:12]), (1, "log not read"))
        self.assertEqual(self.run_cli("status")[0], 0)  # no log yet = nothing rejected

    def test_an_ad_waits_while_the_log_cannot_be_read(self):
        """B102"""
        code = "node({ type: 'n8n-nodes-base.facebookGraphApi', parameters: { httpRequestMethod: 'POST', node: '%s', edge: 'ads' } })" % self.ACT
        sys.path.insert(0, os.path.join(ROOT, ".claude", "hooks"))
        import guard_rules
        tool = "mcp__n8n__create_workflow_from_code"
        self.assertIn("can't be read", guard_rules.mr1(tool, {"code": code}, [], store=self.dir) or "")
        self.assertIsNone(guard_rules.mr1(tool, {"code": code}, [], store=self.store))  # no log yet
        self.assertIsNone(guard_rules.mr1(tool, {"code": "node({})"}, [], store=self.dir))  # not an ad

    def test_rejection_logged_after_the_check_needs_a_new_one(self):
        """B103: whenever Meta made it, and also when a newer one was already covered."""
        self.run_cli("log", self.ACT, "A1", "x", "--at", "2026-12-20T12:00:00-05:00")
        self.assertEqual(self.check(), 0)
        self.assertEqual(meta_reject.open_rejections(self.store), {})
        self.run_cli("log", self.ACT, "A2", "new policy", "--at", "2026-12-20T11:00:00-05:00")
        self.assertEqual(meta_reject.open_rejections(self.store)["1234567"]["ad_id"], "A2")
        self.check()
        self.assertEqual(meta_reject.open_rejections(self.store), {})

    def test_only_a_meta_policy_page_counts(self):
        """B249"""
        for u in ("https://www.facebook.com/ads/library/?id=1", "https://evilfacebook.com/policies", "https://www.facebook.com/ads/library/?q=policy"):
            self.assertEqual(self.check(policy_url=u), 1, u)
        for u in ("https://www.facebook.com/policies/ads", "https://facebook.com/policies/ads/", "https://m.facebook.com/legal/terms",
                  "https://transparency.meta.com/policies/ad-standards/fraud-scams/"):
            self.assertEqual(self.check(policy_url=u), 0, u)

    def test_row_after_a_half_written_line_is_kept(self):
        """B250"""
        with open(self.store, "w") as f:
            f.write('{"type": "check", "acc')
        self.run_cli("log", self.ACT, "B1", "unknown")
        self.run_cli("log", self.ACT, "B2", "unknown")
        self.assertEqual([r["ad_id"] for r in meta_reject.rows(self.store)], ["B1", "B2"])
        with open(self.store) as f:
            self.assertEqual(len(f.readlines()), 3)

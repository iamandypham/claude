"""Audit 25 Dec 2026, batch S7: the Ads head and the client ads head."""
import copy
import datetime as dt
import json
import os
import shutil
import tempfile
import unittest

import ads_head as ah  # noqa: E402
import client_ads_head as ca  # noqa: E402
import n8n_node  # noqa: E402
import project_rules  # noqa: E402
from property import test_data_head as D  # noqa: E402
from property.test_ads_head import run  # noqa: E402
from property.test_client_ads_head import NOW, RULES, ad, at, client, run as judge  # noqa: E402

DAY = dt.date(2026, 12, 16)  # a Wednesday, inside the test pause


def rules_hit(v, i="1"):
    return [(b["rule"], b["action"]) for b in v["breaches"] + v["handoff"] if b["id"] == i]


def flagged(v, start):
    return [f for f in v["flags"] if f.startswith(start)]


class ScaleAndTests(unittest.TestCase):
    def scale(self, spend, booked, reads=0):
        return run(DAY, sets=[{"id": "1", "role": "scale", "spend_14d": spend, "bookings_14d": booked, "reads_over": reads}])

    def test_new_scale_set_is_not_cut_before_it_spent_one_booking(self):  # B013
        for spend in (0, 60, 500, 576):
            self.assertEqual(rules_hit(self.scale(spend, 0, reads=2)), [], spend)
        self.assertEqual([a["id"] for a in self.scale(500, 0)["approaching"]], ["1"])
        self.assertEqual(rules_hit(self.scale(600, 0)), [("AH-R5-SCALE", "step_down_20")])
        self.assertEqual(rules_hit(self.scale(None, 0)), [])  # an unread spend is no verdict, not a crash
        self.assertEqual(rules_hit(self.scale(1200, 2)), [("AH-R5-SCALE", "step_down_20")])

    def test_test_past_its_extension_is_paused(self):  # B079
        self.assertEqual(ah.judge_test({"spend_life": 2100, "bookings_life": 4})[1], "extend")
        for spend in (2101, 2200, 2304, 2305):
            self.assertEqual(ah.judge_test({"spend_life": spend, "bookings_life": 4})[1], "pause", spend)
        self.assertEqual(ah.judge_test({"spend_life": 2200, "bookings_life": 5, "five_k_shows": 1})[1], "graduate")

    def test_ad_that_stopped_booking_is_tired(self):  # B080
        def hit(spend, c7=None):
            return rules_hit(run(DAY, ads=[{"id": "1", "role": "scale", "cpbc_7d": c7, "spend_7d": spend, "cpbc_30d": 250,
                                            "bookings_30d": 10}]))
        self.assertEqual(hit(375), [("AH-FATIGUE", "fatigue_swap")])
        self.assertEqual(hit(374), [])
        self.assertEqual(hit(900, 300), [])  # it books: its own 7d cost decides


class AccountChecks(unittest.TestCase):
    def test_failed_callix_read_is_flagged_not_a_crash(self):  # B082
        v = run(DAY, tracker={"spend_7d": 1000, "bookings_7d": 4, "spend_mtd": 5000, "cash_mtd": 100}, callix=None,
                leads_daily=[2, 2, 2])
        self.assertTrue(flagged(v, "AH-VERIFY-MISSING"))
        self.assertTrue(v["alarm_card"])
        self.assertTrue(v["truth_gate"]["blocked"])

    def test_callix_without_a_booking_count_is_flagged_not_a_crash(self):  # B209
        v = run(DAY, callix={"spend_7d": 1000, "unique_bookers_7d": None})
        self.assertTrue(flagged(v, "AH-VERIFY-MISSING"))
        self.assertFalse(flagged(v, "AH-VERIFY-CPBC10"))
        self.assertIn("TG-ACCOUNT: 7d bookings missing from Callix", v["truth_gate"]["reasons"])

    def test_cost_check_speaks_when_one_side_has_no_booking(self):  # B207
        for ours, theirs in ((0, 4), (4, 0)):
            v = run(DAY, tracker={"spend_7d": 1000, "bookings_7d": ours}, callix={"spend_7d": 1000, "unique_bookers_7d": theirs})
            self.assertTrue(flagged(v, "AH-VERIFY-CPBC10"), (ours, theirs))
        v = run(DAY, tracker={"spend_7d": 1000, "bookings_7d": 0}, callix={"spend_7d": 1000, "unique_bookers_7d": 0})
        self.assertFalse(flagged(v, "AH-VERIFY-CPBC10"))

    def test_no_spend_is_not_a_high_cost(self):  # B208
        for spend in (0, 700):
            v = run(DAY, tracker={"spend_7d": spend, "bookings_7d": 0}, callix={"spend_7d": spend, "unique_bookers_7d": 0})
            self.assertEqual(bool(flagged(v, "AH-ACCOUNT")), spend > 0)

    def test_short_lead_history_is_said(self):  # B077
        self.assertTrue(flagged(run(DAY, leads_daily=[9, 8, 7]), "AH-VOLUME: 3 of 6 days"))
        v = run(DAY, leads_daily=[20, 18, 22, 9, 8, 7])
        self.assertFalse([f for f in v["flags"] if "leads_daily" in f])
        self.assertEqual(v["alarm_card"]["rule"], "AH-ALARM-LEADS-DROP")

    def test_unknown_pending_alarm_is_said(self):  # B210
        self.assertTrue([f for f in run(DAY, leads_daily=[2, 2, 2])["flags"] if "alarm_pending" in f])
        for said in ({"leads_daily": [2, 2, 2], "alarm_pending": False}, {"leads_daily": [9, 9, 9]}):
            self.assertFalse([f for f in run(DAY, **said)["flags"] if "alarm_pending" in f])

    def test_card_names_the_move_that_was_held(self):  # B211
        kill = {"id": "1", "spend_14d": 800, "bookings_14d": 0}
        winner = {"id": "2", "name": "winner", "role": "scale", "spend_14d": 2000, "bookings_14d": 10, "callix_bookings_14d": 15,
                  "five_k_shows_14d": 1}
        other = {"id": "3", "spend_14d": 9000, "bookings_14d": 30}  # the account as a whole agrees with Callix
        lines = run(DAY, ads=[kill], sets=[winner, other])["card"]["lines"]
        self.assertTrue(lines[1].startswith("Held raise 30 on winner (2): tracker 10 vs Callix 15"), lines)


class ClientStatus(unittest.TestCase):
    def tell(self, ads, statuses):
        return [t["line"] for t in judge("calls", client(ads), prev={"clients": {"calls": {"statuses": statuses}}})["tell"]]

    def test_new_ad_rejected_before_the_next_run_is_told_once(self):  # B014
        ads = [ad("1"), ad("2", 0, 0, "DISAPPROVED")]
        self.assertEqual(self.tell(ads, {"1": "ACTIVE"}), ["Meta rejected ad 2"])
        self.assertEqual(self.tell(ads, {"1": "ACTIVE", "2": "DISAPPROVED"}), [])
        self.assertEqual(self.tell(ads, {}), [])  # first run: old rejections are not news

    def test_later_approval_is_told(self):  # B085
        for was in ("DISAPPROVED", "WITH_ISSUES", "IN_PROCESS"):
            self.assertEqual(self.tell([ad("1")], {"1": was}), ["Meta approved ad 1"], was)
        self.assertEqual(self.tell([ad("1")], {"1": "PAUSED"}), [])


class ClientHold(unittest.TestCase):
    def test_missing_cash_show_or_result_day_holds(self):  # B083
        for key in ("cash", "shows", "results"):
            for blank in (True, False):
                c = client([ad()])
                if blank:
                    c["days"][3][key] = None
                else:
                    del c["days"][3][key]
                self.assertEqual(judge("calls", c)["state"], "hold", key)

    def test_today_refunds_and_unused_shows_do_not_hold(self):
        c = client([ad()], days_total=2600)
        c["days"].append({"date": "2026-12-24", "spend": 0, "cash": None})  # today is not a full day yet
        c["days"][3]["cash"] = -500
        self.assertEqual(judge("calls", c)["state"], "ok")
        c = client([ad()])
        c["days"][3]["shows"] = None
        self.assertEqual(judge("sales", c)["state"], "ok")

    def test_platform_without_a_total_holds(self):  # B214
        c = client([ad("1", 400, 0), ad("w", 300, 0, platform="whop")])
        self.assertEqual(judge("sales", c)["state"], "ok")
        del c["ad_totals"]["whop"]
        v = judge("sales", c)
        self.assertEqual((v["state"], v["asks"]), ("hold", []))
        self.assertIn("no whop total", v["report"])


class ClientAsks(unittest.TestCase):
    def cost(self, ads, *decisions):
        rules = copy.deepcopy(RULES)
        rules["clients"]["sales"]["cost_limit"][0]["from"] = "2026-12-24"
        rules["decisions"] = [dict({"client": "sales", "rule": "CA-COST", "why": "x"}, **d) for d in decisions]
        v = ca.check({"now": NOW, "clients": {"sales": client(ads)}}, rules)
        return v, [a["ids"] for a in v["asks"]], [k["ids"] for k in v["clients"]["sales"]["known"]]

    def test_cost_line_needs_real_spend(self):  # B084
        self.assertEqual(self.cost([ad("1", 3, 0, set_id="w1")])[1], [])
        self.assertEqual(self.cost([ad("1", 80, 0, set_id="w1")])[1], [])
        self.assertEqual(self.cost([ad("1", 81, 0, set_id="w1")])[1], [["1"]])

    def test_answered_ad_is_left_out_of_the_cost_ask(self):  # B084
        pair = [ad("A", 300, 2, set_id="w1"), ad("B", 200, 2, set_id="w1")]
        keep = {"ids": ["A"], "status": "decided"}
        v, asks, known = self.cost(pair, keep)
        self.assertEqual((asks, known), ([["B"]], [["A"]]))
        self.assertIn("the rest of B's winners set", v["asks"][0]["question"])
        self.assertIn("$200, 2 sales, $100 each", v["asks"][0]["line"])  # B's own numbers, not A's
        self.assertFalse(ca.gate(v, "off", ["A"]))
        self.assertTrue(ca.gate(v, "off", ["B"]))
        self.assertEqual(self.cost(pair, dict(keep, ids=["A", "B"]))[1:], ([], [["A"], ["B"]]))
        self.assertEqual(self.cost([pair[0], ad("new", 3, 0, set_id="w1")], keep)[1], [])

    def test_unknown_rule_in_a_decision_is_refused(self):  # B215
        c = client([ad("1", 400, 0)])
        with self.assertRaisesRegex(ValueError, "one entry per rule"):
            judge("calls", c, at(RULES, client="calls", rule="*", ids=["1"]))
        self.assertEqual(judge("calls", c, at(RULES, client="calls", rule="CA-STOP", ids=["1"]))["asks"], [])

    def test_budget_ask_saved_with_its_own_empty_list_is_known(self):  # B216
        def asks(ids):
            return judge("calls", client([ad()], daily=400), at(RULES, client="calls", rule="CA-SPEND", ids=ids))["asks"]
        self.assertEqual((asks([]), asks("*")), ([], []))
        self.assertEqual([a["rule"] for a in asks(["a set"])], ["CA-SPEND"])  # an answer about one set is not about the total

    def test_same_name_spend_rows_stop_the_run(self):  # B217
        rows = [{"sid": "a", "ad": "x", "sp": 400}, {"sid": "a", "ad": "x", "sp": 10}]
        with self.assertRaises(ValueError):
            ca.meta_ads(rows, [{"id": "1", "name": "x", "adset_id": "a", "effective_status": "ACTIVE"}])
        self.assertEqual([r["status"] for r in ca.meta_ads(rows, [])], ["NOT_LIVE", "NOT_LIVE"])  # neither is live: no mix-up


class NextDayTap(unittest.TestCase):  # B086
    AD, NEW = "52537681467964", "52537681489564"
    Q = "[Client ads] Turn off 1 A ad past the stop line?"
    CLAIM = ("mcp__n8n__claim_routine_run", {"action": "claim", "routine_key": "client-ads-head"})

    def day2(self, status):
        rules = at(RULES, client="calls", rule="CA-STOP", ids=[self.AD], status=status)
        return ca.check({"now": NOW, "clients": {"calls": client([ad(self.AD, 400, 0)])}}, rules)

    def hook(self, verdict, question, i, asked=AD):
        """Yesterday's card asked about `asked`; today's verdict is `verdict`."""
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        for day, v in (("2026-12-23", {"asks": [{"rule": "CA-STOP", "question": self.Q, "ids": [asked]}]}), ("2026-12-24", verdict)):
            os.makedirs(os.path.join(d, day))
            with open(os.path.join(d, day, "verdict.json"), "w") as f:
                json.dump(v, f)
        uses = [self.CLAIM] + ([("mcp__hearthbot__request_decision", {"question": question})] if question else [])
        return project_rules.h11("mcp__n8n-aed53206__execute_workflow", {"workflowId": "x", "ids": [i], "status": "PAUSED"}, uses,
                                 verdict_dir=d, today="2026-12-24")

    def test_waiting_ask_passes_the_gate_an_answered_one_does_not(self):
        self.assertEqual(self.day2("asked")["asks"], [])
        self.assertTrue(ca.gate(self.day2("asked"), "off", [self.AD]))
        self.assertFalse(ca.gate(self.day2("asked"), "budget", [self.AD]))
        self.assertFalse(ca.gate(self.day2("asked"), "off", [self.AD, self.NEW]))
        self.assertFalse(ca.gate(self.day2("decided"), "off", [self.AD]))

    def test_hook_lets_the_waiting_ad_off_only_in_the_session_with_its_card(self):
        q = self.Q
        self.assertIsNone(self.hook(self.day2("asked"), q, self.AD))
        for v, question, i in ((self.day2("asked"), None, self.AD), (self.day2("asked"), "[Client ads] Trim A's budgets?", self.AD),
                               (self.day2("asked"), q, self.NEW), (self.day2("decided"), q, self.AD)):
            self.assertIn("H11", self.hook(v, question, i))
        self.assertIn("H11", self.hook(self.day2("asked"), q, self.AD, asked=self.NEW))  # the card was about another ad


@n8n_node.needs_node
class Builder(unittest.TestCase):
    """The hourly numbers builder feeds the Ads head."""

    def ads(self, static=None, failed=None, **kw):
        nodes = {**D.nodes(**kw), **{k: [{"error": "timeout"}] for k in failed or ()}}
        out = n8n_node.run(n8n_node.code(D.WF, "Build inputs"), nodes, now_ms=D.NOW, static=static or {}, full=True)["out"]
        return next(json.loads(o["numbers_json"]) for o in out if o["head"] == "ads")

    def reads_over(self, spend, booked):
        old = {"daily": {"2026-12-10": {"account": {}, "sets": [{"id": "9", "spend_14d": spend, "bookings_14d": booked}]}}}
        return self.ads(static=old)["sets"][0]["reads_over"]

    def test_earlier_read_without_bookings_counts_only_over_the_cap(self):  # B013
        self.assertEqual([self.reads_over(*x) for x in ((60, 0), (576, 0), (600, 0), (1200, 2), (1000, 2))], [0, 0, 1, 1, 0])

    def test_six_days_of_leads(self):  # B077
        rows = [["Lead", f"2026-12-{d:02d}", "Meta"] + [""] * 9 for d in (7, 8, 8, 10, 13, 14)]
        self.assertEqual(self.ads(rows=rows)["leads_daily"], [2, 0, 1, 0, 0, 1])

    def test_showed_calls_arrive(self):  # B212
        def call(day, outcome):
            return ["Lead", "2026-12-01", "Meta", "", "1", "", "2026-12-01", day, "", outcome]
        rows = [call("2026-12-07", "showed"), call("2026-12-13", "closer_miss"), call("2026-12-12", "no_show"),
                call("2026-12-06", "showed"), call("2026-12-14", "showed"), call("2026-12-12", "cancelled")]
        ads = self.ads(rows=rows)
        self.assertEqual(ads["showed_7d"], 2)
        self.assertFalse([f for f in ah.decide(ads)["flags"] if "showed_7d" in f or "leads_daily" in f])
        self.assertIsNone(self.ads(failed=["Tracker rows"])["showed_7d"])  # a failed read is not zero shows

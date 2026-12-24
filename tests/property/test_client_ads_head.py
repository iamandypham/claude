"""Property tests for client_ads_head.py (CA-*): one head for our clients' ad accounts.
Andy 24 Dec 2026: "Can we have an ads head for Dmytrii and Daniel". It asks, it never changes an ad by itself."""
import copy
import datetime as dt
import os
import sys
import unittest

from hypothesis import given, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
import client_ads_head as ca  # noqa: E402

NOW = "2026-12-24T07:46:00-05:00"
RULES = {"clients": {
    "calls": {"label": "A", "result": "booking", "has_shows": True, "max_age_h": 3, "daily_approved": 250, "winner": None,
              "stop": [{"line": 300}]},
    "sales": {"label": "B", "result": "sale", "max_age_h": 2, "daily_approved": 400,
              "stop": [{"platform": "whop", "line": 250}, {"set_ids": ["t1"], "line": 150}],
              "winner": {"min_results": 2, "max_cost": 85},
              "cost_limit": [{"name": "winners set", "set_ids": ["w1"], "max_cost": 80, "from": "2026-12-25"}]}},
    "decisions": []}


def ad(i="1", spend=10.0, results=1, status="ACTIVE", set_id="s", platform="meta"):
    return {"id": i, "name": "ad " + i, "set_id": set_id, "platform": platform, "status": status, "spend": spend, "results": results}


def client(ads, daily=200.0, **kw):
    days = [{"date": (dt.date(2026, 12, 9) + dt.timedelta(days=i)).isoformat(), "spend": daily, "cash": 100, "shows": 1, "results": 1}
            for i in range(15)]
    totals = {}
    for a in ads:
        totals[a["platform"]] = totals.get(a["platform"], 0) + a["spend"]
    return {"data_updated_at": "2026-12-24T07:15:00-05:00", "status_read_at": "2026-12-24T07:40:00-05:00", "account_active": True,
            "ads": ads, "ad_totals": totals, "days": days, "days_total": daily * 14, **kw}


def run(name, c, rules=RULES, prev=None, now=NOW):
    return ca.check({"now": now, "clients": {name: c}}, rules, prev)["clients"][name]


def at(rules, **kw):
    r = copy.deepcopy(rules)
    r["decisions"] = [dict({"status": "decided", "why": "he said so", "ids": "*"}, **kw)]
    return r


class Stop(unittest.TestCase):
    @given(st.floats(0, 2000), st.integers(0, 5), st.sampled_from(["ACTIVE", "PAUSED", "DISAPPROVED", "NOT_LIVE"]))
    def test_asks_only_live_zero_result_ads_past_the_line(self, spend, results, status):
        v = run("calls", client([ad("1", spend, results, status)]))
        self.assertEqual(any(a["rule"] == "CA-STOP" for a in v["asks"]), status == "ACTIVE" and results == 0 and spend >= 300)

    @given(st.floats(0, 299.99))
    def test_near_is_a_watch_never_an_ask(self, spend):
        v = run("calls", client([ad("1", spend, 0)]))
        self.assertEqual(v["asks"], [])
        self.assertEqual(bool(v["watch"]), spend >= 240)

    def test_replay_23_dec_15_dollars_short(self):
        v = run("calls", client([ad("52537681467964", 285.18, 0)]))
        self.assertEqual((v["asks"], v["watch"][0]["rule"]), ([], "CA-NEAR"))

    @given(st.floats(150, 249))
    def test_each_kind_of_ad_has_its_own_line(self, spend):
        v = run("sales", client([ad("1", spend, 0, set_id="t1"), ad("2", spend, 0, platform="whop"), ad("3", spend, 0, set_id="x")]))
        self.assertEqual([a["ids"] for a in v["asks"]], [["1"]])

    @given(st.floats(150, 5000))
    def test_no_approved_rule_is_never_an_ask(self, spend):
        v = run("sales", client([ad("3", spend, 0, set_id="x")]))
        self.assertEqual((v["asks"], len(v["watch"])), ([], 1))
        self.assertIn("No stop rule covers it", v["watch"][0]["line"])


class Hold(unittest.TestCase):
    def assertHeld(self, c, word):
        v = run("calls", c)
        self.assertEqual((v["state"], v["asks"], v["watch"], v["urgent"]), ("hold", [], [], []))
        self.assertIn(word, v["report"])

    def test_stale_failed_or_missing(self):
        bad = [ad("1", 900, 0)]
        self.assertHeld(client(bad, data_updated_at="2026-12-24T02:00:00-05:00"), "hours old")
        self.assertHeld(client(bad, data_updated_at=None), "no tracker update time")
        self.assertHeld(client(bad, status_read_at="2026-12-23T23:59:00-05:00"), "status not read today")
        self.assertHeld(client(bad, read_failed=True), "failed")
        self.assertHeld(client([]), "no ads read")
        self.assertHeld({}, "no ads read")

    @given(st.floats(16, 5000))
    def test_rows_must_add_up(self, off):
        c = client([ad("1", 400, 0)])
        c["ad_totals"]["meta"] += off
        v = run("calls", c)
        self.assertEqual(v["state"], "hold" if off > max(15, .03 * (400 + off)) else "ok")
        c = client([ad("1", 400, 0)], days_total=2800 + 14 * off)
        self.assertEqual(run("calls", c)["state"], "hold" if 14 * off > max(15, .03 * (2800 + 14 * off)) else "ok")

    @given(st.sampled_from([None, -1, float("nan"), "12", True]), st.sampled_from(["spend", "results"]))
    def test_a_missing_number_holds(self, value, key):
        c = client([ad("1", 400, 0)])
        c["ads"][0][key] = value
        self.assertHeld(c, "missing")

    def test_no_total_or_a_missing_platform_total_holds(self):
        self.assertHeld(client([ad("1", 400, 0)], ad_totals={}), "no total")
        self.assertHeld(client([ad("1", 400, 0)], ad_totals={"meta": None}), "no meta total")

    def test_one_client_on_hold_leaves_the_other(self):
        v = ca.check({"now": NOW, "clients": {"calls": client([ad("1", 900, 0)]), "sales": {}}}, RULES)
        self.assertEqual([c["state"] for c in v["clients"].values()], ["ok", "hold"])
        self.assertTrue(v["message_andy"])


class Money(unittest.TestCase):
    @given(st.floats(110, 800))
    def test_over_the_approved_day(self, daily):
        v = run("calls", client([ad()], daily=daily))
        self.assertEqual([a["rule"] for a in v["asks"]], ["CA-SPEND"] if daily > 275.0001 else [])

    def test_live_budgets_over_approved(self):
        self.assertEqual(run("calls", client([ad()], live_budget=250))["asks"], [])
        self.assertEqual(run("calls", client([ad()], live_budget=300))["asks"][0]["rule"], "CA-SPEND")

    def test_cost_line_waits_for_its_date(self):
        c = client([ad("1", 285, 3, set_id="w1")])
        self.assertEqual([x["rule"] for x in run("sales", c)["watch"]], ["CA-COST"])
        c.update(data_updated_at="2026-12-25T07:15:00-05:00", status_read_at="2026-12-25T07:15:00-05:00")
        self.assertEqual([a["rule"] for a in run("sales", c, now="2026-12-25T07:46:00-05:00")["asks"]], ["CA-COST"])

    @given(st.integers(0, 10), st.floats(1, 500))
    def test_winner_line(self, n, spend):
        v = run("sales", client([ad("1", spend, n)]))
        self.assertEqual(bool(v["winners"]), n >= 2 and spend / n <= 85)

    def test_dark_and_closed_account_are_urgent(self):
        self.assertEqual([u["rule"] for u in run("calls", client([ad()], daily=10))["urgent"]], ["CA-DARK"])
        self.assertEqual([u["rule"] for u in run("calls", client([ad()], account_active=False))["urgent"]], ["CA-ACCOUNT"])


class Decided(unittest.TestCase):
    C = client([ad("1", 400, 0), ad("2", 500, 0)])

    def test_an_answered_ad_is_not_asked_again_and_the_other_still_is(self):
        v = run("calls", self.C, at(RULES, client="calls", rule="CA-STOP", ids=["1"]))
        self.assertEqual(([a["ids"] for a in v["asks"]], [k["ids"] for k in v["known"]]), ([["2"]], [["1"]]))

    def test_other_client_other_rule_or_expired_does_not_count(self):
        for kw in ({"client": "sales", "rule": "CA-STOP"}, {"client": "calls", "rule": "CA-SPEND"},
                   {"client": "calls", "rule": "CA-STOP", "until": "2026-12-23"}):
            self.assertEqual(run("calls", self.C, at(RULES, **kw))["asks"][0]["ids"], ["1", "2"])

    def test_spend_asked_stays_quiet_until_its_date(self):
        r = at(RULES, client="calls", rule="CA-SPEND", until="2026-12-24")
        self.assertEqual(run("calls", client([ad()], daily=400), r)["asks"], [])


class Status(unittest.TestCase):
    def test_told_once(self):
        c = client([ad("1", 10, 1, "DISAPPROVED"), ad("2")])
        first = {"clients": {"calls": {"statuses": {"1": "ACTIVE", "2": "IN_PROCESS"}}}}
        v = run("calls", c, prev=first)
        self.assertEqual([t["line"] for t in v["tell"]], ["Meta rejected ad 1", "Meta approved ad 2"])
        self.assertEqual(run("calls", c, prev={"clients": {"calls": v}})["tell"], [])

    def test_a_held_run_keeps_the_last_statuses(self):
        prev = {"clients": {"calls": {"statuses": {"1": "ACTIVE"}}}}
        self.assertEqual(run("calls", {}, prev=prev)["statuses"], {"1": "ACTIVE"})


class Gate(unittest.TestCase):
    V = {"asks": [{"rule": "CA-STOP", "ids": ["1", "2"]}, {"rule": "CA-SPEND", "ids": ["9"]}]}

    @given(st.sampled_from(["off", "on", "budget", "launch", "edit", "auto"]), st.lists(st.sampled_from(["1", "2", "3", "9"])))
    def test_only_off_on_asked_ids(self, action, ids):
        self.assertEqual(ca.gate(self.V, action, ids), action == "off" and bool(ids) and set(ids) <= {"1", "2"})


class MetaRows(unittest.TestCase):
    BUY = [{"action_type": "omni_purchase", "value": "4", "7d_click": "4"}, {"action_type": "purchase", "value": "5", "1d_view": "1", "7d_click": "4"}]

    def test_joins_by_set_and_name_and_counts_clicks_once(self):
        rows = ca.meta_ads([{"sid": "a", "ad": "x", "sp": 200.11, "purchases": self.BUY}, {"sid": "a", "ad": "gone", "sp": 5, "purchases": []}],
                           [{"id": "1", "name": "x", "adset_id": "a", "effective_status": "ACTIVE"},
                            {"id": "2", "name": "x", "adset_id": "b", "effective_status": "IN_PROCESS"}])
        self.assertEqual([(r["id"], r["status"], r["spend"], r["results"]) for r in rows],
                         [("1", "ACTIVE", 200.11, 4), ("off:a:gone", "NOT_LIVE", 5.0, 0), ("2", "IN_PROCESS", 0.0, 0)])

    def test_two_live_ads_with_one_name_stop_the_run(self):
        s = {"name": "x", "adset_id": "a", "effective_status": "ACTIVE"}
        with self.assertRaises(ValueError):
            ca.meta_ads([], [dict(s, id="1"), dict(s, id="2")])


class Report(unittest.TestCase):
    def test_leads_with_cash_then_shows_then_results(self):
        r = run("calls", client([ad()]))["report"]
        self.assertTrue(r.startswith("A, 17 Dec to 23 Dec: $700 cash (was $700), 7 calls showed (was 7), 7 bookings (was 7), $1,400 spent"), r)


if __name__ == "__main__":
    unittest.main()

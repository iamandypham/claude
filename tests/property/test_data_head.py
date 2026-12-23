"""Property tests for the Data head + truth layer (Andy 14 Dec 2026: "n8n builds the numbers, the bot only judges"; "make
sure all decisions are being made on correct inputs").

  house-rules/scripts/data_head.py   DH-STAMP, DH-INPUTS, DH-LIVE, DH-ROUTE, DH-SCORE
  SZo0v2n9LVC5BxlH (n8n builder)     DH-FRESH, DH-CASH, DH-UNLINK (no names out), record store (last 3), served record
"""
import hashlib
import json
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import data_head as dh  # noqa: E402
import n8n_node  # noqa: E402

WF = "SZo0v2n9LVC5BxlH"
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")
num = st.one_of(st.integers(-10**6, 10**6), st.floats(min_value=-1e6, max_value=1e6, allow_nan=False))
numbers = st.dictionaries(st.text("abcdefghij_", min_size=1, max_size=8).filter(lambda k: not k.startswith("_")),
                          num, min_size=1, max_size=8)


def record(head, nums):
    nj = json.dumps(nums)
    return {"head": head, "stamp": hashlib.sha256(nj.encode()).hexdigest(), "built_at": "2026-12-14T12:11:00Z",
            "numbers_json": nj}


class Stamp(unittest.TestCase):
    @given(numbers)
    def test_good_record_passes_and_inputs_roundtrip(self, nums):
        rec = record("ads", nums)
        self.assertEqual(dh.verify_record(rec, "ads"), [])
        inputs = dh.make_inputs(rec, {"pending_card": True, "alarm_pending": False})  # AH-ALARM-LEADS context
        self.assertEqual(dh.check_inputs(inputs, rec), [])
        self.assertEqual(inputs["_stamp"], rec["stamp"])

    @given(numbers, st.data())
    def test_any_changed_number_is_refused(self, nums, data):
        """DH-INPUTS: the bot can't change a builder number and still pass."""
        rec = record("ads", nums)
        inputs = dh.make_inputs(rec)
        k = data.draw(st.sampled_from(sorted(nums)))
        inputs[k] = (nums[k] if isinstance(nums[k], (int, float)) else 0) + 1
        self.assertTrue(dh.check_inputs(inputs, rec))

    @given(numbers)
    def test_tampered_numbers_json_fails_stamp(self, nums):
        rec = record("show", nums)
        rec["numbers_json"] = rec["numbers_json"].replace("}", ', "x": 1}')
        self.assertTrue(any(p.startswith("DH-STAMP") for p in dh.verify_record(rec)))
        with self.assertRaises(ValueError):
            dh.make_inputs(rec)

    def test_context_keys_limited_per_head(self):
        rec = record("ads", {"tracker": {"spend_7d": 10}})
        with self.assertRaises(ValueError):
            dh.make_inputs(rec, {"tracker": {"spend_7d": 1}})  # overwrite
        with self.assertRaises(ValueError):
            dh.make_inputs(rec, {"unknown_traced": True})  # not a context key: only the builder sets it
        inputs = dh.make_inputs(rec, {"exceptions": ["1"]})
        inputs["extra"] = 1
        self.assertTrue(dh.check_inputs(inputs, rec))

    def test_live_stamp_must_be_recent(self):
        v = {"inputs_stamp": "a" * 64}
        self.assertEqual(dh.live_problems(v, "ads", lambda h: {"stamp": "b" * 64, "recent": ["b" * 64, "a" * 64]}),
                         ([], True))
        probs, reach = dh.live_problems(v, "ads", lambda h: {"stamp": "b" * 64, "recent": ["b" * 64]})
        self.assertTrue(probs and reach)
        probs, reach = dh.live_problems(v, "ads", lambda h: (_ for _ in ()).throw(OSError("down")))
        self.assertTrue(probs and not reach)
        self.assertTrue(dh.live_problems({}, "ads", lambda h: {})[0])


class Route(unittest.TestCase):
    def go(self, issues, **kw):
        return dh.decide(dict({"date": "2026-12-14", "issues": issues, "_stamp": "c" * 64,
                               "freshness": {"spend": "verified", "bookings": "verified", "cash": "verified",
                                             "meta_status": "verified"}}, **kw))

    def test_first_queue_routes(self):
        v = self.go([{"rule": "DH-CASH", "severity": "high", "text": "Callix 7d cash $11500 vs tracker $0."},
                     {"rule": "DH-UNLINK", "severity": "high", "text": "1 Callix payment(s) with no prospect."},
                     {"rule": "DH-PENDING", "severity": "medium", "text": "2 past call(s) with no outcome."}],
                    callix_health=["Notetaker turned away from Jay's last 83 meetings",
                                   "Calendly event type 1on1 unmapped", "GHL Showed, not closed. stopped 23 days ago"])
        owners = {(t["rule"], t["owner"]) for t in v["tasks"]}
        self.assertIn(("DH-HEALTH", "jay"), owners)
        self.assertIn(("DH-HEALTH", "andy"), owners)
        self.assertIn(("DH-PENDING", "jay"), owners)
        fixes = {f["rule"] for f in v["fixes"]}
        self.assertTrue({"DH-CASH", "DH-UNLINK", "DH-HEALTH"} <= fixes)  # GHL stopped webhook = data-head fix
        self.assertFalse(v["verified"])
        self.assertEqual(v["health"], 100 - 15 - 15 - 5 - 3 * 5)
        self.assertEqual(v["run_card"], "[Data run 2026-12-14]")
        self.assertEqual(v["inputs_stamp"], "c" * 64)

    @given(st.lists(st.tuples(st.sampled_from(["DH-CASH", "DH-PENDING", "DH-HEALTH", "DH-UNKNOWN"]),
                              st.sampled_from(["high", "medium", "low"]), st.text(min_size=1, max_size=30)),
                    max_size=12))
    def test_every_issue_routed_once_and_score_bounded(self, raw):
        issues = [{"rule": r, "severity": s, "text": t} for r, s, t in raw]
        v = self.go(issues)
        self.assertEqual(len(v["fixes"]) + len(v["tasks"]), len(issues))
        self.assertTrue(0 <= v["health"] <= 100)
        self.assertEqual(v["health"], max(0, 100 - sum(dh.PENALTY[s] for _, s, _ in raw)))

    def test_waived_health_warnings_cost_nothing(self):
        """DH-WAIVE (Andy 15 Dec 2026): Louis 1on1 is a CS call; Jay's calls are recorded by Fathom."""
        v = self.go([], callix_health=["\"1on1 W/ Louis Band\" from Calendly isn't mapped",
                                       "Notetaker can't get into Jay McNamara's meetings",
                                       "\"Showed, not closed.\" has stopped firing"])
        self.assertEqual(v["health"], 95)
        self.assertEqual(len(v["waived"]), 2)
        self.assertEqual([t["rule"] for t in v["tasks"]], [])
        self.assertEqual(len(v["fixes"]), 1)

    @given(st.text(max_size=40))
    def test_unwaived_health_warning_always_costs(self, txt):
        if dh.waiver(txt):
            return
        v = self.go([], callix_health=[txt])
        self.assertEqual(v["health"], 95)
        self.assertEqual(v["waived"], [])

    def test_open_tasks_not_recreated(self):
        issue = [{"rule": "DH-PENDING", "severity": "medium", "text": "2 past call(s) with no outcome."}]
        first = self.go(issue)
        self.assertEqual(len(first["hq_cards"]), 1)
        again = self.go(issue, open_cards=[first["hq_cards"][0]["name"]])
        self.assertEqual(again["hq_cards"], [])

    def test_verified_needs_all_fresh(self):
        self.assertTrue(self.go([])["verified"])
        self.assertFalse(self.go([], freshness={"spend": "verified", "bookings": "stale", "cash": "verified",
                                                "meta_status": "verified"})["verified"])


# ---------- n8n builder (fixture copy of the live Code nodes) ----------
NOW = 1797268260000  # 2026-12-14 12:11 ET (17:11Z)


def summary(sync="12/14/2026, 11:30:00 AM · 0 changes", cash7="$0", cash_mtd="$18,000", unknown=10, bookings=38):
    rows = [["x"] * 8 for _ in range(24)]
    rows[1] = ["", "", "", "", "", "", sync, ""]
    rows[2] = ["Window", "2026-12-07", "", "", "2026-12-14", "", "", ""]  # E3 = TODAY(), exclusive (tracker formulas use < E3)
    rows[3] = ["Total Spend", "$11,075.88", "$19,921.72", "", "", "All Bookings", str(bookings), "60"]
    rows[4] = ["Unknown Source Bookings", str(unknown), "", "", "", "Cash Collected", cash7, cash_mtd]
    rows[5] = ["Past Calls Still Pending", "2", "", "", "", "Deals Closed", "0", "1"]
    return rows


def nodes(pay_names=("ZZTEST Payer",), cash7="$0", cash_mtd="$18,000", sync=None, meta_ok=True, rows=None, pays=None, cx14=0):
    pays = pays if pays is not None else [{"_id": f"p{i}", "amount": 6000, "prospectId": None, "occurredAt": NOW - 86400000, "status": "succeeded",
             "customerName": n, "productName": "DFY"} for i, n in enumerate(pay_names)]
    meta = {"data": [{"id": "1", "name": "SCALE | a", "adset_id": "9", "effective_status": "ACTIVE",
                      "created_time": "2026-12-01", "creative": {"url_tags": "utm_source=fb&utm_content={{ad.id}}"}}]}
    ins = {"data": [{"ad_id": "1", "spend": "800", "frequency": "1.5"}]}
    return {
        "Config": [{"bookedEvent": "event:x"}],
        "Tracker summary": [{"values": summary(cash7=cash7, cash_mtd=cash_mtd, **({"sync": sync} if sync else {}))}],
        "Tracker rows": [{"values": rows or [["Lead A", "2026-12-12", "Meta", "", "1", "", "2026-12-12", "2026-12-13", "", "showed"]]}],
        "Meta ads": [meta if meta_ok else {"error": {"message": "token"}}], "Meta ad sets": [{"data": [{"id": "9", "name": "SCALE | s", "effective_status": "ACTIVE", "daily_budget": "57600"}]}],
        "Meta insights 7d": [ins], "Meta insights 14d": [ins], "Meta insights 30d": [ins], "Meta insights life": [ins],
        "Callix 7d metrics": [{"data": [{"key": "event:x", "value": 46, "uniqueProspects": 43}]}],
        "Callix 7d spend": [{"data": [{"metrics": {"ad_spend": 12341.88}}]}],
        "Callix ads 14d": [{"data": [{"adId": "1", "metrics": {"booked_calls": cx14}}]}],
        "Callix ads life": [{"data": [{"adId": "1", "metrics": {"booked_calls": 0}}]}],
        "Callix payments": [{"data": pays}], "Callix health": [{"error": "not found"}],
        "Swarm HQ cards": [{"data": [{"name": "[Ads run 2026-12-14]", "completed": False}]}],
    }


@needs_node
class Builder(unittest.TestCase):
    def run_build(self, static=None, now=NOW, **kw):
        return n8n_node.run(n8n_node.code(WF, "Build inputs"), nodes(**kw), now_ms=now, static=static or {}, full=True)

    def heads(self, **kw):
        return {o["head"]: json.loads(o["numbers_json"]) for o in self.run_build(**kw)["out"]}

    def test_morning_uses_last_nights_sync(self):
        """Review 14 Dec: the tracker sync runs 8 AM-11 PM ET; a 7:11 build on a 10:30 PM sync is fresh."""
        out = self.heads(now=NOW - 5 * 3600e3, sync="12/13/2026, 10:30:00 PM · 0 changes")
        self.assertEqual(out["ads"]["freshness"]["bookings"], "verified")
        out = self.heads(now=NOW - 5 * 3600e3, sync="12/13/2026, 6:00:00 PM · 0 changes")
        self.assertEqual(out["ads"]["freshness"]["bookings"], "stale")

    def test_pending_qualification_not_counted_as_unqualified(self):
        """Review 14 Dec: 'pending' made SCALE read '4 held calls, 0 qualified' (AH-R5-QUALITY pause)."""
        row = lambda q: ["Lead", "2026-12-10", "Meta", "", "1", "", "2026-12-10", "2026-12-11", "", "showed", "", q]
        out = self.heads(rows=[row("pending")] * 4 + [row("not_qualified"), row("qualified")])
        ad = next(a for a in out["ads"]["ads"] if str(a["id"]) == "1")
        self.assertEqual((ad["held_calls"], ad["qualified"]), (2, 1))

    def test_book_id_conflict_flagged(self):
        """DH-BOOK-ID (audit 14 Dec: SCALE tracker 8 vs Callix 33 drove wrong pause cards)."""
        out = self.heads(cx14=5)
        s = out["ads"]["sets"][0]
        self.assertEqual((s["bookings_14d"], s["callix_bookings_14d"], s["bookings_check"]), (1, 5, "conflict"))
        self.assertEqual(out["ads"]["freshness"]["bookings"], "conflict")
        self.assertTrue(any(i["rule"] == "DH-BOOK-ID" for i in out["data"]["issues"]))
        self.assertEqual(self.heads(cx14=1)["ads"]["sets"][0]["bookings_check"], "ok")

    def test_book_uniq_counts_unique_bookers_per_last_ad(self):
        """DH-BOOK-UNIQ (Data head catch-up 14 Dec 9:41 AM ET): Callix booked_calls per ad counts booking EVENTS, so a
        re-book counts twice (14d per-set sum 107 > every tracker booking). Unique booked prospects per last ad instead."""
        import hashlib
        h = lambda e: hashlib.sha256(e.encode()).hexdigest()
        nd = nodes(cx14=5, rows=[["zztest-a@example.com|1", "2026-12-10", "Meta direct", "", "1", "", "2026-12-10", "2026-12-11", "", "showed"],
                                 ["zztest-b@example.com|2", "2026-12-10", "Meta direct", "", "", "", "2026-12-10", "2026-12-11", "", "showed"]])
        ev = lambda pid, days: {"eventType": "call_booked", "eventTypeId": "x", "prospectId": pid, "occurredAt": NOW - days * 86400000}
        nd["Callix booked 14d"] = [{"data": [ev("pA", 3), ev("pA", 1), ev("pB", 2), ev("pC", 2), {"eventType": "call_booked", "prospectId": None, "occurredAt": NOW - 3600000},
                                             ev("pOld", 20), {"eventType": "lead_created", "prospectId": "pL", "occurredAt": NOW}]}]
        nd["Booker prospects"] = [{"data": {"_id": "pA", "email": "ZZTEST-A@example.com", "lastAdId": "1", "lastAdIdSource": "click"}},
                                  {"_id": "pB", "email": "zztest-b@example.com", "lastAdId": "1"},
                                  {"_id": "pC", "email": "zztest-c@example.com", "aliasEmails": [{"email": "x@example.com"}], "lastAdId": "1"}]
        res = n8n_node.run(n8n_node.code(WF, "Build inputs"), nd, now_ms=NOW, static={}, full=True)
        out = {o["head"]: json.loads(o["numbers_json"]) for o in res["out"]}
        s, ad = out["ads"]["sets"][0], out["ads"]["ads"][0]
        self.assertEqual((s["callix_bookings_14d"], s["callix_booking_events_14d"]), (3, 5))
        self.assertEqual(ad["callix_bookings_14d"], 3)
        self.assertEqual(out["data"]["booker_match"], {"basis": "unique_prospects", "events": 5, "events_no_prospect": 1, "bookers": 3,
                                                       "prospect_read": 3, "with_ad": 3, "same_ad": 1, "other_ad": 0, "tracker_no_ad": 1, "not_in_tracker": 1,
                                                       "after_booking": 0, "first_ad": 0,
                                                       "click_read": 0, "click_ad": 0})
        self.assertEqual(sorted(res["staticData"]["book_px"]["pA"]["h"]), [h("zztest-a@example.com")])
        self.assertNotIn("zztest", json.dumps(out))  # counts only: the record is served on a public URL

    def test_book_uniq_falls_back_to_events(self):
        """DH-BOOK-UNIQ: no event read, or under 90% of bookers with a prospect read -> booking events, as before."""
        out = self.heads(cx14=5)
        self.assertEqual(out["ads"]["sets"][0]["callix_bookings_14d"], 5)
        self.assertEqual(out["data"]["booker_match"]["basis"], "events")
        self.assertFalse(out["ads"]["sources"]["callix_bookers"]["ok"])
        nd = nodes(cx14=5)
        nd["Callix booked 14d"] = [{"data": [{"eventType": "call_booked", "prospectId": f"p{i}", "occurredAt": NOW - 3600000} for i in range(10)]}]
        nd["Booker prospects"] = [{"_id": f"p{i}", "email": f"zztest{i}@example.com", "lastAdId": "1"} for i in range(8)]
        out = {o["head"]: json.loads(o["numbers_json"]) for o in n8n_node.run(n8n_node.code(WF, "Build inputs"), nd, now_ms=NOW, static={}, full=True)["out"]}
        self.assertEqual(out["ads"]["sets"][0]["callix_bookings_14d"], 5)
        nd["Booker prospects"] += [{"_id": "p8", "email": "zztest8@example.com", "lastAdId": "1"}]
        out = {o["head"]: json.loads(o["numbers_json"]) for o in n8n_node.run(n8n_node.code(WF, "Build inputs"), nd, now_ms=NOW, static={}, full=True)["out"]}
        self.assertEqual(out["ads"]["sets"][0]["callix_bookings_14d"], 9)

    def test_book_uniq_stops_at_tracker_sync(self):
        """DH-BOOK-SYNC (Data head 17 Dec 2026, SCALE 23 vs 27): 2 of the 4 extra Callix bookers booked after the tracker's last
        sync, so the tracker could not have them yet. Callix bookings after the sync time are not counted; before it they are."""
        nd = nodes(cx14=5)  # tracker synced 11:30 AM ET, NOW 12:11 PM ET
        ev = lambda pid, ms: {"eventType": "call_booked", "prospectId": pid, "occurredAt": ms}
        nd["Callix booked 14d"] = [{"data": [ev("pA", NOW - 2 * 86400000), ev("pB", NOW - 3600000), ev("pC", NOW - 60000), ev("pD", NOW - 30 * 60000)]}]
        nd["Booker prospects"] = [{"_id": p, "email": f"zztest-{p}@example.com", "lastAdId": "1"} for p in ("pA", "pB", "pC", "pD")]
        out = {o["head"]: json.loads(o["numbers_json"]) for o in n8n_node.run(n8n_node.code(WF, "Build inputs"), nd, now_ms=NOW, static={}, full=True)["out"]}
        self.assertEqual(out["ads"]["sets"][0]["callix_bookings_14d"], 2)
        self.assertEqual(out["data"]["booker_match"]["bookers"], 2)
        nd2 = nodes(cx14=5, sync="no sync text")
        nd2["Callix booked 14d"], nd2["Booker prospects"] = nd["Callix booked 14d"], nd["Booker prospects"]
        out = {o["head"]: json.loads(o["numbers_json"]) for o in n8n_node.run(n8n_node.code(WF, "Build inputs"), nd2, now_ms=NOW, static={}, full=True)["out"]}
        self.assertEqual(out["ads"]["sets"][0]["callix_bookings_14d"], 4)  # unknown sync time: no cut

    def test_book_after_click_not_credited(self):
        """DH-BOOK-AFTER (Data head catch-up 14 Dec 12:41 PM ET): Callix lastAdId is the latest click, which can come after
        the booking (Ari booked 4 Dec on NOFILM-T1, clicked PLAN-T1 11 Dec): PLAN-T1 read 0 tracker vs 3 Callix. A booker whose
        last ad was created after their latest booking, or whose booking event's last-touch campaign differs from the
        prospect's current one, is not credited to that ad."""
        nd = nodes(cx14=5)
        nd["Meta ads"] = [{"data": [{"id": "1", "name": "ad one", "adset_id": "9", "effective_status": "ACTIVE", "created_time": "2026-12-01T00:00:00+0000"},
                                    {"id": "2", "name": "ad two", "adset_id": "9", "effective_status": "ACTIVE", "created_time": "2026-12-12T00:00:00+0000"}]}]
        ev = lambda pid, days, cmp: {"eventType": "call_booked", "prospectId": pid, "occurredAt": NOW - days * 86400000, "lastUtmCampaign": cmp}
        nd["Callix booked 14d"] = [{"data": [ev("pA", 3, "C1"), ev("pB", 5, "C1"), ev("pC", 2, "C0"), ev("pD", 2, None), ev("pE", 1, "C1")]}]
        px = lambda pid, ad, cmp: {"_id": pid, "email": f"zztest-{pid}@example.com", "lastAdId": ad, "lastUtmCampaign": cmp}
        # pA same campaign, ad older than booking -> credited; pB ad created after booking -> not; pC campaign changed -> not;
        # pD no paid touch at booking, paid now -> not; pE credited.
        nd["Booker prospects"] = [px("pA", "1", "C1"), px("pB", "2", "C1"), px("pC", "1", "C1"), px("pD", "1", "C1"), px("pE", "1", "C1")]
        res = n8n_node.run(n8n_node.code(WF, "Build inputs"), nd, now_ms=NOW, static={}, full=True)
        out = {o["head"]: json.loads(o["numbers_json"]) for o in res["out"]}
        ads = {str(a["id"]): a for a in out["ads"]["ads"]}
        self.assertEqual(ads["1"]["callix_bookings_14d"], 2)
        self.assertEqual(out["data"]["booker_match"]["after_booking"], 3)
        self.assertEqual(res["staticData"]["book_px"]["pA"]["v"], 3)

    def test_book_after_credits_first_ad_as_of_booking(self):
        """DH-BOOK-FIRST (Data head event run 19 Dec 2026, card [Ads->Data] reconcile-ads-2026-W51, tracker row 654): a lead
        booked 19 Nov on USPLQ-A L-FPV3 and clicked NOFILM-T1 (created 25 Nov) on 29 Nov; DH-BOOK-AFTER dropped him from
        every ad, so USPLQ-A read tracker 13 vs Callix 11 (30d). Same campaign at booking and now, last ad created after the
        booking: credit the first ad when it existed on the booking day. A changed or missing campaign credits no ad."""
        nd = nodes(cx14=5)
        mk = lambda i, created: {"id": i, "name": "ad " + i, "adset_id": "9", "effective_status": "ACTIVE", "created_time": created + "T00:00:00+0000"}
        nd["Meta ads"] = [{"data": [mk("1", "2026-12-01"), mk("2", "2026-12-12"), mk("3", "2026-12-13")]}]
        ev = lambda pid, days, cmp: {"eventType": "call_booked", "prospectId": pid, "occurredAt": NOW - days * 86400000, "lastUtmCampaign": cmp}
        nd["Callix booked 14d"] = [{"data": [ev("pA", 5, "C1"), ev("pB", 5, "C0"), ev("pC", 5, None), ev("pD", 5, "C1"), ev("pE", 5, "C1")]}]
        px = lambda pid, ad, first, cmp="C1": {"_id": pid, "email": f"zztest-{pid}@example.com", "lastAdId": ad, "firstAdId": first, "lastUtmCampaign": cmp}
        # pA: last ad 2 after booking, first ad 1 before it -> ad 1. pB campaign changed -> none. pC no paid touch at booking
        # -> none. pD first ad 3 also created after booking -> none. pE no first ad -> none.
        nd["Booker prospects"] = [px("pA", "2", "1"), px("pB", "2", "1"), px("pC", "2", "1"), px("pD", "2", "3"), px("pE", "2", "")]
        res = n8n_node.run(n8n_node.code(WF, "Build inputs"), nd, now_ms=NOW, static={}, full=True)
        out = {o["head"]: json.loads(o["numbers_json"]) for o in res["out"]}
        ads = {str(a["id"]): a for a in out["ads"]["ads"]}
        self.assertEqual((ads["1"]["callix_bookings_14d"], ads["1"]["callix_bookings_30d"]), (1, 1))
        self.assertEqual((ads["2"]["callix_bookings_14d"], ads["3"]["callix_bookings_14d"]), (0, 0))
        self.assertEqual((out["data"]["booker_match"]["after_booking"], out["data"]["booker_match"]["first_ad"]), (5, 1))
        self.assertEqual(res["staticData"]["book_px"]["pA"]["first"], "1")
        self.assertNotIn("zztest", json.dumps(out))

    def test_book_click_credits_last_ad_clicked_before_booking(self):
        """DH-BOOK-CLICK (Data head 22 Dec 2026, tracker rows 721/777): booked on ad 1, clicked ad 2 later, first ad was ad 3:
        the older rules credited no ad. Callix page visits name the last ad clicked at or before the booking."""
        nd = nodes(cx14=5)
        mk = lambda i, created: {"id": i * 8, "name": "ad " + i, "adset_id": "9", "effective_status": "ACTIVE", "created_time": created + "T00:00:00+0000"}
        nd["Meta ads"] = [{"data": [mk("1", "2026-12-01"), mk("2", "2026-12-12"), mk("3", "2026-11-01")]}]
        t = NOW - 5 * 86400000
        pids = ("pA", "pB", "pC", "pD", "pE")
        nd["Callix booked 14d"] = [{"data": [{"eventType": "call_booked", "prospectId": p, "occurredAt": t, "lastUtmCampaign": "C0"} for p in pids]}]
        nd["Booker ids"] = [{"id": p + "/journey", "click_pid": p, "click_t": t} for p in pids]
        v = lambda at, ad: {"kind": "page_visit", "at": at, "url": f"https://example.com/x?utm_source=fb&ad_id={ad}&z=1"}
        a1, a2, a3 = "1" * 8, "2" * 8, "3" * 8
        px = [{"_id": p, "email": f"zztest-{p}@example.com", "lastAdId": a2, "firstAdId": a3, "lastUtmCampaign": "C1"} for p in pids]
        # pA: ad 3, ad 1, booking, ad 2 -> ad 1. pB: raw macro link only -> none. pC: read failed -> not cached, older rule.
        # pD: cut-off page -> not cached. pE: click at the booking second counts.
        nd["Booker prospects"] = px + [{"prospectId": "pA", "hasMore": False, "data": [v(t - 9e6, a3), v(t - 5e6, a1), v(t + 5e6, a2)]},
                                       {"prospectId": "pB", "hasMore": False, "data": [v(t - 5e6, "{{ad.id}}")]},
                                       {"error": "rate limited"}, {"prospectId": "pD", "hasMore": True, "data": [v(t - 5e6, a1)]},
                                       {"prospectId": "pE", "hasMore": False, "data": [v(t, a1)]}]
        res = n8n_node.run(n8n_node.code(WF, "Build inputs"), nd, now_ms=NOW, static={}, full=True)
        out = {o["head"]: json.loads(o["numbers_json"]) for o in res["out"]}
        ads = {str(a["id"]): a for a in out["ads"]["ads"]}
        self.assertEqual([ads[a]["callix_bookings_14d"] for a in (a1, a2, a3)], [2, 0, 0])
        bm = out["data"]["booker_match"]
        self.assertEqual((bm["click_read"], bm["click_ad"], bm["after_booking"]), (3, 2, 3))
        self.assertEqual({k: c["ad"] for k, c in res["staticData"]["book_clk"].items()}, {"pA": a1, "pB": "", "pE": a1})
        self.assertNotIn("zztest", json.dumps(out))
        # a later re-booking makes the cached click stale: the older rule applies until the new booking is read
        nd["Callix booked 14d"][0]["data"].append({"eventType": "call_booked", "prospectId": "pA", "occurredAt": t + 9e6, "lastUtmCampaign": "C0"})
        nd["Booker ids"], nd["Booker prospects"] = [{"id": "none"}], px
        res = n8n_node.run(n8n_node.code(WF, "Build inputs"), nd, now_ms=NOW, static=res["staticData"], full=True)
        out = {o["head"]: json.loads(o["numbers_json"]) for o in res["out"]}
        self.assertEqual({str(a["id"]): a["callix_bookings_14d"] for a in out["ads"]["ads"]}[a1], 1)

    def test_book_manual_ad_is_not_a_later_click(self):
        """DH-BOOK-MANUAL (Data head 22 Dec 2026, card [Ads->Data] reconcile-ads-2026-W52, tracker row 934): Callix missed an in-app
        click, the ad was set by hand from the Typeform response, and that edit changed the campaign after the booking. The
        campaign check read it as a later click, so the ad set showed tracker 5 vs Callix 4."""
        nd = nodes(cx14=5)
        mk = lambda i, created: {"id": i, "name": "ad " + i, "adset_id": "9", "effective_status": "ACTIVE", "created_time": created + "T00:00:00+0000"}
        nd["Meta ads"] = [{"data": [mk("1", "2026-12-01"), mk("2", "2026-12-12")]}]
        pids = ("pA", "pB", "pC", "pD")
        nd["Callix booked 14d"] = [{"data": [{"eventType": "call_booked", "prospectId": p, "occurredAt": NOW - 5 * 86400000, "lastUtmCampaign": ""} for p in pids]}]
        px = lambda pid, ad, first, src: {"_id": pid, "email": f"zztest-{pid}@example.com", "lastAdId": ad, "firstAdId": first, "lastAdIdSource": src, "lastUtmCampaign": "C1"}
        # pA set by hand -> ad 1. pB tracked click after the booking -> none. pC set by hand to an ad created after the booking
        # -> none. pD set by hand over another first ad -> none.
        nd["Booker prospects"] = [px("pA", "1", "1", "manual"), px("pB", "1", "1", "click"), px("pC", "2", "2", "manual"), px("pD", "1", "3", "manual")]
        res = n8n_node.run(n8n_node.code(WF, "Build inputs"), nd, now_ms=NOW, static={}, full=True)
        out = {o["head"]: json.loads(o["numbers_json"]) for o in res["out"]}
        self.assertEqual({str(a["id"]): a["callix_bookings_14d"] for a in out["ads"]["ads"]}, {"1": 1, "2": 0})
        self.assertEqual(out["data"]["booker_match"]["after_booking"], 3)

    def test_booker_ids_reads_visits_once_per_booking(self):
        """DH-BOOK-CLICK: page visits are read up to the latest booking, once per booking, newest 80 a run."""
        code = n8n_node.code(WF, "Booker ids")
        ev = lambda p, at: {"eventType": "call_booked", "prospectId": p, "occurredAt": at}
        px = {p: {"at": "2026-12-14", "v": 3} for p in ("pA", "pB")}
        nd = {"Callix booked 14d": [{"data": [ev("pA", 500), ev("pA", 900), ev("pB", 700)]}]}
        out = n8n_node.run(code, nd, now_ms=NOW, static={"book_px": px, "book_clk": {"pB": {"t": 700}, "pA": {"t": 500}}})
        self.assertEqual(out, [{"id": "pA/journey?kinds=page_visit&limit=500&until=900", "click_pid": "pA", "click_t": 900}])
        out = n8n_node.run(code, nd, now_ms=NOW, static={"book_px": px, "book_clk": {"pB": {"t": 700}, "pA": {"t": 900}}})
        self.assertEqual(out, [{"id": "none"}])
        nd = {"Callix booked 14d": [{"data": [ev(f"p{i}", i + 1) for i in range(100)]}]}
        out = n8n_node.run(code, nd, now_ms=NOW, static={})
        self.assertEqual([o["click_t"] for o in out if "click_t" in o], list(range(100, 20, -1)))

    def test_life_and_30d_are_unique_bookers(self):
        """DH-BOOK-LIFE (Data head event run 15 Dec 2026, card [Ads->Data] reconcile-ads-2026-W51): callix_bookings_life
        was booking EVENTS (GEO-CA10 tracker 7 vs Callix 10, re-books counted twice) and ads had no callix_bookings_30d.
        Life = unique bookers as of booking over 30d for an ad born inside 30d; older ads keep events."""
        nd = nodes(cx14=5)
        nd["Meta ads"] = [{"data": [{"id": "1", "name": "ad new", "adset_id": "9", "effective_status": "ACTIVE", "created_time": "2026-11-20T00:00:00+0000"},
                                    {"id": "2", "name": "ad old", "adset_id": "9", "effective_status": "ACTIVE", "created_time": "2026-10-20T00:00:00+0000"}]}]
        ev = lambda pid, days: {"eventType": "call_booked", "prospectId": pid, "occurredAt": NOW - days * 86400000, "lastUtmCampaign": "C1"}
        # pA booked twice (re-book) inside 14d, pB at 20 days (30d only), pC at 40 days (outside 30d), pD on the old ad.
        nd["Callix booked 14d"] = [{"data": [ev("pA", 3), ev("pA", 2), ev("pB", 20), ev("pC", 40), ev("pD", 4)]}]
        px = lambda pid, ad: {"_id": pid, "email": f"zztest-{pid}@example.com", "lastAdId": ad, "lastUtmCampaign": "C1"}
        nd["Booker prospects"] = [px("pA", "1"), px("pB", "1"), px("pC", "1"), px("pD", "2")]
        nd["Callix ads life"] = [{"data": [{"adId": "1", "metrics": {"booked_calls": 9}}, {"adId": "2", "metrics": {"booked_calls": 7}}]}]
        res = n8n_node.run(n8n_node.code(WF, "Build inputs"), nd, now_ms=NOW, static={}, full=True)
        out = {o["head"]: json.loads(o["numbers_json"]) for o in res["out"]}
        ads = {str(a["id"]): a for a in out["ads"]["ads"]}
        self.assertEqual((ads["1"]["callix_bookings_14d"], ads["1"]["callix_bookings_30d"]), (1, 2))
        self.assertEqual((ads["1"]["callix_bookings_life"], ads["1"]["callix_life_basis"]), (2, "unique_30d"))
        self.assertEqual(ads["2"]["callix_bookings_30d"], 1)
        self.assertEqual(ads["2"]["callix_life_basis"], "events")
        s = out["ads"]["sets"][0]
        self.assertEqual((s["callix_bookings_30d"], s["callix_life_basis"]), (3, "mixed"))
        self.assertEqual(out["data"]["booker_match"]["events"], 3)  # 14d events only, as before

    def test_booker_ids_rereads_old_cache(self):
        """DH-BOOK-AFTER / DH-BOOK-FIRST: cache rows written before the campaign and first-ad fields (v under 3) are read again once."""
        nd = {"Callix booked 14d": [{"data": [{"eventType": "call_booked", "prospectId": "pA"}, {"eventType": "call_booked", "prospectId": "pB"}, {"eventType": "call_booked", "prospectId": "pC"}]}]}
        out = n8n_node.run(n8n_node.code(WF, "Booker ids"), nd, now_ms=NOW, static={"book_px": {"pA": {"at": "2026-12-14", "v": 3}, "pB": {"at": "2026-12-14"},
                                                                                         "pC": {"at": "2026-12-14", "v": 2}}})
        self.assertEqual(out, [{"id": "pB"}, {"id": "pC"}])

    def test_booker_ids_skips_cached_today(self):
        """DH-BOOK-UNIQ: only bookers not cached today are read again; never an empty item list."""
        today = "2026-12-14"
        nd = {"Callix booked 14d": [{"data": [{"eventType": "call_booked", "prospectId": "pA"}, {"eventType": "call_booked", "prospectId": "pB"},
                                              {"eventType": "lead_created", "prospectId": "pL"}]}]}
        out = n8n_node.run(n8n_node.code(WF, "Booker ids"), nd, now_ms=NOW, static={"book_px": {"pA": {"at": today, "v": 3}}})
        self.assertEqual(out, [{"id": "pB"}])
        self.assertEqual(n8n_node.run(n8n_node.code(WF, "Booker ids"), {}, now_ms=NOW, static={}), [{"id": "none"}])

    def test_ad_name_rows_resolve_to_their_ad(self):
        """DH-ADNAME (Data head run 14 Dec 6:41 AM ET): the tracker writes the ad NAME in col E on many Meta bookings
        ("CA10 | S2 tweet card ... | 1203"); the builder dropped them (GEO-CA10 tracker 1 vs Callix 9)."""
        row = lambda ad: ["Lead", "2026-12-10", "Meta direct", "", ad, "", "2026-12-10", "2026-12-11", "", "showed"]
        out = self.heads(rows=[row("SCALE | a"), row("  scale |  A (post id)"), row("Unknown ad name")], cx14=2)
        s = out["ads"]["sets"][0]
        self.assertEqual((s["bookings_14d"], s["bookings_check"]), (2, "ok"))
        self.assertEqual(out["data"]["ad_name_rows_14d"], {"resolved": 2, "ambiguous": 0, "unresolved": 1})

    def test_month_cash_is_dfy_and_ad_first_by_pay_date(self):
        """DH-MONTHCASH (Andy 14 Dec 04:18Z: "yes first purchases from ads count towards ROAS"; renewals and non-ad first
        purchases stay backend) with DH-CASH-PAYDATE (Andy 19 Dec 5:03 PM ET, "Should every payment count on the day it was
        paid?" -> "One, yes"): a December installment of a November DFY deal now counts on its pay date. December as of
        14 Dec, anonymised."""
        d = 86400000
        pay = lambda i, amt, days, pid, prod, proc="whop": {"_id": i, "amount": amt, "prospectId": pid, "occurredAt": NOW - days * d,
                                                            "status": "succeeded", "productName": prod, "processor": proc}
        pays = [pay("a1", 6000, 12, "pA", "Done-For-You Setup"),      # 2 Dec, first DFY: counts
                pay("j1", 12000, 10, "pJ", "Done-For-You Setup"),     # 4 Dec, first DFY: counts
                pay("n0", 6000, 40, "pN", "Done-For-You Setup"),      # Nov deal ...
                pay("n1", 6000, 1, "pN", "Done-For-You Setup"),       # ... its Dec installment: counts on its pay date (19 Dec)
                pay("o1", 4000, 7, "pO", "Paid Ads Onboarding"),      # not DFY: backend
                {**pay("c1", 1500, 2, "pC", "Content Coaching"), "lastAdIdSource": "click"},  # first purchase, ad click: counts (04:18Z)
                {**pay("c2", 1500, 1, "pC", "Content Coaching"), "lastAdIdSource": "click"},  # same buyer's 2nd payment: backend
                {**pay("m1", 900, 4, "pM", "Coaching"), "lastAdIdSource": "manual"},          # first purchase, not from an ad: backend
                pay("s1", 197, 9, "pS", "Software"),
                pay("st", 700, 3, "pT", "Invoice", "stripe")]         # Stripe $500+: DFY, first in Dec: counts
        out = self.heads(pays=pays, cash7="$8200", cash_mtd="$26,200")  # tracker counts the same (Cash by pay date, 19 Dec)
        cx = out["ads"]["callix"]
        self.assertEqual((cx["cash_mtd"], cx["backend_cash_mtd"]), (26200, 6597))
        self.assertEqual(cx["ad_first_cash_mtd"], 1500)
        self.assertEqual((cx["cash_7d"], cx["backend_cash_7d"]), (8200, 6400))
        self.assertFalse([i for i in out["data"]["issues"] if i["rule"] == "DH-CASH"])

    def test_month_cash_7d_by_pay_date_like_the_tracker(self):
        """DH-CASH-PAYDATE (Andy 19 Dec 2026; supersedes DH-CASH-DATE of 16 Dec): the 2nd $6K of a 2 Dec deal paid 13 Dec
        counts in the 7d window on its pay date, as the tracker's 'Cash by pay date' tab does (19 Dec 7:07 PM ET: tracker
        $27,500 vs builder Callix $14,500 because the builder still dated it at the deal's first payment)."""
        d = 86400000
        pay = lambda i, amt, days, pid, email: {"_id": i, "amount": amt, "prospectId": pid, "occurredAt": NOW - days * d,
                                                "status": "succeeded", "productName": "Done-For-You Setup", "processor": "whop",
                                                "customerEmail": email}
        pays = [pay("a1", 6000, 12, "pBooker", "zztest-payer@example.com"),   # 2 Dec, first payment, linked to the booker
                pay("a2", 6000, 1, "pPayer", "ZZTEST-payer@example.com "),    # 13 Dec, 2nd payment on the payer's own prospect
                pay("k1", 1000, 2, "pK", "zztest-k@example.com")]             # 12 Dec, new deal inside the window
        out = self.heads(pays=pays, cash7="$7000", cash_mtd="$13,000")
        cx = out["ads"]["callix"]
        self.assertEqual((cx["cash_7d"], cx["cash_mtd"], cx["backend_cash_7d"]), (7000, 13000, 0))
        self.assertFalse([i for i in out["data"]["issues"] if i["rule"] == "DH-CASH"])

    def test_throttled_reads_are_missing_not_zero(self):
        """DH-THROTTLE (14 Dec 04:02Z): Meta throttled the account; empty insights read as $0 spend and the Callix per-ad
        read as 0 bookings, which would have cleared DH-BOOK-ID. Empty/throttled reads must be missing."""
        nd = nodes(cx14=30)
        for k in ("Meta insights 7d", "Meta insights 14d"):
            nd[k] = [{"data": []}]
        nd["Callix ads 14d"] = [{"data": [], "metaThrottledUntil": NOW + 60000, "note": "Meta is limiting reads"}]
        out = {o["head"]: json.loads(o["numbers_json"]) for o in
               n8n_node.run(n8n_node.code(WF, "Build inputs"), nd, now_ms=NOW, static={}, full=True)["out"]}
        self.assertEqual(out["ads"]["freshness"]["meta_status"], "missing")
        self.assertIsNone(out["ads"]["sets"][0]["callix_bookings_14d"])
        self.assertEqual(out["ads"]["sets"][0]["bookings_check"], "missing")
        self.assertTrue(any(i["rule"] == "DH-THROTTLE" for i in out["data"]["issues"]))
        self.assertFalse(any(i["rule"] == "DH-SPEND" for i in out["data"]["issues"]))
        self.assertEqual(self.heads(cx14=30)["ads"]["freshness"]["meta_status"], "verified")

    def test_payments_net_of_refunds_and_5k_source_flag(self):
        pays = [{"_id": "a", "amount": 6000, "refundedAmount": 1000, "prospectId": "x", "occurredAt": NOW - 86400000,
                 "status": "succeeded", "productName": "DFY Setup"},
                {"_id": "b", "amount": 3000, "refundedAmount": 3000, "prospectId": "y", "occurredAt": NOW - 86400000,
                 "status": "refunded"}]
        out = self.heads(pays=pays)
        self.assertEqual(out["ads"]["callix"]["cash_7d"], 5000)
        self.assertTrue(any(i["rule"] == "DH-5K" for i in out["data"]["issues"]))

    def test_window_end_is_exclusive_like_the_tracker(self):
        """DH-WIN-1213 (Data head 13 Dec): tracker E3 = TODAY() and every summary formula uses < E3, so the builder's
        7-day window must stop the day before. It was inclusive: live Meta spend and Callix cash took in today's partial
        day (8 days vs the tracker's 7), which faked a DH-SPEND gap ($12,456 vs $11,076) and a 7d DH-CASH gap."""
        today = [{"_id": "t", "amount": 6000, "prospectId": "x", "occurredAt": NOW - 3600e3, "status": "succeeded", "productName": "DFY Setup"}]
        yday = [{"_id": "y", "amount": 6000, "prospectId": "x", "occurredAt": NOW - 86400e3, "status": "succeeded", "productName": "DFY Setup"}]
        self.assertEqual(self.heads(pays=today)["ads"]["callix"]["cash_7d"], 0)
        self.assertEqual(self.heads(pays=today)["ads"]["callix"]["cash_mtd"], 0)
        self.assertEqual(self.heads(pays=yday)["ads"]["callix"]["cash_7d"], 6000)
        self.assertEqual(self.heads(pays=yday)["data"]["tracker"]["window"], ["2026-12-07", "2026-12-13"])

    def test_three_records_and_first_queue(self):
        r = self.run_build()
        out = {o["head"]: json.loads(o["numbers_json"]) for o in r["out"]}
        self.assertEqual(set(out), {"ads", "show", "data"})
        rules = {i["rule"] for i in out["data"]["issues"]}
        self.assertTrue({"DH-CASH", "DH-UNLINK", "DH-UNKNOWN", "DH-PENDING"} <= rules)
        self.assertEqual(out["ads"]["freshness"]["cash"], "conflict")
        self.assertEqual(out["ads"]["freshness"]["bookings"], "verified")
        self.assertIn("2026-12-14", r["staticData"]["daily"])

    @settings(max_examples=25, deadline=None)
    @given(st.lists(st.from_regex(r"[A-Z][a-z]{2,9} [A-Z][a-z]{2,9}", fullmatch=True), min_size=1, max_size=3))
    def test_no_payer_name_leaves_the_builder(self, names):
        """Records are served by a webhook: no person names in any output."""
        r = self.run_build(pay_names=names)
        blob = json.dumps(r["out"])
        for n in names:
            self.assertNotIn(n.split()[0], blob)
        self.assertNotIn("Lead A", blob)

    def test_stale_sync_and_failed_meta(self):
        out = {o["head"]: json.loads(o["numbers_json"]) for o in
               self.run_build(sync="12/14/2026, 3:00:00 AM · 0 changes", meta_ok=False)["out"]}
        self.assertEqual(out["ads"]["freshness"]["bookings"], "stale")
        self.assertEqual(out["ads"]["freshness"]["meta_status"], "missing")
        self.assertTrue(any(i["rule"] == "DH-FRESH" for i in out["data"]["issues"]))

    def test_keep_latest_three_records_thirty_stamps(self):
        static = {}
        for k in range(35):
            items = [{"head": "ads", "stamp": f"s{k}", "built_at": str(k), "et_date": "2026-12-14", "numbers_json": "{}"}]
            r = n8n_node.run(n8n_node.code(WF, "Keep latest"), input_items=items, now_ms=NOW, static=static, full=True,
                             execution={"id": "t", "mode": "trigger"})
            static = r["staticData"]
        self.assertEqual([x["stamp"] for x in static["latest"]["ads"]], ["s34", "s33", "s32"])
        self.assertFalse(r["out"][0]["archive"])  # 12:11 ET trigger run: not archived
        served = n8n_node.run(n8n_node.code(WF, "Serve record"), input_items=[{"query": {"head": "ads"}}],
                              static=static)
        self.assertEqual(served[0]["stamp"], "s34")
        self.assertEqual(served[0]["recent"], [f"s{k}" for k in range(34, 4, -1)])


if __name__ == "__main__":
    unittest.main()


# ---------- DH-5K: tracker col Q fill (fixture copy of live Code node) ----------
QWF = "agF5Ae4nmoSjuXHQ"
LIQ_BANDS = ["Less Than $5k", "$5,000 to $10,000", "$10,000 to $20,000", "$20,000 to $50,000", "$50,000+"]


def tf_item(email, band, at):
    return {"submitted_at": at, "answers": [{"type": "email", "email": email, "field": {"id": "e"}},
                                            {"type": "choice", "choice": {"label": band}, "field": {"id": "q38RpQuP1ia2"}}]}


@needs_node
class ColQFill(unittest.TestCase):
    def plan(self, tf, rows):
        return n8n_node.run(n8n_node.code(QWF, "Plan Q writes"),
                            {"Typeform responses": [{"items": tf}], "Tracker rows": [{"values": rows}]})

    def test_dh5k_band_maps_to_y_n_and_never_overwrites(self):
        tf = [tf_item("a@x.test", LIQ_BANDS[0], "2026-12-01T00:00:00Z"), tf_item("b@x.test", LIQ_BANDS[1], "2026-12-01T00:00:00Z"),
              tf_item("c@x.test", LIQ_BANDS[4], "2026-12-01T00:00:00Z")]
        rows = [["Person"], ["A@x.test|+1"] + [""] * 16, ["b@x.test"] + [""] * 16, ["c@x.test"] + [""] * 15 + ["N"], ["d@x.test"]]
        out = self.plan(tf, rows)
        got = {d["range"]: d["values"][0][0] for d in out[0]["body"]["data"]}
        self.assertEqual(got, {"'Tracker (per booking)'!Q28": "N", "'Tracker (per booking)'!Q29": "Y"})

    def test_dh5k_latest_answer_wins_and_nothing_to_write_is_empty(self):
        tf = [tf_item("a@x.test", LIQ_BANDS[2], "2026-12-05T00:00:00Z"), tf_item("a@x.test", LIQ_BANDS[0], "2026-12-01T00:00:00Z")]
        out = self.plan(tf, [["a@x.test"]])
        self.assertEqual(out[0]["body"]["data"][0]["values"], [["Y"]])
        self.assertEqual(self.plan([], [["a@x.test"]]), [])

    @settings(max_examples=40, deadline=None)
    @given(st.lists(st.tuples(st.sampled_from(["a", "b", "c"]), st.sampled_from(LIQ_BANDS), st.sampled_from(["", "Y", "N"])), max_size=6))
    def test_dh5k_property_only_blank_cells_written(self, spec):
        tf = [tf_item(f"{e}@x.test", band, f"2026-12-0{i + 1}T00:00:00Z") for i, (e, band, _) in enumerate(spec)]
        rows = [[f"{e}@x.test"] + [""] * 15 + [q] for e, _, q in spec]
        out = self.plan(tf, rows)
        for d in (out[0]["body"]["data"] if out else []):
            i = int(d["range"].split("!Q")[1]) - 27
            self.assertEqual(rows[i][16], "")
            self.assertIn(d["values"][0][0], ("Y", "N"))


def tf_typed_item(emails, amount, at):
    ans = [{"type": "email", "email": e, "field": {"id": "e%d" % i}} for i, e in enumerate(emails)]
    ans.append({"type": "number", "number": amount, "field": {"id": "UZUKUVABRaaZ", "ref": "invest_amount"}})
    return {"submitted_at": at, "answers": ans}


@needs_node
class ColQFillTyped(unittest.TestCase):
    """FORM-FRICTION-1217: the DFY money question became a typed number on 17 Dec."""
    def plan(self, tf, rows):
        return n8n_node.run(n8n_node.code(QWF, "Plan Q writes"),
                            {"Typeform responses": [{"items": tf}], "Tracker rows": [{"values": rows}]})

    def test_typed_amount_boundary(self):
        tf = [tf_typed_item(["a@x.test"], 4999, "2026-12-17T00:00:00Z"), tf_typed_item(["b@x.test"], 5000, "2026-12-17T00:00:00Z")]
        out = self.plan(tf, [["a@x.test"], ["b@x.test"]])
        got = {d["range"]: d["values"][0][0] for d in out[0]["body"]["data"]}
        self.assertEqual(got, {"'Tracker (per booking)'!Q27": "N", "'Tracker (per booking)'!Q28": "Y"})

    def test_booker_email_not_decision_maker(self):
        tf = [tf_typed_item(["booker@x.test", "dm1@x.test", "dm2@x.test"], 20000, "2026-12-17T00:00:00Z")]
        out = self.plan(tf, [["booker@x.test"], ["dm1@x.test"]])
        self.assertEqual([d["range"] for d in out[0]["body"]["data"]], ["'Tracker (per booking)'!Q27"])

    @settings(max_examples=60, deadline=None)
    @given(st.integers(min_value=0, max_value=2_000_000))
    def test_property_typed_amount_y_iff_5000_plus(self, n):
        out = self.plan([tf_typed_item(["a@x.test"], n, "2026-12-17T00:00:00Z")], [["a@x.test"]])
        self.assertEqual(out[0]["body"]["data"][0]["values"], [["Y" if n >= 5000 else "N"]])

    def test_old_band_answers_still_mapped(self):
        out = self.plan([tf_item("a@x.test", LIQ_BANDS[3], "2026-12-01T00:00:00Z")], [["a@x.test"]])
        self.assertEqual(out[0]["body"]["data"][0]["values"], [["Y"]])

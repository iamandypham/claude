"""Property tests for the Close head on the truth layer (truth layer phase 2, 14 Dec 2026; Andy: "n8n builds the
numbers, the bot only judges ... one stamped inputs record per head").

  SZo0v2n9LVC5BxlH 'Add close record' node       CR-HELD, CR-MATCH, CR-PAY, CR-ID (no emails/names out), DH-CLOSE
  SZo0v2n9LVC5BxlH 'Close prospect ids'          only uncached prospects fetched; never zero items
  close_head.py                                  grades merged by call_id; builder fields always win over a grade
  data_head.py / hook H4                         close is a stamped head; close-head runs are gated by H4
"""
import hashlib
import json
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
sys.path.insert(0, os.path.join(ROOT, ".claude", "hooks"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import close_head as ch  # noqa: E402
import data_head as dh  # noqa: E402
import n8n_node  # noqa: E402
from property.test_data_head import NOW, nodes  # noqa: E402

WF = "SZo0v2n9LVC5BxlH"
JAY, LOUIS, OTHER = "ns77dw0zf2d9kghqa9w9f4vkjd8fesjf", "ns7a26ac6afhgtp8e7th6ndeq98fh6rz", "nsOTHERREP"
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")
DAY = 86400000


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def ms(day, hour_et=15):
    """Unix ms for an ET wall-clock hour on day (EST, -5h)."""
    import datetime as dt
    y, m, d = map(int, day.split("-"))
    return int(dt.datetime(y, m, d, hour_et + 5, tzinfo=dt.timezone.utc).timestamp() * 1000)


def trow(email, call_date, outcome="showed", cash="", name="ZZTEST Lead", booked="2026-12-01"):
    return [f"{email} | {name}", "2026-12-01", "Meta", "", "1", "", booked, call_date, "", outcome, "", "", cash]


def call(cid, pid, day, rep=JAY, secs=1800, source="call"):
    return {"_id": cid, "prospectId": pid, "occurredAt": ms(day), "repId": rep, "durationSeconds": secs, "source": source}


def pay(pid_, amount, day, refunded=0, email=None, status="succeeded", _id=None):
    return {"_id": _id or f"pay_{pid_}_{day}_{amount}", "amount": amount, "refundedAmount": refunded, "prospectId": pid_,
            "occurredAt": ms(day, 18), "status": status, "customerEmail": email, "customerName": "ZZTEST Buyer"}


def close_nodes(rows, jay=(), louis=(), prospects=(), pays=(), base_pays=None):
    n = nodes(rows=rows, pays=base_pays if base_pays is not None else [])
    n["Close calls Jay"] = [{"data": list(jay), "hasMore": False}]
    n["Close calls Louis"] = [{"data": list(louis), "hasMore": False}]
    n["Close prospects"] = [{"_id": p, "email": e, "aliasEmails": [], "name": "ZZTEST Lead", "phone": "+15550000000"}
                            for p, e in prospects] or [{"error": "not found"}]
    n["Close payments 75d"] = [{"data": list(pays), "hasMore": False}]
    return n


@needs_node
class CloseRecord(unittest.TestCase):
    def run_close(self, n, static=None):
        built = n8n_node.run(n8n_node.code(WF, "Build inputs"), n, now_ms=NOW, static={}, full=True)["out"]
        r = n8n_node.run(n8n_node.code(WF, "Add close record"), n, input_items=built, now_ms=NOW, static=static or {}, full=True)
        recs = {o["head"]: json.loads(o["numbers_json"]) for o in r["out"]}
        self.assertEqual([o["head"] for o in r["out"]], ["ads", "show", "data", "close"])
        return recs["close"], recs["data"], r

    def test_match_recorded_closer_followup_and_call_id(self):
        n = close_nodes([trow("a@zz.test", "2026-12-10"), trow("b@zz.test", "2026-12-09"), trow("c@zz.test", "2026-12-08")],
                        jay=[call("c1", "pA", "2026-12-11"), call("c9", "pA", "2026-12-13"),
                             call("c2", "pB", "2026-12-09", secs=300)],  # under 10 min: not a sales call
                        louis=[call("c3", "pC", "2026-12-04", rep=LOUIS)],  # 4 days off: no match
                        prospects=[("pA", "A@zz.test"), ("pB", "b@zz.test"), ("pC", "c@zz.test")])
        rec, _, _ = self.run_close(n)
        by = {c["call_date"]: c for c in rec["calls"]}
        a = by["2026-12-10"]
        self.assertEqual((a["recorded"], a["closer"], a["callix_call_id"], a["followup_recorded"]), (True, "Jay", "c1", True))
        self.assertEqual(a["call_id"], sha("a@zz.test|2026-12-10")[:12])
        self.assertEqual((by["2026-12-09"]["recorded"], by["2026-12-09"]["closer"]), (False, "unknown"))
        self.assertFalse(by["2026-12-08"]["recorded"])
        self.assertTrue(all(c["showed"] is True for c in rec["calls"]))

    def test_each_callix_call_used_once_and_other_reps_ignored(self):
        n = close_nodes([trow("a@zz.test", "2026-12-10"), trow("a@zz.test", "2026-12-11")],
                        jay=[call("c1", "pA", "2026-12-10"), call("cX", "pA", "2026-12-11", rep=OTHER)],
                        prospects=[("pA", "a@zz.test")])
        rec, _, _ = self.run_close(n)
        self.assertEqual(sorted(str(c["callix_call_id"]) for c in rec["calls"]), ["None", "c1"])

    def test_payment_repeated_across_pages_counted_once(self):
        """Review 14 Dec: a payment that two pages both return must not double the cash."""
        n = close_nodes([trow("a@zz.test", "2026-12-05")], jay=[call("c1", "pA", "2026-12-05")], prospects=[("pA", "a@zz.test")])
        p = pay("pA", 3000, "2026-12-07", _id="P1")
        n["Close payments 75d"] = [{"data": [p], "hasMore": True}, {"data": [p], "hasMore": False}]
        rec, _, _ = self.run_close(n)
        self.assertEqual(rec["calls"][0]["cash"], 3000)

    def test_payment_net_of_refunds_assigned_once_to_latest_call(self):
        n = close_nodes([trow("a@zz.test", "2026-11-20"), trow("a@zz.test", "2026-12-05"), trow("b@zz.test", "2026-12-06")],
                        jay=[call("c1", "pA", "2026-12-05")], prospects=[("pA", "a@zz.test")],
                        pays=[pay("pA", 6000, "2026-12-07", refunded=1000, _id="P1"),
                              pay("pA", 3000, "2026-12-07", refunded=3000, status="refunded"),
                              pay(None, 2500, "2026-12-08", email="B@zz.test", _id="P2")])
        rec, _, _ = self.run_close(n)
        by = {c["call_date"]: c for c in rec["calls"]}
        self.assertEqual((by["2026-12-05"]["cash"], by["2026-12-05"]["payment_id"]), (5000, "P1"))
        self.assertEqual(by["2026-11-20"]["cash"], 0)  # earlier call of the same prospect gets nothing (no double count)
        self.assertEqual((by["2026-12-06"]["cash"], by["2026-12-06"]["payment_id"]), (2500, "P2"))  # matched by payment email
        self.assertEqual(ch.validate(rec["calls"]), [])

    def test_cash_unknown_without_any_match_and_dh_close(self):
        rows = [trow(f"x{i}@zz.test", "2026-12-0" + str(i + 1), cash="$5,000" if i == 0 else "") for i in range(4)]
        rec, data, _ = self.run_close(close_nodes(rows))
        self.assertTrue(all(c["cash"] is None for c in rec["calls"]))
        texts = [i["text"] for i in data["issues"] if i["rule"] == "DH-CLOSE"]
        self.assertTrue(any("matched a Callix prospect" in t for t in texts))
        self.assertTrue(any("$2K+ tracker cash" in t for t in texts))
        self.assertEqual(rec["counts"]["cash_unknown"], 4)

    def test_failed_payments_read_means_unknown_cash(self):
        n = close_nodes([trow("a@zz.test", "2026-12-10")], jay=[call("c1", "pA", "2026-12-10")], prospects=[("pA", "a@zz.test")])
        n["Close payments 75d"] = [{"error": "500"}]
        rec, data, _ = self.run_close(n)
        self.assertIsNone(rec["calls"][0]["cash"])
        self.assertFalse(rec["sources"]["close_payments"]["ok"])
        self.assertTrue(any(i["rule"] == "DH-CLOSE" for i in data["issues"]))

    def test_window_held_only_and_booked_30d(self):
        rows = [trow("a@zz.test", "2026-12-10"), trow("b@zz.test", "2026-12-11", outcome="noshow"),
                trow("c@zz.test", "2026-10-01"), trow("d@zz.test", "2026-12-14"), trow("e@zz.test", "2026-11-20", outcome="closer_miss")]
        rec, _, _ = self.run_close(close_nodes(rows))
        self.assertEqual(sorted(c["call_date"] for c in rec["calls"]), ["2026-11-20", "2026-12-10"])
        self.assertEqual(rec["booked_30d"], 5)  # CR-BOOKED: by Booked Date (all 2026-12-01), cancels and no-shows included

    @settings(max_examples=25, deadline=None)
    @given(st.lists(st.tuples(st.integers(-40, 0), st.integers(-70, 5), st.sampled_from(["showed", "noshow", "cancelled", ""])),
                    max_size=12))
    def test_booked_30d_uses_the_ads_row_rule(self, spec):
        """Audit 14 Dec: CR-BOOKED uses Build inputs' bookings_30d row test (Booked Date >= today-30). With every row on
        a listed ad the two counts are equal; account-wide, close also counts rows with no Ad ID (review 14 Dec)."""
        import datetime as dt
        day = lambda k: (dt.date(2026, 12, 14) + dt.timedelta(days=k)).isoformat()
        rows = [trow(f"r{i}@zz.test", day(c), outcome=o, booked=day(b)) for i, (b, c, o) in enumerate(spec)]
        rec, _, r = self.run_close(close_nodes(rows or [trow("x@zz.test", "2026-12-10", booked="2026-10-01")]))
        ads = next(json.loads(o["numbers_json"]) for o in r["out"] if o["head"] == "ads")
        self.assertEqual(rec["booked_30d"], sum(a["bookings_30d"] for a in ads["ads"]))

    @settings(max_examples=25, deadline=None)
    @given(st.lists(st.tuples(st.from_regex(r"[a-z]{3,8}\.[a-z]{3,8}", fullmatch=True),
                              st.from_regex(r"[A-Z][a-z]{3,8} [A-Z][a-z]{3,8}", fullmatch=True)), min_size=1, max_size=4,
                    unique_by=lambda t: t[0]))
    def test_no_email_name_or_phone_in_any_output(self, people):
        rows = [trow(f"{u}@zz.test", "2026-12-10", cash="$3,000", name=nm) for u, nm in people]
        pros = [(f"p{i}", f"{u}@zz.test") for i, (u, _) in enumerate(people)]
        jay = [call(f"c{i}", f"p{i}", "2026-12-10") for i in range(len(people))]
        pays = [pay(f"p{i}", 3000, "2026-12-11", email=f"{u}@zz.test") for i, (u, _) in enumerate(people)]
        _, _, r = self.run_close(close_nodes(rows, jay=jay, prospects=pros, pays=pays))
        blob = json.dumps(r["out"]) + json.dumps(r["staticData"])
        for u, nm in people:
            self.assertNotIn(u, blob)
            self.assertNotIn(nm.split()[0], blob)
        self.assertNotIn("ZZTEST", blob)
        self.assertNotIn("5550000000", blob)
        self.assertEqual(set(r["staticData"]["close_px"]), {p for p, _ in pros})  # hashes only

    @settings(max_examples=40, deadline=None)
    @given(st.lists(st.tuples(st.integers(0, 2), st.integers(1, 20000), st.integers(0, 100), st.integers(0, 12)),
                    min_size=0, max_size=8))
    def test_cash_never_exceeds_net_payments_and_big_cash_has_payment_id(self, raw):
        """CR-PAY: total cash = net of every matched payment, counted once; $2K+ always has a payment_id."""
        rows = [trow(f"u{i}@zz.test", d) for i, d in enumerate(["2026-12-01", "2026-12-03", "2026-12-05"])]
        pros = [(f"p{i}", f"u{i}@zz.test") for i in range(3)]
        pays = [pay(f"p{who}", amt, f"2026-12-{day + 1:02d}", refunded=round(amt * pct / 100), _id=f"P{k}")
                for k, (who, amt, pct, day) in enumerate(raw)]
        rec, _, _ = self.run_close(close_nodes(rows, prospects=pros, pays=pays))
        matched = sum(round(a - round(a * p / 100), 2) for w, a, p, d in raw
                      if a - round(a * p / 100) > 0 and f"2026-12-{d + 1:02d}" >= ["2026-12-01", "2026-12-03", "2026-12-05"][w])
        self.assertAlmostEqual(sum(c["cash"] or 0 for c in rec["calls"]), matched, places=2)
        self.assertEqual(ch.validate(rec["calls"]), [])

    def test_prospect_ids_only_uncached_and_never_empty(self):
        code = n8n_node.code(WF, "Close prospect ids")
        n = {"Close calls Jay": [{"data": [call("c1", "pA", "2026-12-10"), call("c2", "pB", "2026-12-10"),
                                            call("c3", "pC", "2026-12-10", secs=100)]}], "Close calls Louis": [{"data": []}]}
        out = n8n_node.run(code, n, now_ms=NOW, static={"close_px": {"pA": {"h": [], "at": "2026-12-13"},
                                                                      "pB": {"h": [], "at": "2026-12-01"}}})
        self.assertEqual([o["id"] for o in out], ["pB"])  # pA cached 1 day ago, pB 13 days (refresh), pC under 10 min
        out = n8n_node.run(code, n, now_ms=NOW, static={"close_px": {"pA": {"h": [], "at": "2026-12-14"},
                                                                      "pB": {"h": [], "at": "2026-12-14"}}})
        self.assertEqual(out, [{"id": "none"}])


GRADE = {"fit": True, "money_stated": True, "wants_now": True, "stopper": "decider absent", "red_flags": [],
         "objection_isolated": False, "decider_on_call": False}


def builder_call(i, cash=None, pid=None, day="2026-12-10", closer="Jay", recorded=True):
    return {"call_id": f"id{i:010d}", "call_date": day, "showed": True, "closer": closer, "recorded": recorded,
            "callix_call_id": f"c{i}", "cash": cash, "payment_id": pid, "payment_ids": [pid] if pid else [],
            "followup_recorded": False, "prospect_matched": True}


class CloseHeadGrades(unittest.TestCase):
    def test_grades_merge_by_call_id(self):
        inp = {"date": "2026-12-14", "calls": [builder_call(1, cash=0), builder_call(2, cash=6000, pid="P")],
               "grades": {"id0000000001": GRADE}, "rubric_score": {"id0000000002": 70}}
        v = ch.decide(inp)
        self.assertEqual([n["call_id"] for n in v["near_misses"]], ["id0000000001"])
        self.assertEqual(v["rubric"]["Jay"], {"graded": 1, "avg": 70.0})
        self.assertEqual(inp["calls"][0].get("fit"), None)  # the input is not mutated (H4 re-runs decide on it)

    @given(st.sampled_from(sorted(ch.BUILDER_CALL_KEYS)))
    def test_grade_can_not_overwrite_builder_field(self, key):
        call = builder_call(1, cash=0)
        inp = {"date": "2026-12-14", "calls": [call], "grades": {"id0000000001": dict(GRADE, **{key: 99999})}}
        merged = ch.merge_judgment(inp)
        self.assertEqual(merged[0].get(key), call.get(key))
        self.assertEqual(merged[0]["stopper"], GRADE["stopper"])

    def test_grade_for_a_call_not_in_the_record_is_skipped(self):
        """Review 14 Dec: ledger grades for calls aged out of the 60-day record must not fail the run."""
        inp = {"date": "2026-12-14", "calls": [builder_call(1, cash=0)], "grades": {"nope": GRADE}}
        self.assertEqual(ch.merge_judgment(inp), inp["calls"])
        ch.decide(inp)

    def test_head_may_name_only_an_unknown_closer(self):
        known, unknown = builder_call(1, cash=0), dict(builder_call(2, cash=0), closer="unknown", recorded=False)
        inp = {"date": "2026-12-14", "calls": [known, unknown],
               "grades": {known["call_id"]: {"closer": "Zed"}, unknown["call_id"]: {"closer": "Louis"}}}
        m = {c["call_id"]: c for c in ch.merge_judgment(inp)}
        self.assertEqual((m[known["call_id"]]["closer"], m[unknown["call_id"]]["closer"]), (known["closer"], "Louis"))

    def test_unknown_closer_is_a_flag_not_a_cover_card(self):
        calls = [dict(builder_call(i, cash=0), closer="unknown", recorded=False, call_date="2026-12-10") for i in range(1, 5)]
        v = ch.decide({"date": "2026-12-14", "calls": calls})
        self.assertFalse(any("cover-unknown" in (c.get("key") or c.get("name", "")) for c in v["hq_cards"]))
        self.assertTrue(any(f.startswith("CH-COVER") for f in v["flags"]))

    def test_close_is_a_stamped_head_with_judgment_context_only(self):
        self.assertIn("close", dh.HEADS)
        self.assertEqual(dh.HEAD_OF["close-head"], "close")
        nums = {"date": "2026-12-14", "calls": [builder_call(1, cash=0)], "booked_30d": 5}
        nj = json.dumps(nums)
        rec = {"head": "close", "stamp": sha(nj), "built_at": "x", "numbers_json": nj}
        inputs = dh.make_inputs(rec, {"grades": {"id0000000001": GRADE}, "show_rate_30d": 0.5, "cpbc_30d": 400})
        self.assertEqual(dh.check_inputs(inputs, rec), [])
        self.assertEqual(ch.decide(inputs)["inputs_stamp"], rec["stamp"])
        for bad in ("calls", "booked_30d", "cash"):
            with self.assertRaises(ValueError):
                dh.make_inputs(rec, {bad: 1})

    def test_hook_h4_gates_close_head(self):
        import project_rules as pr
        self.assertEqual(pr.STAMP_HEADS["close-head"], ("close", "close_head"))


if __name__ == "__main__":
    unittest.main()

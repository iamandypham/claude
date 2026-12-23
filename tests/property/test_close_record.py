"""Property tests for the Close head on the truth layer (truth layer phase 2, 14 Dec 2026; Andy: "n8n builds the
numbers, the bot only judges ... one stamped inputs record per head").

  SZo0v2n9LVC5BxlH 'Add close record' node       CR-HELD, CR-MATCH, CR-PAY, CR-ID (no emails/names out), DH-CLOSE
  SZo0v2n9LVC5BxlH 'Close prospect ids'          only uncached prospects fetched; never zero items
  close_head.py                                  grades merged by call_id; builder fields always win over a grade
  data_head.py / hook H4                         close is a stamped head; close-head runs are gated by H4
  unmatched payments (audit 14 Dec)              CR-PAYPX, CR-PAYCALL, CR-PRODUCT, CR-PRIOR (the 5 unmatched payments of
                                                 14 Dec, cases 1-5); CR-BOOKED-ONE; DH-RAISE + swarm.scale_step hold
  CR-FATHOM / CR-FATHOM-NAME                     Fathom recordings by invitee email, full name, invitee name, first name in title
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


def close_nodes(rows, jay=(), louis=(), prospects=(), pays=(), base_pays=None, fathom=()):
    n = nodes(rows=rows, pays=base_pays if base_pays is not None else [])
    n["Close calls Jay"] = [{"data": list(jay), "hasMore": False}]
    n["Close calls Louis"] = [{"data": list(louis), "hasMore": False}]
    n["Close prospects"] = [{"_id": p, "email": e, "aliasEmails": [], "name": "ZZTEST Lead", "phone": "+15550000000"}
                            for p, e in prospects] or [{"error": "not found"}]
    n["Close payments 75d"] = [{"data": list(pays), "hasMore": False}]
    n["Close Fathom meetings"] = [{"items": list(fathom), "next_cursor": None}]
    return n


def fmeet(rid, day, invitees=(), by="jay@businessgrowr.com", mins=40, title="DFY Guarantee Demo", hour_et=15, names=()):
    """A Fathom meeting as GET /external/v1/meetings returns it (CR-FATHOM)."""
    import datetime as dt
    s = dt.datetime.fromtimestamp(ms(day, hour_et) / 1000, tz=dt.timezone.utc)
    return {"recording_id": rid, "title": title, "recording_start_time": s.isoformat().replace("+00:00", "Z"),
            "recording_end_time": (s + dt.timedelta(minutes=mins)).isoformat().replace("+00:00", "Z"),
            "recorded_by": {"email": by, "name": by.split("@")[0]},
            "calendar_invitees": [{"email": e, "is_external": True} for e in invitees]
            + [{"name": nm, "email": None, "is_external": True} for nm in names]}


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

    @given(st.sampled_from(["non_sales_call", "no_show", "NO_SHOW", "closed", "no_close", "follow_up_scheduled", "lost", "", None]))
    @settings(max_examples=12, deadline=None)
    def test_call_the_lead_never_joined_is_not_a_followup(self, outcome):
        """CR-FOLLOW-MET, 22 Dec: an internal review in the lead's Zoom room took an unpaid lead off the follow-up list."""
        later = dict(call("c2", "pA", "2026-12-12"), outcome=outcome)
        n = close_nodes([trow("a@zz.test", "2026-12-10")], jay=[call("c1", "pA", "2026-12-10"), later],
                        prospects=[("pA", "a@zz.test")])
        rec, _, _ = self.run_close(n)
        a = rec["calls"][0]
        self.assertEqual((a["recorded"], a["callix_call_id"]), (True, "c1"))
        self.assertIs(a["followup_recorded"], str(outcome or "").lower() not in ("non_sales_call", "no_show"))

    def test_fathom_recording_counts_as_recorded(self):
        """CR-FATHOM (Close cards 1221523068094329 / 1221523047442136, 16 Dec): Jay and Louis record in Fathom only."""
        n = close_nodes([trow("a@zz.test", "2026-12-10"), trow("b@zz.test", "2026-12-09"), trow("c@zz.test", "2026-12-08"),
                         trow("d@zz.test", "2026-12-07", name="Dana Quill"), trow("e@zz.test", "2026-12-06")],
                        prospects=[("pB", "b@zz.test")],
                        jay=[call("cx", "pB", "2026-12-12", secs=120)],  # short call: prospect read, no Callix match
                        fathom=[fmeet(101, "2026-12-10", ["A@zz.test", "jay@businessgrowr.com"]),
                                fmeet(102, "2026-12-09", ["b@zz.test"], by="louis@businessgrowr.com"),
                                fmeet(103, "2026-12-08", ["c@zz.test"], mins=5),  # under 10 min
                                fmeet(104, "2026-12-07", [], title="Dana Quill: DFY demo"),  # name in title, same day
                                fmeet(105, "2026-12-06", ["e@zz.test"], by="someone@else.test")])  # not a closer
        rec, _, _ = self.run_close(n)
        by = {c["call_date"]: c for c in rec["calls"]}
        self.assertEqual((by["2026-12-10"]["recorded"], by["2026-12-10"]["recorded_via"], by["2026-12-10"]["closer"],
                          by["2026-12-10"]["fathom_recording_id"]), (True, "fathom", "Jay", "101"))
        self.assertEqual((by["2026-12-09"]["recorded"], by["2026-12-09"]["closer"]), (True, "Louis"))
        self.assertFalse(by["2026-12-08"]["recorded"])
        self.assertEqual(by["2026-12-07"]["fathom_recording_id"], "104")
        self.assertEqual((by["2026-12-06"]["recorded"], by["2026-12-06"]["closer"]), (False, "unknown"))
        self.assertEqual((rec["counts"]["recorded"], rec["counts"]["recorded_fathom"]), (3, 3))
        self.assertTrue(rec["sources"]["close_fathom"]["ok"])
        blob = json.dumps(rec)
        self.assertNotIn("zz.test", blob)
        self.assertNotIn("Quill", blob)

    def test_fathom_recording_used_once_and_callix_first(self):
        """A recording that matches a Callix-matched row is used up there; a lead's next-day row can't take it."""
        n = close_nodes([trow("a@zz.test", "2026-12-10"), trow("a@zz.test", "2026-12-11")],
                        jay=[call("c1", "pA", "2026-12-10")], prospects=[("pA", "a@zz.test")],
                        fathom=[fmeet(201, "2026-12-10", ["a@zz.test"])])
        rec, _, _ = self.run_close(n)
        by = {c["call_date"]: c for c in rec["calls"]}
        self.assertEqual((by["2026-12-10"]["recorded_via"], by["2026-12-10"]["callix_call_id"], by["2026-12-10"]["fathom_recording_id"]),
                         ("callix", "c1", "201"))
        self.assertEqual((by["2026-12-11"]["recorded"], by["2026-12-11"]["fathom_recording_id"]), (False, None))

    def test_fathom_prospect_alias_email_and_ambiguous_name(self):
        n = close_nodes([trow("a@zz.test", "2026-12-10"), trow("x@zz.test", "2026-12-09", name="Sam Roe")],
                        prospects=[("pA", "a@zz.test")], jay=[call("cs", "pA", "2026-12-10", secs=100)],
                        fathom=[fmeet(301, "2026-12-11", ["alias@zz.test"]),
                                fmeet(302, "2026-12-09", [], title="Sam Roe demo"), fmeet(303, "2026-12-09", [], title="Sam Roe call 2")])
        n["Close prospects"] = [{"_id": "pA", "email": "a@zz.test", "aliasEmails": ["alias@zz.test"], "name": "ZZTEST"}]
        rec, _, _ = self.run_close(n)
        by = {c["call_date"]: c for c in rec["calls"]}
        self.assertEqual(by["2026-12-10"]["fathom_recording_id"], "301")  # prospect alias email, 1 day off
        self.assertFalse(by["2026-12-09"]["recorded"])  # two recordings fit the name: not attached

    def test_fathom_invitee_name_and_first_name_title(self):
        """CR-FATHOM-NAME (Data head 16 Dec, Close card 1221523068094329): invitee name with no email, then first name in the title."""
        n = close_nodes([trow("a@zz.test", "2026-12-07", name="Basem Romio"),
                         trow("b@zz.test", "2026-12-02", name="Jonathan Zed"), trow("c@zz.test", "2026-12-02", name="Ace Yow"),
                         trow("d@zz.test", "2026-12-03", name="Eric Vee")],
                        fathom=[fmeet(501, "2026-12-07", [], by="louis@businessgrowr.com", title="Bassem's DFY Guarantee Demo Call With Louis Band",
                                      names=["Basem Romio"]),
                                fmeet(502, "2026-12-02", [], title="Jonathan and Ace: DFY Guarantee Demo Meeting | BG AAF"),
                                fmeet(503, "2026-12-03", [], title="Eric: DFY Guarantee Demo Meeting | BG AAF")])
        rec, _, _ = self.run_close(n)
        by = {(c["call_date"], c["call_id"]): c for c in rec["calls"]}
        got = {k[0]: [] for k in by}
        for (d, _), c in by.items():
            got[d].append((c["recorded_via"], c["fathom_recording_id"], c["closer"]))
        self.assertEqual(got["2026-12-07"], [("fathom", "501", "Louis")])  # invitee name, title spelling differs
        self.assertEqual(sorted(got["2026-12-02"]), [("fathom", "502", "Jay"), ("fathom", "502", "Jay")])  # joint demo
        self.assertEqual(got["2026-12-03"], [("fathom", "503", "Jay")])
        self.assertEqual((rec["counts"]["fathom_name"], rec["counts"]["fathom_first_name"]), (1, 3))

    def test_fathom_first_name_refuses_ambiguity(self):
        """CR-FATHOM-NAME: two recordings fit a first name, or two rows share it, or the name is a title word: no match."""
        n = close_nodes([trow("a@zz.test", "2026-12-02", name="Eric Vee"),
                         trow("b@zz.test", "2026-12-03", name="Sam Roe"), trow("c@zz.test", "2026-12-03", name="Sam Poe"),
                         trow("d@zz.test", "2026-12-04", name="Demo Person")],
                        fathom=[fmeet(601, "2026-12-02", [], title="Eric: DFY Demo"), fmeet(602, "2026-12-02", [], title="Eric call 2"),
                                fmeet(603, "2026-12-03", [], title="Sam: DFY Demo"),
                                fmeet(604, "2026-12-04", [], title="Pat: DFY Guarantee Demo Meeting")])
        rec, _, _ = self.run_close(n)
        self.assertFalse(any(c["recorded"] for c in rec["calls"]))
        self.assertEqual(rec["counts"]["fathom_first_name"], 0)

    def test_fathom_name_from_prospect_when_tracker_has_email_and_phone(self):
        """CR-FATHOM-NAME v1.5.7: tracker col A is "email|phone", so the name comes from the Callix prospect (hashed words)."""
        row = trow("a@zz.test", "2026-12-07")
        row[0] = "a@zz.test|+1 555-000-0000"
        n = close_nodes([row], jay=[call("cs", "pA", "2026-12-07", secs=100)], prospects=[("pA", "a@zz.test")],
                        fathom=[fmeet(901, "2026-12-07", [], title="Jonathon: DFY Guarantee Demo Meeting | BG AAF"),
                                fmeet(902, "2026-12-07", [], title="Jonathan: DFY Guarantee Demo Meeting | BG AAF")])
        n["Close prospects"][0]["name"] = "Jonathan King"
        rec, _, r = self.run_close(n)
        c = rec["calls"][0]
        self.assertEqual((c["recorded_via"], c["fathom_recording_id"]), ("fathom", "902"))
        px = r["staticData"]["close_px"]["pA"]
        self.assertEqual(len(px["n"]), 2)
        self.assertNotIn("jonathan", json.dumps(r["staticData"]).lower())  # only hashes kept

    def test_fathom_one_word_prospect_name_uses_first_name_pass(self):
        """CR-FATHOM-ONE (Data head 16 Dec): Callix prospect named "Bassem" (one word) matches "Bassem's ... Demo" by first name only."""
        row = trow("a@zz.test", "2026-12-07")
        row[0] = "a@zz.test|+1 555-000-0000"
        n = close_nodes([row], louis=[call("cs", "pA", "2026-12-07", rep=LOUIS, secs=277)], prospects=[("pA", "a@zz.test")],
                        fathom=[fmeet(951, "2026-12-07", [], by="louis@businessgrowr.com",
                                      title="Bassem's DFY Guarantee Demo Call With Louis Band", names=["Basem Romio"])])
        n["Close prospects"][0]["name"] = "Bassem"
        rec, _, _ = self.run_close(n)
        c = rec["calls"][0]
        self.assertEqual((c["recorded_via"], c["fathom_recording_id"], c["closer"]), ("fathom", "951", "Louis"))
        self.assertEqual((rec["counts"]["fathom_name"], rec["counts"]["fathom_first_name"], rec["counts"]["rows_named"],
                          rec["counts"]["rows_first_only"]), (0, 1, 0, 1))

    def test_fathom_one_word_name_never_used_as_full_name(self):
        """CR-FATHOM-ONE: a one-word name never matches an invitee or a title on another day, and two "Bassem" rows tie."""
        rows = [trow("a@zz.test", "2026-12-07"), trow("b@zz.test", "2026-12-07")]
        for r in rows:
            r[0] = r[0].split(" | ")[0] + "|+1 555-000-0000"
        n = close_nodes(rows, prospects=[("pA", "a@zz.test"), ("pB", "b@zz.test")],
                        louis=[call("c1", "pA", "2026-12-07", rep=LOUIS, secs=100), call("c2", "pB", "2026-12-07", rep=LOUIS, secs=100)],
                        fathom=[fmeet(961, "2026-12-07", [], title="Bassem's DFY Demo", names=["Bassem"]),
                                fmeet(962, "2026-12-08", [], title="Bassem follow up")])
        n["Close prospects"][0]["name"] = "Bassem"
        n["Close prospects"][1]["name"] = "Bassem"
        rec, _, _ = self.run_close(n)
        self.assertFalse(any(c["recorded"] for c in rec["calls"]))

    def test_prospect_ids_refetch_entries_without_name_hashes(self):
        """CR-FATHOM-NAME v1.5.7: a cached prospect with no n (cached before v1.5.7) is fetched again once."""
        code = n8n_node.code(WF, "Close prospect ids")
        n = {"Close calls Jay": [{"data": [call("c1", "pA", "2026-12-10"), call("c2", "pB", "2026-12-10")]}], "Close calls Louis": [{"data": []}]}
        out = n8n_node.run(code, n, now_ms=NOW, static={"close_px": {"pA": {"h": [], "at": "2026-12-13"},
                                                                      "pB": {"h": [], "n": [], "at": "2026-12-13"}}})
        self.assertEqual([o["id"] for o in out], ["pA"])

    def test_fathom_first_name_skips_a_recorded_namesake(self):
        """CR-FATHOM-NAME: "Eric: DFY Demo" on a day when another Eric's row is already recorded in Callix is not taken."""
        n = close_nodes([trow("a@zz.test", "2026-12-02", name="Eric Vee"), trow("b@zz.test", "2026-12-02", name="Eric Wu")],
                        jay=[call("c1", "pA", "2026-12-02")], prospects=[("pA", "a@zz.test")],
                        fathom=[fmeet(801, "2026-12-02", [], title="Eric: DFY Guarantee Demo Meeting")])
        rec, _, _ = self.run_close(n)
        self.assertEqual(sorted(c["recorded_via"] or "" for c in rec["calls"]), ["", "callix"])

    @settings(max_examples=40, deadline=None)
    @given(st.lists(st.sampled_from(["Ann Lee", "Bob Ray", "Cy Dunn", "Ann Moe"]), min_size=1, max_size=4),
           st.lists(st.sampled_from(["Ann: DFY Demo", "Bob and Cy: Demo", "Ann call", "Cy: Demo", "Zed: Demo"]), max_size=4))
    def test_fathom_first_name_each_recording_names_distinct_rows(self, names, titles):
        """CR-FATHOM-NAME property: a recording only goes to rows whose first names are in its title, never two rows with one first name."""
        rows = [trow(f"r{i}@zz.test", "2026-12-05", name=nm) for i, nm in enumerate(names)]
        fm = [fmeet(700 + i, "2026-12-05", [], title=t) for i, t in enumerate(titles)]
        rec, _, _ = self.run_close(close_nodes(rows, fathom=fm))
        title_of = {str(700 + i): t.lower() for i, t in enumerate(titles)}
        firsts = {}
        by_id = {}
        for i, nm in enumerate(names):
            cid = sha(f"r{i}@zz.test|2026-12-05")[:12]
            by_id[cid] = nm
        for c in rec["calls"]:
            if c["fathom_recording_id"] is None:
                continue
            first = by_id[c["call_id"]].split()[0].lower()
            self.assertIn(first, title_of[c["fathom_recording_id"]])
            firsts.setdefault(c["fathom_recording_id"], []).append(first)
        for fs in firsts.values():
            self.assertEqual(len(fs), len(set(fs)))

    def test_fathom_read_failure_changes_no_row_and_flags(self):
        n = close_nodes([trow("a@zz.test", "2026-12-10")], fathom=[fmeet(401, "2026-12-10", ["a@zz.test"])])
        n["Close Fathom meetings"] = [{"error": "401"}]
        rec, data, _ = self.run_close(n)
        self.assertFalse(rec["calls"][0]["recorded"])
        self.assertFalse(rec["sources"]["close_fathom"]["ok"])
        self.assertTrue(any("Fathom read failed" in i["text"] for i in data["issues"] if i["rule"] == "DH-CLOSE"))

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
        out = n8n_node.run(code, n, now_ms=NOW, static={"close_px": {"pA": {"h": [], "n": [], "at": "2026-12-13"},
                                                                      "pB": {"h": [], "n": [], "at": "2026-12-01"}}})
        self.assertEqual([o["id"] for o in out], ["pB", "pC"])  # pA cached 1 day ago, pB 13 days (refresh), pC short call (CR-SHORTPX)
        out = n8n_node.run(code, n, now_ms=NOW, static={"close_px": {"pA": {"h": [], "n": [], "at": "2026-12-14"},
                                                                      "pB": {"h": [], "n": [], "at": "2026-12-14"},
                                                                      "pC": {"h": [], "n": [], "at": "2026-12-14"}}})
        self.assertEqual(out, [{"id": "none"}])


    def test_shortpx_short_call_prospect_fetched_dials_not(self):
        """CR-SHORTPX (Close card 1221523047442136, 15 Dec): a Jay/Louis sales call under 10 min still fetches its prospect;
        dials and unlinked calls never do."""
        code = n8n_node.code(WF, "Close prospect ids")
        n = {"Close calls Jay": [{"data": [call("c1", "pS", "2026-12-07", secs=188), call("d1", "pD", "2026-12-07", source="dial")]}],
             "Close calls Louis": [{"data": [dict(call("c2", None, "2026-12-07", rep=LOUIS, secs=277), prospectId=None)]}]}
        out = n8n_node.run(code, n, now_ms=NOW, static={})
        self.assertEqual([o["id"] for o in out], ["pS"])

    def test_shortpx_held_row_with_short_call_is_matched_unpaid_not_recorded(self):
        """CR-SHORTPX: the held row matches its prospect (cash 0, not unknown) but a short call is not a recorded call."""
        n = close_nodes([trow("short@zz.test", "2026-12-07")], louis=[call("c2", "pS", "2026-12-07", rep=LOUIS, secs=277)],
                        prospects=[("pS", "other@zz.test")])
        n["Close prospects"][0]["aliasEmails"] = ["short@zz.test"]
        rec, _, _ = self.run_close(n)
        c = rec["calls"][0]
        self.assertEqual((c["prospect_matched"], c["cash"], c["recorded"], c["closer"]), (True, 0, False, "unknown"))

    def test_nocallpx_held_rows_with_no_call_or_payment_looked_up(self):
        """CR-NOCALLPX (Close card 1221451160888382, 22 Dec 2026): only held, unmatched, past rows are looked up by email."""
        code = n8n_node.code(WF, "Close prospect ids")
        rows = [trow("New+1@zz.test", "2026-12-07"), trow("known@zz.test", "2026-12-07"), trow("miss@zz.test", "2026-12-07", outcome="no_show"),
                trow("next@zz.test", "2026-12-20"), trow("old@zz.test", "2026-09-01")]
        known = {"pK": {"h": [hashlib.sha256(b"known@zz.test").hexdigest()], "n": [], "at": "2026-12-14"}}
        out = n8n_node.run(code, {"Tracker rows": [{"values": rows}]}, now_ms=NOW, static={"close_px": known})
        self.assertEqual(out, [{"id": "lookup?email=new%2B1%40zz.test"}])

    def test_nocallpx_lookup_reads_zero_cash_not_unknown(self):
        """CR-NOCALLPX: a lookup answer (list of one) matches the row at cash 0; an empty list leaves it unknown."""
        n = close_nodes([trow("solo@zz.test", "2026-12-07"), trow("gone@zz.test", "2026-12-08")])
        n["Close prospects"] = [{"data": [{"_id": "pS", "email": "solo@zz.test", "name": "ZZTEST Lead"}], "count": 1}, {"data": [], "count": 0}]
        rec, _, r = self.run_close(n)
        self.assertEqual([(c["prospect_matched"], c["cash"], c["recorded"]) for c in rec["calls"]], [(True, 0, False), (False, None, False)])
        self.assertEqual(r["staticData"]["close_px"]["pS"]["lk"], 1)
        self.assertNotIn("zz.test", json.dumps(rec))

    def test_nocallpx_lookup_does_not_block_payers_own_call(self):
        """CR-NOCALLPX + CR-PAYCALL: the booker is a known contact, another person paid after a call that day: cash still lands."""
        n = close_nodes([trow("other@zz.test", "2026-11-27")], jay=[call("cz", "pZ", "2026-11-27")], prospects=[("pZ", "payer1@zz.test")],
                        pays=[pay("pZ", 2000, "2026-11-27", email="payer1@zz.test", _id="PZ")])
        n["Close prospects"].append({"data": [{"_id": "pO", "email": "other@zz.test", "name": "ZZTEST Lead"}], "count": 1})
        rec, _, _ = self.run_close(n)
        c = rec["calls"][0]
        self.assertEqual((c["closer"], c["cash"], c["payment_id"], c["match_via"]), ("Jay", 2000, "PZ", "payer_call"))

    # ---- Unmatched-payment fixes (audit 14 Dec, swarm/review-2026-12-14/unmatched-payments-2026-12-14.md) ----
    def test_paypx_payer_prospects_fetched(self):
        """CR-PAYPX: a payer with no recorded call is fetched too (payer != booker; no notetaker on the call)."""
        code = n8n_node.code(WF, "Close prospect ids")
        n = {"Close calls Jay": [{"data": [call("c1", "pA", "2026-12-10")]}], "Close calls Louis": [{"data": []}],
             "Close payments 75d": [{"data": [pay("pPay", 12000, "2026-11-30"), pay("pRef", 3000, "2026-12-01", refunded=3000),
                                              pay("pDone", 2000, "2026-12-01")]}]}
        out = n8n_node.run(code, n, now_ms=NOW, static={"close_px": {"pDone": {"h": [], "n": [], "at": "2026-12-13"}}})
        self.assertEqual(sorted(o["id"] for o in out), ["pA", "pPay"])  # fully refunded and cached payers skipped

    def test_paypx_payer_alias_matches_booker_row(self):
        """Case 2 ($12K, 28 Nov): booker email on the row is an alias of the payer's prospect; no Callix call."""
        n = close_nodes([trow("booker@zz.test", "2026-11-28")], prospects=[("pPay", "payer@zz.test")],
                        pays=[pay("pPay", 12000, "2026-11-30", email="payer@zz.test", _id="P1")])
        n["Close prospects"][0]["aliasEmails"] = ["booker@zz.test"]
        rec, _, _ = self.run_close(n)
        c = rec["calls"][0]
        self.assertEqual((c["cash"], c["payment_id"], c["prospect_matched"], c["recorded"]), (12000, "P1", True, False))

    def test_paycall_attaches_payers_call_to_unmatched_row(self):
        """Case 1 ($2K deposit, 27 Nov): the row's email is unknown to Callix; the payer's Jay call is the same day -> that row's close."""
        rows = [trow("other@zz.test", "2026-11-27"), trow("known@zz.test", "2026-11-27")]
        n = close_nodes(rows, jay=[call("cz", "pZ", "2026-11-27"), call("ck", "pK", "2026-11-27")],
                        prospects=[("pZ", "payer1@zz.test"), ("pK", "known@zz.test")],
                        pays=[pay("pZ", 2000, "2026-11-27", email="payer1@zz.test", _id="PZ")])
        rec, _, r = self.run_close(n)
        by = {c["callix_call_id"]: c for c in rec["calls"]}
        z = by["cz"]
        self.assertEqual((z["closer"], z["recorded"], z["cash"], z["payment_id"], z["match_via"]), ("Jay", True, 2000, "PZ", "payer_call"))
        self.assertEqual(z["call_id"], sha("other@zz.test|2026-11-27")[:12])
        self.assertEqual(by["ck"]["match_via"], "email")
        self.assertEqual(rec["counts"]["payments_payer_call"], 1)
        self.assertNotIn("payer1@", json.dumps(r["out"]))

    def test_paycall_tie_or_far_day_not_attached(self):
        two = [trow("x1@zz.test", "2026-11-27"), trow("x2@zz.test", "2026-11-27")]
        n = close_nodes(two, jay=[call("cz", "pZ", "2026-11-27")], prospects=[("pZ", "payer1@zz.test")],
                        pays=[pay("pZ", 2000, "2026-11-27", _id="PZ")])
        rec, _, _ = self.run_close(n)
        self.assertEqual(sum(c["cash"] or 0 for c in rec["calls"]), 0)
        self.assertEqual(rec["counts"]["payments_ambiguous"], 1)
        far = close_nodes([trow("x1@zz.test", "2026-11-24")], jay=[call("cz", "pZ", "2026-11-27")], prospects=[("pZ", "payer1@zz.test")],
                          pays=[pay("pZ", 2000, "2026-11-27", _id="PZ")])
        rec, _, _ = self.run_close(far)
        self.assertIsNone(rec["calls"][0]["callix_call_id"])

    def test_product_other_never_close_cash(self):
        """Case 5: 'Paid Ads - Onboarding' is another product, not a DFY close."""
        n = close_nodes([trow("a@zz.test", "2026-12-05")], jay=[call("c1", "pA", "2026-12-05")], prospects=[("pA", "a@zz.test")],
                        pays=[dict(pay("pA", 4000, "2026-12-07", _id="PO"), productName="BusinessGrowR Paid Ads \u2014 Onboarding")])
        rec, _, _ = self.run_close(n)
        self.assertEqual((rec["calls"][0]["cash"], rec["counts"]["payments_other_product"]), (0, 1))

    def test_prior_deal_payment_not_a_new_close_but_recent_deposit_is_no_prior_deal(self):
        """Case 4: payer paid 40+ days before the held call = an earlier deal. A deposit 3 days before the call does not
        make the call a prior deal (the balance counts); the deposit itself predates the call and stays unattached."""
        old = close_nodes([trow("a@zz.test", "2026-12-05")], jay=[call("c1", "pA", "2026-12-05")], prospects=[("pA", "a@zz.test")],
                          pays=[pay("pA", 5000, "2026-10-20", _id="P0"), pay("pA", 3000, "2026-12-06", _id="P1")])
        rec, _, _ = self.run_close(old)
        self.assertEqual((rec["calls"][0]["cash"], rec["counts"]["payments_prior_deal"]), (0, 1))
        dep = close_nodes([trow("a@zz.test", "2026-12-05")], jay=[call("c1", "pA", "2026-12-05")], prospects=[("pA", "a@zz.test")],
                          pays=[pay("pA", 1000, "2026-12-02", _id="P0"), pay("pA", 5000, "2026-12-06", _id="P1")])
        rec, _, _ = self.run_close(dep)
        self.assertEqual(rec["calls"][0]["cash"], 5000)  # the 2 Dec deposit was before the call: not this row's cash

    def test_samedeal_second_installment_follows_first_row(self):
        """Review 14 Dec (blocker): a payer's balance after a follow-up call must stay on the deposit's row, never land on
        another person's unmatched row; with no follow-up call it must not be dropped."""
        rows = [trow("u1@zz.test", "2026-11-20"), trow("u2@zz.test", "2026-11-25")]
        n = close_nodes(rows, jay=[call("c1", "pZ", "2026-11-20"), call("c2", "pZ", "2026-11-25")], prospects=[("pZ", "payer@zz.test")],
                        pays=[pay("pZ", 2000, "2026-11-20", _id="P1"), pay("pZ", 8000, "2026-11-26", _id="P2")])
        rec, _, _ = self.run_close(n)
        by = {c["call_date"]: c for c in rec["calls"]}
        self.assertEqual((by["2026-11-20"]["cash"], sorted(by["2026-11-20"]["payment_ids"])), (10000, ["P1", "P2"]))
        self.assertEqual(by["2026-11-25"]["payment_ids"], [])
        n = close_nodes([trow("u1@zz.test", "2026-11-20")], jay=[call("c1", "pZ", "2026-11-20")], prospects=[("pZ", "payer@zz.test")],
                        pays=[pay("pZ", 2000, "2026-11-20", _id="P1"), pay("pZ", 8000, "2026-11-26", _id="P2")])
        rec, _, _ = self.run_close(n)
        self.assertEqual(rec["calls"][0]["cash"], 10000)

    def test_other_product_never_makes_a_prior_deal(self):
        """Review 14 Dec: a Paid Ads client who later buys the program on a call is a new close."""
        n = close_nodes([trow("a@zz.test", "2026-12-05")], jay=[call("c1", "pA", "2026-12-05")], prospects=[("pA", "a@zz.test")],
                        pays=[dict(pay("pA", 1500, "2026-11-01", _id="P0"), productName="Paid Ads"), pay("pA", 6000, "2026-12-05", _id="P1")])
        rec, _, _ = self.run_close(n)
        self.assertEqual((rec["calls"][0]["cash"], rec["counts"]["payments_prior_deal"]), (6000, 0))

    def test_paycall_never_uses_a_row_after_the_payment(self):
        n = close_nodes([trow("u1@zz.test", "2026-11-28")], jay=[call("cz", "pZ", "2026-11-27")], prospects=[("pZ", "payer@zz.test")],
                        pays=[pay("pZ", 2000, "2026-11-27", _id="PZ")])
        rec, _, _ = self.run_close(n)
        self.assertEqual(rec["calls"][0]["payment_ids"], [])

    @settings(max_examples=40, deadline=None)
    @given(st.lists(st.tuples(st.integers(0, 2), st.integers(1, 9000), st.integers(0, 30)), min_size=1, max_size=6))
    def test_payer_payments_never_split_across_people(self, spec):
        """Property (review 14 Dec): every payment of one Callix prospect lands on rows of that payer only (rows u0-u2 have no
        Callix match, so a payment may only reach one via its payer's own call, and all of a payer's payments share it)."""
        import datetime as dt
        rows = [trow(f"u{i}@zz.test", d) for i, d in enumerate(["2026-11-10", "2026-11-20", "2026-11-30"])]
        jay = [call(f"c{w}", f"p{w}", d) for w, d in enumerate(["2026-11-10", "2026-11-20", "2026-11-30"])]
        pays = [pay(f"p{w}", amt, (dt.date(2026, 11, 10) + dt.timedelta(days=d)).isoformat(), _id=f"P{k}") for k, (w, amt, d) in enumerate(spec)]
        rec, _, _ = self.run_close(close_nodes(rows, jay=jay, prospects=[(f"p{i}", f"x{i}@zz.test") for i in range(3)], pays=pays))
        rows_of = {}
        for c in rec["calls"]:
            for pid in c["payment_ids"]:
                who = spec[int(pid[1:])][0]
                rows_of.setdefault(who, set()).add(c["call_id"])
        for who, ids in rows_of.items():
            self.assertEqual(len(ids), 1, f"payer p{who} split over {ids}")
            self.assertEqual(ids, {sha(f"u{who}@zz.test|" + ["2026-11-10", "2026-11-20", "2026-11-30"][who])[:12]})

    @settings(max_examples=30, deadline=None)
    @given(st.lists(st.tuples(st.integers(0, 3), st.integers(1, 9000), st.integers(0, 40), st.booleans()), max_size=8))
    def test_matched_cash_bounded_and_each_payment_once(self, spec):
        """Every new path still assigns each payment at most once and never counts another product."""
        rows = [trow(f"u{i}@zz.test", d) for i, d in enumerate(["2026-11-20", "2026-11-27", "2026-12-03", "2026-12-08"])]
        import datetime as dt
        pays = [dict(pay(f"p{w}", amt, (dt.date(2026, 11, 1) + dt.timedelta(days=d)).isoformat(), _id=f"P{k}"),
                     productName="Paid Ads" if other else "DFY") for k, (w, amt, d, other) in enumerate(spec)]
        rec, _, _ = self.run_close(close_nodes(rows, jay=[call("cz", "p3", "2026-12-08")], prospects=[(f"p{i}", f"u{i}@zz.test") for i in range(3)],
                                               pays=pays))
        ids = [pid for c in rec["calls"] for pid in c["payment_ids"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertLessEqual(sum(c["cash"] or 0 for c in rec["calls"]), sum(a for _, a, _, o in spec if not o) + 0.01)
        other = {f"P{k}" for k, (_, _, _, o) in enumerate(spec) if o}
        self.assertFalse(other & set(ids))
        self.assertEqual(ch.validate(rec["calls"]), [])

    # ---- CR-BOOKED-ONE: one booked definition for every head (final report #7) ----
    @settings(max_examples=25, deadline=None)
    @given(st.lists(st.tuples(st.integers(-40, 0), st.booleans()), max_size=12))
    def test_booked_one_definition_ads_equals_close(self, spec):
        import datetime as dt
        day = lambda k: (dt.date(2026, 12, 14) + dt.timedelta(days=k)).isoformat()
        rows = [trow(f"r{i}@zz.test", "2026-12-10", booked=day(b)) for i, (b, _) in enumerate(spec)]
        for (b, no_ad), r in zip(spec, rows):
            if no_ad:
                r[4] = ""  # no Ad ID: counted account-wide, not on a listed ad
        rec, _, r = self.run_close(close_nodes(rows or [trow("x@zz.test", "2026-12-10")]))
        ads = next(json.loads(o["numbers_json"]) for o in r["out"] if o["head"] == "ads")
        self.assertEqual(ads["account"]["bookings_30d"], rec["booked_30d"])
        self.assertEqual(ads["account"]["booked_def"], rec["booked_def"])
        self.assertLessEqual(ads["account"]["bookings_30d_listed_ads"], rec["booked_30d"])

    # ---- DH-RAISE: last_raise_date for the 24h raise guard (milestone audit row 24) ----
    def run_raise(self, events, sets=None, ok=True):
        n = close_nodes([trow("a@zz.test", "2026-12-10")])
        n["Meta ad sets"] = [{"data": sets or [{"id": "9", "name": "SCALE | s", "effective_status": "ACTIVE", "daily_budget": "57600", "campaign_id": "77"}]}]
        n["Meta budget changes"] = [{"data": events}] if ok else [{"error": {"message": "throttled"}}]
        _, data, r = self.run_close(n)
        ads = next(json.loads(o["numbers_json"]) for o in r["out"] if o["head"] == "ads")
        return ads, data

    @staticmethod
    def ev(obj, old, new, when):
        x = json.dumps({"old_value": {"type": "payment_amount", "old_value": old}, "new_value": {"type": "payment_amount", "new_value": new}})
        return {"event_type": "update_ad_set_budget", "event_time": when, "object_id": obj, "object_type": "CAMPAIGN", "extra_data": x}

    def test_raise_date_latest_increase_only(self):
        ads, data = self.run_raise([self.ev("9", 50000, 65000, "2026-12-13T02:07:37+0000"),   # 12 Dec 9 PM ET
                                    self.ev("9", 65000, 40000, "2026-12-14T01:00:00+0000"),   # a cut: not a raise
                                    self.ev("8", 100, 900, "2026-12-14T03:00:00+0000")])      # another set
        s = ads["sets"][0]
        self.assertEqual((s["last_raise_date"], s["last_raise_read"]), ("2026-12-12", True))
        self.assertTrue(data["sources"]["meta_budget_changes"]["ok"])

    def test_raise_on_campaign_reaches_its_sets(self):
        ads, _ = self.run_raise([self.ev("77", 10000, 13000, "2026-12-14T15:00:00+0000")])
        self.assertEqual(ads["sets"][0]["last_raise_date"], "2026-12-14")

    def test_raise_read_failure_holds_scale_step(self):
        import swarm
        ads, data = self.run_raise([], ok=False)
        s = ads["sets"][0]
        self.assertEqual((s["last_raise_date"], s["last_raise_read"]), (None, False))
        self.assertFalse(data["sources"]["meta_budget_changes"]["ok"])
        proven = dict(s, bookings_14d=10, spend_14d=1000.0, five_k_shows_14d=1)
        self.assertIsNone(swarm.scale_step(proven, "2026-12-15"))
        self.assertIsNotNone(swarm.scale_step(dict(proven, last_raise_read=True), "2026-12-15"))

    def test_five_k_source_counts_col_q(self):
        rows = [trow("a@zz.test", "2026-12-10"), trow("b@zz.test", "2026-12-10")]
        rows[0] += ["", "", "", "Y"]
        _, data, _ = self.run_close(close_nodes(rows))
        self.assertEqual(data["five_k_source"], {"col_q_set": 1, "col_q_blank": 1})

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

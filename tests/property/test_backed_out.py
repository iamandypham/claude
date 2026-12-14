"""Backed-out tracker (Andy 14 Dec 2026: "the people that texted that they were out, we cancel those guys. We have to
track that too and try and minimize that." / a move "is just a reschedule ... counted differently").

n8n irU4rRi1CSwNNRJq "Classify cancels" (BO-*), builder SZo0v2n9LVC5BxlH "Add backed-out" (DH-BACKOUT, BO-PUBLIC),
show_head.py SH-BACKOUT, data_head.py DH-BACKOUT route. Test contacts only (zztest, example.com).
"""
import json
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "house-rules", "scripts"))
import n8n_node  # noqa: E402
import data_head  # noqa: E402
import show_head  # noqa: E402

WF = "irU4rRi1CSwNNRJq"
BUILDER = "SZo0v2n9LVC5BxlH"
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")
H = 3600 * 1000
NOW = 1797264000000  # 2026-12-14T16:00:00Z, a Monday
DFY = "https://api.calendly.com/event_types/d075ce07-0000"


def iso(ms):
    import datetime as dt
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def ev(uid, created, start, canceled=None, by="host", reason=""):
    e = {"uri": f"https://api.calendly.com/scheduled_events/{uid}", "event_type": DFY, "created_at": iso(created),
         "start_time": iso(start), "status": "canceled" if canceled else "active"}
    if canceled:
        e["cancellation"] = {"canceler_type": by, "canceled_by": "Team", "reason": reason, "created_at": iso(canceled)}
    return e


def inv(uid, email, phone, rescheduled=False, status="canceled"):
    return {"collection": [{"event": f"https://api.calendly.com/scheduled_events/{uid}", "email": email,
                            "rescheduled": rescheduled, "status": status, "text_reminder_number": None,
                            "questions_and_answers": [{"question": "Phone number", "answer": phone}]}]}


def run(events, invitees, texts=(), ghl=None, static=None, now=NOW):
    nodes = {"Calendly events": [{"collection": events}], "Calendly invitees": invitees,
             "PB inbound": [{"status": "OK", "data": [{"direction": "inbound", "from_number": p, "created_at": iso(t),
                                                       "content": c} for p, t, c in texts]}]}
    if ghl:
        nodes["GHL todo"] = [{"uuid": u, "email": "x"} for u, _ in ghl]
        nodes["GHL contact"] = [{"contact": {"id": "c"}} for _ in ghl]
        nodes["GHL messages"] = [{"messages": {"messages": m}} for _, m in ghl]
    res = n8n_node.run(n8n_node.code(WF, "Classify cancels"), nodes, now_ms=now, static=static or {}, full=True)
    return json.loads(res["out"][0]["summary_json"]), res["staticData"]


def by_ev(summary):
    return {c["ev"]: c for c in summary["cancels"]}


B = NOW - 3 * 24 * H   # booked last Friday... (inside the previous ET week)


@needs_node
class Classify(unittest.TestCase):
    def test_reschedule_is_moved_never_backed_out(self):
        """BO-MOVED: Calendly rescheduled=true (Andy: "that's just a reschedule ... counted differently")."""
        s, _ = run([ev("a1", B - 4 * 24 * H, B + 2 * 24 * H, canceled=B)], [inv("a1", "zzlead1@example.org", "+15550000001", True)],
                   texts=[("+15550000001", B - H, "can we cancel")])
        self.assertEqual(by_ev(s)["a1"]["bucket"], "moved")
        w = s["weeks"][-2] if s["weeks"][-1]["booked"] == 0 else s["weeks"][-1]
        self.assertEqual(sum(x["backed_out"] for x in s["weeks"]), 0)

    def test_rebooked_after_cancel_is_moved(self):
        """BO-MOVED: same lead books again within 7 days after the cancel (sibling trace: 1 'clash' was a rebook)."""
        s, _ = run([ev("b1", B - 5 * 24 * H, B + 24 * H, canceled=B - 2 * 24 * H), ev("b2", B - 24 * H, B + 3 * 24 * H)],
                   [inv("b1", "zzlead2@example.org", "+15550000002"), inv("b2", "zzlead2@example.org", "+15550000002", status="active")])
        self.assertEqual((by_ev(s)["b1"]["bucket"], by_ev(s)["b1"]["tag"]), ("moved", "rebooked"))

    def test_calendar_move_is_moved(self):
        """BO-MOVED: Calendly's 'rescheduled from connected calendar event' = the team moved it (the team moved it in Google Calendar; no new event, so it stays in bookings)."""
        s, _ = run([ev("h1", B - 2 * 24 * H, B + 2 * 24 * H, canceled=B, reason="Rescheduled from connected calendar event")],
                   [inv("h1", "zzlead20@example.org", "+15550000020")])
        self.assertEqual((by_ev(s)["h1"]["bucket"], by_ev(s)["h1"]["tag"]), ("moved", "calendar_move"))

    def test_review_edge_cases(self):
        """Review 14 Dec: cleanup beats loose text words; an earlier new booking = moved; a lead's own Calendly cancel = out;
        a calendar move stays in bookings."""
        evs = [ev("k1", B - 3 * 24 * H, B - 24 * H, canceled=B - 20 * H),                       # after start, money talk
               ev("k2", B - 3 * 24 * H, B + 24 * H, canceled=B), ev("k3", B - 3 * H, B + 3 * 24 * H),  # new slot booked 3h before cancel
               ev("k4", B - 2 * 24 * H, B + 24 * H, canceled=B, by="invitee"),                  # lead cancelled in Calendly
               ev("k5", B - 2 * 24 * H, B + 24 * H, canceled=B, reason="Rescheduled from connected calendar event")]
        invs = [inv("k1", "zzlead30@example.org", "+15550000030"), inv("k2", "zzlead31@example.org", "+15550000031"),
                inv("k3", "zzlead31@example.org", "+15550000031", status="active"), inv("k4", "zzlead32@example.org", "+15550000032"),
                inv("k5", "zzlead33@example.org", "+15550000033")]
        s, _ = run(evs, invs, texts=[("+15550000030", B - 30 * H, "i want to make more money"),
                                     ("+15550000031", B - 4 * H, "can we do another day")])
        c = by_ev(s)
        self.assertEqual((c["k1"]["bucket"], c["k1"]["tag"]), ("team_cleanup", "after_start"))
        self.assertEqual((c["k2"]["bucket"], c["k2"]["tag"]), ("moved", "rebooked"))
        self.assertEqual((c["k4"]["bucket"], c["k4"]["tag"]), ("out", "unstated"))
        self.assertEqual((c["k5"]["bucket"], c["k5"]["tag"]), ("moved", "calendar_move"))
        w = [x for x in s["weeks"] if x["booked"]]
        self.assertEqual(sum(x["bookings"] for x in w), 5 - 1)   # only k2's move leaves; k5 has no new event

    def test_partial_calendly_read_not_ok_and_keeps_cache(self):
        nodes = {"Calendly events": [{"collection": [ev("m1", B - 24 * H, B + 24 * H)], "pagination": {"next_page_token": "abc"}}],
                 "Calendly invitees": [], "PB inbound": [{"status": "OK", "data": []}]}
        res = n8n_node.run(n8n_node.code(WF, "Classify cancels"), nodes, now_ms=NOW, static={"inv": {"gone": {"email": "x"}}}, full=True)
        s = json.loads(res["out"][0]["summary_json"])
        self.assertFalse(s["sources"]["calendly"]["ok"])
        self.assertIn("gone", res["staticData"]["inv"])

    def test_ghl_contact_without_conversation_is_cached(self):
        nodes = {"Calendly events": [{"collection": [ev("n1", B - 2 * 24 * H, B + 2 * 24 * H, canceled=B)]}],
                 "Calendly invitees": [inv("n1", "zzlead40@example.org", "+15550000040")], "PB inbound": [{"status": "OK", "data": []}],
                 "GHL todo": [{"uuid": "n1", "email": "x"}], "GHL contact": [{"contact": {"id": "c"}}],
                 "GHL conversation": [{"conversations": []}], "GHL messages": [{"statusCode": 404}]}
        res = n8n_node.run(n8n_node.code(WF, "Classify cancels"), nodes, now_ms=NOW, static={}, full=True)
        self.assertEqual(res["staticData"]["ghl"].get("n1"), [])
        self.assertEqual(json.loads(res["out"][0]["summary_json"])["sources"]["ghl"]["pending"], 0)

    def test_out_text_with_reason(self):
        """BO-OUT: a stated price reason = out, price (sibling trace 14 Dec)."""
        s, _ = run([ev("c1", B - 2 * 24 * H, B + 2 * 24 * H, canceled=B)], [inv("c1", "zzlead3@example.org", "+15550000003")],
                   texts=[("+15550000003", B - 3 * H, "Honestly the up-front price is too much for me right now.")])
        c = by_ev(s)["c1"]
        self.assertEqual((c["bucket"], c["tag"]), ("out", "price"))
        self.assertNotIn("555", c["quote"])

    def test_bare_cancel_is_out_unstated(self):
        s, _ = run([ev("d1", B - 2 * 24 * H, B + 2 * 24 * H, canceled=B)], [inv("d1", "zzlead4@example.org", "+15550000004")],
                   texts=[("+15550000004", B - H, "Cancel")])
        self.assertEqual((by_ev(s)["d1"]["bucket"], by_ev(s)["d1"]["tag"]), ("out", "unstated"))

    def test_clash_not_moved_counts_as_backed_out(self):
        """BO-CLASH (Andy 15:41Z: we only cancel when people say they need to cancel)."""
        s, _ = run([ev("e1", B - 2 * 24 * H, B + 2 * 24 * H, canceled=B)], [inv("e1", "zzlead5@example.org", "+15550000005")],
                   ghl=[("e1", [{"direction": "inbound", "body": "Let's do next week, I am sick right now", "dateAdded": iso(B - 2 * H)}])])
        self.assertEqual(by_ev(s)["e1"]["bucket"], "clash")
        self.assertEqual(sum(w["backed_out"] for w in s["weeks"]), 1)

    def test_ghl_texts_cached_and_failed_reads_retry(self):
        """GHL read failure is not cached as 'no texts' (retry next run)."""
        nodes_ok = run([ev("f1", B - 2 * 24 * H, B + 2 * 24 * H, canceled=B)], [inv("f1", "zzlead6@example.org", "+15550000006")],
                       ghl=[("f1", [])])[1]
        self.assertEqual(nodes_ok["ghl"].get("f1"), [])
        nodes = {"Calendly events": [{"collection": [ev("f2", B - 2 * 24 * H, B + 2 * 24 * H, canceled=B)]}],
                 "Calendly invitees": [inv("f2", "zzlead7@example.org", "+15550000007")], "PB inbound": [{"status": "OK", "data": []}],
                 "GHL todo": [{"uuid": "f2", "email": "x"}], "GHL contact": [{"statusCode": 401}], "GHL messages": [{"statusCode": 404}]}
        res = n8n_node.run(n8n_node.code(WF, "Classify cancels"), nodes, now_ms=NOW, static={}, full=True)
        self.assertNotIn("f2", res["staticData"]["ghl"])

    def test_team_side_buckets(self):
        """BO-CLEANUP: duplicate, dup (<1h, no text), after start, released with no reply; BO-TEAM test bookings left out."""
        evs = [ev("g1", B - 3 * 24 * H, B + 3 * 24 * H, canceled=B - 24 * H), ev("g2", B - 3 * 24 * H + 600000, B + 4 * 24 * H),
               ev("g3", B - 2 * 24 * H, B + 2 * 24 * H, canceled=B - 2 * 24 * H + 600000),
               ev("g4", B - 2 * 24 * H, B - 24 * H, canceled=B - 24 * H + 600000),
               ev("g5", B - 2 * 24 * H, B + 2 * 24 * H, canceled=B),
               ev("g6", B - 2 * 24 * H, B + 2 * 24 * H, canceled=B - 2 * 24 * H + 300000)]
        invs = [inv("g1", "zzlead8@example.org", "+15550000008"), inv("g2", "zzlead8@example.org", "+15550000008", status="active"),
                inv("g3", "zzlead9@example.org", "+15550000009"), inv("g4", "zzlead10@example.org", "+15550000010"),
                inv("g5", "zzlead11@example.org", "+15550000011"), inv("g6", "someone@businessgrowr.com", "+15550000012")]
        s, _ = run(evs, invs)
        c = by_ev(s)
        self.assertEqual({k: (v["bucket"], v["tag"]) for k, v in c.items()},
                         {"g1": ("team_cleanup", "duplicate"), "g3": ("team_cleanup", "dup"), "g4": ("team_cleanup", "after_start"),
                          "g5": ("team_cleanup", "released_no_reply")})
        self.assertEqual(sum(w["backed_out"] for w in s["weeks"]), 0)

    def test_failed_calendly_read_keeps_cache(self):
        s, sd = run([], [], static={"inv": {"keep": {"email": "zzlead@example.org"}}, "ghl": {"keep": []}})
        self.assertIn("keep", sd["inv"])
        self.assertFalse(s["sources"]["calendly"]["ok"])

    @settings(max_examples=40, deadline=None)
    @given(st.lists(st.tuples(st.booleans(), st.integers(0, 4), st.sampled_from(
        ["", "Cancel", "too expensive", "can we do another time", "yes", "not ready", "ok see you"])), min_size=1, max_size=8))
    def test_every_cancel_one_bucket_and_rate_bounds(self, spec):
        """BO-RATE: one bucket each; moved never backed out; 0 <= rate <= rate_upper; bookings never count moves."""
        evs, invs, texts = [], [], []
        for k, (resched, h, txt) in enumerate(spec):
            uid = f"p{k}"
            evs.append(ev(uid, B - (k + 2) * 24 * H, B + 2 * 24 * H, canceled=B - h * H))
            invs.append(inv(uid, f"zzlead{k}@example.org", f"+1555100{k:04d}", resched))
            if txt:
                texts.append((f"+1555100{k:04d}", B - h * H - H, txt))
        s, _ = run(evs, invs, texts)
        buckets = {"moved", "out", "clash", "team_cleanup", "unknown"}
        self.assertTrue(all(c["bucket"] in buckets for c in s["cancels"]))
        for c, (resched, _, _) in zip(sorted(s["cancels"], key=lambda c: int(c["ev"][1:])), spec):
            if resched:
                self.assertEqual(c["bucket"], "moved")
        for w in s["weeks"]:
            self.assertEqual(w["cancels"], w["moved"] + w["out"] + w["clash"] + w["team_cleanup"] + w["unknown"])
            self.assertEqual(w["backed_out"], w["out"] + w["clash"])
            if w["bookings"]:
                self.assertLessEqual(0, w["rate"])
                self.assertLessEqual(w["rate"], w["rate_upper"])
            self.assertLessEqual(w["bookings"], w["booked"] - w["moved"])


def head_items():
    return [{"head": h, "numbers_json": json.dumps({"health": 80, "issues": []}), "health": 80} for h in ("ads", "show", "data", "close")]


@needs_node
class BuilderAdd(unittest.TestCase):
    def add(self, row, now=NOW):
        nodes = {"Add close record": head_items(), "Backed-out summary": [row] if row else [{}]}
        return {o["head"]: o for o in n8n_node.run(n8n_node.code(BUILDER, "Add backed-out"), nodes, now_ms=now)}

    def summary(self, age_h=1, cal=True, pb=True):
        return {"key": "latest", "summary_json": json.dumps({
            "as_of": iso(NOW - age_h * H), "sources": {"calendly": {"ok": cal}, "project_blue": {"ok": pb}},
            "weeks": [{"week": "2026-12-07", "bookings": 40, "backed_out": 3, "rate": 0.075, "reasons": {"price": 1}}],
            "cancels": [{"ev": "abc12345", "quote": "zztest secret quote"}]})}

    def test_counts_only_on_public_record(self):
        """BO-PUBLIC: the show record gets weekly counts, never quotes or event ids."""
        out = self.add(self.summary())
        show = json.loads(out["show"]["numbers_json"])
        self.assertTrue(show["backed_out"]["ok"])
        self.assertEqual(show["backed_out"]["weeks"][0]["backed_out"], 3)
        self.assertNotIn("zztest", out["show"]["numbers_json"])
        self.assertNotIn("abc12345", out["show"]["numbers_json"])
        self.assertEqual(json.loads(out["data"]["numbers_json"])["issues"], [])
        self.assertEqual(out["ads"]["numbers_json"], head_items()[0]["numbers_json"])

    def test_missing_or_stale_is_a_data_issue(self):
        """DH-BACKOUT: missing / stale / Calendly failed = medium (-5); Project Blue failed alone = low (-2)."""
        for row, sev, health, ok in [(None, "medium", 75, False), (self.summary(age_h=30), "medium", 75, False),
                                     (self.summary(cal=False), "medium", 75, False), (self.summary(pb=False), "low", 78, True)]:
            out = self.add(row)
            data = json.loads(out["data"]["numbers_json"])
            self.assertEqual([i["severity"] for i in data["issues"]], [sev])
            self.assertEqual((data["health"], out["data"]["health"]), (health, health))
            self.assertEqual(json.loads(out["show"]["numbers_json"])["backed_out"]["ok"], ok)


def show_inp(bo, date="2026-12-14"):
    return {"date": date, "calls": [], "backed_out": bo, "open_cards": [], "inbound": []}


class ShowHead(unittest.TestCase):
    def wk(self, week, bookings, out, clash=0, unknown=0, reasons=None):
        return {"week": week, "bookings": bookings, "backed_out": out + clash, "out": out, "clash": clash, "unknown": unknown,
                "released_no_reply": 0, "moved": 2, "reasons": reasons or {"price": out}}

    def test_pooled_last_four_complete_weeks(self):
        """SH-BACKOUT: weeks not settled yet (this week and last week) are left out; 4 settled weeks pooled."""
        weeks = [self.wk("2026-11-09", 40, 10), self.wk("2026-11-16", 40, 1), self.wk("2026-11-23", 40, 1),
                 self.wk("2026-11-30", 40, 2, clash=1), self.wk("2026-12-07", 40, 1), self.wk("2026-12-14", 2, 2)]
        bk = show_head.backout(show_inp({"ok": True, "weeks": weeks + [self.wk("2026-12-14", 40, 9)]}, date="2026-12-21"))
        self.assertEqual(bk["weeks"], ["2026-11-16", "2026-11-23", "2026-11-30", "2026-12-07"])
        self.assertEqual((bk["bookings"], bk["backed_out"], bk["rate"]), (160, 6, 0.0375))
        self.assertEqual(bk["reasons"]["time_clash"], 1)

    def test_flag_over_target_and_missing_data(self):
        weeks = [self.wk(w, 30, 3) for w in ("2026-11-16", "2026-11-23", "2026-11-30", "2026-12-07")]
        v = show_head.decide(show_inp({"ok": True, "weeks": weeks, "ghl_pending": 3}, date="2026-12-21"))
        self.assertEqual(v["backed_out_rate_4w"], 0.1)
        self.assertTrue(any("estimate" in f and "3 cancels' GHL texts" in f for f in v["flags"]))
        self.assertTrue(any(f.startswith("SH-BACKOUT: 12 of 120") for f in v["flags"]))
        v = show_head.decide(show_inp({"ok": False, "weeks": weeks}, date="2026-12-21"))
        self.assertIsNone(v["backed_out_rate_4w"])
        self.assertTrue(any("no fresh backed-out data" in f for f in v["flags"]))
        v = show_head.decide(show_inp(None))
        self.assertTrue(any("no fresh backed-out data" in f for f in v["flags"]))

    @given(st.lists(st.tuples(st.integers(0, 60), st.integers(0, 10), st.integers(0, 5)), min_size=0, max_size=8))
    def test_rate_bounds(self, spec):
        weeks = []
        for k, (n, o, u) in enumerate(spec):
            o = min(o, n)
            weeks.append(self.wk(f"2026-10-{5 + k * 7:02d}" if 5 + k * 7 < 32 else f"2026-11-{5 + k * 7 - 31:02d}", n, o, unknown=u))
        bk = show_head.backout(show_inp({"ok": True, "weeks": weeks}))
        if bk["bookings"]:
            self.assertLessEqual(0, bk["rate"])
            self.assertLessEqual(bk["rate"], bk["rate_upper"])
        else:
            self.assertIsNone(bk["rate"])

    def test_data_head_routes_backout_to_itself(self):
        rt, owner, _ = data_head.route({"rule": "DH-BACKOUT", "text": "Backed-out summary is 30h old."})
        self.assertEqual((rt, owner), ("fix", "data-head"))


if __name__ == "__main__":
    unittest.main()

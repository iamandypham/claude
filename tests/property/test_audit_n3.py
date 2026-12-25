"""Audit fixes, batch N3 (25 Dec 2026), run on the n8n Code-node copies in tests/fixtures/n8n.

B019, B137, B138 tracker sync (GQvBxNetZZm9cLi0); B022, B141 show marker (ekl0X6e0Y67H7bFn);
B142, B143 backed-out tracker (irU4rRi1CSwNNRJq); B144 Typeform to GHL (y7Lksw9o5jJbetf9).
"""
import json
import unittest

from property import test_b1_outcome as b1  # noqa: E402
from property import test_backed_out as bo  # noqa: E402
from property import test_tracker_cash as cash  # noqa: E402
from property import test_tracker_held_show as held  # noqa: E402
from property import test_tracker_source as source  # noqa: E402
import n8n_node  # noqa: E402

needs_node = n8n_node.needs_node
DFY = "Done-For-You Setup"
BUYER = "a@example.com"


def row(booked, m="", n="", k="open", aa="", src="unknown"):
    r = cash.row(BUYER, src, booked)
    r[10], r[12], r[13], r[26] = k, m, n, aa
    return r


def pay(amt, days_ago, title=DFY, refunded=0, pid=None):
    p = cash.whop(BUYER, amt, days_ago, title, pid or "p%s" % days_ago)
    p["refunded_amount"] = refunded
    return p


def charge(amt, days_ago, refunded=0):
    return {"id": "ch%s" % days_ago, "status": "succeeded", "paid": True, "refunded": refunded == amt, "amount_captured": amt * 100,
            "amount_refunded": refunded * 100, "created": (cash.NOW - days_ago * cash.D) // 1000, "receipt_email": BUYER}


def sync(rows, whop=(), stripe=()):
    nodes = {"Config": [{"tab": cash.WF, "now": cash.NOW}], "Sheet rows": [{"values": rows}],
             "Whop payments": [{"data": list(whop)}], "Stripe charges": [{"data": list(stripe)}]}
    out = n8n_node.run(n8n_node.code(cash.WF, "Installments split"), nodes, input_items=[{"body": {"data": []}, "changes": []}],
                       now_ms=cash.NOW)[0]
    data = {d["range"].split("!")[1]: d["values"] for d in out["body"]["data"]}
    ledger = [r[:4] for r in data["A2:E401"] if r[0]]
    return {k: v[0] for k, v in data.items()}, ledger, out


@needs_node
class TrackerCash(unittest.TestCase):
    """B019. NOW is 14 Dec 2026; 6 days ago = 8 Dec, 40 days ago = 4 Nov, 10 days ago = 4 Dec."""

    def test_refunded_deal_is_not_booked_back(self):
        paid = row("2026-12-05", "$6,000.00", "2026-12-08", "closed")
        for kw in ({"whop": [pay(6000, 6, refunded=6000)]}, {"stripe": [charge(6000, 6, 6000)]}):
            _, ledger, out = sync([paid], **kw)
            self.assertEqual((ledger, out["paydate_cash"]["mtd"], out["inbound"]["mtd"]), ([], 0, 0))

    def test_partial_refund_counts_net_on_both_processors(self):
        for m in ("", "6000", "5000"):
            for kw in ({"whop": [pay(6000, 6, refunded=1000)]}, {"stripe": [charge(6000, 6, 1000)]}):
                _, ledger, out = sync([row("2026-12-05", m, "2026-12-08" if m else "")], **kw)
                self.assertEqual(ledger, [["2026-12-08", 5000, 27, "close-month"]])
                self.assertEqual(out["inbound"]["mtd"], 5000)

    def test_foreign_currency_refund_is_taken_out_in_dollars(self):
        p = dict(pay(8000, 6, refunded=2000), currency="eur", usd_total=4000)
        self.assertEqual(sync([row("2026-12-05")], [p])[1], [["2026-12-08", 3000, 27, "close-month"]])

    def test_hand_entered_cash_is_still_topped_up(self):
        _, ledger, _ = sync([row("2026-12-05", "6000", "2026-12-08")], [pay(1500, 5, "Content Coaching", 1500)])
        self.assertEqual(ledger, [["2026-12-08", 6000, 27, "col M top-up"]])

    def test_refunded_ad_first_purchase_is_not_booked_back(self):
        _, ledger, _ = sync([row("2026-12-05", "1500", "2026-12-08", src="Meta direct")], [pay(1500, 6, "Content Coaching", 1500)])
        self.assertEqual(ledger, [])

    def test_second_booking_does_not_turn_an_installment_into_a_deal(self):
        for m, n, k in (("", "", "open"), ("6000", "2026-11-04", "closed")):
            w, ledger, _ = sync([row("2026-11-01", m, n, k), row("2026-12-01")], [pay(6000, 40), pay(3000, 10)])
            self.assertNotIn("K28", w)
            self.assertNotIn("M28:N28", w)
            self.assertEqual(w["AA27"], [3000])
            self.assertEqual(ledger, [["2026-11-04", 6000, 27, "close-month"], ["2026-12-04", 3000, 27, "installment"]])

    def test_lead_who_first_buys_after_the_second_booking_closes_that_one(self):
        w, _, _ = sync([row("2026-11-01"), row("2026-12-01")], [pay(6000, 6)])
        self.assertEqual((w["K28"], w["M28:N28"]), (["closed"], [6000, "2026-12-08"]))

    def test_dfy_after_an_earlier_ad_first_purchase_closes_on_its_own_booking(self):
        w, _, _ = sync([row("2026-11-01", "1500", "2026-11-04", src="Meta direct"), row("2026-12-01")],
                       [pay(1500, 40, "Content Coaching"), pay(6000, 6)])
        self.assertEqual((w["K28"], w["M28:N28"]), (["closed"], [6000, "2026-12-08"]))

    def test_deal_already_split_over_two_rows_is_not_counted_twice(self):
        for m, k in (("3000", "closed"), ("2000", "open")):
            _, ledger, out = sync([row("2026-12-01", "6000", "2026-12-04", "closed"), row("2026-12-07", m, "2026-12-08", k)],
                                  [pay(6000, 10), pay(int(m), 6)])
            self.assertEqual(out["paydate_cash"]["mtd"], 6000 + int(m), ledger)

    def test_payment_stays_on_a_later_row_that_is_already_closed(self):
        _, _, out = sync([row("2026-11-01", "6000", "2026-11-04", "closed"), row("2026-12-05", "3000", "2026-12-10", "closed")], [pay(6000, 40), pay(3000, 6)])
        self.assertEqual(out["paydate_cash"]["mtd"], 3000)

    def test_refunded_installment_of_a_lead_with_two_bookings(self):
        _, ledger, _ = sync([row("2026-12-01", "6000", "2026-12-04", "closed"), row("2026-12-07")], [pay(3000, 10), pay(3000, 6, refunded=3000)])
        self.assertEqual(ledger, [["2026-12-04", 3000, 27, "close-month"]])

    def test_deal_older_than_the_payment_window_keeps_its_close_month(self):
        w, ledger, _ = sync([row("2026-09-10", "2000", "2026-09-15", "closed")], [pay(5000, 40), pay(5000, 10)])
        self.assertNotIn("M27:N27", w)
        self.assertEqual(w["AA27"], [10000])
        self.assertEqual({r[3] for r in ledger}, {"installment"})
        w, _, _ = sync([row("2026-09-10", "2000", "2026-09-15", "closed", aa="10000")], [pay(5000, 10)])
        self.assertNotIn("AA27", w)


@needs_node
class TrackerSource(unittest.TestCase):
    """B137."""

    def one(self, **callix):
        return source.run([source.src(930)], [callix])[0]

    def test_two_visits_are_not_mixed(self):
        self.assertEqual(self.one(lastUtmSource="google", lastUtmMedium="paid_search", firstUtmSource="facebook", firstUtmMedium="organic"), {})
        self.assertEqual(self.one(lastUtmSource="fb", lastUtmMedium="paid", firstUtmSource="youtube")["C930"], "Meta, ad unknown")

    def test_paid_counts_in_the_medium_only(self):
        self.assertEqual(self.one(lastUtmSource="instagram", lastUtmMedium="social", lastUtmCampaign="how i get paid"), {})
        self.assertEqual(self.one(lastUtmSource="ig", lastUtmMedium="paid_social")["C930"], "Meta, ad unknown")

    def test_ad_id_written_is_the_one_that_set_the_label(self):
        w = self.one(lastAdId="120200000000001111", firstAdId="120200000000000295")
        self.assertEqual((w["C930"], w["E930"]), ("Meta direct", "120200000000000295"))


@needs_node
class TrackerNoShow(unittest.TestCase):
    def test_no_show_never_turns_into_a_show(self):
        """B138: also not on the next run, once the row carries the new date."""
        rec = [held.recording("2026-12-21", 15)]
        w, _ = held.run([held.row("2026-12-21", "no-show")], rec, [held.MOVE])
        self.assertEqual(w, {"H27:J27": ["2026-12-22", 1, "pending"]})
        self.assertEqual(held.run([held.row("2026-12-22", moves=1)], rec)[0], {})
        w, _ = held.run([held.row("2026-12-21", "no-show")], rec, [held.write("J27", "cancelled")])
        self.assertEqual(w, {"J27": ["cancelled"]})


@needs_node
class ShowMarker(unittest.TestCase):
    """B022, B141."""

    def call(self, pass_="final"):
        en = b1.NOW - (600 if pass_ == "final" else 90) * b1.MIN
        st = en - 60 * b1.MIN
        a = {"id": "A1", "calendarId": b1.DFY_CAL, "contactId": "C1", "assignedUserId": b1.JAY_GHL, "startMs": st, "endMs": en,
             "status": "confirmed", "pass": pass_, "startET": "x", "name": "Jordan Rivera", "email": "jordan@example.com", "zoomId": "8001",
             "inviteeUri": "https://api.calendly.com/invitees/1"}
        booked = {"id": "A1", "calendarId": b1.DFY_CAL, "dateAdded": b1.chi(st - 4320 * b1.MIN), "startTime": b1.chi(st), "appointmentStatus": "confirmed"}
        return {"a": a, "msgs": [], "cap": {"events": [booked]}, "calendly": {"resource": {"status": "active"}},
                "fathom": [{"items": []}], "callix": [{"data": []}], "owners": [], "texts": set()}

    def decide(self, s, **nodes):
        out = n8n_node.run(n8n_node.code(b1.WF, "Decide Outcome"), dict(b1.nodes_for(s), **nodes))
        return out[0]["decision"]

    def eod(self, s, text):
        return self.decide(s, **{"Discord Read #sales-eod": [{"id": "900001", "timestamp": b1.iso(s["a"]["endMs"] + b1.MIN), "content": text}]})

    def test_outcome_on_the_line_below_the_name_is_read(self):
        other = {"id": "B2", "startTime": b1.iso(b1.NOW), "notes": "Name: Maria Smith\nEmail: maria@example.com"}
        for pass_ in ("fresh", "final"):
            s = self.call(pass_)
            s["owners"] = [other]
            for word in ("Cancelled", "Canceled", "Rescheduled", "Re-scheduled", "No show"):
                for text in ("EOD\nJordan Rivera\nOutcome: %s", "Jordan Rivera\n\nOutcome: %s\n", "Jordan Rivera\nOffer: 6k\n**Outcome:** %s", "Jordan Rivera\nMaria Smith\nJordan Rivera\nOutcome: %s"):
                    self.assertEqual(self.eod(s, text % word), "UNSURE", (pass_, text, word))
            self.assertEqual(self.eod(s, "Jordan Rivera - cancelled"), "UNSURE")
            for held_text in ("Jordan Rivera\nOutcome: Follow up\nMaria Smith\nOutcome: Cancelled", "Jordan Rivera\nOutcome: Closed\n\nUnknown Lead\nOutcome: No show",
                              "Jordan Rivera\nOutcome: Follow up\nUnknown Lead\nOutcome: Rescheduled", "Jordan Rivera - follow up\n\nCancelled: 2", "Jordan Rivera - follow up\nNo shows: 1\nCancelled: 2", "Jordan Rivera, held, 6k"):
                self.assertEqual(self.eod(s, held_text), "SHOWED", held_text)

    def test_no_show_on_the_name_line_still_decides_itself(self):
        self.assertEqual(self.eod(self.call(), "Jordan Rivera - no show"), "NOSHOW")

    def test_unreadable_texts_or_eod_are_unsure(self):
        s = self.call()
        failed = {"GHL Get Messages": [{"statusCode": 404}]}
        for search in ({"error": "timeout"}, {"conversations": [{"id": "c1"}]}):
            for pass_ in ("fresh", "final"):
                self.assertEqual(self.decide(self.call(pass_), **failed, **{"GHL Search Conversation": [search]}), "UNSURE")
        self.assertEqual(self.decide(s, **failed, **{"GHL Search Conversation": [{"conversations": []}]}), "NOSHOW")
        self.assertEqual(self.decide(s, **{"Discord Read #sales-eod": [{"message": "401: Unauthorized", "code": 0}]}), "UNSURE")

    def test_moved_call_with_unreadable_texts_is_unsure(self):
        for pass_ in ("fresh", "final"):
            s = self.call(pass_)
            st = s["a"]["startMs"]
            s["cap"]["events"].append({"id": "A2", "calendarId": b1.DFY_CAL, "dateAdded": b1.chi(st - 60 * b1.MIN), "startTime": b1.chi(st + 2880 * b1.MIN),
                                       "appointmentStatus": "confirmed"})
            self.assertEqual(self.decide(s), "CANCELLED")
            self.assertEqual(self.decide(s, **{"GHL Get Messages": [{"statusCode": 404}], "GHL Search Conversation": [{"error": "timeout"}]}), "UNSURE")

    def test_short_recording_is_not_a_show(self):
        for mins, want in ((2, "UNSURE"), (11, "UNSURE"), (12, "SHOWED"), (45, "SHOWED")):
            s = self.call()
            st = s["a"]["startMs"]
            s["fathom"] = [{"items": [{"recording_id": 9, "recording_start_time": b1.iso(st), "recording_end_time": b1.iso(st + mins * b1.MIN),
                                       "calendar_invitees": [{"email": s["a"]["email"]}]}]}]
            self.assertEqual(self.decide(s), want, mins)
            s = self.call()
            s["callix"] = [{"data": [{"_id": "call0001", "source": "call", "title": "Jordan Rivera", "occurredAt": st, "durationSeconds": mins * 60}]}]
            self.assertEqual(self.decide(s), want, mins)

    def test_texts_that_only_look_like_a_cancel(self):
        for text, want in (("please don't cancel my call, I'll be there", "UNSURE"), ("can i do 2 payments?", "UNSURE"), ("do not cancel", "UNSURE"),
                           ("don't wait for me, I need to cancel", "CANCELLED"), ("can we do 4?", "CANCELLED"), ("please cancel", "CANCELLED"),
                           ("don't cancel, can we reschedule", "CANCELLED")):
            s = self.call()
            s["msgs"] = [b1.sms(text, s["a"]["startMs"] - 120 * b1.MIN)]
            self.assertEqual(self.decide(s), want, text)

    def test_early_phone_demo_that_runs_into_the_slot_is_unsure(self):
        """B141."""
        g = b1.PhoneCallGuard()
        for at_min, secs, want in ((-11, 1500, "UNSURE"), (-20, 2400, "UNSURE"), (-11, 5400, "UNSURE"), (-10, 1500, "UNSURE"),
                                   (-30, 1500, "NOSHOW"), (-20, 1740, "NOSHOW")):
            s = self.call()
            _, after = g.guard(s, g.dial(s, at_min, secs), {"_id": "P1", "email": s["a"]["email"]})
            self.assertEqual(after["decision"], want, (at_min, secs))


@needs_node
class BackedOut(unittest.TestCase):
    """B142, B143."""

    def test_texts_after_the_cancel_are_read_again(self):
        cancel = bo.B
        nodes = {"Calendly events": [{"collection": [bo.ev("a1", cancel - 48 * bo.H, cancel + 48 * bo.H, canceled=cancel)]}],
                 "Calendly invitees": [bo.inv("a1", "zzlead1@example.org", "+15550000001")], "PB inbound": [{"status": "OK", "data": []}],
                 "GHL contact": [{"contact": {"id": "c"}}], "GHL conversation": [{"conversations": [{"id": "v"}]}]}
        text = {"direction": "inbound", "body": "too expensive for me", "dateAdded": bo.iso(cancel + bo.H)}
        static, seen = {}, []
        for after_h, msgs in ((0.5, []), (1.5, [text]), (2.5, [text]), (3.5, [text])):
            now = int(cancel + after_h * bo.H)
            todo = n8n_node.run(n8n_node.code(bo.WF, "GHL todo"), nodes, now_ms=now, static=static)
            res = n8n_node.run(n8n_node.code(bo.WF, "Classify cancels"),
                               dict(nodes, **{"GHL todo": todo, "GHL messages": [{"messages": {"messages": msgs}}]}), now_ms=now, static=static, full=True)
            static = res["staticData"]
            c = json.loads(res["out"][0]["summary_json"])["cancels"][0]
            seen.append((todo[0]["uuid"], c["tag"]))
        self.assertEqual(seen, [("a1", "released_no_reply"), ("a1", "price"), ("a1", "price"), ("", "price")])

    def test_failed_second_read_keeps_the_first(self):
        e = [bo.ev("a1", bo.B - 48 * bo.H, bo.B + 48 * bo.H, canceled=bo.B)]
        first = {"ghl": {"a1": [{"created_at": bo.iso(bo.B - bo.H), "content": "too expensive", "direction": "inbound"}]}, "ghlAt": {"a1": 1}}
        nodes = {"Calendly events": [{"collection": e}], "Calendly invitees": [bo.inv("a1", "zzlead1@example.org", "+15550000001")],
                 "PB inbound": [{"status": "OK", "data": []}], "GHL todo": [{"uuid": "a1", "at": 2}], "GHL contact": [{}], "GHL messages": [{"statusCode": 500}]}
        res = n8n_node.run(n8n_node.code(bo.WF, "Classify cancels"), nodes, now_ms=bo.NOW, static=first, full=True)
        self.assertEqual(res["staticData"]["ghlAt"], {"a1": 1})
        self.assertEqual(json.loads(res["out"][0]["summary_json"])["cancels"][0]["tag"], "price")

    def one(self, texts, reason=""):
        s, _ = bo.run([bo.ev("a1", bo.B - 48 * bo.H, bo.B + 48 * bo.H, canceled=bo.B, reason=reason)], [bo.inv("a1", "zzlead1@example.org", "+15550000001")],
                      texts=[("+15550000001", bo.B - (9 - k) * bo.H, t) for k, t in enumerate(texts)])
        return s["cancels"][0]

    def test_greetings_and_slang_are_not_a_reason(self):
        for text in ("Happy new year! See you Monday", "that's sick, see you Monday", "Sick! can't wait"):
            self.assertEqual(self.one([text], "not a fit")["tag"], "disqualified", text)
        for text, tag in (("let's talk after the new year", "not_ready"), ("Maybe in the new year", "not_ready"), ("I'm sick", "time"),
                          ("my kid is sick", "time"), ("my kids are sick", "time"), ("woke up sick", "time"), ("he is sick", "time"),
                          ("let's do new year", "not_ready"), ("been really sick all week", "time"), ("sorry, sick today", "time")):
            self.assertEqual(self.one([text])["tag"], tag, text)

    def test_quote_is_the_text_that_gave_the_tag(self):
        self.assertEqual(self.one(["yes see you then"], "too expensive")["quote"], "too expensive")
        self.assertEqual(self.one(["it is too expensive", "ok thanks"])["quote"], "it is too expensive")

    def test_oldest_week_counts_bookings_made_early_on_monday(self):
        monday = bo.NOW - 42 * 24 * bo.H - 16 * bo.H  # 2 Nov 2026 00:00 UTC
        evs = [bo.ev("a1", monday + 8 * bo.H, monday + 90 * bo.H, canceled=monday + 40 * bo.H), bo.ev("a2", monday + 50 * bo.H, monday + 90 * bo.H)]
        s, _ = bo.run(evs, [bo.inv("a1", "zzlead1@example.org", "+15550000001"), bo.inv("a2", "zzlead2@example.org", "+15550000002", status="active")],
                      texts=[("+15550000001", monday + 39 * bo.H, "cancel")])
        w = s["weeks"][0]
        self.assertEqual((w["week"], w["booked"], w["cancels"], w["rate"]), ("2026-11-02", 2, 1, 0.5))


@needs_node
class TypeformPlaceholders(unittest.TestCase):
    """B144."""
    WF = "y7Lksw9o5jJbetf9"

    def fields(self, **hidden):
        body = {"event_type": "form_response", "form_response": {"form_id": "vo5b0ncp", "submitted_at": "2026-12-20T00:00:00Z", "hidden": hidden,
                                                                "answers": [{"type": "email", "email": "zztest@example.com", "field": {}}]}}
        out = n8n_node.run(n8n_node.code(self.WF, "Map Typeform Answers"), {}, input_items=[{"body": body}], now_ms=1797861600000)[0]
        return sorted(f["field_value"] for f in out["upsertBody"]["customFields"])

    def test_blank_placeholder_is_never_saved(self):
        keys = ("ad_id", "ad_group_id", "campaign_id", "utm_source", "callix_sid", "fbp", "ua", "ip", "gclid")
        self.assertEqual(self.fields(**{k: "_____" for k in keys}), [])

    def test_real_value_behind_a_placeholder_is_used(self):
        self.assertEqual(self.fields(campaign_id="_____", utm_campaign="spring", ad_group_id="xxxxx", adset_id="120200000000000295"),
                         ["120200000000000295", "spring", "spring"])

    def test_real_values_are_kept(self):
        self.assertEqual(self.fields(ad_id="ad_1_x", utm_source="fb", ua="Mozilla%2F5.0"), ["Mozilla/5.0", "ad_1_x", "fb"])

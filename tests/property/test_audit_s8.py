"""Bug audit 25 Dec 2026, batch S8: Close head counts, unpaid-lead list, forecasts, and the budget reply check."""
import unittest

import ads_math  # noqa: E402
import close_head as ch  # noqa: E402

TODAY = "2026-12-24"
VERIFIED = {"_stamp": "a" * 64, "health": 100, "freshness": dict.fromkeys(("spend", "bookings", "cash", "meta_status"), "verified")}


def call(**kw):
    return dict({"call_date": "2026-12-10", "closer": "Jay", "showed": True, "cash": 0.0, "recorded": True, "fit": True,
                 "money_stated": True, "red_flags": []}, **kw)


def run(calls, **kw):
    return ch.decide({"date": "2026-12-15", "calls": calls, **VERIFIED, **kw})


def fit_cards(v):
    return [c["name"] for c in v["hq_cards"] if c["to"] == "ads-head"]


class LeadFit(unittest.TestCase):
    FLAGGED = [call(red_flags=["budget"])] * 30

    def ungraded(self, n):
        return [{k: x for k, x in call().items() if k != "red_flags"}] * n

    def test_ungraded_calls_never_lift_the_share(self):  # B087
        v = run(self.FLAGGED + self.ungraded(71))
        self.assertEqual(v["qualified_share"], 0.0)
        self.assertTrue(fit_cards(v))
        self.assertEqual({k: t["held"] for k, t in v["close_by_tier"].items()}, {"flagged": 30, "ungraded": 71})

    def test_ungraded_calls_do_not_fill_the_minimum(self):  # B087
        v = run(self.FLAGGED[:29] + self.ungraded(5))
        self.assertFalse(fit_cards(v))
        self.assertIsNone(run(self.ungraded(30))["qualified_share"])

    def test_card_states_the_calls_it_measured(self):  # B220
        self.assertIn("0% of 36 graded held calls", fit_cards(run([call(red_flags=["budget"])] * 36 + [call(recorded=False)] * 4))[0])


class ReminderQueue(unittest.TestCase):
    DAYS = ("2026-12-10", "2026-11-13")  # near and older half

    def test_second_call_keeps_an_unpaid_lead_listed_and_a_payer_off(self):  # B088
        for day in self.DAYS:
            for payer, n in ((False, 1), (True, 0)):
                v = run([call(call_date=day, followup_recorded=True, payer=payer)])
                self.assertEqual(len(v["reminder_queue"]), n, (day, payer))

    def test_followed_up_call_stays_off_while_payment_is_unknown(self):  # B088: records without "payer"
        for day in self.DAYS:
            self.assertEqual(run([call(call_date=day, followup_recorded=True)])["reminder_queue"], [], day)
            self.assertEqual(len(run([call(call_date=day)])["reminder_queue"]), 1, day)

    def test_deposit_is_named_as_an_open_balance(self):  # B089
        for day in self.DAYS:
            q = run([call(call_date=day, cash=1000.0, stopper="none")])["reminder_queue"]
            self.assertEqual([x["stopper"] for x in q], ["deposit $1,000 paid, balance open"])
        self.assertEqual(run([call(stopper="partner")])["reminder_queue"][0]["stopper"], "partner")

    def test_held_older_leads_are_counted_as_held(self):  # B221
        v = run([call(call_date="2026-11-13")], health=25)
        self.assertEqual(v["reminder_queue"], [])
        self.assertIn("CH-REMIND", [h["rule"] for h in v["held"]])


class Forecast(unittest.TestCase):
    def reclose(self, calls):
        return next(m["projection"] for m in run(calls)["moves"] if m["move"] == "re-close drafts")

    def test_no_deal_uses_the_goal_and_says_so(self):  # B218
        p = self.reclose([call()])
        self.assertIn("~$900 in 7 days", p["short"])
        self.assertIn("$9,000 goal", p["because"])
        p = self.reclose([call(), call(cash=12000.0, payment_id="pay_x")])
        self.assertIn("~$1,200 in 7 days", p["short"])
        self.assertNotIn("goal", p["because"])

    def test_score_only_coaching_shows_the_score(self):  # B219
        def coach(**kw):
            return next(m["projection"] for m in run([call(**kw)] * ch.LEVER_N)["moves"] if m["move"] == "coaching draft Jay")
        p = coach(rubric_score=40)
        self.assertIn("pre-price score 40/100", p["short"])
        self.assertNotIn("0% lever", p["short"])
        self.assertNotIn("separated buyers", p["because"])
        p = coach(rubric_score=40, link_live=False)
        self.assertIn("0% lever rate", p["short"])
        self.assertIn("link_live separated buyers", p["because"])


def row(i, key, status, note="", **kw):
    return dict({"id": i, "lead_key": key, "status": status, "note": note, "due_date": "", "posted_on": "", "call_url": ""}, **kw)


class LeadState(unittest.TestCase):
    def states(self, want, *notes):
        for note in notes:
            self.assertEqual(ch.lead_state(row(1, "fathom-1", "stopped", note), TODAY)[0], want, note)

    def test_a_deposit_is_not_paid(self):  # B089
        self.states("next", "paid: pay_6HYja4ZGpk ($1,000 deposit)", "paid $1K deposit 14 Dec (payment pay_6HYja4ZGpk), balance $11K due 29 Jan",
                    "paid: pay_6HYja4ZGpk, deposit")
        self.states("paid", "paid: pay_6HYja4ZGpk", "paid: pay_6HYja4ZGpk ($2,000, 23 Dec). Balance is Louis", "paid: pay_6HYja4ZGpk ($12K)",
                    "paid in full: pay_6HYja4ZGpk ($1,000 was the last part)")

    def test_stripe_ids_prove_a_payment(self):  # B089
        self.states("paid", "paid: pi_3QabcDEF", "paid: ch_3QabcDEF", "paid: py_3QabcDEF")
        self.states("next", "paid: soon", "paid: pi_")

    def test_silence_is_never_a_no(self):  # B090
        self.states("next", "no: ghosted us", "no: never replied", "no: didn't answer 3 texts", "no: didn\u2019t reply", "no: went silent",
                    "no: many tries, no answer", "no: has not responded", "no: reply after 2 texts", "no: no money until March",
                    "no: did not get back to us", "no: left us on read", "no: ignored 3 texts", "no: unreachable", "no: no word back",
                    'no: we asked "should we close your file?", no answer')

    def test_a_real_no_counts_however_short(self):  # B090
        self.states("no", "no: stop", "no: Nah.", "no: pass", 'no: reply was "not interested"', 'no: "stop, i will not answer"',
                    "no: \u201cplease don\u2019t reply\u201d", "no: do not call back", "no: not responsible for the budget", "no: marked lost after a call on 10 Dec",
                    'no: texted "i\'m good man thanks" on 14 Dec, after we asked if we should move on')
        self.states("next", "no:", "no: ?", "no: tbd")


class Track(unittest.TestCase):
    def counts(self, *rows, flagged=()):
        return ch.track(rows, TODAY, flagged)["counts"]

    def test_an_unproved_stop_yields_to_a_booked_call(self):  # B222
        rows = [row(1, "fathom-901", "stopped", "no reply after 2 texts"), row(2, "fathom-901", "cancelled", "call 2026-12-30 2 PM ET")]
        self.assertEqual(self.counts(*rows), {"paid": 0, "no": 0, "dated": 1, "next": 0})

    def test_a_text_queued_after_any_stop_has_no_date(self):  # B222: the 9:55 AM reminder never posts it
        rows = [row(1, "fathom-901", "stopped", "no reply after 2 texts"), row(2, "fathom-901", "queued", due_date="2026-12-30")]
        self.assertEqual(self.counts(*rows)["next"], 1)
        self.assertEqual(self.counts(rows[1])["dated"], 1)

    def test_a_proven_payment_survives_a_later_unproved_stop(self):  # B222
        rows = [row(1, "fathom-901", "stopped", "paid: pay_6HYja4ZGpk"), row(2, "fathom-901", "stopped", "duplicate row")]
        self.assertEqual(self.counts(*rows)["paid"], 1)

    def test_a_row_without_a_key_joins_no_lead(self):  # B222
        rows = [row(1, "", "queued", due_date="2026-12-30", call_url="https://fathom.video/calls/901"),
                row(2, "", "stopped", "paid: pay_6HYja4ZGpk")]
        self.assertEqual(self.counts(*rows), {"paid": 0, "no": 0, "dated": 1, "next": 0})

    def test_call_id_row_and_fathom_row_are_one_lead(self):  # B222
        rows = [row(1, "d8a1c5c654dd", "queued", due_date="2026-12-20"),
                row(2, "d8a1c5c654dd", "stopped", "paid: pay_6HYja4ZGpk", call_url="https://fathom.video/calls/901")]
        self.assertEqual(self.counts(*rows), {"paid": 1, "no": 0, "dated": 0, "next": 0})
        rows[1].update(status="posted", posted_on="2026-12-20", note="")
        t = ch.track(rows, TODAY, ["d8a1c5c654dd"])
        self.assertEqual([(x["lead_key"], x["flagged"]) for x in t["next"]], [("fathom-901", True)])


class BudgetReply(unittest.TestCase):  # B213
    def test_needs_the_account_total(self):
        for ok in ("Total $1.2k/day -> $1.5k/day", "Account total $500/day \u2192 $550/day.", "$500 to $550 a day in total", "Total per day: $1,200 -> $1,500"):
            self.assertTrue(ads_math.spend_reply_ok(ok, True), ok)
        for bad in ("A booking costs $300 to $450.", "Set CA10: $50/day -> $65/day.", "Set CA10: $50/day -> $65/day. The total is fine."):
            self.assertFalse(ads_math.spend_reply_ok(bad, True), bad)

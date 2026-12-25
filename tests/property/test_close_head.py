"""Property tests for the Close head (house-rules/scripts/close_head.py; swarm build 14 Dec 2026).
Rule ids: CH-PAID, CH-RATE, CH-GRADE, CH-COVER, CH-NEAR, CH-LEVERS, CH-RUBRIC, CH-DECIDER, CH-FIT, CH-DECIDE, CH-SEND,
CH-REMIND, CH-REPRATE, CH-RULES, CH-RULES-AUDIENCE.
"""
import datetime as dt
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
import close_head as ch  # noqa: E402

DAY = dt.date(2026, 12, 15)
b = st.one_of(st.none(), st.booleans())
call = st.fixed_dictionaries({
    "call_date": st.integers(0, 70).map(lambda n: (DAY - dt.timedelta(days=n)).isoformat()),
    "closer": st.sampled_from(["Jay", "Louis", None]),
    "showed": st.booleans(), "cash": st.one_of(st.none(), st.sampled_from([0.0, 1000.0, 1999.0, 2000.0, 12000.0])),
    "fit": st.booleans(), "money_stated": st.booleans(), "wants_now": st.booleans(), "final_no": st.booleans(),
    "followup_recorded": st.booleans(), "recorded": st.booleans(),
    "red_flags": st.lists(st.sampled_from(["partner", "budget", "trader_only", "later"]), max_size=2),
    "objection_isolated": b, "pitch_tied_to_discovery": b, "link_live": b, "decider_on_call": b,
    "rubric_score": st.one_of(st.none(), st.integers(0, 100)),
})


VERIFIED = {"_stamp": "a" * 64, "health": 100,
            "freshness": {"spend": "verified", "bookings": "verified", "cash": "verified", "meta_status": "verified"}}


def run(calls, **kw):
    """Close rules on verified data (CH-TRUTH passes); pass health/freshness to test the gate."""
    calls = [dict(c, payment_id="pay_x") if (c.get("cash") or 0) >= 2000 else c for c in calls]
    return ch.decide({"date": DAY.isoformat(), "calls": calls, **VERIFIED, **kw})


class Paid(unittest.TestCase):
    @given(st.lists(call, max_size=30))
    def test_rate_is_payments_over_held_in_window(self, calls):
        v = run(calls)
        win = [c for c in calls if 0 < (DAY - dt.date.fromisoformat(c["call_date"])).days <= 30 and c["showed"]]
        known = [c for c in win if c["cash"] is not None]  # CH-MATCH: no payment lookup = unknown, not unpaid
        want = None if not known else round(sum(c["cash"] >= 2000 for c in known) / len(known), 4)
        self.assertEqual(v["close_rate_30d"], want)
        self.assertEqual(v["held_30d"], len(win))

    @given(st.lists(call, max_size=30))
    def test_volume_fields(self, calls):
        """CH-VOLUME (Andy 19 Dec): cash_30d = cash from held calls in the window, showed_30d = those held calls."""
        v = run(calls)
        win = [c for c in calls if 0 < (DAY - dt.date.fromisoformat(c["call_date"])).days <= 30 and c["showed"]]
        self.assertAlmostEqual(v["cash_30d"], round(sum(c["cash"] or 0.0 for c in win), 2))
        self.assertEqual(v["showed_30d"], len(win))
        self.assertEqual(v["cash_30d"], v["grade"]["cash_window"])

    def test_higher_rate_on_less_cash_is_still_stuck(self):
        """One $2K close on one held call is a 100% close rate and still far under the cash goal."""
        c = {"call_date": "2026-12-10", "closer": "Jay", "showed": True, "cash": 2000.0}
        v = run([c])
        self.assertEqual(v["close_rate_30d"], 1.0)
        self.assertTrue(any("cash_30d missed" in r for r in v["research_required"]))

    def test_stage_never_counts(self):
        c = {"call_date": "2026-12-10", "closer": "Jay", "showed": True, "cash": 0.0, "stage": "closed"}
        self.assertEqual(run([c])["close_rate_30d"], 0.0)
        self.assertEqual(run([dict(c, cash=1999.0)])["close_rate_30d"], 0.0)  # under $2K is not high-ticket
        self.assertEqual(run([dict(c, cash=2000.0)])["close_rate_30d"], 1.0)

    def test_missing_payment_lookup_flagged(self):
        v = run([{"call_date": "2026-12-10", "closer": "Jay", "showed": True}])
        self.assertTrue(any(f.startswith("CH-PAID") for f in v["flags"]))


class Input(unittest.TestCase):
    """CH-INPUT: no silent defaults; paid needs a payment id."""
    def test_missing_showed_refused(self):
        with self.assertRaises(ValueError):
            ch.decide({"date": "2026-12-15", "calls": [{"call_date": "2026-12-10", "cash": 0.0}]})

    @given(st.floats(min_value=2000, max_value=50000, allow_nan=False))
    def test_cash_needs_payment_id(self, cash):
        c = {"call_date": "2026-12-10", "showed": True, "cash": cash}
        with self.assertRaises(ValueError):
            ch.decide({"date": "2026-12-15", "calls": [c]})
        self.assertEqual(ch.decide({"date": "2026-12-15", "calls": [dict(c, payment_id="pay_1")]})["close_rate_30d"], 1.0)


class Grade(unittest.TestCase):
    def test_dec_numbers(self):
        """Dec-shaped: 30 held, 2 paid $12K, 60 booked, show 50%, CPBC $474 -> implied ROAS ~0.84; 14% doubles it."""
        calls = [{"call_date": "2026-12-10", "closer": "Jay", "showed": True, "cash": 12000.0 if i < 2 else 0.0} for i in range(30)]
        v = run(calls, booked_30d=60, show_rate_30d=0.5, cpbc_30d=474.0)
        g = v["grade"]
        self.assertEqual(g["cash_per_booked_call"], 400.0)
        self.assertEqual(g["cash_per_held_call"], 800.0)
        self.assertAlmostEqual(g["implied_roas_at"]["14%"] / g["implied_roas_now"], 0.14 / (2 / 30), places=1)
        self.assertGreater(g["implied_roas_at"]["14%"], 2 * g["implied_roas_now"] - 0.01)


class Cover(unittest.TestCase):
    @given(st.integers(3, 12), st.integers(0, 12))
    def test_card_below_90(self, n, rec):
        rec = min(rec, n)
        calls = [{"call_date": "2026-12-10", "closer": "Jay", "showed": True, "cash": 0.0, "recorded": i < rec} for i in range(n)]
        cards = [c for c in run(calls)["hq_cards"] if c["to"] == "data-head"]
        self.assertEqual(bool(cards), rec / n < 0.90)


class Near(unittest.TestCase):
    @given(st.lists(call, max_size=30))
    def test_near_miss_definition(self, calls):
        v = run(calls)
        for n in v["near_misses"]:
            self.assertLessEqual((DAY - dt.date.fromisoformat(n["call_date"])).days, 21)
        want = [c for c in calls if (DAY - dt.date.fromisoformat(c["call_date"])).days <= 21 and c["showed"] and c["fit"]
                and c["money_stated"] and c["cash"] is not None and c["cash"] < 2000
                and not c["final_no"] and not c["followup_recorded"]]  # CH-MATCH: unknown payment is never a near-miss
        self.assertEqual(len(v["near_misses"]), len(want))
        win = [c for c in calls if 0 < (DAY - dt.date.fromisoformat(c["call_date"])).days <= 30 and c["showed"]]
        unmatched_ok = not win or sum(c["cash"] is None for c in win) / len(win) <= 0.10
        queue = v["reminder_queue"]
        self.assertEqual(queue[:len(want)], v["near_misses"] if unmatched_ok else [])
        self.assertTrue(all((DAY - dt.date.fromisoformat(n["call_date"])).days > 21 for n in queue[len(want):]))
        self.assertFalse(v["card_allowed"])
        self.assertIsNone(v["card_question"])

    def test_reclose_never_asks_andy(self):
        """CH-REMIND (Andy 24 Dec): re-close texts go to the 9:55 AM reminder, never to an approval card."""
        c = {"call_date": "2026-12-12", "showed": True, "fit": True, "money_stated": True, "wants_now": True, "cash": 0.0}
        for pending in (False, True):
            v = run([c], pending_card=pending)
            self.assertEqual(len(v["reminder_queue"]), 1)
            self.assertFalse(v["card_allowed"])


class Send(unittest.TestCase):
    @given(st.lists(call, max_size=20))
    def test_never_sends_and_every_move_has_projection(self, calls):
        v = run(calls, open_decisions=[{"since": "2026-12-04", "what": "$1K refundable deposit"}])
        self.assertFalse(v["sends_allowed"])
        for m in v["moves"]:
            self.assertEqual(m["gated"], m["move"] != "re-close drafts")  # CH-REMIND: closers send these, no approval
            p = m["projection"]
            self.assertTrue(p["short"] and p["long"] and p["because"])
        self.assertTrue(any("deposit" in a for a in v["morning_asks"]))


N = ch.LEVER_N  # SW-SAMPLE minimum closer calls (Andy 19 Dec, item 19)


class Levers(unittest.TestCase):
    def closable(self, n, **kw):
        return [dict({"call_date": "2026-12-10", "closer": "Jay", "showed": True, "cash": 0.0, "fit": True, "money_stated": True,
                      "wants_now": True, "recorded": True}, **kw) for _ in range(n)]

    def test_partial_recording_holds_coaching(self):
        """CH-PARTIAL: a closer with under 90% of held calls recorded gets no coaching draft (partial sample)."""
        v = run(self.closable(N + 1, link_live=False) + self.closable(N, recorded=False))
        self.assertFalse(any("link_live" in a for a in v["morning_asks"]))
        self.assertTrue(any(h["rule"] == "CH-PARTIAL" for h in v["held"]))

    def test_link_lever_coaching_is_a_draft(self):
        v = run(self.closable(N, link_live=False))
        self.assertTrue(any("Jay" in a and "link_live" in a for a in v["morning_asks"]))
        self.assertFalse(run(self.closable(N - 1, link_live=False))["morning_asks"])  # SW-SAMPLE: under N calls, no claim

    def test_operator_agreement(self):
        v = run(self.closable(N, operator_20k=True, shown_agreement=False))
        self.assertTrue(any("shown_agreement" in a for a in v["morning_asks"]))
        v = run(self.closable(N - 1, operator_20k=True, shown_agreement=False))
        self.assertFalse(any("shown_agreement" in a for a in v["morning_asks"]))  # SW-SAMPLE

    def test_rubric(self):
        v = run(self.closable(N, rubric_score=40))
        self.assertTrue(any("rubric" in a for a in v["morning_asks"]))

    def test_decider_card(self):
        D = ch.swarm.MIN_SAMPLE["close_decider_lost"]
        v = run(self.closable(D // 2, decider_on_call=False) + self.closable(D - D // 2, decider_on_call=True))
        self.assertTrue(any(c["to"] == "show-head" for c in v["hq_cards"]))
        v = run(self.closable(D // 5, decider_on_call=False) + self.closable(D - D // 5, decider_on_call=True))
        self.assertFalse(any(c["to"] == "show-head" for c in v["hq_cards"]))

    def test_fit_card(self):
        F = ch.FIT_MIN_HELD
        v = run(self.closable(F, red_flags=["budget"]))
        self.assertTrue(any(c["to"] == "ads-head" for c in v["hq_cards"]))
        self.assertEqual(v["close_by_tier"]["flagged"]["held"], F)
        self.assertFalse(any(c["to"] == "ads-head" for c in run(self.closable(F - 1, red_flags=["budget"]))["hq_cards"]))


class Decide(unittest.TestCase):
    def test_age(self):
        v = run([], open_decisions=[{"since": "2026-12-10", "what": "x"}])
        self.assertFalse(v["morning_asks"])
        v = run([], open_decisions=[{"since": "2026-12-08", "what": "x"}])
        self.assertTrue(v["morning_asks"])



class TruthHandoff(unittest.TestCase):
    """Review 14 Dec (TG-HANDOFF): on untrusted data the Close head's hand-offs to other heads (fit, decider) are held;
    only cards to the Data head go out. CH-PARTIAL: a closer with no coverage entry gets no coaching."""

    @settings(max_examples=150)
    @given(st.lists(call, max_size=40), st.integers(0, 69))
    def test_blocked_only_data_cards(self, calls, health):
        v = run(calls, health=health)
        self.assertTrue(all(c["to"] == "data-head" for c in v["hq_cards"]), v["hq_cards"])

    @settings(max_examples=150)
    @given(st.lists(call, max_size=40))
    def test_decider_counts_matched_calls_only(self, calls):
        v = run([dict(c, cash=None) for c in calls])
        self.assertFalse([c for c in v["hq_cards"] if c["key"].startswith("decider-")])

class Track(unittest.TestCase):
    """CH-TRACK (Andy 24 Dec 2026: each unpaid lead tracked "until they pay, say no or have a date")."""
    def row(self, i, status, key=None, **k):
        return {"id": i, "status": status, "lead_key": key or f"fathom-{900 + i}", "note": "", "due_date": "", "posted_on": "", **k}

    def test_nobody_ages_out(self):
        rows = [self.row(1, "posted", posted_on="2026-11-20"), self.row(2, "queued", due_date="2026-12-01"),
                self.row(3, "queued", due_date="2026-12-30"), self.row(4, "stopped", note="paid 23 Dec, row 412"),
                self.row(5, "stopped", note="no: wants a job, not a program"), self.row(6, "stopped", note="no reply after 2 texts"),
                self.row(7, "posted", posted_on="2026-12-24"), self.row(8, "queued", key="zztest-1", call_url="https://fathom.video/calls/2", due_date="2026-12-01"),
                self.row(9, "queued", key="ghl-abc", due_date="2026-12-01")]
        t = ch.track(rows, "2026-12-24", ["fathom-901"])
        self.assertEqual(t["counts"], {"paid": 1, "no": 1, "dated": 2, "next": 3})
        self.assertEqual([x["row"] for x in t["next"]], [2, 6, 1, 9])  # clean, then partner first, then other rows
        self.assertEqual(t["line"], "Unpaid leads: 7 tracked, 1 paid, 1 said no, 5 open: 2 have a text or call dated, 3 need a next step")
        self.assertEqual(t["other_rows"], 1)

    def test_silence_is_not_a_no_and_paid_needs_its_payment(self):
        for note, want in (("no: no reply after 2 texts", "next"), ("no money until March, call then", "next"), ("paid nothing yet", "next"),
                           ("no-show again", "next"), ('no: "nah, im good"', "no"), ("paid: pay_6HYja4ZGpkQvRY", "paid")):
            self.assertEqual(ch.lead_state(self.row(1, "stopped", note=note), "2026-12-24")[0], want, note)
        for day, want in (("2026-12-27", "dated"), ("2026-12-20", "next")):
            self.assertEqual(ch.lead_state(self.row(1, "cancelled", note=f"call {day} 2 PM ET"), "2026-12-24")[0], want)

    def test_old_unpaid_calls_reach_the_list(self):
        old = {"call_date": "2026-11-13", "showed": True, "fit": True, "money_stated": True, "wants_now": True, "cash": 0.0}
        v = run([old])
        self.assertFalse(v["near_misses"])
        self.assertEqual(len(v["reminder_queue"]), 1)

    def test_call_id_key_is_an_unpaid_lead(self):
        t = ch.track([self.row(1, "queued", key="d8a1c5c654dd", due_date="2026-12-30")], "2026-12-24")
        self.assertEqual((t["counts"]["dated"], t["other_rows"]), (1, 0))

    def test_same_call_is_one_lead_and_paid_is_final(self):
        url = "https://fathom.video/calls/901"
        rows = [self.row(1, "stopped", note="Paid in full, payment_id abc123456"), self.row(2, "queued", key="x", call_url=url)]
        self.assertEqual(ch.track(rows, "2026-12-24")["counts"]["paid"], 1)

    @given(st.lists(st.tuples(st.integers(1, 6), st.sampled_from(["queued", "posted", "blocked", "cancelled", "stopped", ""]),
                              st.sampled_from(["", "2026-12-01", "2026-12-24", "2027-01-05", "soon"]),
                              st.sampled_from(["", "paid", "no", "waiting"])), max_size=25))
    def test_counts_add_up(self, raw):
        rows = [self.row(i, s, key=f"fathom-{k}", due_date=due, posted_on=due, note=n) for i, (k, s, due, n) in enumerate(raw, 1)]
        t = ch.track(rows, "2026-12-24")
        self.assertEqual(sum(t["counts"].values()), len({k for k, *_ in raw}))
        self.assertEqual(len(t["next"]), t["counts"]["next"])


if __name__ == "__main__":
    unittest.main()


class Truth(unittest.TestCase):
    """CH-MATCH / CH-TRUTH (Andy 14 Dec 03:43Z: never decide on data missing half the picture)."""
    near = {"call_date": "2026-12-12", "showed": True, "fit": True, "money_stated": True, "wants_now": True, "cash": 0.0}

    def test_low_health_or_cash_conflict_queues_nothing(self):
        self.assertTrue(run([self.near])["reminder_queue"])
        self.assertFalse(run([self.near], health=25)["reminder_queue"])
        fresh = dict(VERIFIED["freshness"], cash="conflict")
        self.assertFalse(run([self.near], freshness=fresh)["reminder_queue"])

    def test_unmatched_prospect_is_not_a_near_miss(self):
        v = run([dict(self.near, prospect_matched=False)])
        self.assertFalse(v["near_misses"])
        self.assertIsNone(v["close_rate_30d"])


class Closable(unittest.TestCase):
    """CH-CLOSABLE (dreaming 239): "wants to start later" is an objection, never a disqualifier."""
    @given(call)
    def test_timing_never_disqualifies(self, c):
        later = dict(c, wants_now=False)
        self.assertEqual(ch.closable(later), ch.closable(dict(c, wants_now=True)))
        self.assertEqual(ch.closable(c), bool(c["showed"] is True and c["fit"] and c["money_stated"]))


class RepRates(unittest.TestCase):
    """CH-REPRATE (dreaming 246): per-closer rates use every held call by unique person and state the denominator."""
    person_call = st.fixed_dictionaries({
        "closer": st.sampled_from(["Jay", "Louis", "Andy"]), "person_id": st.sampled_from(list("abcdefgh")),
        "showed": st.booleans(), "cash": st.one_of(st.none(), st.sampled_from([0.0, 2000.0, 12000.0])),
        "pif": st.booleans(), "graded": st.booleans(), "rubric_score": st.one_of(st.none(), st.integers(0, 100)),
    })

    @given(st.lists(person_call, max_size=30))
    def test_grading_never_changes_rates(self, calls):
        stripped = [{k: v for k, v in c.items() if k not in ("graded", "rubric_score")} for c in calls]
        self.assertEqual(ch.rep_rates(calls), ch.rep_rates(stripped))

    @given(st.lists(person_call, max_size=30))
    def test_denominator_is_unique_held_people(self, calls):
        r = ch.rep_rates(calls)
        for closer, v in r.items():
            people = {c["person_id"] for c in calls if c["showed"] is True and c["closer"] == closer}
            self.assertEqual(v["held_people"], len(people))
            self.assertIn(f"of {len(people)} people, all held calls", v["text"])
            self.assertLessEqual(v["pif"], v["closed"])
            self.assertLessEqual(v["closed"], v["held_people"])

    @given(st.lists(person_call, max_size=30))
    def test_repeat_calls_never_inflate(self, calls):
        self.assertEqual(ch.rep_rates(calls), ch.rep_rates(calls + calls))

    def test_jay_case(self):
        """16 Dec: 64 graded of 146 people showed Jay at 20%; on all held calls it is 11%."""
        calls = [{"closer": "Jay", "person_id": i, "showed": True, "cash": 12000.0 if i < 16 else 0.0,
                  "graded": i < 64} for i in range(146)]
        self.assertEqual(ch.rep_rates(calls)["Jay"]["text"], "11% (16 of 146 people, all held calls)")


RULE = {"id": "RIF-DEPOSIT", "start": "2026-12-10", "review": {"date": "2027-01-04", "kill_number": "k"}}
rule_grade = st.one_of(st.none(), st.fixed_dictionaries({
    "triggered": st.one_of(st.none(), st.booleans()), "trigger_quote": st.sampled_from([None, "", "[12:01] moving it"]),
    "run": b, "run_quote": st.sampled_from([None, "", "[13:00] refundable thousand"]),
    "deposit_cash": st.sampled_from([None, 0.0, 500.0, 1000.0]), "deposit_payment_id": st.sampled_from([None, "pay_d"]),
    "deposit_claimed": b, "money_call": b}))
rcall = call.flatmap(lambda c: st.tuples(rule_grade, st.sampled_from([None, "pay_r"])).map(
    lambda t: dict(c, payment_id=t[1], **({"rules": {"RIF-DEPOSIT": t[0]}} if t[0] else {}))))


class Rules(unittest.TestCase):
    """CH-RULES / CH-RULES-AUDIENCE (Andy 19 Dec: keep the sales team running decided changes; dry run, Andy only)."""

    @given(st.lists(rcall, max_size=30))
    def test_counts_add_up_and_only_count_quoted_held_calls_since_start(self, calls):
        v = run(calls, rules=[RULE])
        r = v["rules_in_force"]["rules"]["RIF-DEPOSIT"]
        t = r["total"]
        scope = [c for c in calls if c["showed"] and "2026-12-10" <= c["call_date"] <= DAY.isoformat()]
        self.assertEqual(t["checked"] + t["ungraded"] + t["malformed"], len(scope))
        self.assertEqual(t["run"] + t["missed"], t["applied"])
        self.assertEqual(len(r["misses"]), t["missed"])
        self.assertLessEqual(t["applied"], t["checked"])
        for m in r["misses"]:
            self.assertTrue(m["trigger_quote"])  # a miss always carries the words that triggered it
            self.assertGreaterEqual(m["call_date"], "2026-12-10")
        for name, row in r["per_closer"].items():
            self.assertLessEqual(row["run"], row["applied"])

    @given(st.lists(rcall, max_size=30))
    def test_deposit_needs_a_claim_and_a_builder_payment_each_id_once(self, calls):
        v = run(calls, rules=[RULE])
        r = v["rules_in_force"]["rules"]["RIF-DEPOSIT"]
        t = r["total"]
        self.assertEqual(t["deposits_taken"], sum(a["deposit"] for a in r["applied_calls"]))
        self.assertEqual(len(r["applied_calls"]), t["applied"])
        self.assertLessEqual(t["deposits_taken"] + t["claimed_no_record"], t["applied"])

    def test_same_payment_counts_once_and_bad_grades_never_crash(self):
        g = {"triggered": True, "trigger_quote": "[1:00] money is in savings", "deposit_claimed": True,
             "deposit_cash": 1000}
        a = {"call_id": "a", "call_date": "2026-12-11", "closer": "Jay", "showed": True, "cash": 0.0,
             "payment_ids": ["pay_1"], "rules": {"RIF-DEPOSIT": g}}
        b = dict(a, call_id="b", call_date="2026-12-12")
        bad = dict(a, call_id="c", rules={"RIF-DEPOSIT": {"triggered": True, "trigger_quote": "x", "deposit_cash": "$1,000"}})
        worse = dict(a, call_id="e", rules={"RIF-DEPOSIT": ["x"]})
        nopay = dict(a, call_id="f", payment_ids=[])
        v = run([a, b, bad, worse, nopay], rules=[RULE, {"id": "RIF-X", "start": "soon"}])
        t = v["rules_in_force"]["rules"]["RIF-DEPOSIT"]["total"]
        self.assertEqual((t["deposits_taken"], t["deposit_dollars"], t["malformed"]), (1, 1000.0, 1))
        self.assertEqual(t["claimed_no_record"], 2)  # b reuses pay_1, f has no record; c ("$1,000") is no claim
        self.assertEqual(v["rules_in_force"]["bad_rules"], ["RIF-X"])

    def test_future_calls_are_not_checked(self):
        c = {"call_date": "2026-12-20", "closer": "Jay", "showed": True, "cash": 0.0,
             "rules": {"RIF-DEPOSIT": {"triggered": True, "trigger_quote": "q"}}}
        self.assertEqual(run([c], rules=[RULE])["rules_in_force"]["rules"]["RIF-DEPOSIT"]["total"]["applied"], 0)

    def test_grades_merge_from_the_ledger(self):
        c = {"call_id": "z", "call_date": "2026-12-12", "closer": "Louis", "showed": True, "cash": 0.0}
        g = {"z": {"rules": {"RIF-DEPOSIT": {"triggered": True, "trigger_quote": "q", "run": True, "run_quote": "r"}}}}
        t = run([c], rules=[RULE], grades=g)["rules_in_force"]["rules"]["RIF-DEPOSIT"]["total"]
        self.assertEqual((t["applied"], t["run"]), (1, 1))

    @given(st.lists(rcall, max_size=30))
    def test_dry_run_andy_only_never_coaching_or_send(self, calls):
        v = run(calls, rules=[RULE])
        self.assertTrue(v["rules_in_force"]["dry_run"])
        self.assertEqual(v["rules_in_force"]["audience"], "operations")  # never the sales team (Andy 21 Dec)
        self.assertFalse(v["sends_allowed"])
        self.assertFalse(any("RIF-" in a for a in v["morning_asks"]))  # review not due on 15 Dec
        base = run([{k: x for k, x in c.items() if k != "rules"} for c in calls])
        self.assertEqual(v["moves"], base["moves"])  # rule counts never become coaching or moves
        self.assertEqual(v["levers"], base["levers"])

    def test_unquoted_run_is_a_miss_and_review_due_asks(self):
        c = {"call_date": "2026-12-12", "closer": "Jay", "showed": True, "cash": 0.0, "prospect_matched": True,
             "rules": {"RIF-DEPOSIT": {"triggered": True, "trigger_quote": "[20:00] money is in my brokerage",
                                        "run": True, "run_quote": ""}}}
        r = run([c], rules=[RULE])["rules_in_force"]["rules"]["RIF-DEPOSIT"]
        self.assertEqual((r["total"]["run"], r["total"]["missed"], r["total"]["unquoted"]), (0, 1, 1))
        late = ch.decide({"date": "2027-01-05", "calls": [c], **VERIFIED, "rules": [RULE]})
        self.assertTrue(any("RIF-DEPOSIT" in a and "kill number" in a for a in late["morning_asks"]))

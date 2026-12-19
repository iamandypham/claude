"""Property tests for the Ads head rule engine (house-rules/scripts/ads_head.py; Andy 14 Dec "write all of it into
code"). Rule ids: AH-R5-700, AH-R5-QUALITY, AH-R7-TEST, AH-R5-SCALE, AH-R10, AH-APPROACH, AH-ACCOUNT, AH-VERIFY-*,
AH-ALARM-LEADS, AH-MONTHU, AH-ONECARD, AH-SCALE-UP, AH-RANK, AH-TEST-VELOCITY, AH-R7-5K, AH-AUTO-700, AH-FATIGUE.
"""
import datetime as dt
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
import ads_head as ah  # noqa: E402
import swarm  # noqa: E402

money = st.floats(min_value=0, max_value=20000, allow_nan=False)
count = st.integers(min_value=0, max_value=40)
days = st.dates(min_value=dt.date(2026, 11, 1), max_value=dt.date(2027, 2, 28))
role = st.sampled_from(["scale", "test", None])
row = st.fixed_dictionaries({"id": st.integers(10**14, 10**18).map(str), "spend_14d": money, "bookings_14d": count,
                             "spend_life": money, "bookings_life": count, "held_calls": count, "qualified": count,
                             "five_k_shows": count, "reads_over": st.integers(0, 4), "role": role})


def agree(r):
    """A row whose Callix counts match the tracker (the default world: sources agree, so AH-TRUTH lets rules run)."""
    r = dict(r)
    for w in ("14d", "life", "30d", "7d"):
        if "bookings_" + w in r:
            r.setdefault("callix_bookings_" + w, r["bookings_" + w])
    return r


VERIFIED = {"_stamp": "a" * 64, "health": 100,
            "freshness": {"spend": "verified", "bookings": "verified", "cash": "verified", "meta_status": "verified"}}


def run(date, sets=(), ads=(), pending=False, **kw):
    """Rules on verified, agreeing data (AH-TRUTH passes); pass health/freshness/_stamp/callix to test the gate."""
    return ah.decide(dict({"date": date.isoformat(), "sets": [agree(r) for r in sets], "ads": [agree(r) for r in ads],
                           "pending_card": pending, **VERIFIED,
                           "tracker": {"spend_7d": 1000, "bookings_7d": 4}, "callix": {"spend_7d": 1000,
                           "unique_bookers_7d": 4}}, **kw))


class Volume(unittest.TestCase):
    """AH-VOLUME (Andy 19 Dec: "always optimize for total output volume, not % vanity metrics")."""

    @given(st.one_of(st.none(), st.integers(0, 80000)), st.one_of(st.none(), st.integers(0, 80)), st.integers(0, 100))
    def test_volume_block_and_stuck_on_cash(self, cash, showed, bookings):
        import datetime as _dt
        tracker = {"spend_7d": 1000, "bookings_7d": bookings, **({} if cash is None else {"cash_7d": cash})}
        v = run(_dt.date(2026, 12, 16), tracker=tracker,
                callix={"spend_7d": 1000, "unique_bookers_7d": bookings}, showed_7d=showed,
                volume_history=[1000.0, 2000.0])
        self.assertEqual(v["volume"]["cash_7d"], cash)
        self.assertEqual(v["volume"]["showed_7d"], showed)
        self.assertEqual(v["volume"]["bookings_7d"], bookings)
        self.assertIn("cpbc_7d", v["account"])  # context stays
        self.assertEqual(any("cash_7d missed" in r for r in v["research_required"]),
                         cash is not None and cash < swarm.CASH_GOAL_7D)  # no reading = not judged
        for k, val in (("cash_7d", cash), ("showed_7d", showed)):
            self.assertEqual(any(f"no {k} in the ads inputs" in f for f in v["flags"]), val is None)

    def test_low_cpbc_is_not_the_grade(self):
        """CPBC under goal with little cash still has the head behind (stuck on cash)."""
        import datetime as _dt
        v = run(_dt.date(2026, 12, 16), tracker={"spend_7d": 1000, "bookings_7d": 10, "cash_7d": 0},
                callix={"spend_7d": 1000, "unique_bookers_7d": 10}, volume_history=[0.0, 0.0])
        self.assertLessEqual(v["account"]["cpbc_7d"], 250)
        self.assertTrue(any("cash_7d missed" in r for r in v["research_required"]))


class Kills(unittest.TestCase):
    @given(days, money, st.sampled_from(["14d", "life"]))
    def test_700_zero_always_pauses(self, d, spend, window):
        r = {"id": "1", "spend_" + window: 700 + spend, "bookings_" + window: 0}
        v = run(d, ads=[r])
        self.assertEqual([(b["rule"], b["action"]) for b in v["breaches"] + v["handoff"]
                          if b["id"] == "1" and b["rule"] == "AH-R5-700"][0][1].split()[0], "pause")

    @given(days, st.floats(min_value=0, max_value=699.99), count)
    def test_under_700_no_zero_kill(self, d, spend, bk):
        v = run(d, ads=[{"id": "1", "spend_14d": spend, "bookings_14d": bk}])
        self.assertFalse([b for b in v["breaches"] if b["rule"] == "AH-R5-700"])

    @given(days, st.integers(4, 40))
    def test_quality_kill(self, d, held):
        v = run(d, ads=[{"id": "1", "spend_14d": 100, "bookings_14d": 5, "held_calls": held, "qualified": 0}])
        self.assertIn("AH-R5-QUALITY", [b["rule"] for b in v["breaches"] + v["handoff"]])

    @given(st.floats(min_value=1500, max_value=20000), st.integers(1, 40))
    def test_test_over_cap_pauses_unless_extension(self, spend, bk):
        res = ah.judge_test({"spend_life": spend, "bookings_life": bk, "five_k_shows": 0})
        if 3 <= bk <= 4 and spend <= ah.TEST_EXTENSION:
            self.assertEqual(res[1], "extend")
        elif spend / bk > ah.CAP:
            self.assertEqual(res[1], "pause")
        else:
            self.assertTrue(res is None or res[1] != "pause")

    @given(st.floats(min_value=0, max_value=1499.99), st.integers(0, 4))
    def test_test_not_judged_early(self, spend, bk):
        self.assertIsNone(ah.judge_test({"spend_life": spend, "bookings_life": bk}))

    @given(st.integers(0, 4), st.floats(min_value=577, max_value=3000))
    def test_scale_step_down_then_off(self, reads, c):
        s = {"id": "9", "role": "scale", "spend_14d": c * 10, "bookings_14d": 10, "reads_over": reads}
        v = run(dt.date(2026, 12, 15), sets=[s])
        acts = [b["action"] for b in v["breaches"] + v["handoff"] if b["rule"] == "AH-R5-SCALE"]
        self.assertEqual(acts, ["pause"] if reads + 1 >= 3 else ["step_down_20"])


class Gates(unittest.TestCase):
    @settings(max_examples=200)
    @given(days, st.lists(row, max_size=6), st.lists(row, max_size=6), st.booleans())
    def test_card_only_off_change_day_with_breach(self, d, sets, ads, pending):
        v = run(d, sets, ads, pending)
        self.assertEqual(v["card_allowed"], bool(v["breaches"]) and d.weekday() not in (0, 3) and not pending)
        if v["card_allowed"]:
            self.assertEqual(set(v["card"]["targets"]), {b["id"] for b in v["breaches"]})
            self.assertIsNone(ah.gate(v, "card", []))
            self.assertIsNone(ah.gate(v, "pause", v["card"]["targets"][:1]))
        else:
            self.assertIsNone(v["card"])
            self.assertIsNotNone(ah.gate(v, "pause", ["1"]))
        self.assertIsNotNone(ah.gate(v, "budget", []))
        self.assertTrue(all(b["action"] == "pause" for b in v["breaches"]))
        self.assertEqual(v["account"]["headline_source"], "tracker")

    @given(days, st.lists(row, min_size=1, max_size=6))
    def test_pause_never_outside_targets(self, d, ads):
        v = run(d, ads=ads)
        if v["card_allowed"]:
            self.assertIsNotNone(ah.gate(v, "pause", v["card"]["targets"] + ["999"]))

    @given(days)
    def test_r10_window(self, d):
        v = run(d, sets=[{"id": "5", "role": "test", "spend_life": 100, "bookings_life": 1}])
        self.assertEqual(any(h["rule"] == "AH-R10" for h in v["handoff"]),
                         dt.date(2026, 12, 14) <= d <= dt.date(2027, 1, 1))


class Verify(unittest.TestCase):
    @given(st.floats(min_value=100, max_value=20000), st.floats(min_value=0, max_value=0.5))
    def test_spend_gap_flag(self, spend, g):
        v = run(dt.date(2026, 12, 15), tracker={"spend_7d": spend, "bookings_7d": 10},
                callix={"spend_7d": spend * (1 + g), "unique_bookers_7d": 10})
        self.assertEqual(any(f.startswith("AH-VERIFY-SPEND10") for f in v["flags"]), ah.gap(spend, spend * (1 + g)) > 0.10)
        self.assertEqual(v["account"]["cpbc_7d"], round(spend / 10, 2))  # headline stays the tracker

    @given(st.integers(1, 60), st.integers(0, 60))
    def test_unknown_share(self, total, unknown):
        unknown = min(unknown, total)
        v = run(dt.date(2026, 12, 15), tracker={"spend_7d": 1000, "bookings_7d": total, "unknown_bookings_7d": unknown})
        self.assertEqual(any(f.startswith("AH-VERIFY-UNKNOWN20") for f in v["flags"]), unknown / total > 0.20)

    @given(st.lists(st.integers(0, 15), min_size=3, max_size=3))
    def test_leads_alarm(self, leads):
        v = run(dt.date(2026, 12, 15), leads_daily=leads)
        self.assertEqual(any(f.startswith("AH-ALARM-LEADS") for f in v["flags"]), sum(n < 5 for n in leads) >= 2)

    @given(days, st.lists(st.integers(0, 15), min_size=3, max_size=8), st.booleans(), st.booleans(), st.booleans())
    def test_leads_alarm_card_whatever_the_hold(self, d, leads, pending_alarm, pending, blocked):
        """AH-ALARM-LEADS (Andy 15 Dec): the alarm is its own card on any day, under AH-TRUTH, R10 or a pending pause
        card; it hands the change day a diagnose line and is never a Meta change."""
        kw = {"leads_daily": leads, "alarm_pending": pending_alarm}
        if blocked:
            kw["health"] = 10
        v = run(d, pending=pending, **kw)
        last3, prior = leads[-3:], leads[-6:-3]
        low = sum(n < 5 for n in last3) >= 2
        drop = len(prior) == 3 and sum(prior) > 0 and sum(last3) < 0.5 * sum(prior)
        fired = low or drop
        self.assertEqual(any(f.startswith("AH-ALARM-LEADS") for f in v["flags"]), fired)
        self.assertEqual(any(h["rule"].startswith("AH-ALARM-LEADS") and h["action"] == "diagnose" for h in v["handoff"]),
                         fired)
        self.assertEqual(bool(v["alarm_card"]), fired and not pending_alarm)
        self.assertEqual(ah.gate(v, "alarm", []) is None, fired and not pending_alarm)
        if v["alarm_card"]:
            self.assertEqual(v["alarm_card"]["question"], ah.ALARM_QUESTION)
            self.assertNotIn("targets", v["alarm_card"])

    def test_15_dec_leads_now_card(self):
        v = run(dt.date(2026, 12, 15), leads_daily=[5, 3, 1])
        self.assertTrue(v["alarm_card"])
        v = run(dt.date(2026, 12, 13), leads_daily=[20, 18, 22, 9, 8, 7])  # halved from a high base, never under 5
        self.assertEqual(v["alarm_card"]["rule"], "AH-ALARM-LEADS-DROP")

    def test_missing_callix_is_flagged(self):
        v = ah.decide({"date": "2026-12-15", "tracker": {"spend_7d": 1, "bookings_7d": 1}})
        self.assertTrue(any(f.startswith("AH-VERIFY-MISSING") for f in v["flags"]))

    def test_dry_run_14_dec_numbers(self):
        v = run(dt.date(2026, 12, 15), tracker={"spend_7d": 11075.88, "bookings_7d": 38, "unknown_bookings_7d": 10,
                                               "cash_7d": 0},
                callix={"spend_7d": 12260.63, "unique_bookers_7d": 42, "cash_7d": 11500, "unlinked_payments": 1})
        names = {f.split(":")[0] for f in v["flags"]}
        self.assertEqual(names - {"AH-DATA-UNVERIFIED", "AH-VOLUME"}, {"AH-VERIFY-SPEND10", "AH-VERIFY-CASH", "AH-VERIFY-UNKNOWN20"})
        self.assertEqual(v["account"]["cpbc_7d"], 291.47)


if __name__ == "__main__":
    unittest.main()


class Offense(unittest.TestCase):
    """AH-SCALE-UP, AH-RANK, AH-TEST-VELOCITY, AH-R7-5K (independent review 14 Dec: the head must scale winners and
    keep tests moving, not only kill)."""

    @given(days, st.floats(min_value=0, max_value=250), st.integers(10, 40), st.integers(1, 5))
    def test_winner_gets_scale_up_never_pause(self, d, c, bk, shows):
        r = {"id": "7", "spend_14d": c * bk, "bookings_14d": bk, "spend_life": c * bk, "bookings_life": bk,
             "five_k_shows_14d": shows, "role": "scale"}
        v = run(d, sets=[r])
        acts = [(b["rule"], b["action"]) for b in v["breaches"] + v["handoff"] if b["id"] == "7"]
        if swarm.in_no_raise(d):  # SW-ACT-SCALE: no raise steps in the Christmas ~50% cut window
            self.assertNotIn(("AH-SCALE-UP", "raise_30"), acts)
            self.assertFalse([a for a in acts if a[1] == "pause"])
        else:  # SW-ACT-SCALE: +30% step every run while it holds (massive action, Andy 14 Dec)
            self.assertIn(("AH-SCALE-UP", "raise_30"), acts)
        self.assertNotIn("7", v.get("card", None) and v["card"]["targets"] or [])

    @given(days, st.floats(min_value=250.01, max_value=2000), st.integers(0, 40))
    def test_no_scale_up_over_target(self, d, c, bk):
        r = {"id": "8", "spend_14d": c * max(bk, 1), "bookings_14d": bk, "five_k_shows_14d": 3, "role": "scale"}
        v = run(d, sets=[r])
        self.assertFalse([b for b in v["handoff"] if b["rule"] == "AH-SCALE-UP"])

    def test_raise_read_failure_holds_and_flags(self):
        """AH-SCALE-BLOCKED-READ (review 14 Dec): when the builder could not read Meta budget changes, a proven set gets no
        step and the verdict says why; with the read OK it steps."""
        r = {"id": "7", "spend_14d": 2000, "bookings_14d": 10, "five_k_shows_14d": 1, "role": "scale", "last_raise_read": False}
        v = run(dt.date(2026, 12, 15), sets=[r])
        self.assertFalse([b for b in v["handoff"] if b["rule"] == "AH-SCALE-UP"])
        self.assertTrue(any(f.startswith("AH-SCALE-BLOCKED-READ") for f in v["flags"]))
        v = run(dt.date(2026, 12, 15), sets=[dict(r, last_raise_read=True)])
        self.assertTrue([b for b in v["handoff"] if b["rule"] == "AH-SCALE-UP"])
        self.assertFalse(any(f.startswith("AH-SCALE-BLOCKED-READ") for f in v["flags"]))

    def test_ranking_by_cash_roas(self):
        sets = [{"id": "1", "spend_14d": 1000, "bookings_14d": 2, "cash_14d": 500},
                {"id": "2", "spend_14d": 1000, "bookings_14d": 2, "cash_14d": 4000, "five_k_shows_14d": 2}]
        v = run(dt.date(2026, 12, 15), sets=sets)
        self.assertEqual([r["id"] for r in v["ranking"]], ["2", "1"])
        self.assertEqual(v["ranking"][0]["cost_per_5k_show"], 500)

    def test_test_velocity(self):
        v = run(dt.date(2027, 1, 5), tests_launched_7d=1)
        self.assertEqual([b["action"] for b in v["handoff"] if b["rule"] == "AH-TEST-VELOCITY"], ["test_pack"])
        v = run(dt.date(2026, 12, 15), tests_launched_7d=1)
        self.assertEqual([b["action"] for b in v["handoff"] if b["rule"] == "AH-TEST-VELOCITY"], ["ask"])
        self.assertFalse([b for b in run(dt.date(2027, 1, 5), tests_launched_7d=6)["handoff"]
                          if b["rule"] == "AH-TEST-VELOCITY"])

    def test_five_bookings_no_5k_show_is_flagged(self):
        r = {"id": "9", "spend_life": 1200, "bookings_life": 5, "five_k_shows": 0, "role": "test"}
        v = run(dt.date(2027, 1, 5), sets=[r])
        self.assertEqual([(b["rule"], b["action"]) for b in v["handoff"] if b["id"] == "9"], [("AH-R7-5K", "ask")])

    def test_cash_reconcile_flag(self):
        v = run(dt.date(2026, 12, 15), tracker={"spend_7d": 1000, "bookings_7d": 4, "cash_mtd": 0, "spend_mtd": 5000},
                callix={"spend_7d": 1000, "unique_bookers_7d": 4, "cash_mtd": 11500})
        self.assertTrue(any(f.startswith("AH-CASH-RECONCILE") for f in v["flags"]))
        self.assertEqual(v["roas"]["cash"]["cash"], 11500)

    def test_backend_cash_shown_not_counted(self):
        """DH-MONTHCASH (Andy 14 Dec): Dec $18K month cash (DFY closed in Dec); $12,091 backend shown apart."""
        v = run(dt.date(2026, 12, 15), tracker={"spend_7d": 1000, "bookings_7d": 4, "cash_mtd": 18000, "spend_mtd": 19921.72},
                callix={"spend_7d": 1000, "unique_bookers_7d": 4, "cash_mtd": 18000, "backend_cash_mtd": 12091})
        self.assertEqual((v["roas"]["cash"]["cash"], v["roas"]["roas_mtd"], v["roas"]["backend_cash_mtd"]), (18000, 0.9, 12091))
        self.assertFalse(any(f.startswith("AH-CASH-RECONCILE") for f in v["flags"]))


class AutoPause(unittest.TestCase):
    """AH-AUTO-700 (Andy 14 Dec 01:52Z standing rule): verified $700/0 pauses run without a card; any failed check
    sends the breach to the normal card."""

    def row(self, **kw):
        r = {"id": "5", "spend_14d": 820.0, "bookings_14d": 0, "meta_read": "2026-12-15", "meta_status": "ACTIVE",
             "callix_bookings_14d": 0, "url_tags_ok": True}
        r.update(kw)
        return r

    def go(self, date, ads, **kw):
        kw.setdefault("tracker", {"spend_7d": 1000, "bookings_7d": 4, "synced_hours_ago": 2})
        kw.setdefault("unknown_traced", True)
        kw.setdefault("_stamp", "a" * 64)
        kw.setdefault("freshness", {"spend": "verified", "bookings": "verified", "cash": "conflict",
                                    "meta_status": "verified"})
        return run(date, ads=ads, **kw)

    def test_all_checks_pass_auto(self):
        v = self.go(dt.date(2026, 12, 15), [self.row()])
        self.assertEqual([a["id"] for a in v["auto_pause"]], ["5"])
        self.assertIn("long", v["auto_pause"][0]["projection"])
        self.assertFalse(v["breaches"])

    @given(st.sampled_from([{"meta_read": "2026-12-14"}, {"meta_status": "PAUSED"}, {"url_tags_ok": None},
                            {"unknown_matches": 1}]))
    def test_any_failed_check_goes_to_card(self, bad):
        v = self.go(dt.date(2026, 12, 15), [self.row(**bad)])
        self.assertFalse(v["auto_pause"])
        self.assertEqual([b["id"] for b in v["breaches"]], ["5"])
        self.assertTrue(v["breaches"][0]["auto_blocked"])

    @given(st.sampled_from([None, 1, 3]))
    def test_callix_disagrees_is_held_not_carded(self, cx):
        """AH-TRUTH / TG-ROW: tracker 0 but Callix has bookings (or no count) = no pause, no card; held for Data."""
        v = self.go(dt.date(2026, 12, 15), [self.row(callix_bookings_14d=cx)])
        self.assertFalse(v["auto_pause"] or v["breaches"] or v["card"])
        self.assertEqual([h["id"] for h in v["held"]], ["5"])

    def test_attribution_and_freshness_block(self):
        d = dt.date(2026, 12, 15)
        self.assertFalse(self.go(d, [self.row()], callix={})["auto_pause"])
        self.assertFalse(self.go(d, [self.row()], tracker={"spend_7d": 1000, "bookings_7d": 4, "unknown_bookings_7d": 2,
                                                         "synced_hours_ago": 2})["auto_pause"])
        self.assertFalse(self.go(d, [self.row()], tracker={"spend_7d": 1000, "bookings_7d": 4,
                                                         "synced_hours_ago": 30})["auto_pause"])
        self.assertFalse(self.go(d, [self.row()], unknown_traced=False)["auto_pause"])
        self.assertFalse(self.go(d, [self.row()], exceptions=["5"])["auto_pause"])

    @given(st.sampled_from(["spend", "bookings", "meta_status"]), st.sampled_from(["stale", "missing", "conflict"]))
    def test_unstamped_or_stale_inputs_never_auto_pause(self, key, state):
        """AH-DATA: no auto-pause unless the inputs are the builder's stamped record and fresh."""
        d = dt.date(2026, 12, 15)
        v = self.go(d, [self.row()], _stamp=None)
        self.assertFalse(v["auto_pause"])
        self.assertTrue(any(f.startswith("AH-DATA-UNVERIFIED") for f in v["flags"]))
        fresh = {"spend": "verified", "bookings": "verified", "meta_status": "verified", key: state}
        v = self.go(d, [self.row()], freshness=fresh)
        self.assertFalse(v["auto_pause"])
        self.assertFalse(v["breaches"] or v["card"])  # AH-TRUTH (TG-FRESH): unverified inputs never card either
        self.assertEqual([h["id"] for h in v["held"]], ["5"])

    def test_verdict_carries_stamp(self):
        self.assertEqual(self.go(dt.date(2026, 12, 15), [self.row()])["inputs_stamp"], "a" * 64)

    def test_change_days_included(self):
        self.assertTrue(self.go(dt.date(2026, 12, 14), [self.row(meta_read="2026-12-14")])["auto_pause"])

    def test_fatigue_swap_allowed_in_r10(self):
        ad = {"id": "6", "role": "scale", "frequency_7d": 3.4, "spend_14d": 300, "bookings_14d": 2, "bookings_30d": 4}
        v = run(dt.date(2026, 12, 16), ads=[ad])
        self.assertEqual([(b["rule"], b["action"]) for b in v["handoff"] if b["id"] == "6"], [("AH-FATIGUE", "fatigue_swap")])
        ad2 = {"id": "7", "role": "scale", "cpbc_7d": 450, "cpbc_30d": 250, "bookings_30d": 6}
        self.assertTrue([b for b in run(dt.date(2026, 12, 16), ads=[ad2])["handoff"] if b["rule"] == "AH-FATIGUE"])
        # Review 14 Dec: no Callix 30d count = fatigue is judged on nothing it can check, so it is held (no 14d fallback)
        v = run(dt.date(2026, 12, 16), ads=[{k: x for k, x in ad.items() if k != "bookings_30d"}])
        self.assertFalse([b for b in v["handoff"] if b["id"] == "6"])
        self.assertEqual([h["rule"] for h in v["held"] if h["id"] == "6"], ["AH-FATIGUE"])


class BookId(unittest.TestCase):
    """AH-DATA-BOOKID (audit 14 Dec): no id-level move when tracker and Callix disagree on that id's bookings."""
    TONIGHT = [  # 14 Dec record: (name, role, spend_14d, spend_life, tracker bk14, Callix bk14)
        ("SCALE | US broad", "scale", 8066.64, 8066.64, 8, 33), ("GEO-US09R", "test", 3612.42, 3612.42, 5, 16),
        ("GEO-CA10", "test", 1567.89, 1567.89, 1, 9), ("US09R R1", "test", 2447.4, 2447.4, 4, 14)]

    def test_tonights_four_held(self):
        sets = [{"id": str(i), "name": n, "role": r, "spend_14d": s, "spend_life": sl, "bookings_14d": b,
                 "bookings_life": b, "callix_bookings_14d": c, "reads_over": 2}
                for i, (n, r, s, sl, b, c) in enumerate(self.TONIGHT)]
        v = run(dt.date(2026, 12, 15), sets=sets)
        self.assertEqual(v["breaches"], [])
        self.assertFalse(v["card_allowed"])
        self.assertEqual(sorted(c["id"] for c in v["book_conflicts"]), ["0", "1", "2", "3"])
        self.assertFalse(any(h["action"] in ("pause", "step_down_20", "raise_20") for h in v["handoff"]))
        self.assertTrue(any(f.startswith("AH-DATA-BOOKID") for f in v["flags"]))

    @given(st.floats(min_value=500, max_value=1e5), st.integers(0, 50), st.integers(0, 50))
    def test_no_move_on_conflicted_id(self, spend, bk, cx):
        r = {"id": "9", "role": "test", "spend_14d": spend, "spend_life": spend, "bookings_14d": bk,
             "bookings_life": bk, "callix_bookings_14d": cx}
        v = run(dt.date(2026, 12, 15), sets=[r])
        conflicted = (cx >= 3 and bk < 0.7 * cx) or (cx - bk > 2)
        moves = [b for b in v["breaches"] + v["handoff"] if b["id"] == "9" and b["rule"] not in ("AH-R10", "AH-DATA-BOOKID")]
        if conflicted:
            self.assertEqual(moves, [])
        self.assertEqual(ah.book_conflict(r), conflicted)


class MassiveActionScale(unittest.TestCase):
    """SW-ACT-SCALE on real data (audit 14 Dec): the 13 Dec replay record has tracker vs Callix bookings 3-4x apart and no
    $5K+ show source, so no +30% raise may come out of it; the blocked offense is said out loud."""

    def test_13_dec_replay_no_raise(self):
        import json
        fx = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "swarm",
                          "ads-2026-12-13-carded.json")
        v = ah.decide(json.load(open(fx)))
        self.assertFalse([h for h in v["handoff"] if h.get("action") == "raise_30"])

    def test_blocked_without_5k_source(self):
        r = {"id": "9", "spend_14d": 2000.0, "bookings_14d": 10, "spend_life": 2000.0, "bookings_life": 10, "role": "scale"}
        v = run(dt.date(2026, 12, 15), sets=[r])
        self.assertTrue(any(f.startswith("AH-SCALE-BLOCKED-5K") for f in v["flags"]))
        self.assertFalse([h for h in v["handoff"] if h.get("action") == "raise_30"])

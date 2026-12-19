"""Property tests for the agent swarm (house-rules/scripts/swarm.py, show_head.py; Andy 14 Dec 2026).
Rule ids: SW-ACT-MIN, SW-ACT-NONE, SW-ACT-SCALE, SW-ACT-DRAFT, SW-JOINT, SW-CARD, SW-KPI, SW-ROAS, SW-STUCK, SH-RATE, SH-SET, SH-UNKNOWN, SH-ANDY, SH-PM.
"""
import datetime as dt
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
import show_head  # noqa: E402
import swarm  # noqa: E402

cpbc = st.one_of(st.none(), st.floats(min_value=0, max_value=2000, allow_nan=False))
rate = st.one_of(st.none(), st.floats(min_value=0, max_value=1, allow_nan=False))
DAY = dt.date(2026, 12, 15)
outcome = st.sampled_from(["showed", "noshow", "cancelled", "", "closer_miss", "rescheduled", None])
call = st.fixed_dictionaries({"call_date": st.integers(1, 20).map(lambda d: (DAY - dt.timedelta(days=d)).isoformat()),
                              "outcome": outcome, "set": st.sampled_from(["SCALE", "USPLQ-A", "GEO-CA10", None])})


class Joint(unittest.TestCase):
    @given(st.one_of(st.none(), st.integers(0, 120)), cpbc, rate)
    def test_joint_ok_on_showed_calls_whatever_the_rates(self, n, c, r):
        """SW-VOLKPI (Andy 19 Dec): the joint goal is showed calls; CPBC and show rate are context only."""
        ok = n is not None and n >= swarm.SHOWED_GOAL_7D
        self.assertEqual(swarm.joint_ok(n), ok)
        self.assertEqual(swarm.joint_card("2026-12-15", n, c, r) is None, ok)

    @given(st.lists(st.sampled_from(["a", "b", "c"]), max_size=6), st.lists(st.sampled_from(["a", "b", "c"]), max_size=3))
    def test_one_open_card_per_key(self, wanted, open_):
        cards = swarm.new_cards([{"key": k} for k in wanted], [f"[Ads→Show] {k}: x" for k in open_])
        keys = [c["key"] for c in cards]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertFalse(set(keys) & set(open_))
        self.assertEqual(set(keys), set(wanted) - set(open_))


class Roas(unittest.TestCase):
    @given(st.floats(min_value=0, max_value=1e6), st.floats(min_value=1, max_value=1e6))
    def test_roas_behind_and_gap(self, cash, spend):
        r = swarm.roas_status(cash, spend)
        self.assertEqual(r["behind"], cash / spend < 3.0)
        self.assertAlmostEqual(r["cash_needed_for_3x"], round(max(0.0, 3 * spend - cash), 2), places=2)

    def test_14_dec_baseline(self):
        self.assertEqual(swarm.roas_status(18000, 19921.72)["roas_mtd"], 0.9)


class Stuck(unittest.TestCase):
    @given(st.lists(st.floats(min_value=0, max_value=1000), max_size=6))
    def test_three_misses_means_research(self, hist):
        # SW-VOLKPI: the Ads main KPI is cash in 7 days (more is better), goal CASH_GOAL_7D.
        missed = len(hist) >= 3 and all(v < swarm.CASH_GOAL_7D for v in hist[-3:])
        self.assertEqual(bool(swarm.stuck("ads-head", hist)), missed)

    @given(st.floats(0, 1), st.floats(0, 1), st.integers(0, 20))
    def test_change_that_did_not_work(self, before, after, age):
        c = {"date": (DAY - dt.timedelta(days=age)).isoformat(), "before": before, "after": after}
        r = swarm.stuck("show-head", [], [c], DAY.isoformat())
        self.assertEqual(bool(r), age >= swarm.CHANGE_FLOOR_DAYS["show-head"] and not after > before)

    @given(st.lists(st.floats(min_value=0, max_value=1000), max_size=6), st.floats(min_value=0, max_value=1000))
    def test_current_run_counts_as_newest(self, hist, now):
        # SW-STUCK-NOW: this run's KPI is the newest of the last 3 runs.
        allv = hist + [now]
        missed = len(allv) >= 3 and all(v < swarm.CASH_GOAL_7D for v in allv[-3:])
        self.assertEqual(bool(swarm.stuck("ads-head", hist, current=now)), missed)

    def test_17_dec_ads_cpbc_met_today(self):
        # SW-VOLKPI (19 Dec): CPBC under goal no longer clears the flag; cash on pace does.
        self.assertTrue(swarm.stuck("ads-head", [14500.0, 9000.0], current=12000.0))
        self.assertFalse(swarm.stuck("ads-head", [14500.0, 9000.0], current=swarm.CASH_GOAL_7D))

    def test_no_move(self):
        self.assertTrue(swarm.stuck("show-head", [], has_move=False))

    def test_every_head_has_main_kpi(self):
        for head, k in swarm.KPIS.items():
            self.assertTrue(k, head)
        self.assertEqual(swarm.KPIS["ads-head"]["cpbc"], (250.0, False))
        self.assertEqual(swarm.KPIS["show-head"]["show_rate"], (0.60, True))

    def test_show_and_close_main_kpis_are_totals(self):
        """SW-VOLKPI (Andy 19 Dec): the main (first) KPI of Show and Close is a count or cash, never a rate."""
        self.assertEqual(next(iter(swarm.KPIS["show-head"])), "showed_7d")
        self.assertEqual(next(iter(swarm.KPIS["close-head"])), "cash_30d")
        self.assertEqual(next(iter(swarm.KPIS["ads-head"])), "cash_7d")
        for head, fields in swarm.VOLUME_FIELDS.items():
            self.assertEqual(next(iter(swarm.KPIS[head])), fields[0].split(".")[-1])
            for f in fields:
                self.assertNotIn("rate", f)
                self.assertNotIn("cpbc", f)


class ShowHead(unittest.TestCase):
    @settings(max_examples=150)
    @given(st.lists(call, max_size=40), cpbc, st.booleans())
    def test_verdict(self, calls, c, pending):
        v = show_head.decide({"date": DAY.isoformat(), "calls": calls, "ads_cpbc_7d": c, "pending_card": pending,
                              "health": 100, "_stamp": "a" * 64,
                              "freshness": {"spend": "verified", "bookings": "verified", "meta_status": "verified"}})
        last7 = [x for x in calls if DAY - dt.timedelta(days=7) <= dt.date.fromisoformat(x["call_date"]) < DAY]
        s = sum(x["outcome"] in ("showed", "closer_miss") for x in last7)
        n = sum(x["outcome"] in ("noshow", "cancelled", "rescheduled") for x in last7)  # SR-2: cancels count as no-shows
        self.assertEqual(v["show_rate_7d"], None if s + n == 0 else round(s / (s + n), 4))
        self.assertEqual(v["card_allowed"], v["show_rate_7d"] is not None and s / (s + n) < 0.60 and s + n >= show_head.ANDY_MIN_DECIDED
                         and not pending and v["unknown_share_14d"] <= 0.20)  # SH-TRUTH
        self.assertEqual(any(k["key"].startswith("joint-") for k in v["hq_cards"]),
                         not swarm.joint_ok(v["showed_7d"])
                         and v["unknown_share_14d"] <= 0.20)  # review 14 Dec: the joint card is held on untrusted data
        for k in v["hq_cards"]:
            if k["key"].startswith("show-"):
                st_ = v["per_set_14d"][k["key"].split("-", 1)[1].rsplit("-2026", 1)[0]]
                self.assertTrue(st_["decided"] >= show_head.SET_MIN_DECIDED and st_["show_rate"] < 0.5)

    @settings(max_examples=150)
    @given(st.lists(call, max_size=40), st.one_of(st.none(), st.floats(0, 50000)))
    def test_volume_fields(self, calls, cash):
        """SH-VOLUME: showed_7d counts showed calls in the 7 days, cash_7d passes through, missing cash is flagged."""
        inp = {"date": DAY.isoformat(), "calls": calls}
        if cash is not None:
            inp["cash_7d"] = cash
        v = show_head.decide(inp)
        last7 = [x for x in calls if DAY - dt.timedelta(days=7) <= dt.date.fromisoformat(x["call_date"]) < DAY]
        self.assertEqual(v["showed_7d"], sum(x["outcome"] in ("showed", "closer_miss") for x in last7))
        self.assertEqual(v["cash_7d"], cash)
        self.assertEqual(any("no cash_7d" in f for f in v["flags"]), cash is None)
        self.assertEqual(any(f.startswith("SH-VOLUME:") and "goal" in f for f in v["flags"]),
                         v["showed_7d"] < swarm.SHOWED_GOAL_7D)

    def test_stuck_judges_showed_calls_not_rate(self):
        """Show rate 100% on 3 calls is still stuck: the goal is showed calls."""
        calls = [{"call_date": (DAY - dt.timedelta(days=k)).isoformat(), "outcome": "showed", "set": "SCALE"}
                 for k in (1, 2, 3)]
        v = show_head.decide({"date": DAY.isoformat(), "calls": calls})
        self.assertEqual(v["show_rate_7d"], 1.0)
        self.assertTrue(any("showed_7d missed" in r for r in v["research_required"]))

    def test_min_sample(self):
        """SW-SAMPLE (Andy 19 Dec, item 19): no card to Andy and no per-set card under 30 decided calls, however bad
        the rate; at 30 the card is allowed."""
        self.assertEqual(show_head.ANDY_MIN_DECIDED, 30)
        self.assertEqual(show_head.SET_MIN_DECIDED, 30)
        base = {"date": DAY.isoformat(), "health": 100, "_stamp": "a" * 64,
                "freshness": {"spend": "verified", "bookings": "verified", "meta_status": "verified"}}
        for n, allowed in ((29, False), (30, True)):
            calls = [{"call_date": (DAY - dt.timedelta(days=1 + i % 6)).isoformat(), "outcome": "noshow", "set": "SCALE"}
                     for i in range(n)]
            v = show_head.decide(dict(base, calls=calls))
            self.assertEqual(v["card_allowed"], allowed)
            self.assertEqual(any(k["key"].startswith("show-SCALE") for k in v["hq_cards"]), allowed)

    def test_change_verdict_floors(self):
        """SW-SAMPLE verdict tier (Jeremy 19 Dec): a show/close change is not judged before 14 days or under 60 calls."""
        ch = [{"date": "2026-12-01", "before": 0.5, "after": 0.4}]
        self.assertFalse(swarm.stuck("show-head", [], ch, "2026-12-10"))  # 9 days: under the 14-day floor
        self.assertTrue(swarm.stuck("show-head", [], ch, "2026-12-15"))
        self.assertFalse(swarm.stuck("show-head", [], [dict(ch[0], n_after=59)], "2026-12-15"))
        self.assertTrue(swarm.stuck("close-head", [], [dict(ch[0], n_after=60)], "2026-12-15"))
        self.assertEqual(swarm.MIN_SAMPLE["close_closer_calls"], 30)
        self.assertEqual(swarm.MIN_SAMPLE["close_decider_lost"], 30)

    def test_scale_needs_ten_bookings_and_seven_days(self):
        row = {"bookings_14d": 9, "spend_14d": 1800.0, "five_k_shows_14d": 1}
        self.assertIsNone(swarm.scale_step(row, "2026-12-15"))
        self.assertIsNotNone(swarm.scale_step(dict(row, bookings_14d=10, spend_14d=2000.0), "2026-12-15"))
        self.assertIsNone(swarm.scale_step(dict(row, bookings_14d=10, spend_14d=2000.0, age_days=6), "2026-12-15"))

    def test_unknown_never_noshow(self):
        calls = [{"call_date": "2026-12-14", "outcome": "", "set": "SCALE"}] * 5
        v = show_head.decide({"date": DAY.isoformat(), "calls": calls})
        self.assertIsNone(v["show_rate_7d"])
        self.assertTrue(any(f.startswith("SH-UNKNOWN") for f in v["flags"]))


pm_call = st.fixed_dictionaries({
    "lead": st.sampled_from(["A", "B", "C"]), "outcome": st.sampled_from(show_head.PM_OUTCOMES),
    "set": st.sampled_from(["SCALE", "USPLQ-A", "brought_back", "unknown"]),
    "booked_hours_ahead": st.floats(min_value=0, max_value=200, allow_nan=False),
    "replied_after_booking": st.booleans(), "reminders": st.sampled_from(show_head.PM_REMINDERS),
    "cause_code": st.sampled_from(show_head.PM_CAUSES),
    "cancel_source": st.sampled_from(sorted(show_head.PM_CANCEL_SOURCES)),
    "cause": st.just("why it happened, in a sentence"), "evidence": st.just("Calendly abc; GHL def")})


class PostMortem(unittest.TestCase):
    """SH-PM (Andy 15 Dec 2026): daily showed vs no-show post-mortem, why, by ad set; a team click on a cancel the lead
    asked for is a lead cancel."""

    @settings(max_examples=150)
    @given(st.lists(pm_call, min_size=1, max_size=15))
    def test_complete_rows_pass_and_counts_add_up(self, calls):
        pm = {"day": "2026-12-14", "calls": calls}
        self.assertEqual(show_head.pm_problems(pm, "2026-12-14"), [])
        s = show_head.pm_summary(pm)
        self.assertEqual(sum(s["counts"].values()), len(calls))
        n_s, n_n, n_x = (sum(c["outcome"] == o for c in calls) for o in ("showed", "no-show", "cancelled"))
        self.assertEqual(s["show_rate"], None if n_s + n_n + n_x == 0 else round(n_s / (n_s + n_n + n_x), 4))
        for split in ("by_set", "by_lead_time", "by_reply", "by_cause"):  # every decided call lands in exactly one group
            self.assertEqual(sum(g["showed"] + g["no-show"] + g["cancelled"] for g in s[split].values()), n_s + n_n + n_x)
        lead = sum(c["outcome"] == "cancelled" and show_head.PM_CANCEL_SOURCES[c["cancel_source"]] == "lead" for c in calls)
        self.assertEqual(s["cancels_by_owner"], {"lead": lead, "ours": n_x - lead})
        silent = [c for c in calls if c["outcome"] == "no-show" and not c["replied_after_booking"]]
        self.assertEqual(any(f.startswith("SH-PM-SILENT") for f in s["flags"]), bool(silent))

    @given(st.lists(pm_call, min_size=1, max_size=8), st.sampled_from(
        ["outcome", "set", "booked_hours_ahead", "replied_after_booking", "reminders", "evidence"]), st.data())
    def test_missing_field_fails(self, calls, field, data):
        i = data.draw(st.integers(0, len(calls) - 1))
        calls = [dict(c) for c in calls]
        calls[i].pop(field)
        self.assertTrue(show_head.pm_problems({"day": "2026-12-14", "calls": calls}))

    def test_miss_needs_cause_and_cancel_needs_source(self):
        row = {"lead": "A", "outcome": "cancelled", "set": "SCALE", "booked_hours_ahead": 30, "replied_after_booking": True,
               "reminders": "all_delivered", "evidence": "Calendly x", "cause_code": "lead_asked",
               "cause": "lead texted he had a family event"}
        self.assertIn("cancel_source", " ".join(show_head.pm_problems({"day": "2026-12-14", "calls": [row]})))
        row["cancel_source"] = "lead_conflict"
        self.assertEqual(show_head.pm_problems({"day": "2026-12-14", "calls": [row]}), [])
        self.assertEqual(show_head.pm_summary({"calls": [row]})["cancels_by_owner"], {"lead": 1, "ours": 0})
        row["cause"] = "x"
        self.assertTrue(show_head.pm_problems({"day": "2026-12-14", "calls": [row]}))
        self.assertTrue(show_head.pm_problems({"day": "2026-12-13", "calls": [row]}, "2026-12-14"))
        self.assertTrue(show_head.pm_problems({"day": "2026-12-14", "calls": []}))
        self.assertEqual(show_head.pm_problems({"day": "2026-12-14", "calls": [], "none_reason": "Sunday, no calls"}), [])

    def test_verdict_asks_for_yesterday(self):
        v = show_head.decide({"date": DAY.isoformat(), "calls": []})
        self.assertTrue(v["postmortem_required"])
        self.assertEqual(v["postmortem_day"], "2026-12-14")
        self.assertTrue(v["postmortem_path"].endswith("/2026-12-15/postmortem.json"))


if __name__ == "__main__":
    unittest.main()


class Letter(unittest.TestCase):
    """SW-ONBOARD / SW-LETTER (Andy 14 Dec 2026: new heads audit like a new C-suite; monthly CEO letter whose mood
    follows the numbers)."""

    @given(st.floats(0, 10), st.integers(0, 12), st.integers(1, 12))
    @settings(max_examples=300)
    def test_mood_follows_numbers(self, roas, hit, total):
        hit = min(hit, total)
        m = swarm.mood(roas, hit, total)
        if roas < swarm.ROAS_GOAL / 2 or hit / total < 0.4:
            self.assertEqual(m, "distressed")
        elif roas >= swarm.ROAS_GOAL and hit / total >= 0.7:
            self.assertEqual(m, "proud")
        else:
            self.assertEqual(m, "concerned")

    def test_current_month_is_distressed(self):
        # 14 Dec 2026 tracker: cash $18,000 / spend $19,921.72 = 0.90x
        self.assertEqual(swarm.mood(0.90, 3, 10), "distressed")

    def test_lint_sections_sources_and_mood(self):
        body = "".join(f"## {n}\nWe spent 19,922 and got 18,000 back this month, a real miss.\n" for n in swarm.LETTER_SECTIONS)
        probs = swarm.lint("letter", body)
        self.assertTrue(any("2+ sources" in p for p in probs) and any("Mood" in p for p in probs))
        ok = "Mood: concerned\n" + body.replace("## Verified against\nWe", "## Verified against\ntracker + Callix: We")
        self.assertEqual(swarm.lint("letter", ok, "concerned"), [])
        self.assertTrue(swarm.lint("letter", ok, "proud"))
        onb = "".join(f"## {n}\nMeta and GHL agree: 38 bookings, CPBC 291 for the week\n" for n in swarm.ONBOARD_SECTIONS)
        self.assertEqual(swarm.lint("onboarding", onb), [])
        self.assertTrue(swarm.lint("onboarding", onb.replace("## Fixes ranked", "## Other")))

    def test_onboarding_flag(self):
        def missing(p):
            raise OSError
        self.assertTrue(swarm.onboarding("ads-head", read=missing)["onboarding_required"])
        self.assertTrue(swarm.onboarding("ads-head", read=lambda p: "## Results so far\nstub\n")["onboarding_required"])
        good = "".join(f"## {n}\nMeta and GHL agree: 38 bookings, CPBC 291 for the week\n" for n in swarm.ONBOARD_SECTIONS)
        self.assertFalse(swarm.onboarding("show-head", read=lambda p: good)["onboarding_required"])
        self.assertTrue(swarm.lint("onboarding", good.replace("38 bookings, CPBC 291", "lots")))


class Cash(unittest.TestCase):
    """SW-CASH: north-star cash is reconciled across tracker, Callix, Whop/Stripe."""

    @given(st.floats(0, 1e6), st.one_of(st.none(), st.floats(0, 1e6)), st.one_of(st.none(), st.floats(0, 1e6)))
    @settings(max_examples=300)
    def test_never_below_tracker_and_flags_big_gaps(self, tr, cx, ot):
        r = swarm.cash_mtd(tr, cx, ot)
        self.assertGreaterEqual(r["cash"], round(tr, 2) - 0.01)
        top = max(x for x in (tr, cx, ot) if x is not None)
        low = min(x for x in (cx, ot) if x is not None) if (cx, ot) != (None, None) else tr
        self.assertEqual(r["reconcile"], top > tr * 1.10 + 1e-9 or low < tr * 0.90 - 1e-9)  # both directions (14 Dec)

    def test_dec14_gap(self):
        r = swarm.cash_mtd(0.0, 11500.0)
        self.assertTrue(r["reconcile"])
        self.assertEqual((r["cash"], r["source"]), (11500.0, "callix"))


class Projection(unittest.TestCase):
    """SW-PROJECT (Andy 14 Dec: projections with reasoning for every move)."""

    def test_move_line(self):
        self.assertTrue(swarm.move_line_ok("projection: CPBC short 291 -> 300 long 240 by 13 Jan because new ads learn first"))
        self.assertFalse(swarm.move_line_ok("projection: CPBC 291 -> 260 by 21 Dec because the two worst sets are off"))
        self.assertFalse(swarm.move_line_ok("2026-12-15 · Ads · no move"))  # SW-ACT-NONE
        self.assertTrue(swarm.move_line_ok("2026-12-15 · Ads · data fix: link the $6K unlinked payment"))
        self.assertFalse(swarm.move_line_ok("paused 2 ads"))
        self.assertFalse(swarm.move_line_ok("projection: better soon because"))

    @given(st.floats(100, 20000), st.integers(1, 60))
    def test_raise_projection_is_discounted(self, spend, bk):
        p = swarm.projection("raise_20", {"spend_14d": spend, "bookings_14d": bk})
        self.assertIn("worse than plan", p["because"])
        cpbc = float(p["short"].split("~$")[1].split()[0].replace(",", ""))
        self.assertTrue(p["long"])
        self.assertAlmostEqual(cpbc, round(spend / bk * swarm.CALIBRATION), delta=1)

    def test_letter_has_projection_section(self):
        self.assertIn("Projections vs actuals", swarm.LETTER_SECTIONS)


    def test_stuck_waits_for_horizon(self):
        ch = [{"date": "2026-12-01", "before": 291, "after": 300, "horizon_days": 21}]
        self.assertFalse(swarm.stuck("ads-head", [], ch, "2026-12-15"))
        self.assertTrue(swarm.stuck("ads-head", [], ch, "2026-12-23"))


class Volume(unittest.TestCase):
    """SW-VOLUME (Andy 19 Dec 2026: "always optimize for total output volume, not % vanity metrics";
    "less calls at higher close rate does not always equal higher cash"). Cause: 18 Dec Show head projected
    confirm-or-release as a 36% -> 45-55% show-rate lift."""

    vol = st.fixed_dictionaries({"cash": st.integers(0, 100000), "showed": st.integers(0, 200),
                                 "bookings": st.integers(0, 400)})
    rates = st.fixed_dictionaries({"show_rate": st.floats(0, 1), "close_rate": st.floats(0, 1),
                                   "cpbc": st.floats(1, 5000)})

    @given(vol, vol, rates, rates)
    def test_rates_never_change_the_verdict(self, a, b, ra, rb):
        self.assertEqual(swarm.volume_verdict({**a, **ra}, {**b, **rb}), swarm.volume_verdict(a, b))

    @given(vol, vol)
    def test_one_cash_window_never_decides(self, a, b):
        """SW-CASH2 (Jeremy 19 Dec): with one cash window, showed calls (the leading indicator) decide."""
        v = swarm.volume_verdict(a, b)
        if b["showed"] != a["showed"]:
            self.assertEqual(v, "better" if b["showed"] > a["showed"] else "worse")

    @given(vol, vol, st.integers(0, 100000), st.integers(0, 100000))
    def test_cash_decides_when_two_windows_agree(self, a, b, a2, b2):
        v = swarm.volume_verdict(dict(a, cash_2=a2), dict(b, cash_2=b2))
        if b["cash"] != a["cash"] and b2 != a2 and (b["cash"] > a["cash"]) == (b2 > a2):
            self.assertEqual(v, "better" if b["cash"] > a["cash"] else "worse")
        elif b["showed"] != a["showed"]:
            self.assertEqual(v, "better" if b["showed"] > a["showed"] else "worse")

    def test_fewer_calls_higher_close_less_cash_is_worse(self):
        before = {"cash": 30000, "showed": 40, "close_rate": 0.10}
        after = {"cash": 24000, "showed": 20, "close_rate": 0.20}
        self.assertEqual(swarm.volume_verdict(before, after), "worse")

    def test_projection_lines(self):
        self.assertIsNotNone(swarm.volume_problem(
            "projection: show rate short 36% -> 45-55% long 55% because confirm-or-release cuts silent bookers"))
        self.assertIsNotNone(swarm.volume_problem(  # the 18 Dec case with totals written but flat
            "projection: show rate short 36% -> 50% long 55%, showed calls 14 -> 14/week, cash $12K -> $12K "
            "because we release silent bookers"))
        self.assertIsNone(swarm.volume_problem(
            "projection: show rate short 36% -> 50%, showed calls +3/week, cash $12K -> $12K because we release "
            "silent bookers and refill the slots"))
        self.assertIsNone(swarm.volume_problem(
            "projection: close rate short 10% -> 14%, 14 showed calls/week, cash $12K -> $15K because we filter out "
            "sub-5K leads"))
        self.assertIsNone(swarm.volume_problem("projection: bookings/week short +2 long +8 because +20% budget"))
        self.assertIsNone(swarm.volume_problem("2026-12-15 · Ads · data fix: link the $6K unlinked payment"))

    def test_stuck_judges_changes_on_totals(self):
        ch = [{"date": "2026-12-01", "before": 0.40, "after": 0.55,
               "volume_before": {"cash": 20000, "showed": 30}, "volume_after": {"cash": 15000, "showed": 22}}]
        self.assertTrue(any("cash or showed" in r for r in swarm.stuck("show-head", [], ch, today="2026-12-19")))
        ch[0]["volume_after"] = {"cash": 26000, "showed": 30}  # one cash window up, calls flat: not proven (SW-CASH2)
        self.assertTrue(swarm.stuck("show-head", [], ch, today="2026-12-19"))
        ch[0]["volume_before"]["cash_2"], ch[0]["volume_after"]["cash_2"] = 18000, 25000  # two windows agree
        self.assertFalse(swarm.stuck("show-head", [], ch, today="2026-12-19"))


class MassiveAction(unittest.TestCase):
    """SW-ACT (Andy 14 Dec 03:47Z: "massive action grant cardone hormozi style ... find what works and then double down
    and again and again and again"; drafts to #marketing-team + Asana as a doc link)."""

    @given(st.sampled_from(sorted(swarm.MIN_MOVES)), st.lists(st.text(min_size=1, max_size=30), max_size=6))
    def test_moves_never_short(self, head, own):
        moves = swarm.next_moves(head, {"handoff": [{"ask": o} for o in own]})
        self.assertGreaterEqual(len(moves), min(swarm.MIN_MOVES[head], len(set(own)) + len(swarm.LEVERS[head])))
        for o in own:
            if o.strip():
                self.assertIn(o, moves)  # the verdict's own moves are never dropped for levers

    @given(st.lists(st.text(min_size=3, max_size=30), min_size=1, max_size=4))
    def test_data_first_leads(self, fixes):
        moves = swarm.next_moves("ads-head", {"data_first": {"do_now": fixes}, "handoff": [{"ask": "raise SCALE"}]})
        self.assertEqual(moves[:len([f for f in fixes if f.strip()])], [f for f in fixes if f.strip()])

    def test_run_card_moves(self):
        ok = "CPBC $291.\nNext moves:\n1. Propose +30% on S2 for the change day\n2. Two 2 Jan concepts from TD01\n3. Swap list for the tired SCALE ads"
        self.assertIsNone(swarm.moves_problem("ads-head", ok))
        self.assertIn("SW-ACT-MIN", swarm.moves_problem("ads-head", "Nothing to do today."))
        self.assertIn("SW-ACT-MIN", swarm.moves_problem("ads-head", "Next moves:\n1. Watch S2 one more day"))
        self.assertIsNone(swarm.moves_problem("ads-head", "Next moves:\n1. Re-pull Callix spend for 13 Dec",
                                              {"data_first": {"do_now": ["re-pull Callix spend"]}}))

    @given(st.integers(10, 60), st.floats(0, 250), st.integers(1, 5), st.one_of(st.none(), st.floats(0, 2000)),
           st.dates(min_value=dt.date(2026, 12, 1), max_value=dt.date(2027, 1, 31)))
    def test_scale_step(self, bk, c14, shows, c3, day):
        step = swarm.scale_step({"bookings_14d": bk, "spend_14d": c14 * bk, "five_k_shows_14d": shows, "cpbc_3d": c3},
                                day, 1000.0)
        holds = c3 is None or c3 <= swarm.CPBC_GOAL
        xmas = dt.date(2026, 12, 23) <= day <= dt.date(2027, 1, 1)
        self.assertEqual(step is not None, holds and not xmas)
        if step:
            self.assertEqual(step["step"], 0.30)
            self.assertLessEqual(step["new_budget"], 1000.0 * 1.3 + 1e-6)  # never over the house cap

    @given(st.integers(0, 9), st.floats(251, 3000))
    def test_no_step_for_unproven(self, bk, c14):
        self.assertIsNone(swarm.scale_step({"bookings_14d": bk, "spend_14d": 100.0 * bk, "five_k_shows_14d": 1}, DAY))
        self.assertIsNone(swarm.scale_step({"bookings_14d": 9, "spend_14d": c14 * 9, "five_k_shows_14d": 1}, DAY))
        self.assertIsNone(swarm.scale_step({"bookings_14d": 9, "spend_14d": 900.0, "five_k_shows_14d": 0}, DAY))

    def test_draft_post(self):
        good = "Drafts to approve, nothing sent: https://docs.google.com/document/d/x Card: https://app.asana.com/0/1/2"
        self.assertTrue(swarm.draft_post_ok(good))
        self.assertTrue(swarm.draft_post_ok(good.replace("docs.google.com/document/d/x", "claude.ai/artifact/abc")))
        self.assertFalse(swarm.draft_post_ok("Drafts: https://app.asana.com/0/1/2"))  # no doc link
        self.assertFalse(swarm.draft_post_ok("Drafts: https://docs.google.com/document/d/x"))  # no HQ card
        self.assertFalse(swarm.draft_post_ok(good + " <@&123456>"))  # no pings
        self.assertFalse(swarm.draft_post_ok(good + " lead jane@example.com"))  # no lead details
        self.assertFalse(swarm.draft_post_ok(good + " call 704-555-0199"))

    def test_letter_grades_shots_on_goal(self):
        self.assertIn("Shots on goal", swarm.LETTER_SECTIONS)

    def test_no_stacked_raises(self):
        """Audit 14 Dec: one +30% step per 24h from the last applied raise (two hand-offs can't stack to +69%)."""
        row = {"bookings_14d": 10, "spend_14d": 2000.0, "five_k_shows_14d": 1}
        self.assertIsNotNone(swarm.scale_step(row, DAY))
        self.assertIsNone(swarm.scale_step(dict(row, last_raise_date=DAY.isoformat()), DAY))
        self.assertIsNotNone(swarm.scale_step(dict(row, last_raise_date=(DAY - dt.timedelta(days=1)).isoformat()), DAY))

    def test_holds_and_data_fixes_are_moves(self):
        self.assertTrue(swarm.move_line_ok("2026-12-15 · Ads · HOLD 120252453499850295 (truth gate)"))
        self.assertTrue(swarm.move_line_ok("2026-12-15 · Ads · fix data: tracker vs Callix bookings 3x apart on SCALE"))


# SW-READ (Slite usage audit 14 Dec 2026, Andy picked "All fixes F1-F8")
@given(st.sampled_from(sorted(swarm.MUST_READ)), st.lists(st.sampled_from(
    sorted({p for v in swarm.MUST_READ.values() for p in v} | set(swarm.MEMORY.values()))), max_size=12))
def test_sw_read_missing_is_must_read_minus_read(seat, read):
    need = swarm.must_read(seat)
    assert swarm.missing_reads(seat, read) == [p for p in need if p not in read]
    if seat in swarm.MEMORY:
        assert need[:2] == [swarm.MEMORY[seat], swarm.MEMORY["shared"]]
    assert len(need) == len(set(need))


@given(st.sampled_from(sorted(swarm.MUST_READ)), st.integers(0, 10), st.integers(0, 10), st.integers(0, 3), st.booleans())
def test_sw_read_score_bounds(seat, moves, cited, refailed, kb):
    full = swarm.slite_use_score(swarm.must_read(seat), seat, moves, min(cited, moves), refailed, kb)
    none = swarm.slite_use_score([], seat, moves, min(cited, moves), refailed, kb)
    assert 0 <= none <= full <= 10
    assert abs(full - none - 4) <= 0.1  # must-reads are worth 4 of 10 (score rounds to 0.1)


def test_sw_read_every_head_seat_has_pages():
    for key, seat in swarm.MUST_READ_KEYS.items():
        assert swarm.MUST_READ[seat]

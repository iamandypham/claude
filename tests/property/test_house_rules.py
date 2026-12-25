"""Property tests for fixes that were memory rules until now (.claude/skills/house-rules/scripts/).
Rule ids match the module docstrings: OFFER-FACT, GUARANTEE-IMAGE-ONLY, LEAD-VOICE, REPORT, F-041 exclusions,
CPBC-ALL, BANDS, KILL, RANK, SETS, PLAN-MIN, SHOW, ET-ONLY, REVIEW-WINDOW, FOLLOWUP-48H, REBOOK-7D.
"""
import datetime as dt
import math
import os
import sys
import unittest

from hypothesis import assume, example, given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
import ads_math  # noqa: E402
import copy_rules  # noqa: E402
import outreach  # noqa: E402
import times  # noqa: E402

FILLER = ["we", "help", "trading", "discord", "owners", "grow", "their", "community", "with", "organic", "content",
          "funnels", "and", "email", "follow", "up", "your", "members", "get", "results", "today", "book", "a", "call"]
filler = st.lists(st.sampled_from(FILLER), max_size=12).map(" ".join)
case = st.sampled_from([str.lower, str.upper, str.title, lambda s: s])
spaced = lambda s: st.sampled_from([" ", "  ", "\n"]).map(lambda sep: sep.join(s.split()))


# ---------- copy ----------
class OfferFacts(unittest.TestCase):
    BAD = ["you film", "you trade and film", "we script", "we script every recording", "write your ads",
           "we write your ads", "you'll film"]
    ADS_DENIALS = ["we don't run ads", "we do not run ads", "we never run paid ads", "we don't write or run your ads",
                   "we don't write ads, and we don't run ads", "we won't run your ads", "it runs on organic. no ad budget.", "no ad spend needed"]

    @settings(max_examples=300)
    @given(filler, filler, st.sampled_from(BAD), case, st.sampled_from(["text", "image"]))
    def test_banned_offer_claims_flagged(self, pre, post, bad, c, field):
        """OFFER-FACT (F-040): any case, any place, text or image."""
        t = " ".join(x for x in (pre, c(bad), post) if x)
        self.assertTrue(any(p.startswith("OFFER-FACT") for p in copy_rules.ad_problems(t, field)), t)

    @settings(max_examples=200)
    @given(filler, st.sampled_from(["we do not write your ads", "we never script", "we don't write your ads"]), case)
    def test_negated_offer_facts_allowed(self, pre, good, c):
        """The true statement of the offer must stay usable."""
        t = (pre + " " + c(good)).strip()
        self.assertFalse([p for p in copy_rules.ad_problems(t, "image") if p.startswith("OFFER-FACT")], t)

    @settings(max_examples=300)
    @given(filler, filler, st.sampled_from(ADS_DENIALS), case, st.sampled_from(["text", "image"]))
    def test_ads_denial_flagged(self, pre, post, bad, c, field):
        """OFFER-ADS (Andy 19 Dec: "yes, we do run ads"): denying it is wrong, in ads and in lead texts."""
        t = " ".join(x for x in (pre, c(bad), post) if x)
        self.assertTrue(any(p.startswith("OFFER-ADS") for p in copy_rules.ad_problems(t, field)), t)
        self.assertTrue(any(p.startswith("OFFER-ADS") for p in copy_rules.lead_followup_problems(t.lower())), t)

    @settings(max_examples=200)
    @given(filler, st.sampled_from(["we run ads", "we run your ads", "we run paid ads too", "run your ads"]), case)
    def test_running_ads_allowed(self, pre, good, c):
        """OFFER-ADS: saying we run ads is true now, so it passes."""
        t = (pre + " " + c(good)).strip()
        self.assertFalse([p for p in copy_rules.ad_problems(t, "text") if p.startswith(("OFFER-FACT", "OFFER-ADS"))], t)

    @settings(max_examples=200)
    @given(filler)
    def test_clean_filler_passes(self, t):
        self.assertEqual(copy_rules.ad_problems(t, "text"), [])

    @settings(max_examples=200)
    @given(filler, st.sampled_from(["GUARANTEED", "guarantee", "or you don't pay", "money-back"]), case)
    def test_guarantee_image_only(self, pre, g, c):
        """GUARANTEE-IMAGE-ONLY (27 Nov): flagged in post text, allowed on the image."""
        t = (pre + " " + c(g)).strip()
        self.assertTrue(any(p.startswith("GUARANTEE") for p in copy_rules.ad_problems(t, "text")))
        self.assertFalse(any(p.startswith("GUARANTEE") for p in copy_rules.ad_problems(t, "image")))


class LeadVoice(unittest.TestCase):
    NAMED_PROOF = "you actually remind me of this one guy we worked with. his name is {n}. he's doing over $40k now."

    @settings(max_examples=200)
    @given(filler.filter(bool))
    def test_any_capital_flagged(self, t):
        """LEAD-VOICE (rule 166): all lowercase."""
        self.assertEqual(copy_rules.lead_followup_problems(t), [])
        self.assertIn("LEAD-VOICE: not all lowercase", copy_rules.lead_followup_problems(t[0].upper() + t[1:]))

    @settings(max_examples=300)
    @given(filler, filler, st.sampled_from(["sorry", "apologies", "that's on us", "the call should have gone better", "my bad",
                                            "you were going to pay", "send the wire", "the contract", "attorney",
                                            "$10k per month", "15k a month", "20k/mo", "guaranteed", "we don't run ads",
                                            "this one guy we worked with", "[CHECK amount]"]))
    def test_banned_lead_lines(self, pre, post, bad):
        t = " ".join(x for x in (pre, bad, post) if x).lower()
        self.assertTrue(copy_rules.lead_followup_problems(t), t)

    @settings(max_examples=100)
    @given(st.sampled_from(["alex", "sam", "jordan", "casey"]), filler)
    def test_named_proof_allowed(self, n, post):
        """Andy 4 Dec: 'one guy' is fine when the next words name him."""
        t = (self.NAMED_PROOF.format(n=n) + " " + post).strip()
        self.assertEqual(copy_rules.lead_followup_problems(t), [])


class Reports(unittest.TestCase):
    @settings(max_examples=200)
    @given(st.integers(0, 23), st.integers(0, 59), st.sampled_from(["UTC", "utc", "GMT", "Z"]), filler)
    def test_utc_flagged(self, h, m, z, pre):
        """ET-ONLY (F-002)."""
        t = ("%s at %02d:%02d%s" % (pre, h, m, ("" if z == "Z" else " ") + z)).strip()
        self.assertTrue(any("UTC" in p for p in copy_rules.report_problems(t)), t)

    @settings(max_examples=200)
    @given(st.integers(1_767_225_600_000, 1_830_297_600_000))
    def test_et_label_passes_report_rules(self, ms):
        lab = times.et_label(ms)
        self.assertTrue(lab.endswith(" ET"))
        self.assertEqual(copy_rules.report_problems("Runs " + lab), [])

    @settings(max_examples=100)
    @given(st.integers(0, 9), st.integers(0, 9), st.integers(0, 9), st.integers(1, 12), st.integers(1, 28))
    def test_score_codes_not_dates(self, a, b, c, mo, d):
        self.assertTrue(copy_rules.report_problems("score %d/%d/%d" % (a, b, c)))
        self.assertEqual(copy_rules.report_problems("on %d/%d/2026" % (mo, d)), [])

    @settings(max_examples=100)
    @given(st.integers(1, 10 ** 9))
    def test_private_fathom_links(self, n):
        t = "recording: https://fathom.video/calls/%d" % n
        self.assertTrue(copy_rules.report_problems(t, outsider=True))
        self.assertEqual(copy_rules.report_problems(t.replace("/calls/", "/share/"), outsider=True), [])


# ---------- outreach exclusion ----------
emails = st.from_regex(r"[a-z]{3,8}[0-9]{0,2}@(gmail|yahoo|icloud)\.com", fullmatch=True)
phones = st.from_regex(r"[2-9][0-9]{9}", fullmatch=True)
names = st.tuples(st.sampled_from(["alex", "sam", "jordan", "casey", "riley", "morgan"]),
                  st.sampled_from(["smith", "garcia", "brown", "jones", "lee"])).map(" ".join)
TODAY = dt.date(2026, 12, 5)


def variant(kind, v, style):
    if kind == "email":
        return [v, v.upper(), "  " + v + " ", v.title()][style % 4]
    if kind == "phone":
        return [v, "+1" + v, "(%s) %s-%s" % (v[:3], v[3:6], v[6:]), "1-%s-%s-%s" % (v[:3], v[3:6], v[6:])][style % 4]
    return [v, v.upper(), v.title(), "  " + v.replace(" ", "   ")][style % 4]


contact = st.fixed_dictionaries({"email": emails, "phone": phones, "name": names, "tags": st.just([]), "dnd": st.just(False),
                                 "stage": st.just("open"), "appointments": st.just([])})


# Written out, not read from outreach.py, so a tag dropped there fails here.
NEVER_MESSAGE = ["unsubscribed", "reactivation-do-not-send", "blast-suppress", "suppress-optout-dnd", "suppress-negative-reply",
                 "do-not-contact", "bf-gmail-stop", "jay-remove-from-blasts", "blast-exclude-hiring", "setter-dq",
                 "customer-dfy", "closed-dfy", "customer-lt", "blast-exclude-customer"]


class Exclusion(unittest.TestCase):
    def test_no_tag_was_dropped(self):
        for tag in NEVER_MESSAGE:
            self.assertTrue(outreach.exclusion_reasons({"tags": [tag]}, outreach.buyer_index([]), TODAY), tag)

    @settings(max_examples=300)
    @given(contact, st.sampled_from(NEVER_MESSAGE), case, st.lists(st.sampled_from(["lead", "optin"])))
    def test_any_suppression_or_customer_tag_excludes(self, c, tag, cs, other):
        """F-041: every GHL suppression tag and customer tag, any case, among other tags."""
        c["tags"] = other + [cs(tag)]
        self.assertTrue(outreach.exclusion_reasons(c, outreach.buyer_index([]), TODAY))

    @settings(max_examples=100)
    @given(contact)
    def test_dnd_and_won_exclude(self, c):
        self.assertEqual(outreach.exclusion_reasons(c, outreach.buyer_index([]), TODAY), [])
        self.assertTrue(outreach.exclusion_reasons(dict(c, dnd=True), outreach.buyer_index([]), TODAY))
        self.assertTrue(outreach.exclusion_reasons(dict(c, stage="Won"), outreach.buyer_index([]), TODAY))

    @settings(max_examples=300)
    @given(contact, st.sampled_from(["email", "phone", "name"]), st.integers(0, 3), st.integers(0, 3))
    def test_buyer_matched_by_any_one_key_any_format(self, c, key, s1, s2):
        """Rule 167: buyers matched by email, phone and name, whatever the formatting on either side."""
        buyer = {key: variant(key, c[key], s1)}
        probe = dict(c, **{key: variant(key, c[key], s2)})
        self.assertIn("buyer", outreach.exclusion_reasons(probe, outreach.buyer_index([buyer]), TODAY))

    @settings(max_examples=200)
    @given(contact, st.integers(-30, 30))
    def test_booked_call_today_or_later_excludes(self, c, offset):
        """Never message anyone with a booked call."""
        c["appointments"] = [(TODAY + dt.timedelta(days=offset)).isoformat() + "T15:00:00Z"]
        self.assertEqual("has a booked call" in outreach.exclusion_reasons(c, outreach.buyer_index([]), TODAY), offset >= 0)

    @settings(max_examples=150)
    @given(st.lists(contact, max_size=8), st.lists(contact, max_size=4))
    def test_split_is_a_partition(self, cs, buyers):
        send, held = outreach.split(cs, buyers, TODAY)
        self.assertEqual(len(send) + len(held), len(cs))
        idx = outreach.buyer_index(buyers)
        for c in send:
            self.assertEqual(outreach.exclusion_reasons(c, idx, TODAY), [])

    @settings(max_examples=100)
    @given(contact, st.sampled_from(["alex", "sam"]))
    def test_first_name_alone_never_matches(self, c, first):
        self.assertNotIn("buyer", outreach.exclusion_reasons(dict(c, name=first), outreach.buyer_index([{"name": first}]), TODAY))

    @given(st.lists(contact, max_size=6), st.integers(0, 14), st.integers(0, 14))
    def test_ob1_check_needs_both_buyer_sources(self, cs, n_dash, n_pay):
        """OB1 (dreaming 259): the 21 Dec Christmas list was filtered on tags only, so 2 clients and a buyer got it."""
        buyers = [{"source": "cs_dashboard", "email": f"d{i}@c.com"} for i in range(n_dash)] + \
                 [{"source": "payments", "email": f"p{i}@c.com"} for i in range(n_pay)]
        now = dt.datetime(2026, 12, 23, 14, 0, tzinfo=dt.timezone.utc)
        if min(n_dash, n_pay) < outreach.MIN_BUYERS:
            with self.assertRaises(ValueError):
                outreach.check(cs, buyers, now)
            return
        r = outreach.check(cs, buyers, now)
        self.assertEqual(len(r["send"]) + len(r["held"]), len(cs))

    def test_ob1_check_holds_the_21_dec_people(self):
        buyers = [{"source": s, "email": f"{s}{i}@c.com"} for s in outreach.BUYER_SOURCES for i in range(10)]
        buyers.append({"source": "cs_dashboard", "name": "Client Person"})
        ok = {"id": "a", "email": "lead@x.com", "name": "New Lead", "tags": ["lead"], "dnd": False}
        r = outreach.check([ok, dict(ok, id="b", tags=["blast-exclude-hiring"]), dict(ok, id="c", name="client person"),
                            {"id": "d", "email": "e@x.com"}], buyers, dt.datetime(2026, 12, 23, 14, 0, tzinfo=dt.timezone.utc))
        self.assertEqual([p["id"] for p in r["send"]], ["a"])
        self.assertEqual([p["id"] for p in r["held"]], ["b", "c", "d"])


# ---------- ad math ----------
money = st.floats(0, 1e6, allow_nan=False)


class AdMath(unittest.TestCase):
    @settings(max_examples=300)
    @given(st.lists(st.tuples(money, st.integers(0, 50)), min_size=1, max_size=8))
    def test_cpbc_is_all_bookings_over_all_spend(self, parts):
        """CPBC-ALL (F-039): any split of the same spend and bookings gives the same account CPBC."""
        s, b = sum(p[0] for p in parts), sum(p[1] for p in parts)
        got = ads_math.account_cpbc(s, b)
        if b == 0:
            self.assertEqual(got, math.inf)
        else:
            self.assertAlmostEqual(got, s / b, places=6)
            self.assertLessEqual(got, max(ads_math.account_cpbc(*p) for p in parts) + 1e-6)

    @settings(max_examples=200)
    @example(299.99)
    @example(300.0)
    @example(454.0)
    @example(454.01)
    @given(st.floats(0, 5000, allow_nan=False))
    def test_bands(self, c):
        """BANDS: scale under $300, hold to break-even $454, over beyond."""
        want = "scale" if c < 300 else "hold" if c <= 454 else "over"
        self.assertEqual(ads_math.band(c), want)

    @settings(max_examples=200)
    @given(money, st.integers(0, 5), st.sampled_from([700.0, 1500.0]))
    def test_kill_line(self, spend, bk, line):
        self.assertEqual(ads_math.kill(spend, bk, line), bk == 0 and spend >= line)

    @settings(max_examples=200)
    @given(st.lists(st.fixed_dictionaries({"name": st.text(min_size=1, max_size=4), "spend": st.floats(1, 1e4), "bookings": st.integers(0, 30),
                                           "qualified_pct": st.floats(0, 1)}), min_size=2, max_size=8, unique_by=lambda s: s["name"]))
    def test_rank_ignores_qualified_pct(self, sets):
        """RANK: bookings first, then CPBC; qualified % never moves a set."""
        r = ads_math.rank_sets(sets)
        self.assertEqual([s["bookings"] for s in r], sorted((s["bookings"] for s in sets), reverse=True))
        shuffled = [dict(s, qualified_pct=1 - s["qualified_pct"]) for s in sets]
        self.assertEqual([s["name"] for s in ads_math.rank_sets(shuffled)], [s["name"] for s in r])

    @settings(max_examples=200)
    @example([{"effective_status": "ACTIVE", "spend_7d": 1.0}] * 5)
    @example([{"effective_status": "ACTIVE", "spend_7d": 1.0}] * 6)
    @given(st.lists(st.fixed_dictionaries({"effective_status": st.sampled_from(["ACTIVE", "PAUSED", "CAMPAIGN_PAUSED", "ADSET_PAUSED"]),
                                           "spend_7d": money}), max_size=12))
    def test_set_cap_counts_active_only(self, sets):
        """SETS: spend in the window never makes a paused set count."""
        n = sum(1 for s in sets if s["effective_status"] == "ACTIVE")
        self.assertEqual(len(ads_math.active_sets(sets)), n)
        self.assertEqual(ads_math.over_set_cap(sets), n > 5)

    @settings(max_examples=200)
    @given(st.lists(st.tuples(money, money).map(sorted).map(lambda t: {"min": t[0], "max": t[1]}), min_size=1, max_size=6))
    def test_plan_total_never_above_all_minimums(self, levers):
        """PLAN-MIN (F-027)."""
        self.assertAlmostEqual(ads_math.plan_total_at_minimum(levers), sum(l["min"] for l in levers))

    @settings(max_examples=300)
    @given(st.lists(st.sampled_from(["showed", "closer_miss", "our_miss", "noshow", "no_show", "cancelled", "rescheduled", "", None, "pending"]),
                    max_size=20))
    def test_show_rate(self, outcomes):
        """SHOW (SR-1 + SR-2, Andy 14 Dec "cancels count as no shows"): closer miss counts as showed; cancels and
        reschedules are in the denominator; unknowns are never counted."""
        r = ads_math.show_rate(outcomes)
        s = sum(o in ("showed", "closer_miss", "our_miss") for o in outcomes)
        n = sum(o in ("noshow", "no_show") for o in outcomes)
        x = sum(o in ("cancelled", "rescheduled") for o in outcomes)
        self.assertEqual(r, None if s + n + x == 0 else s / (s + n + x))
        self.assertEqual(ads_math.show_rate(outcomes + [None, "pending"]), r)
        self.assertEqual(ads_math.cancel_rate(outcomes), None if s + n + x == 0 else x / (s + n + x))

    def test_show_rate_dec13_basis(self):
        """SR-2 restated: 6-12 Dec calls 17 showed / 17 no-show / 20 cancelled = 31%, not the old 50%."""
        o = ["showed"] * 17 + ["no-show"] * 17 + ["cancelled"] * 20 + ["pending"] * 2
        self.assertAlmostEqual(ads_math.show_rate(o), 17 / 54)


# ---------- times ----------
class Windows(unittest.TestCase):
    @settings(max_examples=200)
    @given(st.dates(dt.date(2025, 1, 1), dt.date(2028, 1, 1)))
    def test_review_window(self, launch):
        """REVIEW-WINDOW: 7 full days, starting the day after launch."""
        a, b = times.review_window(launch)
        self.assertEqual((a - launch).days, 1)
        self.assertEqual((b - a).days, 6)

    @settings(max_examples=200)
    @example(0, 48 * 3600 * 1000)
    @example(0, 48 * 3600 * 1000 + 1)
    @given(st.integers(0, 10 ** 12), st.integers(0, 10 * 86400 * 1000))
    def test_followup_48h(self, end, gap):
        self.assertEqual(times.followup_stale(end, end + gap), gap > 48 * 3600 * 1000)

    @settings(max_examples=200)
    @example(dt.date(2026, 12, 1), 7)
    @example(dt.date(2026, 12, 1), 8)
    @given(st.dates(dt.date(2025, 1, 1), dt.date(2028, 1, 1)), st.integers(-3, 60))
    def test_rebook_7_days(self, prev, gap):
        """REBOOK-7D (F-006): 7 days, not the old 30."""
        assume(gap >= 0)
        self.assertEqual(times.is_rebooking(prev, prev + dt.timedelta(days=gap)), gap <= 7)


class RaiseCap(unittest.TestCase):
    @settings(max_examples=300)
    @given(st.integers(50, 5000), st.lists(st.floats(0, 0.5), min_size=1, max_size=4))
    def test_raises_in_one_day_stack_against_30pct(self, start, steps):
        """RAISE-CAP-30 (Andy 6 Dec): several raises in one day are judged together from the start-of-day budget."""
        b = float(start)
        for step in steps:
            b *= 1 + step
        self.assertEqual(ads_math.raise_ok(start, b), b <= start * 1.3 + 1e-9)
        self.assertTrue(ads_math.raise_ok(start, start * 1.3))
        self.assertFalse(ads_math.raise_ok(start, start * 1.3 + 1))


class MoreRules(unittest.TestCase):
    @settings(max_examples=200)
    @given(st.dictionaries(st.text(min_size=1, max_size=3), st.integers(0, 2000), min_size=1, max_size=6), st.data())
    def test_reallocate_keeps_total(self, before, data):
        """REALLOCATE: moving money between sets keeps the total; adding money does not."""
        names = list(before)
        a, b = data.draw(st.sampled_from(names)), data.draw(st.sampled_from(names))
        amt = data.draw(st.integers(0, before[a]))
        after = dict(before)
        after[a] -= amt
        after[b] += amt
        self.assertTrue(ads_math.reallocate_ok(before, after))
        self.assertFalse(ads_math.reallocate_ok(before, dict(before, **{a: before[a] + 1})))

    @settings(max_examples=200)
    @given(st.floats(0, 5000), st.floats(1, 20000), st.floats(1, 2000))
    def test_test_budget(self, t, total, goal):
        self.assertEqual(ads_math.test_budget_ok(t, total, goal), t <= 0.1 * total + 1e-9 and t < goal)

    @settings(max_examples=200)
    @example(15, 20)
    @example(15, 19)
    @example(14, 19)
    @example(2, 0)
    @example(3, 0)
    @given(st.integers(0, 200), st.integers(0, 200))
    def test_callix_gap(self, tracker, callix):
        """CALLIX-GAP (two-sided 14 Dec): tracker and Callix differ by over a quarter of the larger, 3+ bookings."""
        hi = max(tracker, callix)
        self.assertEqual(ads_math.callix_gap_flag(tracker, callix), hi >= 3 and abs(tracker - callix) > 0.25 * hi)
        self.assertEqual(ads_math.callix_gap_flag(tracker, callix), ads_math.callix_gap_flag(callix, tracker))

    @settings(max_examples=200)
    @given(st.text(alphabet="abcdefghij0123456789_.", max_size=30), st.text(alphabet="abcdefghij0123456789_.", max_size=30))
    def test_ad_driven(self, a, b):
        self.assertTrue(ads_math.ad_driven(a + "AdId" + b))
        assume("adid" not in (a + b).lower())
        self.assertFalse(ads_math.ad_driven(a + b))

    @settings(max_examples=200)
    @given(filler, filler, case)
    def test_email_discord_lowercase(self, pre, post, c):
        t = " ".join(x for x in (pre, c("discord"), post) if x)
        disc = [p for p in copy_rules.email_problems(t) if p.startswith("EMAIL-DISCORD")]
        self.assertEqual(bool(disc), c("discord") != "discord")

    @settings(max_examples=200)
    @given(filler, filler)
    def test_email_needs_sources_line(self, pre, post):
        """COPY-SOURCE (dreaming 227): an email draft without a Sources: line is flagged; with one it isn't."""
        t = " ".join(x for x in (pre, post) if x)
        assume(not copy_rules.SOURCES_LINE.search(t))
        self.assertTrue(any(p.startswith("COPY-SOURCE") for p in copy_rules.email_problems(t)))
        self.assertFalse(any(p.startswith("COPY-SOURCE")
                             for p in copy_rules.email_problems(t + "\nSources: What we teach, Reach")))

    @settings(max_examples=200)
    @given(st.sampled_from(["stop loss", "drawdown", "take profit", "margin call", "position sizing"]), filler)
    def test_trading_analogy_needs_check(self, term, pre):
        """ANALOGY (dreaming 227; Andy 14 Dec "stop loss is nothing like the example")."""
        t = pre + " your funnel has no " + term + "\nSources: x"
        self.assertTrue(any(p.startswith("ANALOGY") for p in copy_rules.email_problems(t)))
        self.assertFalse(any(p.startswith("ANALOGY")
                             for p in copy_rules.email_problems(t + "\nAnalogy check: same mechanism")))

    @settings(max_examples=100)
    @given(st.lists(st.sampled_from(list(copy_rules.SECTIONS)), min_size=2, max_size=6))
    def test_sequence_one_section_per_email(self, secs):
        """SEQ-REPEAT (dreaming 227; Andy 14 Dec "They shouldn't all have the same advice")."""
        t = "".join(f"## E{i + 1}\nTeaches: {s}\nSources: x\nbody\n" for i, s in enumerate(secs))
        rep = [p for p in copy_rules.sequence_problems(t) if "SEQ-REPEAT" in p]
        self.assertEqual(len(rep), len(secs) - len(set(secs)))

    @settings(max_examples=100)
    @given(st.sampled_from(["pro-rated refund", "refund", "a credit", "payout", "discount", "money back"]), filler)
    def test_contract_money_term_needs_source(self, term, pre):
        """CONTRACT-TERM (dreaming 230; Andy 13 Dec "No pro rated refund if we don't deliver wtf")."""
        t = pre + " 8.1 client gets " + term + " if we miss delivery."
        self.assertTrue(copy_rules.contract_problems(t))
        self.assertEqual(copy_rules.contract_problems(t + "\nTerm source: call 12 Dec 14:02, Louis"), [])

    @settings(max_examples=200)
    @given(filler, st.sampled_from(["VSO", "BSL", "HVPO", "HPCO", "HBCO"]), filler)
    def test_term_fixes_idempotent(self, pre, bad, post):
        t = " ".join(x for x in (pre, bad, post) if x)
        fixed = copy_rules.fix_terms(t)
        self.assertNotIn(bad, fixed.split())
        self.assertEqual(copy_rules.fix_terms(fixed), fixed)


class MessageVoice(unittest.TestCase):
    """192 / F-052: team and candidate notes carry no assignments or hype framing."""

    @given(st.sampled_from(["Homework: watch these.", "The catch is simple.", "come ready to prove it",
                            "Watch these before your next call.", "watch start to finish"]), case)
    def test_teacher_voice_flagged(self, line, c):
        self.assertTrue(copy_rules.message_problems(c(line)))

    def test_plain_note_passes(self):
        self.assertEqual(copy_rules.message_problems("Thanks for the note on your numbers. Speak to you tomorrow!"), [])


class ClientScriptSource(unittest.TestCase):
    """191 / G20a / F-051: a client ad script names its winner source ad on line 1."""

    @given(st.text(alphabet="abc xyz", min_size=1, max_size=30), case)
    def test_source_line_passes(self, name, c):
        assume(name.strip())
        self.assertEqual(copy_rules.client_script_problems("\n" + c("Source ad: ") + name + "\nHook..."), [])

    def test_missing_source_flagged(self):
        self.assertTrue(copy_rules.client_script_problems("Hook: are you a trader?\nSource ad: x"))


class ScriptCopy(unittest.TestCase):
    """SCRIPT (dreaming 185, 9 Dec; F-049): spoken scripts, one idea per sentence, no client ranking on camera."""

    @given(st.integers(min_value=26, max_value=60))
    def test_long_sentence_flagged(self, n):
        self.assertTrue(any(p.startswith("SCRIPT-LONG") for p in copy_rules.script_problems(" ".join(["word"] * n) + ".")))

    @given(st.lists(st.integers(min_value=1, max_value=25), min_size=1, max_size=6))
    def test_short_sentences_pass(self, ns):
        text = " ".join(" ".join(["word"] * n) + "." for n in ns)
        self.assertEqual(copy_rules.script_problems(text), [])

    @given(st.sampled_from(["Keyflow is the best example here.", "the client who did that part best",
                            "He did it best.", "our best client"]), case)
    def test_ranking_flagged(self, line, c):
        self.assertTrue(any(p.startswith("SCRIPT-RANKING") for p in copy_rules.script_problems(c(line))))

    def test_here_is_an_example_passes(self):
        self.assertEqual(copy_rules.script_problems("Here's an example. FiFi grew her community fast.\n[screen: FiFi proof]"), [])


class Financing(unittest.TestCase):
    """FINANCE-WITH-PRICE (dreaming 241, Andy 15 Dec): financing never in the same sentence as the price."""
    @given(st.sampled_from(["financing", "a payment plan", "installments", "Klarna"]),
           st.sampled_from(["$12,000", "12k", "the price", "the investment"]))
    def test_flagged_same_sentence(self, fin, price):
        line = f"It's {price} and we can do {fin} if needed."
        for f in (copy_rules.message_problems, copy_rules.script_problems, copy_rules.lead_followup_problems):
            self.assertTrue(any(p.startswith("FINANCE") for p in f(line)))

    def test_separate_sentences_pass(self):
        ok = "The investment is $12,000. If money comes up as the objection, offer a payment plan."
        self.assertEqual(copy_rules.financing_problems(ok), [])


class SpendAndChecks(unittest.TestCase):
    @settings(max_examples=200)
    @given(st.integers(50, 5000), st.integers(50, 5000))
    def test_spend_reply_shows_before_after(self, before, after):
        """SPEND-TOTAL-B9 (F-068): a budget reply passes only with a before -> after dollar total."""
        self.assertTrue(ads_math.spend_reply_ok(f"Account total ${before:,}/day -> ${after:,}/day.", True))
        self.assertFalse(ads_math.spend_reply_ok("Got it, holding at today's level, about $500/day.", True))
        self.assertTrue(ads_math.spend_reply_ok("No budget touched.", False))

    @settings(max_examples=200)
    @given(st.integers(50, 5000), st.integers(0, 2000))
    def test_hold_means_last_approved(self, approved, thread_raise):
        """SPEND-TOTAL-B9 (F-068): 'hold' = last total Andy approved, not one the thread raised since."""
        self.assertEqual(ads_math.hold_target(approved, approved + thread_raise), approved)

    def test_offer_instead_of_check(self):
        """SOR-CHECK-G92 (F-067): never end by offering a read a connected tool can do."""
        self.assertTrue(copy_rules.offers_own_check("34 showed. Want me to pull each showed call from Callix and tag it by lead source?"))
        self.assertFalse(copy_rules.offers_own_check("12 of 43 shows were Nathan sets, from Project Blue dials and Callix bookings."))
        self.assertFalse(copy_rules.offers_own_check("Want me to send it to Nathan?"))


if __name__ == "__main__":
    unittest.main()

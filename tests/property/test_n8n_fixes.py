"""Property tests for fixes that live in n8n Code nodes (script copies, redacted, in tests/fixtures/n8n/<id>.json).

  BbUcL7H2AYZJ4x4W  Nathan speed-to-lead texts   STL-RESCHED (no text on reschedules), STL-HOURS (8 AM-9 PM ET), STL-DEDUPE (30 min)
  Z5NleLuQPXqP7jm7  IG/FB comment auto-delete    KW-PROTECT (ManyChat keywords kept), HIDE-NEEDS-PERMISSION, DRY-RUN-NO-DELETE
  3a440u77x6M5moZd  Dynamic Calendly window      WINDOW-8 (smallest window with 8 slots, up to 7 days), KEEP-BASE-DATES
  4sFV0isV8GHMypzI  Daily Closers.io review      CIO-MONDAY (Mon covers Sat+Sun), CIO-DEDUPE (each call once, held 10+ min sales calls)
"""
import datetime as dt
import os
import sys
import unittest
from zoneinfo import ZoneInfo

from hypothesis import assume, given, settings, strategies as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import n8n_node  # noqa: E402

ET = ZoneInfo("America/New_York")
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")
needs_luxon = unittest.skipUnless(n8n_node.node_available() and n8n_node.luxon_available(),
                                  "luxon missing: npm install --prefix tests")
# 2026-2027 instants
instant = st.integers(1_767_225_600_000, 1_830_297_600_000)


def et_hour(ms):
    return dt.datetime.fromtimestamp(ms / 1000, ET).hour


# ---------- Nathan speed-to-lead texts ----------
STL = "BbUcL7H2AYZJ4x4W"
phone10 = st.from_regex(r"[2-9][0-9]{9}", fullmatch=True)


def fmt_phone(d, style):
    return [d, "1" + d, "+1" + d, "(%s) %s-%s" % (d[:3], d[3:6], d[6:]), "+1 %s.%s.%s" % (d[:3], d[3:6], d[6:])][style]


def stl(body, now_ms, static=None):
    r = n8n_node.run(n8n_node.code(STL, "Build Text"), input_items=[{"body": body}], now_ms=now_ms,
                     static=static if static is not None else {}, full=True)
    return r["out"][0], r["staticData"]


@needs_node
class NathanTexts(unittest.TestCase):
    @settings(max_examples=200, deadline=None)
    @given(instant, phone10, st.sampled_from([True, "true"]))
    def test_reschedule_never_texts(self, now, ph, flag):
        """STL-RESCHED: Andy 23 Nov 4:25 PM CT, no texts on call reschedules."""
        out, _ = stl({"kind": "booked", "isReschedule": flag, "phone": ph, "contactId": "c1", "name": "A"}, now)
        self.assertEqual(out["decision"], "SKIP")

    @settings(max_examples=300, deadline=None)
    @given(instant, phone10, st.sampled_from(["optin", "booked"]))
    def test_quiet_hours(self, now, ph, kind):
        """STL-HOURS: real (non-test) texts only 8 AM-9 PM ET."""
        out, _ = stl({"kind": kind, "phone": ph, "contactId": "c1", "name": "A"}, now)
        self.assertEqual(out["decision"] == "SEND", 8 <= et_hour(now) < 21, et_hour(now))

    @settings(max_examples=200, deadline=None)
    @given(instant, phone10, st.integers(0, 4), st.integers(0, 4), st.integers(0, 60 * 60_000), st.sampled_from(["optin", "booked"]))
    def test_dedupe_same_person_any_phone_format(self, now, ph, s1, s2, gap, kind):
        """STL-DEDUPE: the same person (phone in any format) is texted once per 30 min, per kind."""
        assume(8 <= et_hour(now) < 20)
        first, sd = stl({"kind": kind, "phone": fmt_phone(ph, s1), "name": "A"}, now)
        self.assertEqual(first["decision"], "SEND")
        self.assertIn("\n+1" + ph + "\n", first["message"])  # any input format shows as +1XXXXXXXXXX
        second, _ = stl({"kind": kind, "phone": fmt_phone(ph, s2), "name": "A"}, now + gap, sd)
        self.assertEqual(second["decision"], "SEND" if gap >= 30 * 60_000 else "SKIP", gap)

    @settings(max_examples=100, deadline=None)
    @given(instant, st.text(max_size=12))
    def test_unknown_kind_skips(self, now, kind):
        assume(kind.lower() not in ("optin", "booked"))
        out, _ = stl({"kind": kind, "phone": "2125550100"}, now)
        self.assertEqual(out["decision"], "SKIP")


# ---------- comment auto-delete ----------
CMT = "Z5NleLuQPXqP7jm7"
MANYCHAT = ["leaks", "leak", "checklist", "checklists"]
SAFE_WORDS = ["send", "me", "the", "please", "yes", "want", "this", "now", "bro", "thanks", "🔥", "!!", "pls"]


def collect(messages):
    real = [{"object": "instagram", "media_id": "m1", "username": "u", "from_id": "f", "received_utc": "2026-12-01T00:00:00.000Z"}
            for _ in messages]
    items = [{"id": "c%d" % i, "text": m, "media": {"id": "m1", "media_product_type": "AD"}} for i, m in enumerate(messages)]
    out = n8n_node.run(n8n_node.code(CMT, "Collect"), {"Real comment?": real}, items)
    return out[0]["comments"] if out else []


@needs_node
class CommentDeleter(unittest.TestCase):
    @settings(max_examples=300, deadline=None)
    @given(st.sampled_from(MANYCHAT), st.lists(st.sampled_from(SAFE_WORDS), max_size=7), st.integers(0, 7),
           st.sampled_from([str.lower, str.upper, str.title]))
    def test_manychat_keyword_kept_in_short_comment(self, kw, words, pos, case):
        """KW-PROTECT (31 Oct, 8 Nov proposal 81): a ManyChat keyword anywhere in a comment of up to 8 words is kept."""
        words.insert(min(pos, len(words)), case(kw))
        c = collect([" ".join(words)])[0]
        self.assertEqual(c["rule_label"], "keep", c["message"])

    @settings(max_examples=150, deadline=None)
    @given(st.sampled_from(MANYCHAT), st.lists(st.sampled_from(["send", "me", "the", "please", "yes", "want", "this", "now"]),
                                               min_size=9, max_size=14))
    def test_keyword_in_long_comment_not_auto_kept(self, kw, words):
        """KW-PROTECT 8 Nov: the anywhere-match is for short comments (8 words or fewer) only."""
        c = collect([" ".join(words + [kw])])[0]
        self.assertEqual(c["rule_label"], "", c["message"])

    @settings(max_examples=150, deadline=None)
    @given(st.sampled_from(["offer", "price", "funnel", "system", "guide"]), st.lists(st.sampled_from(SAFE_WORDS), min_size=1, max_size=6))
    def test_other_protected_words_only_alone(self, kw, words):
        """KW-PROTECT review 8 Nov: 'this offer is garbage' must still be deletable; non-ManyChat words protect only alone."""
        alone = collect([kw])[0]
        self.assertEqual(alone["rule_label"], "keep")
        assume(not any(w.lower() in MANYCHAT for w in words) and any(w.isalpha() for w in words))
        mixed = collect([" ".join(words + [kw, "is", "garbage"])])[0]
        self.assertNotEqual(mixed["rule_label"], "keep", mixed["message"])

    @settings(max_examples=150, deadline=None)
    @given(st.lists(st.fixed_dictionaries({"rule_label": st.sampled_from(["hide", "keep", ""]), "can_hide": st.booleans(),
                                           "model": st.sampled_from(["hide", "borderline", "keep", None])}), min_size=1, max_size=6),
           st.sampled_from(["live", "dry_run"]))
    def test_decide_guards(self, cs, mode):
        """HIDE-NEEDS-PERMISSION, DRY-RUN-NO-DELETE, and a keyword-kept comment is never deleted whatever the model says."""
        comments = [{"comment_id": "c%d" % i, "rule_label": c["rule_label"], "rule_hit": "x", "can_hide": c["can_hide"], "message": "m"}
                    for i, c in enumerate(cs)]
        labels = [{"i": i, "label": c["model"], "reason": "r"} for i, c in enumerate(cs) if c["model"]]
        import json
        out = n8n_node.run(n8n_node.code(CMT, "Decide"), {"Config": [{"mode": mode, "action": "delete"}],
                                                          "Collect": [{"comments": comments}]},
                           [{"text": json.dumps(labels)}])
        for c, o in zip(cs, out):
            if o["action"] == "delete":
                self.assertEqual(mode, "live")
                self.assertTrue(c["can_hide"])
                self.assertNotEqual(c["rule_label"], "keep")
            if c["rule_label"] == "keep":
                self.assertEqual(o["label"], "keep")


# ---------- dynamic Calendly window ----------
WIN = "3a440u77x6M5moZd"
LADDER = [48, 72, 96, 120, 144, 168]
BASE = [{"type": "wday", "wday": d, "intervals": [{"from": "10:00", "to": "18:00"}]}
        for d in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]]


@needs_luxon
class BookingWindow(unittest.TestCase):
    @settings(max_examples=200, deadline=None)
    @given(instant, st.lists(st.integers(0, 9 * 24 * 60), max_size=30), st.lists(st.integers(1, 9), max_size=2, unique=True))
    def test_window_rule(self, now, slot_mins, keep_offsets):
        """WINDOW-8 (Andy 29 Nov): the smallest of 48..168 h whose window holds 8+ whole open slots, else 168 h;
        KEEP-BASE-DATES: dates already in the base rules are never overwritten; blocks stay within today..today+10."""
        now -= now % 60_000
        iso = lambda ms: dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).isoformat()
        slots = [{"status": "available", "start_time": iso(now + m * 60_000)} for m in slot_mins]
        today = dt.datetime.fromtimestamp(now / 1000, ET).date()
        keep = [{"type": "date", "date": (today + dt.timedelta(days=o)).isoformat(), "intervals": []} for o in keep_offsets]
        base = BASE + keep
        out = n8n_node.run(n8n_node.code(WIN, "Pick window"), {
            "Get available times": [{"collection": slots}],
            "Restore base rules": [{"user": "u", "timezone": "America/New_York", "base": base}]}, now_ms=now)[0]
        fits = lambda h: sum(1 for m in slot_mins if m + 60 <= h * 60)
        want = next((h for h in LADDER if fits(h) >= 8), 168)
        self.assertEqual(out["window_hours"], want)
        self.assertEqual(out["rules"][:len(base)], base)
        cutoff_day = (dt.datetime.fromtimestamp(now / 1000, dt.timezone.utc) + dt.timedelta(hours=want)).astimezone(ET).date()
        for d in out["blocked_dates"]:
            day = dt.date.fromisoformat(d)
            self.assertGreaterEqual(day, cutoff_day)
            self.assertLessEqual(day, today + dt.timedelta(days=10))
            self.assertNotIn(d, {k["date"] for k in keep})


# ---------- daily Closers.io review ----------
CIO = "4sFV0isV8GHMypzI"


@needs_luxon
class CloserReview(unittest.TestCase):
    @settings(max_examples=200, deadline=None)
    @given(instant)
    def test_report_window(self, now):
        """CIO-MONDAY: a Monday run covers Sat+Sun; other days cover yesterday (all in ET)."""
        out = n8n_node.run(n8n_node.code(CIO, "Report window"), now_ms=now, execution={"id": "1", "mode": "trigger"})[0]
        local = dt.datetime.fromtimestamp(now / 1000, ET)
        end = local.date()
        days = 2 if local.weekday() == 0 else 1
        self.assertEqual(out["fromDate"], (end - dt.timedelta(days=days)).isoformat())
        self.assertEqual(out["toDate"], (end - dt.timedelta(days=1)).isoformat())
        self.assertEqual(out["until"], int(dt.datetime.combine(end, dt.time(), ET).timestamp() * 1000))
        self.assertEqual(out["isMonday"], local.weekday() == 0)

    @settings(max_examples=200, deadline=None)
    @given(st.lists(st.fixed_dictionaries({
        "_id": st.sampled_from(["a", "b", "c", "d", "e", "f"]), "source": st.sampled_from(["call", "dial"]),
        "durationSeconds": st.integers(0, 3600), "occurredAt": st.integers(0, 10 ** 6),
        "outcome": st.sampled_from(["closed", "no_close", "non_sales_call", "showed_not_recorded"]),
        "title": st.sampled_from(["Sam's Demo With Jay @ x", "Kickoff with client", "KPI check-in", "Lee's Call With Louis @ y"])}),
        max_size=12), st.integers(1, 3))
    def test_pick_held_calls(self, calls, pages):
        """CIO-DEDUPE: each recorded sales call once (even across pages), 10+ min, no dials, CS calls or not-held outcomes."""
        page_items = [{"data": calls} for _ in range(pages)]
        out = n8n_node.run(n8n_node.code(CIO, "Pick held sales calls"), {"Report window": [{"label": "L"}]}, page_items)
        if out and out[0].get("noCalls"):
            out = []
        ids = [o["callId"] for o in out]
        self.assertEqual(len(ids), len(set(ids)))
        firsts = {}
        for c in calls:  # dials are dropped before the duplicate check; the first recorded call per id decides
            if c["source"] == "call":
                firsts.setdefault(c["_id"], c)
        for o in out:
            c = firsts[o["callId"]]
            self.assertEqual(c["source"], "call")
            self.assertGreaterEqual(c["durationSeconds"], 600)
            self.assertNotIn(c["outcome"], ("non_sales_call", "showed_not_recorded"))
        self.assertEqual([o["occurredAt"] for o in out], sorted(o["occurredAt"] for o in out))


if __name__ == "__main__":
    unittest.main()

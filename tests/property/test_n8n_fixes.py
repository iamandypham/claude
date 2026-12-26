"""Property tests for fixes that live in n8n Code nodes (script copies, redacted, in tests/fixtures/n8n/<id>.json).

Each class names its workflow id and rule; the map with versions is COVERAGE.md.
"""
import datetime as dt
import json
import unittest
from zoneinfo import ZoneInfo

from hypothesis import assume, given, settings, strategies as st

import n8n_node  # noqa: E402

ET = ZoneInfo("America/New_York")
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


@n8n_node.needs_node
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


@n8n_node.needs_node
class CommentDeleter(unittest.TestCase):
    @settings(max_examples=300, deadline=None)
    @given(st.sampled_from(MANYCHAT), st.lists(st.sampled_from(SAFE_WORDS), max_size=7), st.integers(0, 7),
           st.sampled_from([str.lower, str.upper, str.title]))
    def test_manychat_keyword_kept_in_short_comment(self, kw, words, pos, case):
        """KW-PROTECT (31 Oct, 8 Nov proposal 81): a ManyChat keyword anywhere in a comment of up to 8 words is kept."""
        words.insert(min(pos, len(words)), case(kw))
        c = collect([" ".join(words)])[0]
        self.assertEqual(c["rule_label"], "keep", c["message"])

    # GOOD TEST: caught a real mistake (a fixture committed with its fix undone, 87d89846). Don't purge.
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
        out = n8n_node.run(n8n_node.code(CMT, "Decide"), {"Config": [{"mode": mode, "action": "delete"}],
                                                          "Collect": [{"comments": comments}]},
                           [{"text": json.dumps(labels)}])
        for c, o in zip(cs, out):
            hide = c["can_hide"] and (c["rule_label"] or c["model"]) == "hide"
            self.assertEqual("delete" in o["action"], hide)
            if hide:
                self.assertEqual(o["action"], "delete" if mode == "live" else "would_delete")
            if c["rule_label"] == "keep":
                self.assertEqual(o["label"], "keep")


# ---------- dynamic Calendly window ----------
WIN = "3a440u77x6M5moZd"
LADDER = [48, 72, 96, 120, 144, 168]
BASE = [{"type": "wday", "wday": d, "intervals": [{"from": "10:00", "to": "18:00"}]}
        for d in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]]


@n8n_node.needs_luxon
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
        cutoff = (dt.datetime.fromtimestamp(now / 1000, dt.timezone.utc) + dt.timedelta(hours=want)).astimezone(ET)
        days = [today + dt.timedelta(days=n) for n in range(11)]
        blocked = [d for d in days if d >= cutoff.date() and d.isoformat() not in {k["date"] for k in keep}]
        self.assertEqual(out["blocked_dates"], [d.isoformat() for d in blocked])
        for d, r in zip(blocked, out["rules"][len(base):]):  # the cutoff day closes at the cutoff, later days all day
            end = min(cutoff.strftime("%H:%M"), "18:00")
            open_part = d == cutoff.date() and d.weekday() != 6 and end > "10:00"
            self.assertEqual(r["intervals"], [{"from": "10:00", "to": end}] if open_part else [])


# ---------- daily Closers.io review ----------
CIO = "4sFV0isV8GHMypzI"


@n8n_node.needs_luxon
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
        firsts = {}
        for c in calls:  # dials are dropped before the duplicate check; the first recorded call per id decides
            if c["source"] == "call":
                firsts.setdefault(c["_id"], c)
        want = [i for i, c in firsts.items() if c["durationSeconds"] >= 600 and "With" in c["title"]
                and c["outcome"] not in ("non_sales_call", "showed_not_recorded")]
        self.assertEqual(sorted(o["callId"] for o in out), sorted(want))
        self.assertEqual([o["occurredAt"] for o in out], sorted(o["occurredAt"] for o in out))


# ---------- Pre-call texts v2: DND bookers (DND-BOOKER-1, Andy 14 Dec 2026 03:43Z) ----------
PV2 = "GzG0PLDi52ILc2r1"
GATE = "Gate (cancel, moved, window, DND, replies)"
STOP_TAGS = ["do-not-contact", "unsubscribed", "do-not-sms", "dnc", "andy-no-outbound", "spam-complaint",
             "smsvid-optout", "crm-react-blast-negative", "suppress-negative-reply"]
CHANNELS = ["SMS", "sms", "Email", "email", "Call", "call", "WhatsApp", "whatsApp", "FB", "fb", "iMessage", "All", "all"]
NOON_ET = 1_797_440_400_000  # Wed 16 Dec 2026 12:00 ET
status = st.sampled_from(["inactive", "Inactive", "INACTIVE"])
on_status = st.sampled_from(["active", "permanent", "Active", "PERMANENT"])
safe_tags = st.lists(st.sampled_from(["blast-suppress", "suppress-never-engaged", "manual reactivation",
                                      "booked", "calendly-book", "no show", "lt5k"]), max_size=5)
# review r1 #2: suppression tags that also block a DND booker (a manual DND toggle sets every channel inactive).
DND_BLOCK_TAGS = ["reactivation-do-not-send", "suppress-optout-dnd", "dialer-off", "bf-gmail-stop", "jay-remove-from-blasts"]


def contact(dnd, settings, tags=(), inbound=None):
    c = {"id": "c1", "phone": "+12125550100", "firstName": "Sam", "dnd": dnd, "dndSettings": settings, "tags": list(tags)}
    if inbound is not None:
        c["inboundDndSettings"] = inbound
    return c


def plan(c):
    v = {"tz": "America/New_York", "opts": {}, "start": "2026-12-17T20:00:00Z", "startRaw": "2026-12-17T20:00:00Z",
         "first": "Sam", "hostFirst": "Jay", "zoom": "", "inviteeUri": "https://api.calendly.com/scheduled_events/e/invitees/i",
         "eventUri": "https://api.calendly.com/scheduled_events/e", "bookedAt": "2026-12-16T16:59:00Z", "email": "sam@example.org",
         "test": False, "dry": True, "name": "Sam", "phoneCal": "", "rescheduled": False}
    return n8n_node.run(n8n_node.code(PV2, "Plan Texts"), nodes={"Verify": [v], "Get Contact": [{"contact": c}]}, now_ms=NOON_ET)


def gate(c, pages, convs=None, kind="T1"):
    s = {"kind": kind, "tz": "America/New_York", "dry": False, "test": False, "startOverridden": False,
         "startRaw": "2026-12-17T20:00:00Z", "bookedAt": "2026-12-16T16:59:00Z", "message": "hi", "contactId": "c1",
         "eventUri": "e", "inviteeUri": "i", "start": "2026-12-17T20:00:00Z"}
    out = n8n_node.run(n8n_node.code(PV2, GATE), nodes={
        "Step In": [s], "Still On (Calendly)": [{"resource": {"status": "active", "start_time": "2026-12-17T20:00:00Z"}}],
        "Get Contact Now": [{"contact": c}], "Messages": pages, "Read Switch": [{"mode": "live"}],
        "Find Conversation": [{"conversations": convs if convs is not None else [{"id": "v1", "lastMessageType": "TYPE_SMS"}]}]},
        now_ms=NOON_ET)
    return out[0]


def page(msgs, more=False):
    return {"messages": {"messages": msgs, "nextPage": more, "lastMessageId": "m"}}


def inbound(body):
    return {"direction": "inbound", "type": 2, "messageType": "TYPE_SMS", "body": body, "dateAdded": "2026-01-24T20:13:33Z"}


@n8n_node.needs_luxon
class PrecallDndBookers(unittest.TestCase):
    @settings(max_examples=60, deadline=None)
    @given(st.dictionaries(st.sampled_from(CHANNELS), status, max_size=6), safe_tags)
    def test_old_global_flag_only_is_planned(self, chans, tags):
        """DND-BOOKER-1: dnd true with every channel inactive and no STOP-list tag = booking texts are planned."""
        out = plan(contact(True, {k: {"status": v} for k, v in chans.items()}, tags, {"all": {"status": "inactive"}}))
        self.assertNotIn("stop", out[0], out[0])
        self.assertTrue(out[0]["dndOverride"])

    @settings(max_examples=80, deadline=None)
    @given(st.booleans(), st.sampled_from(["SMS", "sms", "iMessage", "All", "all"]), on_status, safe_tags)
    def test_active_text_channel_dnd_blocks(self, dnd, ch, on, tags):
        """DND-BOOKER-1: an active/permanent SMS/iMessage/All DND always blocks, any key case, with or without the flag."""
        out = plan(contact(dnd, {ch: {"status": on}}, tags))
        self.assertTrue(out[0].get("stop"), out[0])
        self.assertIn("DND on", out[0]["stopWhy"])

    @settings(max_examples=40, deadline=None)
    @given(st.sampled_from(["Email", "Call", "WhatsApp", "fb"]), on_status)
    def test_flag_plus_any_active_channel_blocks(self, ch, on):
        """DND-BOOKER-1: the override needs EVERY channel inactive; an active email/call DND keeps the booker blocked."""
        out = plan(contact(True, {ch: {"status": on}, "SMS": {"status": "inactive"}}))
        self.assertTrue(out[0].get("stop"), out[0])

    @settings(max_examples=40, deadline=None)
    @given(st.booleans(), st.sampled_from(STOP_TAGS), safe_tags)
    def test_stop_list_tag_blocks(self, dnd, stop_tag, tags):
        """DND-BOOKER-1: STOP-list tags (CRM-REACT-BLAST-NEG1 stamps crm-react-blast-negative + do-not-contact) always block."""
        out = plan(contact(dnd, {}, tags + [stop_tag.upper() if dnd else stop_tag]))
        self.assertEqual(out[0].get("stopWhy"), "opt-out tag", out[0])

    def test_clean_contact_unchanged(self):
        out = plan(contact(False, {"SMS": {"status": "inactive"}}))
        self.assertNotIn("stop", out[0])
        self.assertFalse(out[0]["dndOverride"])

    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(["STOP", "stop texting me", "I told the other guys to stop texting me too",
                            "please unsubscribe me", "don't text me", "wrong number", "take me off this"]),
           st.integers(0, 150))
    def test_gate_skips_dnd_booker_who_ever_opted_out(self, body, pos):
        """DND-BOOKER-1: a STOP-type reply anywhere in GHL history (any age, any page) keeps a DND booker silent."""
        filler = [{"direction": "outbound", "type": 3, "messageType": "TYPE_EMAIL", "dateAdded": "2025-10-01T00:00:00Z"}] * 150
        msgs = filler[:pos] + [inbound(body)] + filler[pos:]
        pages = [page(msgs[i:i + 100], more=i + 100 < len(msgs)) for i in range(0, len(msgs), 100)]
        out = gate(contact(True, {"sms": {"status": "inactive"}}, ["precall-v2"]), pages)
        self.assertEqual(out["decision"], "SKIP", out["reason"])

    def test_gate_fail_closed(self):
        c = contact(True, {}, ["precall-v2"])
        self.assertEqual(gate(c, [page([], more=True)])["decision"], "SKIP")  # history not fully read
        self.assertEqual(gate(c, [{"error": "x"}])["decision"], "SKIP")  # read failed (T1 would go for others)
        other = [{"id": "v1", "lastMessageType": "TYPE_SMS"}, {"id": "v2", "lastMessageType": "TYPE_SMS", "messageTypes": [2]}]
        self.assertEqual(gate(c, [page([])], other)["decision"], "SKIP")  # second conversation could hold texts

    def test_gate_sends_clean_dnd_booker(self):
        """A DND booker who never replied and has no suppression tag or do-not-call note gets the texts.
        Our own outbound texts may carry opt-out footers; they must not block."""
        c = contact(True, {"sms": {"status": "inactive"}}, ["precall-v2", "blast-suppress"])
        calls = [{"id": "v1", "lastMessageType": "TYPE_SMS"}, {"id": "v2", "lastMessageType": "TYPE_CUSTOM_CALL", "messageTypes": []}]
        ours = {"direction": "outbound", "type": 2, "messageType": "TYPE_SMS", "body": "Reply STOP to opt out. Text DNC to stop.", "dateAdded": "2025-10-01T00:00:00Z"}
        out = gate(c, [page([ours])], calls)
        self.assertEqual(out["decision"], "SEND", out["reason"])  # switch live, plan live in this stub

    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(["sounds good", "Please remove me", "Opt out", "STOPALL", "cancel", "Who is this? Stop.",
                            "never text me again", "fuck off", "ok", "\U0001F44D"]), st.sampled_from(["TYPE_SMS", "TYPE_EMAIL", "TYPE_CALL"]))
    def test_gate_skips_dnd_booker_with_any_reply(self, body, mtype):
        """review r1 #1: STOP wording is too varied to tell a manual DND from an opt-out, so ANY past inbound skips."""
        m = {"direction": "inbound", "type": 2, "messageType": mtype, "body": body, "dateAdded": "2026-01-24T20:13:33Z"}
        out = gate(contact(True, {"sms": {"status": "inactive"}}, ["precall-v2"]), [page([m])])
        self.assertEqual(out["decision"], "SKIP", out["reason"])

    @settings(max_examples=30, deadline=None)
    @given(st.sampled_from(["Disposition: Do Not Call", "do not contact", "DNC per lead", "Do not text"]))
    def test_gate_skips_dnd_booker_with_dnc_note(self, body):
        """review r1 #2: a dialer/internal 'Do Not Call' note keeps a DND booker silent."""
        note = {"direction": "outbound", "type": 25, "messageType": "TYPE_INTERNAL_COMMENT", "body": body, "dateAdded": "2026-09-16T00:00:00Z"}
        out = gate(contact(True, {"sms": {"status": "inactive"}}, ["precall-v2"]), [page([note])])
        self.assertEqual(out["decision"], "SKIP", out["reason"])

    @settings(max_examples=40, deadline=None)
    @given(st.sampled_from(DND_BLOCK_TAGS), safe_tags)
    def test_dnd_suppression_tag_blocks(self, tag, tags):
        """review r1 #2: a DND booker with a suppression tag is not planned (non-DND contacts unaffected)."""
        out = plan(contact(True, {"sms": {"status": "inactive"}}, tags + [tag]))
        self.assertEqual(out[0].get("stopWhy"), "DND booker: suppression tag", out[0])
        self.assertNotIn("stop", plan(contact(False, {}, tags + [tag]))[0])

    def test_gate_non_dnd_read_failure_still_sends_logistics(self):
        """Unchanged: a non-DND booker's T1 still goes when GHL messages can't be read (review r1 #7)."""
        out = gate(contact(False, {}, ["precall-v2"]), [{"error": "x"}])
        self.assertEqual(out["decision"], "SEND", out["reason"])


# ---------- #new-calls card: form-disqualified flag ----------
CARD = "5UPzP8bovSe1DceO"
DQ_BIZ = ["Software, SaaS or tech company", "Prop firm or trading platform",
          "Agency, consulting or service provider", "Affiliate or partnership seeker"]
OK_BIZ = ["Full-time trader building a trading education business", "Trading community or Discord owner",
          "Trading content creator or influencer", "Something else", ""]
DQ_SIT = "None of these apply to me"
OK_SIT = ["I run a trading community that's already generating revenue", "", "—"]
PINGS = "\n\n<@&111> <@&222>"


def card(biz, sit, filler=0):
    content = ("**Booked By:** Calendly (no form attribution)\n\n**Name:** A\n\n" + "x" * filler +
               "\n\n**What they are now**\n—\n\n**Liquid to invest**\n—" + PINGS)
    cfs = [{"id": "CF_BIZ_TYPE", "value": biz}, {"id": "CF_SITUATION", "value": sit}]
    return n8n_node.run(n8n_node.code(CARD, "Add Business To Card"),
                        nodes={"GHL GET Contact": [{"contact": {"customFields": cfs}}]},
                        input_items=[{"content": content}])[0]


@n8n_node.needs_node
class NewCallsDqFlag(unittest.TestCase):
    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(DQ_BIZ), st.sampled_from(OK_SIT + [DQ_SIT]), st.sampled_from(["", " ", "  "]),
           st.booleans(), st.integers(0, 1990))
    def test_dq_biz_flags_first_line(self, biz, sit, pad, upper, filler):
        """FORMDQ1: Andy 16 Dec, a prop firm (or other DQ answer) booked anyway is flagged at the top of the card."""
        b = pad + (biz.upper() if upper else biz) + pad
        out = card(b, sit, filler)
        self.assertTrue(out["formDq"])
        self.assertTrue(out["content"].startswith("🔴 **DISQUALIFIED ON THE FORM"))
        self.assertLessEqual(len(out["content"]), 2000)
        self.assertTrue(out["content"].endswith(PINGS))

    @settings(max_examples=30, deadline=None)
    @given(st.sampled_from(OK_BIZ))
    def test_dq_situation_flags(self, biz):
        out = card(biz, DQ_SIT)
        self.assertTrue(out["formDq"])
        self.assertIn(DQ_SIT, out["content"].split("\n")[0])

    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(OK_BIZ), st.sampled_from(OK_SIT), st.integers(0, 1990))
    def test_qualifying_answers_never_flagged(self, biz, sit, filler):
        out = card(biz, sit, filler)
        self.assertFalse(out["formDq"])
        self.assertNotIn("DISQUALIFIED", out["content"])


def run_card_node(node, nodes, item):
    return n8n_node.run(n8n_node.code(CARD, node), nodes=nodes, input_items=[item])[0]


def flagged(biz="Prop firm or trading platform"):
    return card(biz, "")


@n8n_node.needs_node
class NewCallsDqSetter(unittest.TestCase):
    @settings(max_examples=40, deadline=None)
    @given(st.sampled_from(DQ_BIZ), st.sampled_from(["https://api.calendly.com/users/u1", ""]),
           st.sampled_from(["", "setter.nathan", "bg1.1.2.x"]))
    def test_setter_booked_dq_says_so(self, biz, scheduled_by, su):
        """FORMDQ1b: Andy 16 Dec, a DQ lead booked by a setter (setter link or a setter's own Calendly login) says
        "This was manually setter booked." in the red flag; self-booked DQ leads keep "Check why"."""
        inv = {"resource": {"tracking": {"salesforce_uuid": su}, "invitee_scheduled_by": scheduled_by or None}}
        out = run_card_node("Add Meta Ad Set", {"Calendly GET Invitee": [inv], "GHL GET Contact": [{"contact": {}}]},
                            flagged(biz))
        first = out["content"].split("\n")[0]
        setter = su.startswith("setter.")
        self.assertEqual("This was manually setter booked." in first, setter)
        self.assertEqual("Check why they were booked" in first, not setter)
        self.assertEqual(out["formDqSetter"], setter)

    @settings(max_examples=20, deadline=None)
    @given(st.sampled_from(OK_BIZ), st.sampled_from(["https://api.calendly.com/users/u1", ""]))
    def test_qualified_lead_never_gets_setter_flag(self, biz, scheduled_by):
        inv = {"resource": {"tracking": {}, "invitee_scheduled_by": scheduled_by or None}}
        out = run_card_node("Add Meta Ad Set", {"Calendly GET Invitee": [inv], "GHL GET Contact": [{"contact": {}}]},
                            card(biz, ""))
        self.assertNotIn("setter booked", out["content"])
        self.assertFalse(out["formDqSetter"])


NATHAN_USER = "https://api.calendly.com/users/USER_NATHAN"
JAY_USER = "https://api.calendly.com/users/USER_JAY"


@n8n_node.needs_node
class SetterScheduledByCredit(unittest.TestCase):
    """SETTER-SCHEDBY1: Andy 19 Dec, "setter booked call should credit Nathan". A booking Nathan makes inside
    Calendly (invitee_scheduled_by = his user) credits him with no Project Blue call; closers and reschedules
    credit no one; the setter link still wins and is never doubled."""

    def _run(self, scheduled_by, su="", old_invitee=None, resched=False, biz="Trading community"):
        inv = {"resource": {"tracking": {"salesforce_uuid": su}, "invitee_scheduled_by": scheduled_by,
                            "old_invitee": old_invitee}}
        item = dict(card(biz, ""), isReschedule=resched)
        return run_card_node("Add Meta Ad Set", {"Calendly GET Invitee": [inv], "GHL GET Contact": [{"contact": {}}],
                                                 "Mark Reschedule": [{"isReschedule": resched}]}, item)

    @settings(max_examples=40, deadline=None)
    @given(st.sampled_from([NATHAN_USER, JAY_USER, None, ""]), st.sampled_from(["", "bg1.1.2.x", "setter.nathan"]),
           st.booleans(), st.booleans())
    def test_credit_rules(self, by, su, resched, moved):
        out = self._run(by, su, "https://api.calendly.com/scheduled_events/e/invitees/i" if moved else None, resched)
        link = su.startswith("setter.")
        sched = by == NATHAN_USER and not resched and not moved
        self.assertEqual(out["setter_booked"], "nathan" if (link or sched) else None)
        self.assertLessEqual(out["content"].count("**Setter:**"), 1)
        if link:
            self.assertEqual(out["setter_via"], "setter link")
        elif sched:
            self.assertEqual(out["setter_via"], "booked in Calendly")
            self.assertIn("**Setter:** Nathan (booked in Calendly)", out["content"])
            self.assertIn("**Booked By:** Nathan (setter), in Calendly", out["content"])
        else:
            self.assertNotIn("**Setter:**", out["content"])
        self.assertLessEqual(len(out["content"]), 2000)

    def test_closer_booking_never_credits(self):
        out = self._run(JAY_USER)
        self.assertIsNone(out["setter_booked"])
        self.assertIn("**Booked By:** Calendly (no form attribution)", out["content"])

    CALL = {"to_number": "+15550100000", "answered_at": "2026-12-16T16:34:23Z", "ended_at": "2026-12-16T16:38:00Z",
            "duration_seconds": 200, "transcript": "Prospect: I run a Discord with paying members. " * 10}

    def _stl(self, item, calls):
        item = dict(item, contactId="c1", phone="+15550100000")
        nodes = {"Ad Names + Cost": [item], "Mark Reschedule": [{"isReschedule": False}],
                 "Post Discord Webhook": [{"id": "m1", "timestamp": "2026-12-16T16:31:52Z"}],
                 "PB Calls BG Line": [calls], "PB Calls Reactivation Line": [[]],
                 "GHL GET Contact": [{"contact": {"dateAdded": "2026-12-16T16:19:57Z"}}]}
        return n8n_node.run(n8n_node.code(CARD, "Setter + STL Check"), nodes=nodes, input_items=[{}])[0]

    @settings(max_examples=30, deadline=None)
    @given(st.sampled_from(DQ_BIZ), st.text(alphabet="abc .,", min_size=0, max_size=120))
    def test_transcript_reasons_on_dq_card(self, biz, reason):
        """FORMDQ1b: the setter call transcript is read for reasons and they land under the red flag."""
        s = self._stl(flagged(biz), [self.CALL])
        self.assertTrue(s["askDq"] and s["askTranscript"] and s["edit"])
        self.assertIn(biz, s["openaiBody"]["messages"][0]["content"])
        oai = {"choices": [{"message": {"content": json.dumps({"dq_reasons": reason})}}]}
        f = n8n_node.run(n8n_node.code(CARD, "Fill Answers From Call"), nodes={"Setter + STL Check": [s]},
                         input_items=[oai])[0]
        head = f["content"].split("\n\n")[0].split("\n")
        self.assertTrue(head[0].startswith("🔴"))
        self.assertTrue(head[1].startswith("**Why booked anyway (from the setter call):** "))
        if not reason.strip():
            self.assertIn("not covered on the call", head[1])
        self.assertEqual(f["content"].count("**Why booked anyway"), 1)

    def test_no_transcript_yet_waits_then_rechecks(self):
        """FORMDQ1c: transcripts are often not ready 8 min after booking; the card says it is waiting and the
        later pass fills the reasons or says none was found."""
        s = self._stl(flagged(), [])
        self.assertFalse(s["askDq"])
        self.assertTrue(s["dqLater"])
        wait = "**Why booked anyway:** waiting for the setter call transcript"
        self.assertIn(wait, s["content"].split("\n\n")[0])
        call = {"to_number": "+15550100000", "answered_at": "2026-12-16T16:34:23Z", "ended_at": "2026-12-16T16:45:00Z",
                "duration_seconds": 600, "transcript": "Prospect: I run a Discord with paying members. " * 10}
        later = lambda calls: n8n_node.run(n8n_node.code(CARD, "DQ Reasons Later"), nodes={
            "Setter + STL Check": [s], "Ad Names + Cost": [flagged()],
            "PB Calls BG Line (DQ)": [calls], "PB Calls Reactivation Line (DQ)": [[]]}, input_items=[{}])
        none = later([])[0]
        self.assertFalse(none["ask"])
        self.assertIn("no setter call transcript found", none["content"])
        self.assertNotIn(wait, none["content"])
        got = later([call])[0]
        self.assertTrue(got["ask"])
        self.assertIn("Prop firm or trading platform", got["openaiBody"]["messages"][0]["content"])
        oai = {"choices": [{"message": {"content": json.dumps({"dq_reasons": "Runs a paid Discord"})}}]}
        f = n8n_node.run(n8n_node.code(CARD, "DQ Reasons Fill"), nodes={"DQ Reasons Later": [got]}, input_items=[oai])[0]
        self.assertIn("**Why booked anyway (from the setter call):** Runs a paid Discord", f["content"])
        self.assertNotIn(wait, f["content"])
        self.assertLessEqual(len(f["content"]), 2000)

    def test_later_pass_silent_when_nothing_waits(self):
        s = self._stl(card("Trading community or Discord owner", ""), [])
        out = n8n_node.run(n8n_node.code(CARD, "DQ Reasons Later"), nodes={
            "Setter + STL Check": [s], "Ad Names + Cost": [{}],
            "PB Calls BG Line (DQ)": [[]], "PB Calls Reactivation Line (DQ)": [[]]}, input_items=[{}])
        self.assertEqual(out, [])

    @settings(max_examples=30, deadline=None)
    @given(st.integers(1500, 1990))
    def test_reasons_never_cost_filled_answers(self, filler):
        """Review fix: the reasons line is added last and only if it fits."""
        item = card("Prop firm or trading platform", "", filler)
        s = self._stl(item, [self.CALL])
        oai = {"choices": [{"message": {"content": json.dumps({"what_they_are_now": "500 members",
                                                                "dq_reasons": "r" * 300})}}]}
        f = n8n_node.run(n8n_node.code(CARD, "Fill Answers From Call"), nodes={"Setter + STL Check": [s]},
                         input_items=[oai])[0]
        self.assertLessEqual(len(f["content"]), 2000)
        no_dq = n8n_node.run(n8n_node.code(CARD, "Fill Answers From Call"),
                             nodes={"Setter + STL Check": [dict(s, askDq=False)]}, input_items=[oai])[0]
        self.assertEqual("500 members" in f["content"], "500 members" in no_dq["content"])

    @settings(max_examples=20, deadline=None)
    @given(st.sampled_from(OK_BIZ))
    def test_qualified_lead_no_dq_lines_from_call(self, biz):
        s = self._stl(card(biz, ""), [])
        self.assertNotIn("Why booked anyway", s["content"])
        self.assertFalse(s["askDq"])

    def test_reasons_asked_even_when_no_blank_answers(self):
        """FORMDQ1b: answers all filled still reads the transcript for the DQ reasons."""
        item = flagged()
        item["content"] = item["content"].replace("—", "filled")
        s = self._stl(item, [self.CALL])
        self.assertEqual(s["blanks"], [])
        self.assertTrue(s["askDq"] and s["askTranscript"])


# CRM-REACT-BLAST-NEG1 v8NF6W3cxRZjKeHN: NO-REPLY-NOT-OPTOUT1 (16 Dec 2026)
def optout(body, tags):
    o = n8n_node.run(n8n_node.code("v8NF6W3cxRZjKeHN", "Normalize + classify"),
                     input_items=[{"body": {"contact_id": "c1", "message_body": body, "direction": "inbound",
                                            "tags": ",".join(tags)}}])[0]
    return n8n_node.run(n8n_node.code("v8NF6W3cxRZjKeHN", "STOP from anyone"), input_items=[o])[0]["pass"]


FENCE = "manual reactivation"
BOOKED_TAGS = ["calendly-book", "booked", "first-booked", "call-booked-enrolled", "customer-dfy", "client", "precall-v2"]
case = st.sampled_from([str.lower, str.upper, str.title])
punct = st.sampled_from(["", ".", "!", "?", " "])


@n8n_node.needs_node
class NoReplyNotOptout(unittest.TestCase):
    @settings(max_examples=150, deadline=None)
    @given(st.sampled_from(["no", "nah", "nope", "cancel", "ni"]), case, punct,
           st.lists(st.sampled_from(BOOKED_TAGS), max_size=2))
    def test_bare_no_never_opts_out(self, word, c, p, extra):
        self.assertFalse(optout(c(word) + p, [FENCE] + extra))

    @settings(max_examples=150, deadline=None)
    @given(st.sampled_from(["not interested", "no thanks", "please remove", "wrong person"]), case,
           st.sampled_from(BOOKED_TAGS))
    def test_booked_or_client_soft_negatives_never_opt_out(self, phrase, c, tag):
        self.assertFalse(optout(c(phrase), [FENCE, tag]))

    @settings(max_examples=150, deadline=None)
    @given(st.sampled_from(["stop", "STOP", "Stop texting me", "unsubscribe", "remove me", "do not contact me"]),
           st.lists(st.sampled_from(BOOKED_TAGS + [FENCE]), max_size=3))
    def test_explicit_stop_always_opts_out(self, body, tags):
        self.assertTrue(optout(body, tags))


def dnd_writes(body, tags, channel="sms"):
    """BOOKED-NO-DND1: the JSON bodies the live HTTP nodes would PUT/POST for one inbound reply (None = no write)."""
    o = n8n_node.run(n8n_node.code("v8NF6W3cxRZjKeHN", "Normalize + classify"),
                     input_items=[{"body": {"contact_id": "c1", "message_body": body, "direction": "inbound", "channel": channel,
                                            "tags": ",".join(tags)}}])[0]
    o = n8n_node.run(n8n_node.code("v8NF6W3cxRZjKeHN", "STOP from anyone"), input_items=[o])[0]
    if not o["pass"]:
        return None
    nodes = {"Normalize + classify": [o], "STOP from anyone": [o], "Assert DNC": [o]}
    out = {}
    for name, expr in n8n_node.fixture("v8NF6W3cxRZjKeHN")["expressions"].items():
        if name.startswith("Tag email-stop first") and not o["email_stop"]:
            continue
        js = "return [{ json: { v: JSON.parse(" + expr[len("={{"):-len("}}")].strip() + ") } }];"
        out[name.split(".")[0]] = n8n_node.run(js, nodes=nodes, input_items=[o])[0]["v"]
    return out


def dnd_channels(writes):
    on = set()
    for b in writes.values():
        for ch, v in (b.get("dndSettings") or {}).items():
            if v.get("status") in ("active", "permanent"):
                on.add(ch.lower())
        if b.get("dnd") is True:
            on.add("all")
    return on


@n8n_node.needs_node
class BookedNoDnd(unittest.TestCase):
    """BOOKED-NO-DND1 (Andy 16 Dec 2026: "Make DND impossible while they have a call booked with us"):
    a booked lead or client is never put on call or master DND by our reply rule; an explicit STOP by text
    stops texts only (carrier rule) and never adds do-not-contact. Email: see EmailStopBooked."""

    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(["stop", "STOP", "Stop texting me", "unsubscribe", "remove me", "opt out"]),
           st.lists(st.sampled_from(BOOKED_TAGS), min_size=1, max_size=2), st.booleans())
    def test_booked_stop_is_texts_only(self, body, booked, fenced):
        w = dnd_writes(body, booked + ([FENCE] if fenced else []))
        self.assertIsNotNone(w)
        self.assertEqual(dnd_channels(w), {"sms"})
        tags = w["Tag crm-react-blast-negative"]["tags"]
        self.assertNotIn("do-not-contact", tags)
        self.assertNotIn("crm-react-blast-negative", tags)

    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(["No", "NI", "nope", "cancel", "Not interested", "no thanks", "maybe later"]),
           st.lists(st.sampled_from(BOOKED_TAGS), min_size=1, max_size=2))
    def test_booked_other_replies_write_nothing(self, body, booked):
        self.assertIsNone(dnd_writes(body, booked + [FENCE]))

    def test_unbooked_fenced_opt_out_still_full_dnd(self):
        w = dnd_writes("Not interested", [FENCE])
        self.assertEqual(dnd_channels(w), {"all", "email", "call", "sms"})
        self.assertIn("do-not-contact", w["Tag crm-react-blast-negative"]["tags"])


@n8n_node.needs_node
class EmailStopBooked(unittest.TestCase):
    """EMAIL-STOP-BOOKED1 (Andy, 26 Dec 2026): a booked lead or client who asks for no more email is taken off email only.
    The email-stop tag goes on before the DND, because GHL 460d3939 undoes email DND on booked leads without that tag."""

    BOOKED = st.lists(st.sampled_from(BOOKED_TAGS), min_size=1, max_size=2)

    def check(self, body, tags, channel, email, text):
        w = dnd_writes(body, tags, channel)
        if not email and not text:
            self.assertIsNone(w, body)
            return
        self.assertIsNotNone(w, body)
        self.assertEqual(dnd_channels(w), ({"email"} if email else set()) | ({"sms"} if text else set()), body)
        want = (["sms-stop", "dialer-off"] if text else []) + (["email-stop"] if email else [])
        self.assertEqual(w["Tag crm-react-blast-negative"]["tags"], want, body)
        self.assertEqual("Tag email-stop first" in w, email, body)

    @settings(max_examples=80, deadline=None)
    @given(st.sampled_from(["stop emailing me", "Please stop the emails", "stop sending me emails", "Don\u2019t email me anymore",
                            "do not email me", "take me off your email list", "unsubscribe me from your emails",
                            "stop emailing me, text me instead", "dont email me. text me", "stop emailing me please stop"]),
           case, BOOKED, st.sampled_from(["sms", "email", ""]))
    def test_no_email_ask_turns_off_email_only(self, body, c, tags, channel):
        self.check(c(body).replace("\u2019T", "\u2019t"), tags, channel, True, False)

    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(["stop emailing and texting me", "stop texting and emailing me", "don't email or text me",
                            "do not call or email me", "stop texting me and stop emailing me"]), BOOKED,
           st.sampled_from(["sms", "email"]))
    def test_both_named_turns_off_both(self, body, tags, channel):
        self.check(body, tags, channel, True, True)

    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(["did you stop emailing me?", "why did you stop emailing me", "don't stop emailing me",
                            "you stopped emailing me", "Don't email me the contract, text it", "dont email it to that address",
                            "what's your email?", "email me the zoom link", "I got no emails from you", "can't stop laughing"]),
           BOOKED, st.sampled_from(["sms", "email"]))
    def test_lookalikes_write_nothing(self, body, tags, channel):
        self.check(body, tags, channel, False, False)

    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(["unsubscribe", "STOP", "stop please", "remove me", "take me off your list", "opt out"]), BOOKED)
    def test_plain_stop_means_the_channel_it_came_on(self, body, tags):
        self.check(body, tags, "email", True, False)
        self.check(body, tags, "sms", False, True)

    def test_stop_by_email_that_names_texts_or_all_contact(self):
        self.check("stop texting me", ["booked"], "email", False, True)
        self.check("do not contact me", ["booked"], "email", True, True)
        self.check("leave me alone", ["booked"], "email", True, True)

    def test_wordings_the_review_found(self):
        """(message, email off and texts off when sent by email, the same when sent by text): E, T, ET or - for nothing."""
        for body, by_email, by_text in [
                ("Do not contact me by email", "E", "E"), ("Don't contact me by email, text is fine", "E", "E"),
                ("opt out of emails", "E", "E"), ("Please unsubscribe my email", "E", "E"), ("never email me again", "E", "E"),
                ("I don't want any more emails", "E", "E"), ("Stop e-mailing me", "E", "E"), ("no more emails", "E", "E"),
                ("I asked you to stop emailing me", "E", "E"), ("don't email me and call me instead", "E", "E"),
                ("Unsubscribe and stop texting me", "ET", "T"), ("Remove me from your list and do not text me", "ET", "T"),
                ("Do not email, text or call me", "ET", "ET"), ("do not text, call or email me", "ET", "ET"),
                ("Stop the emails and the texts", "ET", "ET"), ("stop emailing me & texting me", "ET", "ET"),
                ("Stop\n\nJohn Smith", "E", "T"), ("Hi Andy,\nplease stop", "E", "T"), ("Unsubcribe", "E", "T"),
                ("don't call me, email me", "T", "T"), ("stop texting me. email is fine", "T", "T"),
                ("don't email me a link, text it", "-", "-"), ("do not email me yet, I'm still filling out the form", "-", "-"),
                ("Can I stop emails going to spam?", "-", "-"), ("don't send emails to my old address, use this one", "-", "-"),
                ("did the team stop emailing me", "-", "-"), ("I didn't mean to unsubscribe", "-", "-"),
                ("will you please stop emailing me", "E", "E"), ("I want to stop getting your emails", "E", "E"),
                ("unsubscribe me from emails. also STOP", "E", "ET"), ("don't text or email me before 9", "T", "T"),
                ("Why are you texting me stop texting me", "T", "T"), ("Have a good day and please take me off your list", "E", "T"),
                ("I want to stop emailing my list manually", "-", "-"), ("we had to stop sending emails", "-", "-"),
                ("People unsubscribe from my newsletter every week", "-", "-"), ("don't email me contracts, use pandadoc", "-", "-")]:
            self.check(body, ["booked"], "email", "E" in by_email, "T" in by_email)
            self.check(body, ["booked"], "sms", "E" in by_text, "T" in by_text)

    def test_email_and_text_dnd_are_separate_writes(self):
        """A refused SMS change (carrier-level opt-out) must not block the email one, so they never share a PUT."""
        w = dnd_writes("don't email or text me", ["booked"], "email")
        self.assertEqual(list(w["PUT GHL Email DNC"]["dndSettings"]), ["Email"])
        self.assertEqual(list(w["PUT GHL SMS DNC"]["dndSettings"]), ["SMS"])

    @settings(max_examples=40, deadline=None)
    @given(st.sampled_from(["stop emailing me", "unsubscribe", "take me off your email list", "stop"]),
           st.sampled_from(["sms", "email"]))
    def test_unbooked_still_full_opt_out(self, body, channel):
        w = dnd_writes(body, [], channel)
        self.assertEqual(dnd_channels(w), {"all", "email", "call", "sms"})
        self.assertIn("do-not-contact", w["Tag crm-react-blast-negative"]["tags"])
        self.assertNotIn("Tag email-stop first", w)


# ---------- Typeform -> GHL contact: ads-offer forms (ADS-OFFER-1216, Andy 16 Dec) ----------
TF = "y7Lksw9o5jJbetf9"
ADS = {"yMuQnH1N": "ads-offer-indicators", "zXYaQ73U": "ads-offer-education"}
SITUATION_REF = "0d4a2777-6ace-4836-8b96-c885e8730850"
LIQUID_REF = "01M0K343NH47KDD45VCV54GG5D"
DFY_SITUATIONS = ["I run a trading community that's already generating revenue",
                  "None of these apply to me"]
ADS_SITUATIONS = ["I sell an indicator, algo or trading tool and it's already making sales",
                  "I sell a $2K+ trading program and it's already making sales", "None of these apply to me"]
LIQUID = ["Less Than $5k", "$5,000 to $10,000", "$50,000+"]


def tf_payload(form_id, situation, liquid, extra=(), partial=False):
    ans = [{"type": "text", "text": "Zz Test", "field": {"id": "n1", "ref": "83147bb2-64cc-4b70-8496-4dcc338ee15f"}},
           {"type": "email", "email": "zztest@example.com", "field": {"id": "n2", "ref": "d914009d"}},
           {"type": "choice", "choice": {"label": situation}, "field": {"id": "n6", "ref": SITUATION_REF}},
           {"type": "choice", "choice": {"label": liquid}, "field": {"id": "n7", "ref": LIQUID_REF}}]
    for ref, val in extra:
        ans.append({"type": "boolean", "boolean": val, "field": {"id": "x" + ref, "ref": ref}} if isinstance(val, bool)
                   else {"type": "text", "text": val, "field": {"id": "x" + ref, "ref": ref}})
    fr = {"form_id": form_id, "token": "t", "hidden": {}, "answers": ans}
    if partial:
        fr["staged_at"] = "2026-12-16T20:00:00Z"
    else:
        fr["submitted_at"] = "2026-12-16T20:00:00Z"
    return {"body": {"event_type": "form_response_partial" if partial else "form_response", "form_response": fr}}


def tf_map(payload):
    return n8n_node.run(n8n_node.code(TF, "Map Typeform Answers"), input_items=[payload])[0]


@n8n_node.needs_node
class AdsOfferForms(unittest.TestCase):
    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(sorted(ADS)), st.sampled_from(ADS_SITUATIONS), st.sampled_from(LIQUID), st.booleans())
    def test_ads_forms_pass_with_offer_tag_and_no_dfy_situation(self, form, situation, liquid, partial):
        o = tf_map(tf_payload(form, situation, liquid, partial=partial))
        self.assertTrue(o["shouldUpsert"])
        self.assertIn(ADS[form], o["tags"])
        self.assertEqual(o["situation"], situation)  # read by ref: duplicated forms get new field ids
        values = [c["field_value"] for c in o["upsertBody"]["customFields"]]
        self.assertNotIn(situation, values)
        self.assertIn(liquid, values)  # liquid labels unchanged, so the lt5k rules keep working

    @settings(max_examples=40, deadline=None)
    @given(st.sampled_from(DFY_SITUATIONS), st.sampled_from(LIQUID), st.booleans())
    def test_dfy_form_unchanged(self, situation, liquid, partial):
        o = tf_map(tf_payload("vo5b0ncp", situation, liquid, partial=partial))
        self.assertTrue(o["shouldUpsert"])
        self.assertEqual(o["tags"], ["dfy-partial"] if partial else ["typeform-app"])
        self.assertEqual(o["adsLines"], [])
        self.assertIn(situation, [c["field_value"] for c in o["upsertBody"]["customFields"]])

    @settings(max_examples=40, deadline=None)
    @given(st.from_regex(r"[A-Za-z0-9]{8}", fullmatch=True))
    def test_other_forms_dropped(self, form):
        assume(form not in ADS and form != "vo5b0ncp")
        self.assertFalse(tf_map(tf_payload(form, DFY_SITUATIONS[0], LIQUID[1]))["shouldUpsert"])

    def test_card_shows_offer_and_answers(self):
        m = tf_map(tf_payload("yMuQnH1N", ADS_SITUATIONS[0], LIQUID[1],
                              extra=[("ind_offer", "TV indicator $97/mo"), ("ad_commit", True)]))
        self.assertIn("Sells: TV indicator $97/mo", m["adsLines"])
        self.assertIn("Commits $5K+/mo for 60 days: Yes", m["adsLines"])
        card = {"content": "**Finished DFY**\n\n**Zz Test**\n\nSituation: x\nEmail: zztest@example.com\n\n<@&1>",
                "tags": []}
        out = n8n_node.run(n8n_node.code(TF, "Add Business Line"), input_items=[card],
                           nodes={"Map Business Answers": [{}], "Map Typeform Answers": [m]})[0]
        first = out["content"].split("\n")[0]
        self.assertEqual(first, "**Finished Ads Offer: Indicators & Algos**")
        self.assertIn("Sells: TV indicator $97/mo", out["content"])
        self.assertLessEqual(len(out["content"]), 2000)

    def test_dfy_card_untouched(self):
        m = tf_map(tf_payload("vo5b0ncp", DFY_SITUATIONS[0], LIQUID[1]))
        card = {"content": "**Finished DFY**\n\nSituation: x\n", "tags": []}
        out = n8n_node.run(n8n_node.code(TF, "Add Business Line"), input_items=[card],
                           nodes={"Map Business Answers": [{}], "Map Typeform Answers": [m]})[0]
        self.assertEqual(out["content"], card["content"])
# ---------- Reactivation F/D canonical SMS suppression rule ----------
REACT_F = "JNnXlDJ8oq3WakYM"
SUPPRESS = "Suppress: canonical SMS rule v1"
CLIENT_TAGS = ["customer-dfy", "customer dfy", "customer-lt", "closed-dfy", "software-client"]
LEAD_TAGS = ["dormant", "blast-ok-2026-09-30", "needs-verification", "manual reactivation", "kit-optin",
             "dfy-partial", "bf-sms-2026-11-27", "client-call-notes", "software-trial-optin"]


def suppress(contacts):
    out = n8n_node.run(n8n_node.code(REACT_F, SUPPRESS), input_items=contacts)
    return {c["id"] for c in out}


@n8n_node.needs_node
class ReactivationClientSuppress(unittest.TestCase):
    """SUPPRESS-SWCLIENT (Andy 16 Dec): a client tagged only software-client (a DFY client)
    was released into the reactivation texts. Any client tag, in any case or padding, keeps a contact out."""

    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(CLIENT_TAGS), st.lists(st.sampled_from(LEAD_TAGS), max_size=4),
           st.sampled_from(["", " ", "  "]), st.booleans())
    def test_client_tag_always_suppressed(self, tag, extra, pad, upper):
        t = pad + (tag.upper() if upper else tag) + pad
        c = {"id": "client", "tags": extra + [t], "phone": "+12125550134"}
        self.assertEqual(suppress([c, {"id": "lead", "tags": extra, "phone": "+12125550135"}]), {"lead"})

    @settings(max_examples=40, deadline=None)
    @given(st.lists(st.sampled_from(LEAD_TAGS), max_size=5))
    def test_plain_leads_pass(self, tags):
        self.assertEqual(suppress([{"id": "lead", "tags": tags, "phone": "+12125550135"}]), {"lead"})


# ---------- 16 Dec: form did not save, booked anyway ----------
BACKSTOP = "7HUTA1vCzqGAuoZz"
CLIENTS = ["customer-dfy", "software-client", "client", "customer"]
SOURCES = [("youtube", "organic", "channel-about"), ("fb", "paid", "TD01"), ("ig", "", ""), ("", "", "")]


def cal_url(email, tier=None, guests=False, src=("", "", "")):
    q = ["name=Ann%20Lee", "email=" + email.replace("@", "%40"), "phone=%2B15550100000"]
    if tier:
        q.append("tier=" + tier)
    if guests:
        q.append("guests=")
    for k, v in zip(("utm_source", "utm_medium", "utm_campaign"), src):
        if v:
            q.append(k + "=" + v)
    return "https://businessgrowr.com/dfy-calendar?" + "&".join(q)


def decide(visits, tf_items, tags):
    pick = {"prospectId": "p1", "email": "ann@lead.test", "name": "Ann Lee", "phone": "", "createdAt": 1797447491234}
    journey = {"data": [{"kind": "page_visit", "at": at, "url": u} for at, u in visits]}
    ghl = {"contact": {"id": "c1", "tags": tags} if tags is not None else None}
    return n8n_node.run(n8n_node.code(BACKSTOP, "Decide"),
                        nodes={"Pick New": [pick], "Callix Journey": [journey], "Typeform By Email": [tf_items]},
                        input_items=[ghl])


@n8n_node.needs_node
class FormSaveBackstop(unittest.TestCase):
    """FORMSAVE-BACKSTOP1 (Andy 16 Dec "make sure that doesn't happen, so we don't miss out on leads"): a person who
    reached /dfy-calendar from the application with no saved Typeform answers becomes an opt-in; anyone whose answers
    saved, who already opted in today, or who is a client never does."""

    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from([None, "lt5k"]), st.booleans(), st.sampled_from(SOURCES),
           st.sampled_from([None, [], ["calendly-book"]]))
    def test_lost_form_becomes_lead(self, tier, guests, src, tags):
        out = decide([(1797447490000, cal_url("ann@lead.test", tier, guests, src))], {"items": []}, tags)
        self.assertEqual(len(out), 1)
        o = out[0]
        want = "Under $5K" if tier == "lt5k" else ("$5K or more" if guests else "unknown")
        self.assertEqual(o["money"], want)
        self.assertEqual(o["lt5k"], tier == "lt5k")
        self.assertEqual(o["email"], "ann@lead.test")
        self.assertEqual(o["dayET"], "2026-12-16")
        self.assertEqual(o["source"].startswith("unknown"), not src[0])

    @settings(max_examples=40, deadline=None)
    @given(st.sampled_from(["completed", "partial"]), st.sampled_from([None, "lt5k"]))
    def test_saved_answers_skip(self, kind, tier):
        items = {"items": [{"response_type": kind, "answers": [{"type": "text", "text": "x"}]}]}
        self.assertEqual(decide([(1797447490000, cal_url("ann@lead.test", tier))], items, []), [])

    @settings(max_examples=40, deadline=None)
    @given(st.sampled_from(CLIENTS + ["optin-stl-et-2026-12-16", "form-save-lost-2026-12-16"]), st.booleans())
    def test_clients_and_todays_optins_skip(self, tag, upper):
        t = tag.upper() if upper else tag
        self.assertEqual(decide([(1797447490000, cal_url("ann@lead.test", "lt5k"))], {"items": []}, [t]), [])

    @settings(max_examples=30, deadline=None)
    @given(st.sampled_from(["https://businessgrowr.com/book-a-call-vsl?utm_source=youtube",
                            "https://businessgrowr.com/dfy-calendar", "https://businessgrowr.com/dfy-calendar?tier=lt5k"]))
    def test_no_calendar_link_with_email_skip(self, url):
        self.assertEqual(decide([(1797447490000, url)], {"items": []}, []), [])

    def test_pick_new_excludes_before_go_live_and_tests(self):
        now = 1797460000000
        rows = [{"_id": "a", "email": "old@lead.test", "createdAt": 1797447491234},
                {"_id": "b", "email": "zztest@lead.test", "createdAt": now - 600000},
                {"_id": "c", "email": "x@example.com", "createdAt": now - 600000},
                {"_id": "d", "email": "new@lead.test", "createdAt": now - 120000},
                {"_id": "e", "email": "ok@lead.test", "createdAt": now - 600000}]
        js = n8n_node.code(BACKSTOP, "Pick New")
        r = n8n_node.run(js, input_items=[{"data": rows}], now_ms=now, full=True)
        self.assertEqual([i["prospectId"] for i in r["out"]], ["e"])
        again = n8n_node.run(js, input_items=[{"data": rows}], now_ms=now + 300000, static={"seen": {"e": now}})
        self.assertEqual([i["prospectId"] for i in again], ["d"])  # each prospect looked at once (Decide marks it)


def noform_card(visits, lookup, has_form=False):
    content = ("**Booked By:** Calendly (no form attribution)\n**Lead history:** " +
               ("Typeform 1 Dec" if has_form else "no Typeform on file") +
               "\n\n**Liquid to invest**\n—\n\n**How they heard about us**\n—" + PINGS)
    nodes = {"Ad Names + Cost": [{"content": content, "contactId": "c1", "phone": "+15550100000"}],
             "Mark Reschedule": [{"isReschedule": False}],
             "Post Discord Webhook": [{"id": "m1", "timestamp": "2026-12-16T18:58:31Z"}],
             "GHL GET Contact": [{"contact": {"dateAdded": "2026-12-16T18:58:00Z"}}],
             "PB Calls BG Line": [{"data": []}], "PB Calls Reactivation Line": [{"data": []}],
             "Callix Lookup (no form)": [lookup],
             "Callix Journey (no form)": [{"data": [{"kind": "page_visit", "at": at, "url": u} for at, u in visits]}]}
    return n8n_node.run(n8n_node.code(CARD, "Setter + STL Check"), nodes=nodes, input_items=[{}])[0]


@n8n_node.needs_node
class NoFormCardFromCallix(unittest.TestCase):
    """NOFORM-CALLIX1 (Andy 16 Dec "build that booking card for source and money"): a #new-calls card with no Typeform
    on file gets Liquid to invest from the calendar link's tier and How they heard from Callix; cards with a form are
    left alone; nothing is invented when Callix has nothing."""

    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from([None, "lt5k"]), st.booleans(), st.sampled_from(SOURCES))
    def test_fills_money_and_source(self, tier, guests, src):
        visits = [(1, "https://businessgrowr.com/book-a-call-vsl?utm_source=%s&utm_medium=%s&utm_campaign=%s" % src)
                  if src[0] else (1, "https://businessgrowr.com/book-a-call-vsl"),
                  (2, cal_url("ann@lead.test", tier, guests))]
        o = noform_card(visits, {"data": {"_id": "p1"}})
        c = o["content"]
        money = "Under $5K" if tier == "lt5k" else ("$5K or more" if guests else "")
        if money:
            self.assertIn("**Liquid to invest**\n" + money + " _(", c)
        else:
            self.assertIn("**Liquid to invest**\n—", c)
        self.assertEqual("**How they heard about us**\n—" in c, not src[0])
        self.assertTrue(c.endswith(PINGS))
        self.assertLessEqual(len(c), 2000)

    def test_lookup_first_utm_fallback(self):
        o = noform_card([(2, cal_url("ann@lead.test", "lt5k"))], {"data": [{"_id": "p", "firstUtmSource": "fb",
                                                                           "firstUtmCampaign": "TD01"}]})
        self.assertIn("**How they heard about us**\nMeta (TD01) _(from Callix)_", o["content"])

    @settings(max_examples=20, deadline=None)
    @given(st.sampled_from([None, "lt5k"]))
    def test_card_with_form_untouched(self, tier):
        o = noform_card([(2, cal_url("ann@lead.test", tier, src=("youtube", "organic", "x")))], {}, has_form=True)
        self.assertIn("**Liquid to invest**\n—", o["content"])
        self.assertIn("**How they heard about us**\n—", o["content"])


# ---------- Reactivation E: Whop buyer -> GHL contact by phone when the email misses ----------
WHOP_E = "x0eTxFkbegpRTcKU"
WHOOK = "Whop Webhook (payment.succeeded)"


def whop_phone(data):
    return n8n_node.run(n8n_node.code(WHOP_E, "Whop phone (DFY)"), nodes={WHOOK: [{"body": {"data": data}}]})


def phone_matches(last10, contacts):
    out = n8n_node.run(n8n_node.code(WHOP_E, "Phone match check (DFY)"),
                       nodes={"Whop phone (DFY)": [{"last10": last10}]},
                       input_items=[{"contacts": contacts, "total": len(contacts)}])
    return {c["id"] for c in out}


@n8n_node.needs_node
class WhopPhoneMatch(unittest.TestCase):
    """WHOP-PHONE1 (Andy 16 Dec): a client paid on Whop with another email than his GHL contact,
    so the sync never tagged him a client. The fallback matches by phone, and only on the same last 10 digits."""

    @settings(max_examples=60, deadline=None)
    @given(phone10, st.sampled_from(["{d}", "1{d}", "+1{d}", "+1 ({a}) {b}-{c}", "1-{a}-{b}-{c}", "{a}.{b}.{c}"]),
           st.sampled_from(["customer_phone", "user", "billing_address"]))
    def test_any_us_format_normalises(self, d, fmt, where):
        raw = fmt.format(d=d, a=d[:3], b=d[3:6], c=d[6:])
        data = {"customer_phone": raw} if where == "customer_phone" else {where: {"phone": raw}}
        self.assertEqual(whop_phone(data), [{"phone": "+1" + d, "last10": d}])

    @settings(max_examples=30, deadline=None)
    @given(st.sampled_from([None, "", "n/a", "12345", "555-1234"]))
    def test_no_usable_phone_stops_branch(self, raw):
        self.assertEqual(whop_phone({"customer_phone": raw, "user": {"email": "zztest@example.com"}}), [])

    @settings(max_examples=60, deadline=None)
    @given(phone10, phone10, st.sampled_from(["+1{d}", "{d}", "(+1) {d}"]))
    def test_only_same_last10_is_tagged(self, want, other, fmt):
        assume(want != other)
        got = phone_matches(want, [{"id": "match", "phone": fmt.format(d=want)},
                                   {"id": "decoy", "phone": "+1" + other}, {"id": "nophone"}])
        self.assertEqual(got, {"match"})

    def test_no_contacts_is_no_match(self):
        self.assertEqual(phone_matches("2125550143", []), set())


# ---------- Typeform -> GHL contact: typed money amount (FORM-FRICTION-1217, Andy 17 Dec) ----------
LIQUID_BUCKETS = [(0, 5000, "Less Than $5k"), (5000, 10000, "$5,000 to $10,000"), (10000, 20000, "$10,000 to $20,000"),
                  (20000, 50000, "$20,000 to $50,000"), (50000, 10**9, "$50,000+")]


def tf_typed(amount, extra=()):
    p = tf_payload("vo5b0ncp", DFY_SITUATIONS[0], LIQUID[0], extra=extra)
    ans = p["body"]["form_response"]["answers"]
    ans[:] = [a for a in ans if a["field"]["ref"] != LIQUID_REF]
    ans.append({"type": "number", "number": amount, "field": {"id": "nX", "ref": "invest_amount"}})
    return p


@n8n_node.needs_node
class TypedMoneyAmount(unittest.TestCase):
    @settings(max_examples=80, deadline=None)
    @given(st.integers(min_value=0, max_value=5_000_000))
    def test_typed_amount_buckets_into_old_labels(self, amount):
        o = tf_map(tf_typed(amount))
        want = next(lbl for lo, hi, lbl in LIQUID_BUCKETS if lo <= amount < hi)
        self.assertEqual(o["liquid"], want)  # DQ card, lt5k tag and GHL field keep reading the old labels
        self.assertIn(want, [c["field_value"] for c in o["upsertBody"]["customFields"]])
        self.assertEqual(o["liquidTyped"], str(amount))

    def test_boundaries(self):
        for amount, want in [(4999, "Less Than $5k"), (5000, "$5,000 to $10,000"), (49999, "$20,000 to $50,000"),
                             (50000, "$50,000+")]:
            self.assertEqual(tf_map(tf_typed(amount))["liquid"], want)

    @settings(max_examples=20, deadline=None)
    @given(st.sampled_from(LIQUID))
    def test_old_choice_answers_unchanged(self, liquid):
        o = tf_map(tf_payload("vo5b0ncp", DFY_SITUATIONS[0], liquid))
        self.assertEqual(o["liquid"], liquid)
        self.assertEqual(o["liquidTyped"], "")

    def test_new_text_answers_passed_on(self):
        o = tf_map(tf_typed(15000, extra=[("why_us", "Saw the case studies"), ("about_you", "x" * 120)]))
        self.assertEqual(o["whyUs"], "Saw the case studies")
        self.assertEqual(o["aboutYou"], "x" * 120)

    def test_card_lines_for_new_answers(self):
        m = tf_map(tf_typed(15000, extra=[("why_us", "Saw the case studies"), ("about_you", "y" * 900)]))
        self.assertEqual(m["adsLabel"], "")  # DFY card keeps its DFY title
        self.assertIn("Typed cash: $15,000", m["adsLines"])
        self.assertIn("Why us: Saw the case studies", m["adsLines"])
        self.assertIn("About them: " + "y" * 600, m["adsLines"])  # capped so the card stays under Discord's 2,000


# ---------- FORM-FRICTION-1217: daily DQ report reads the typed money amount ----------
DQWF = "Y5lc6thpMizdypyX"
SIT_OK = "I run a trading community that's already generating revenue"


def dq_item(sit, money=None, band=None, ad=None, at="2026-12-16T15:00:00Z"):
    ans = [{"type": "choice", "choice": {"label": sit}, "field": {"id": "8B8gfFXNgV4N"}}]
    if money is not None:
        ans.append({"type": "number", "number": money, "field": {"id": "UZUKUVABRaaZ", "ref": "invest_amount"}})
    if band is not None:
        ans.append({"type": "choice", "choice": {"label": band}, "field": {"id": "q38RpQuP1ia2"}})
    return {"submitted_at": at, "answers": ans, "hidden": {"ad_id": ad} if ad else {}}


@n8n_node.needs_luxon
class DqReportTypedMoney(unittest.TestCase):
    def report(self, items):
        return n8n_node.run(n8n_node.code(DQWF, "Build DQ Report"), {"Build Dates": [{"yesterdayIso": "2026-12-16"}]},
                            input_items=[{"items": items}], static={}, execution={"id": "t", "mode": "manual"})[0]

    def test_typed_amounts_counted_not_mid_form(self):
        r = self.report([dq_item(SIT_OK, money=3000), dq_item(SIT_OK, money=15000), dq_item("None of these apply to me"),
                         dq_item(SIT_OK, band="$5,000 to $10,000"), dq_item(SIT_OK, band="Less Than $5k")])
        self.assertEqual(r["day"], {"applicants": 5, "dq1": 1, "dq2": 2, "qualified": 2, "inflight": 0})
        self.assertFalse(r["post"])  # manual run never posts

    @settings(max_examples=40, deadline=None)
    @given(st.lists(st.integers(min_value=0, max_value=200000), min_size=1, max_size=8))
    def test_property_gate2_dq_iff_under_5000(self, amounts):
        r = self.report([dq_item(SIT_OK, money=n) for n in amounts])
        self.assertEqual(r["day"]["dq2"], sum(1 for n in amounts if n < 5000))
        self.assertEqual(r["day"]["qualified"], sum(1 for n in amounts if n >= 5000))
        self.assertEqual(r["day"]["inflight"], 0)


# ---------- SWARM-RACE1: two status posts in the same second, only the first logged one goes out ----------
SWARM = "DbWsLlIWeT1sdSzj"
T0 = 1_797_981_874_000  # 22 Dec 2026, 6:24 PM ET


def swarm_row(i, kind="eod", head="ads-head", day="2026-12-22", posted=True, at=T0):
    iso = dt.datetime.fromtimestamp(at / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return {"id": i, "kind": kind, "head": head, "day_et": day, "posted": posted, "posted_at": iso,
            "ok": posted, "note": "posted" if posted else "refused earlier"}


def settle(me, log):
    return n8n_node.run(n8n_node.code(SWARM, "Settle"), {"Log post": [me], "Check post": [me]}, input_items=log)[0]


@n8n_node.needs_node
class SwarmStatusRace(unittest.TestCase):
    @settings(max_examples=100, deadline=None)
    @given(st.sampled_from(["plan", "eod", "rules", "update"]), st.sets(st.integers(1, 9999), min_size=1, max_size=6), st.randoms())
    def test_exactly_the_first_logged_post_wins(self, kind, ids, rnd):
        log = [swarm_row(i, kind) for i in ids]
        rnd.shuffle(log)
        self.assertEqual([r["id"] for r in log if settle(r, log)["posted"]], [min(ids)])

    def test_other_heads_kinds_days_and_refused_rows_never_block(self):
        me = swarm_row(50)
        log = [me, swarm_row(1, head="show-head"), swarm_row(2, kind="plan"), swarm_row(3, day="2026-12-21"),
               swarm_row(4, posted=False)]
        self.assertTrue(settle(me, log)["posted"])

    def test_update_gap_is_50_minutes(self):
        me = swarm_row(9, "update")
        self.assertFalse(settle(me, [swarm_row(8, "update", at=T0 - 49 * 60000), me])["posted"])
        self.assertTrue(settle(me, [swarm_row(8, "update", at=T0 - 50 * 60000), me])["posted"])

    def test_draft_cap_is_8_a_day(self):
        log = [swarm_row(i, "draft") for i in range(1, 11)]
        self.assertEqual([settle(r, log)["posted"] for r in log], [True] * 8 + [False] * 2)

    def test_refused_post_stays_refused_with_its_reason(self):
        me = swarm_row(5, posted=False)
        out = settle(me, [me])
        self.assertEqual((out["ok"], out["posted"], out["note"]), (False, False, "refused earlier"))


BRIDGE, FORMATTER = "vJbD5SqvkKLlUdLA", "j5ON1VfuPkIEZoB8"
NOW = 1_798_300_000_000
OUR_EMAIL = "most discords lose january in december. me too, hopping on the call\nAndy Pham\nBusinessGrowR LLC"
QUOTES = ["\n\nOn Wed, Dec 16, 2026 at 11:01 AM Andy Pham <a@example.com> wrote:\n> %s\n> unsubscribe",
          "\n\nOn Wed, Dec 16, 2026 at 11:01 AM Andy Pham\n<a@example.com> wrote:\n\n> %s\n\n> unsubscribe",
          "\n\nFrom: Andy Pham <a@example.com>\nSent: Wednesday\nTo: x\nSubject: y\n\n%s\nunsubscribe",
          "\n\nAm Donnerstag, Dezember 17, 2026 schrieb Andy <a@example.com>:\n\n%s\nunsubscribe"]
quoted = st.builds(lambda q, sig: sig + q % OUR_EMAIL.replace("\n", "\n> "), st.sampled_from(QUOTES),
                   st.sampled_from(["", "\n\nSent from my iPhone", "\n\nGet Outlook for Android"]))
own_words = st.sampled_from(["January", "January.", "me too", "nvm im in", "stop emailing me", "what does this cost", ">20k a month"])


def bridge(convs, lists):
    """The live bridge from GHL's conversation list to the reply it hands on: [] = dropped."""
    kept = n8n_node.run(n8n_node.code(BRIDGE, "Filter fresh inbound"), input_items=[{"conversations": convs}], now_ms=NOW)
    if not kept:
        return []
    items = [{"messages": {"messages": lists[k["conversation_id"]]}} for k in kept]
    return n8n_node.run(n8n_node.code(BRIDGE, "Keep inbound email"), nodes={"Filter fresh inbound": kept},
                        input_items=items, now_ms=NOW)


def conv(cid, body, email="lead@example.com"):
    return {"id": cid, "contactId": "c" + cid, "email": email, "lastMessageDirection": "inbound",
            "lastMessageType": "TYPE_EMAIL", "lastMessageDate": NOW - 60_000, "lastMessageBody": body}


def listed(cid, body, direction="inbound"):
    return {"id": "m" + cid, "conversationId": cid, "type": 3, "direction": direction,
            "dateAdded": n8n_node.iso(NOW - 60_000), "body": body}


def working_deal(is_email, tags="", stage=None, status="open"):
    """'move', 'create' or 'leave': what the formatter does with the Sales OS deal after a reply."""
    opps = [{"id": "o1", "status": status, "pipelineId": "zd7BuJAB5oCboT0sqsiD", "pipelineStageId": stage}] if stage else []
    out = n8n_node.run(n8n_node.code(FORMATTER, "Pick Working opp"), input_items=[{"opportunities": opps}],
                       nodes={"Format Discord message1": [{"contact_id": "c1", "is_email": is_email}],
                              "GHL Webhook (reply)": [{"body": {"tags": tags}}]})
    return ("move" if out[0]["has_opp"] else "create") if out else "leave"


@n8n_node.needs_node
class EmailQuotePeel(unittest.TestCase):
    """EMAIL-QUOTE-PEEL1 (26 Dec 2026): an email reply is judged on what the sender typed. Quoting our email, a phone
    signature, or a word that is also in our email dropped real replies before anyone saw them."""

    @settings(max_examples=100, deadline=None)
    @given(own_words, quoted)
    def test_a_quoted_reply_arrives_with_only_their_words(self, own, quote):
        got = bridge([conv("1", own + quote)], {"1": [listed("1", OUR_EMAIL)]})
        self.assertEqual([g["message_body"] for g in got], [own])

    @settings(max_examples=60, deadline=None)
    @given(quoted)
    def test_our_own_text_never_arrives(self, quote):
        for c in (conv("1", OUR_EMAIL), conv("1", quote.lstrip()), conv("1", "see you there", "x@businessgrowr.com")):
            self.assertEqual(bridge([c], {"1": [listed("1", OUR_EMAIL)]}), [])

    def test_a_dropped_candidate_does_not_hold_up_the_next(self):
        ours = "most discords lose january in december and here is how we fix that"
        got = bridge([conv("1", ours), conv("2", "January")], {"1": [listed("1", ours, "outbound")], "2": [listed("2", OUR_EMAIL)]})
        self.assertEqual([g["contact_id"] for g in got], ["c2"])

    def test_long_input_does_not_hang(self):
        for body in ("On our side we have 900 members paying monthly " * 400, "On a\n" * 4000, "> " * 9000):
            bridge([conv("1", body)], {"1": []})

    @settings(max_examples=60, deadline=None)
    @given(own_words.filter(lambda w: len(w) < 40), st.sampled_from(["email", "sms"]))
    def test_formatter_keeps_a_short_email_reply(self, own, channel):
        hook = {"body": {"channel": channel, "direction": "inbound", "message": {"type": 3 if channel == "email" else 2, "body": own}}}
        out = n8n_node.run(n8n_node.code(FORMATTER, "Classify last outbound"), nodes={"GHL Webhook (reply)": [hook]},
                           input_items=[{"messages": [listed("1", OUR_EMAIL)]}], now_ms=NOW)[0]
        if channel == "email":
            self.assertNotIn("hard_rule_drop", out)
        elif own == "January":
            self.assertEqual(out["hard_rule_drop"], "ECHO_LAST_OUTBOUND_30M")

    def test_email_reply_never_moves_a_deal_back_or_opens_one_for_a_client(self):
        ahead = ["a347b7a5-2f2d-452f-b93a-7fa159c83748", "30cd2bdc-636a-43bb-9c60-266e1731c3ac",
                 "62d84252-6d9a-4338-8f44-72dd2f955cfb", "13545d26-9f80-408f-aed4-1b0abeadea8d"]
        for stage in ahead:
            self.assertEqual(working_deal(True, stage=stage), "leave")
            self.assertEqual(working_deal(False, stage=stage), "move")
        for tag in ("client", "customer", "customer-dfy", "customer dfy", "closed-lt", "software-client", "blast-exclude-customer"):
            self.assertEqual(working_deal(True, tags="x, " + tag), "leave")
        self.assertEqual(working_deal(True, stage="any", status="won"), "leave")
        self.assertEqual(working_deal(True, stage="any"), "move")
        self.assertEqual(working_deal(True), "create")

    def test_email_search_also_reads_won_deals(self):
        expr = n8n_node.fixture(FORMATTER)["expressions"]["Search BG Sales OS opp.url"][len("={{"):-len("}}")]
        for is_email, want in ((True, ""), (False, "&status=open")):
            got = n8n_node.run("return [{ json: { v: " + expr + " } }];", nodes={"Format Discord message1": [{"is_email": is_email}]})
            self.assertEqual(got[0]["v"], want)

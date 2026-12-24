"""Property tests for the B1 DFY outcome marker (n8n ekl0X6e0Y67H7bFn).

The Code nodes are script copies of the live workflow, redacted (version and source hashes in tests/fixtures/n8n/ekl0X6e0Y67H7bFn.json),
run through node.js. Each test names the fix it holds in place:
  SR-1   show-rate rule (Andy 25 Nov): reschedule / can't make it = CANCELLED, never a no-show
  OUTCOME-1125  fresh pass 45-180 min, final pass 6h-72h, 3h-6h skipped; final pass decides a clean no-show itself
  JOIN-1202     a lead who texted "i'm here / tried calling" in the slot is never auto no-show
  MOVED-1203    a move text, a rebooking, or another upcoming booking is never auto no-show
  OVERLAP-1129  a closer recording that belongs to another booked lead does not change the decision
  FAILSAFE      Fathom or Callix unreadable is never auto no-show
  RESCHED-1213  "can we do 430?" / "not gonna be back home in time" before the call = CANCELLED (Albert 10 Dec)
  PHONE-1223    a demo held by phone (10+ min dial to the lead in the slot) is never auto no-show
"""
import datetime as dt
import os
import re
import sys
import unittest
from zoneinfo import ZoneInfo

from hypothesis import given, settings, strategies as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import n8n_node  # noqa: E402

WF = "ekl0X6e0Y67H7bFn"
MIN = 60_000
NOW = 1_764_705_600_000  # 2 Dec 2026 20:00 UTC
CHI = ZoneInfo("America/Chicago")
JAY_GHL = "GHL_USER_A"
DFY_CAL = "DFY_CAL_1"
DECISIONS = {"SHOWED", "NOSHOW", "CANCELLED", "UNSURE", "SKIP"}

FIRST = ["jordan", "maria", "deshawn", "li", "ahmed", "keisha", "tomas"]
LAST = ["rivera", "nguyen", "okafor", "smith", "haddad", "kowalski"]
JOIN_SLOT = ["i'm here", "Im here now", "tried calling you", "are you on?", "i'm waiting", "I'm on now"]
JOIN_ANY = ["I'm in the zoom", "nobody was there", "where's the link", "no one showed up"]
CANCEL = ["need to cancel", "can we reschedule", "can't make it", "something came up", "stuck at work", "another day?",
          "Sorry can we do 430?", "Not gonna be back home in time", "won't be home in time", "can we do 4:30 instead"]
RESCHED_1213 = ["Sorry can we do 430?", "Not gonna be back home in time", "I won't be back in time", "can't get there in time",
                "can we do 5", "can you do it at 4:30?"]
MOVE = ["can we do tomorrow", "I thought I booked it for later", "wrong day sorry", "can you make 3pm work", "on the 4th?"]
NEUTRAL = ["ok", "thanks", "sounds good", "cool", "got it"]

skip_no_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")


def chi(ms):
    return dt.datetime.fromtimestamp(ms / 1000, CHI).strftime("%Y-%m-%d %H:%M:%S")


def iso(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def sms(body, t):
    return {"direction": "inbound", "messageType": "TYPE_SMS", "body": body, "dateAdded": iso(t)}


@st.composite
def scenario(draw, pass_=None, clean=False):
    p = pass_ or draw(st.sampled_from(["fresh", "final"]))
    ago = draw(st.integers(45, 180) if p == "fresh" else st.integers(360, 72 * 60))
    en = NOW - ago * MIN
    stt = en - 60 * MIN
    name = draw(st.sampled_from(FIRST)) + " " + draw(st.sampled_from(LAST))
    email = name.replace(" ", ".") + "@example.com"
    a = {"id": "A1", "calendarId": DFY_CAL, "contactId": "C1", "assignedUserId": JAY_GHL, "startMs": stt, "endMs": en,
         "status": "confirmed", "pass": p, "startET": "x", "name": name.title(), "email": email, "zoomId": "8001",
         "inviteeUri": "https://api.calendly.com/invitees/1"}
    self_evt = {"id": "A1", "calendarId": DFY_CAL, "dateAdded": chi(stt - 3 * 24 * 60 * MIN), "startTime": chi(stt),
                "appointmentStatus": "confirmed"}
    s = {"a": a, "msgs": [], "cap": {"events": [self_evt]}, "calendly": {"resource": {"status": "active"}},
         "fathom": [{"items": []}], "callix": [{"data": []}], "owners": [], "texts": set()}
    if clean:
        return s
    if draw(st.booleans()):
        s["calendly"] = {"resource": {"status": draw(st.sampled_from(["active", "canceled"]))}}
    for _ in range(draw(st.integers(0, 3))):
        kind = draw(st.sampled_from(["join_slot", "join", "cancel", "move", "neutral"]))
        if kind == "join_slot":
            t = draw(st.integers(stt - 10 * MIN, min(en + 15 * MIN, NOW)))
        elif kind == "join":
            t = draw(st.integers(stt - 3 * 60 * MIN, min(stt + 3 * 60 * MIN, NOW)))
        elif kind == "cancel":
            t = draw(st.integers(stt - 24 * 60 * MIN, min(stt + 3 * 60 * MIN, NOW)))
        elif kind == "move":
            t = draw(st.integers(stt - 24 * 60 * MIN, stt + 15 * MIN))
        else:
            t = draw(st.integers(stt - 24 * 60 * MIN, NOW))
        bank = {"join_slot": JOIN_SLOT, "join": JOIN_ANY, "cancel": CANCEL, "move": MOVE, "neutral": NEUTRAL}[kind]
        s["msgs"].append(sms(draw(st.sampled_from(bank)), t))
        s["texts"].add(kind)
    if draw(st.booleans()):  # another booking for this contact, booked before the slot, starting later = a moved call
        s["cap"]["events"].append({"id": "A2", "calendarId": DFY_CAL, "dateAdded": chi(stt - 60 * MIN),
                                   "startTime": chi(NOW + draw(st.integers(1, 5 * 24 * 60)) * MIN),
                                   "appointmentStatus": draw(st.sampled_from(["confirmed", "new", "cancelled"]))})
        s["texts"].add("other_booking")
    if draw(st.integers(0, 9)) == 0:
        s["fathom"] = [{"error": "timeout"}]
        s["texts"].add("unreadable")
    if draw(st.integers(0, 9)) == 0:
        s["callix"] = [{"error": "timeout"}]
        s["texts"].add("unreadable")
    return s


def nodes_for(s):
    a = s["a"]
    raw = {"id": a["id"], "calendarId": a["calendarId"], "startTime": iso(a["startMs"]), "endTime": iso(a["endMs"]),
           "notes": "Name: %s\nEmail: %s" % (a["name"], a["email"]), "address": "https://zoom.us/j/" + a["zoomId"]}
    return {
        "Build Window": [{"mode": "dry_run", "nowMs": NOW, "test": False, "replay": False, "finalMaxMin": 72 * 60}],
        "Collect Appointments": [a],
        "Calendly Get Invitee": [s["calendly"]],
        "GHL Get Messages": [{"messages": {"messages": s["msgs"]}}],
        "GHL Contact Appointments": [s["cap"]],
        "Fathom List Meetings": s["fathom"],
        "Callix List Calls": s["callix"],
        "Callix Get Prospect": [{}],
        "Discord Read #sales-eod": [{}],
        "GHL List DFY Appointments": [{"events": [raw] + s["owners"]}],
        "GHL List Extended DFY Appointments": [{"events": []}],
    }


def decide(s):
    out = n8n_node.run(n8n_node.code(WF, "Decide Outcome"), nodes_for(s))
    rows = [r for r in out if not r.get("SUMMARY")]
    assert len(rows) == 1, out
    return rows[0]


@skip_no_node
class DecideOutcome(unittest.TestCase):
    @settings(max_examples=300, deadline=None)
    @given(scenario())
    def test_decision_shape(self, s):
        r = decide(s)
        self.assertIn(r["decision"], DECISIONS)
        put = {"SHOWED": "showed", "NOSHOW": "noshow", "CANCELLED": "cancelled"}.get(r["decision"])
        self.assertEqual(r["wouldPut"], put)
        if r["ourMiss"]:
            self.assertEqual(r["decision"], "SHOWED")

    @settings(max_examples=400, deadline=None)
    @given(scenario())
    def test_never_noshow_with_doubt(self, s):
        """SR-1, JOIN-1202, MOVED-1203, FAILSAFE: any join, cancel, move text, other booking or unreadable source."""
        doubt = s["texts"] & {"join_slot", "join", "cancel", "move", "other_booking", "unreadable"}
        if doubt:
            self.assertNotEqual(decide(s)["decision"], "NOSHOW", sorted(doubt))

    @settings(max_examples=150, deadline=None)
    @given(scenario(), st.sampled_from(["cancel", "rescheduled"]))
    def test_reschedule_is_cancelled_not_noshow(self, s, how):
        """SR-1: a final-pass call the lead cancelled or Calendly rescheduled is CANCELLED (or UNSURE), never NOSHOW."""
        s["a"]["pass"] = "final"
        if how == "cancel":
            s["msgs"].append(sms("so sorry, need to cancel", s["a"]["startMs"] - 2 * 60 * MIN))
        else:
            s["calendly"] = {"resource": {"status": "canceled", "rescheduled": True}}
        self.assertIn(decide(s)["decision"], {"CANCELLED", "UNSURE", "SHOWED"})

    @settings(max_examples=150, deadline=None)
    @given(scenario(pass_="final", clean=True), st.sampled_from(RESCHED_1213), st.integers(5, 23 * 60))
    def test_time_change_text_before_call_is_cancelled(self, s, text, before_min):
        """RESCHED-1213: Albert 10 Dec texted "Sorry can we do 430?" / "Not gonna be back home in time" 20 min before; final pass = CANCELLED."""
        s["msgs"].append(sms(text, s["a"]["startMs"] - before_min * MIN))
        self.assertEqual(decide(s)["decision"], "CANCELLED", text)

    @settings(max_examples=150, deadline=None)
    @given(scenario())
    def test_recording_with_lead_is_showed(self, s):
        a = s["a"]
        if "unreadable" in s["texts"]:
            s["fathom"] = [{"items": []}]
        s["fathom"][0]["items"].append({
            "recording_id": 9, "recording_start_time": iso(a["startMs"] + 2 * MIN), "recording_end_time": iso(a["endMs"]),
            "calendar_invitees": [{"email": a["email"], "name": a["name"]}], "recorded_by": {"email": "closer-a@team.example"},
            "meeting_url": "https://zoom.us/j/" + a["zoomId"], "title": "Demo"})
        self.assertEqual(decide(s)["decision"], "SHOWED")

    @settings(max_examples=100, deadline=None)
    @given(scenario(pass_="final", clean=True))
    def test_final_clean_noshow_decides_itself(self, s):
        """OUTCOME-1125: 6h+ after the call, no evidence, no texts, nothing else booked = NOSHOW, not left pending."""
        self.assertEqual(decide(s)["decision"], "NOSHOW")

    @settings(max_examples=150, deadline=None)
    @given(scenario(pass_="final", clean=True), st.sampled_from(JOIN_SLOT), st.integers(-10, 75))
    def test_final_in_slot_join_text_is_our_miss(self, s, text, at_min):
        """JOIN-1202: an in-slot "i'm here" or "tried calling" text means the lead was there; the final pass counts it as showed + our miss."""
        s["msgs"].append(sms(text, s["a"]["startMs"] + at_min * MIN))
        r = decide(s)
        self.assertEqual((r["decision"], r["ourMiss"]), ("SHOWED", True), text)

    @settings(max_examples=150, deadline=None)
    @given(scenario(clean=True), st.integers(1, 7 * 24 * 60), st.sampled_from(["confirmed", "new"]))
    def test_upcoming_booking_guard(self, s, ahead_min, status):
        """MOVED-1203 (4): a lead with another upcoming booking (booked after this slot) is never auto no-show, in either pass."""
        s["cap"]["events"].append({"id": "A3", "calendarId": DFY_CAL, "dateAdded": chi(s["a"]["endMs"] + 5 * MIN),
                                   "startTime": chi(NOW + ahead_min * MIN), "appointmentStatus": status})
        self.assertNotEqual(decide(s)["decision"], "NOSHOW")

    @settings(max_examples=100, deadline=None)
    @given(scenario(clean=True), st.sampled_from(["new", "cancelled", "noshow", "showed"]))
    def test_not_confirmed_is_skipped(self, s, status):
        s["a"]["status"] = status
        self.assertEqual(decide(s)["decision"], "SKIP")

    @settings(max_examples=200, deadline=None)
    @given(scenario(), st.integers(10, 60), st.sampled_from(FIRST), st.sampled_from(LAST))
    def test_other_leads_overrun_does_not_change_decision(self, s, overlap_min, f, l):
        """OVERLAP-1129: the assigned closer's recording of ANOTHER booked lead running into this slot is ignored."""
        a = s["a"]
        other = f + " " + l
        if other.lower() == a["name"].lower():
            return
        base = decide(s)["decision"]
        o_email = other.replace(" ", ".") + "@other.com"
        o_start = a["startMs"] - 60 * MIN
        s["owners"].append({"id": "B9", "startTime": iso(o_start), "endTime": iso(o_start + 60 * MIN),
                            "notes": "Name: %s\nEmail: %s" % (other.title(), o_email), "address": "https://zoom.us/j/7777"})
        if "items" in s["fathom"][0]:
            s["fathom"][0]["items"].append({
                "recording_id": 77, "recording_start_time": iso(o_start), "recording_end_time": iso(a["startMs"] + overlap_min * MIN),
                "calendar_invitees": [{"email": o_email, "name": other.title()}], "recorded_by": {"email": "closer-a@team.example"},
                "meeting_url": "https://zoom.us/j/7777", "title": "Demo with " + other.title()})
        self.assertEqual(decide(s)["decision"], base)


@skip_no_node
class PhoneCallGuard(unittest.TestCase):
    """PHONE-1223: 23 Dec 3 PM ET demo was a 25 min phone call, got marked no-show and the lead was texted "missed each other"."""

    def guard(self, s, dial, prospect):
        nodes = nodes_for(s)
        nodes["Callix List Calls"] = [{"data": [dial]}]
        ids = n8n_node.run(n8n_node.code(WF, "Callix Recorded Calls"), nodes)
        nodes["Callix Get Prospect"] = [prospect] if ids[0]["prospectId"] == "P1" else [{}]
        before = n8n_node.run(n8n_node.code(WF, "Decide Outcome"), nodes)
        after = n8n_node.run(n8n_node.code(WF, "Phone Call Guard"), nodes, before)
        self.assertEqual(len(after), len(before))
        self.assertEqual(sum(after[-1]["counts"].values()), len(after) - 1)
        return before[0], after[0]

    @staticmethod
    def dial(s, at_min, secs):
        return {"_id": "dial0001", "source": "dial", "prospectId": "P1", "durationSeconds": secs,
                "occurredAt": s["a"]["startMs"] + at_min * MIN}

    @settings(max_examples=200, deadline=None)
    @given(scenario(clean=True), st.integers(-10, 90), st.integers(600, 5400), st.sampled_from(["email", "name", "unreadable"]))
    def test_phone_demo_is_never_noshow(self, s, at_min, secs, how):
        a = s["a"]
        p = {"email": {"_id": "P1", "email": a["email"].upper()}, "name": {"_id": "P1", "email": "x@y.example", "name": a["name"]},
             "unreadable": {"error": "timeout"}}[how]
        before, after = self.guard(s, self.dial(s, at_min, secs), p)
        self.assertEqual((before["decision"], after["decision"], after["wouldPut"]), ("NOSHOW", "UNSURE", None))
        self.assertIn("PHONE", after["flags"][-1])

    @settings(max_examples=200, deadline=None)
    @given(scenario(clean=True), st.sampled_from([(5, 599, True), (-11, 1500, True), (91, 1500, True), (5, 1500, False)]))
    def test_other_dials_leave_a_real_noshow_alone(self, s, case):
        """A short dial, one outside the slot, or a long call with someone else does not hide a real no-show."""
        at_min, secs, same = case
        p = {"_id": "P1", "email": s["a"]["email"] if same else "someone@else.example", "name": "Someone Else"}
        before, after = self.guard(s, self.dial(s, at_min, secs), p)
        self.assertEqual(after, before)
        self.assertEqual(after["decision"], "NOSHOW")

    @settings(max_examples=200, deadline=None)
    @given(scenario())
    def test_only_noshow_rows_change(self, s):
        before, after = self.guard(s, self.dial(s, 5, 1500), {"_id": "P1", "email": s["a"]["email"]})
        if before["decision"] == "NOSHOW":
            self.assertEqual(after["decision"], "UNSURE")
        else:
            self.assertEqual(after, before)


@skip_no_node
class CollectAppointments(unittest.TestCase):
    @settings(max_examples=300, deadline=None)
    @given(st.integers(-120, 80 * 60), st.booleans())
    def test_windows(self, ago, deleted):
        """OUTCOME-1125: fresh = ended 45-180 min ago, final = 360 min-72h; 180-360 and <45 and >72h are left out."""
        en = NOW - ago * MIN
        ev = {"id": "E1", "calendarId": DFY_CAL, "contactId": "C1", "startTime": iso(en - 60 * MIN), "endTime": iso(en),
              "appointmentStatus": "confirmed", "notes": "Name: A B\nEmail: a@b.co", "deleted": deleted}
        out = n8n_node.run(n8n_node.code(WF, "Collect Appointments"), {
            "Build Window": [{"nowMs": NOW, "replay": False, "finalMaxMin": 72 * 60}],
            "GHL List DFY Appointments": [{"events": [ev]}], "GHL List Extended DFY Appointments": [{"events": []}]})
        keep = (not deleted) and 45 <= ago <= 72 * 60 and not (180 < ago < 360)
        self.assertEqual(len(out), 1 if keep else 0, ago)
        if keep:
            self.assertEqual(out[0]["pass"], "fresh" if ago <= 180 else "final")


CHICAGO_FN = re.search(r"const chicagoMs = \(t\) => \{.*?\n\};", n8n_node.code(WF, "Decide Outcome"), re.S).group(0)


@skip_no_node
class ChicagoTimes(unittest.TestCase):
    @settings(max_examples=300, deadline=None)
    @given(st.integers(1_735_689_600, 1_830_297_600))  # 2025-2027, both DST edges included
    def test_naive_chicago_round_trip(self, secs):
        """MOVED-1203 v5b: GHL contact appointments come as naive Chicago times; parsing must return the real instant."""
        local = dt.datetime.fromtimestamp(secs, CHI)
        naive = local.strftime("%Y-%m-%d %H:%M:%S")
        if local.fold or dt.datetime.strptime(naive, "%Y-%m-%d %H:%M:%S").replace(tzinfo=CHI).utcoffset() != local.utcoffset():
            return  # the repeated hour when clocks go back has no single answer
        got = n8n_node.run(CHICAGO_FN + "\nreturn [{json: {ms: chicagoMs(%r)}}];" % naive)[0]["ms"]
        self.assertEqual(got, secs * 1000)
        with_ms = n8n_node.run(CHICAGO_FN + "\nreturn [{json: {ms: chicagoMs(%r)}}];" % (naive + ".123"))[0]["ms"]
        self.assertEqual(with_ms, secs * 1000)


if __name__ == "__main__":
    unittest.main()

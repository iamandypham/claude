"""CANCEL-CALENDLY-1222: a lead who cancelled a demo leaves the booking texts and emails (n8n qjUo7nbZ0ougKRuc).

Our Calendly bridge deletes the GHL appointment on a cancel, so the cleaner (GHL events only) never saw cancels and
those leads still got "hey, hopping on the call now" (21 Dec 2026, two leads). It now reads the cancels from Calendly and
clears a lead only when no other call is coming: moves, a second booking, a GHL appointment or an incomplete read keep them.
"""
import datetime as dt
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import n8n_node  # noqa: E402

WF = "qjUo7nbZ0ougKRuc"
NOW = 1_798_000_000_000
H = 3_600_000
DFY = "https://api.calendly.com/event_types/d075ce07-7d5a-418b-9cca-c47e5733db3e"
ONE = "https://api.calendly.com/event_types/e2141bcd-b6b8-4e74-9776-532e0f829ca8"
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")


def iso(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def event(n, status, hours, etype=DFY, reason=None):
    return {"uri": "https://api.calendly.com/scheduled_events/ev%d" % n, "status": status, "event_type": etype,
            "start_time": iso(NOW + hours * H), "end_time": iso(NOW + (hours + 1) * H),
            "cancellation": {"reason": reason} if status == "canceled" else None}


def invitee(ev, email, phone="", rescheduled=False):
    return {"collection": [{"event": ev["uri"], "email": email, "rescheduled": rescheduled, "text_reminder_number": phone}]}


def cleaner(events, invs, ghl_events=(), appts=None, contact=True, next_page=None, static=None):
    """Contact ids the cleaner would clear. invs: event uri -> invitee page (missing = failed read)."""
    pages = [{"collection": events, "pagination": {"next_page_token": next_page}}]
    static = static if static is not None else {}
    find = n8n_node.run(n8n_node.code(WF, "Find Candidates"), input_items=[{"events": list(ghl_events)}], now_ms=NOW)
    pick = n8n_node.run(n8n_node.code(WF, "Calendly invitee list"), nodes={"Calendly events": pages}, now_ms=NOW, static=static)
    r = n8n_node.run(n8n_node.code(WF, "Cancelled leads"), nodes={"Calendly events": pages}, now_ms=NOW, static=static,
                     input_items=[invs.get(p["uri"], {"message": "error"}) for p in pick], full=True)
    leads = r["out"]
    contacts = [{"contact": {"id": "c:" + l["email"], "email": l["email"]} if contact and l["startMs"] else None} for l in leads]
    ap = [{"events": []} if appts is None else appts for _ in leads]
    merged = n8n_node.run(n8n_node.code(WF, "Merge candidates"), now_ms=NOW, nodes={
        "Find Candidates": find, "Cancelled leads": leads, "GHL contact by email": contacts, "GHL lead appointments": ap})
    out = n8n_node.run(n8n_node.code(WF, "Filter Candidates"), input_items=merged, now_ms=NOW)
    return sorted(o["contactId"] for o in out), r["staticData"]


hours = st.integers(-300, 300)
A = "a@lead.test"


@needs_node
class CancelledDemoLeavesTheWorkflow(unittest.TestCase):
    @settings(max_examples=80, deadline=None)
    @given(hours)
    def test_cancelled_lead_is_cleared_even_with_no_ghl_appointment(self, h):
        c = event(1, "canceled", h)
        self.assertEqual(cleaner([c], {c["uri"]: invitee(c, A)})[0], ["c:" + A])

    @settings(max_examples=80, deadline=None)
    @given(hours, st.integers(0, 300), st.sampled_from([DFY, ONE]), st.booleans())
    def test_another_upcoming_call_keeps_them(self, h, h2, etype, by_phone):
        c, a = event(1, "canceled", h), event(2, "active", h2, etype)
        invs = {c["uri"]: invitee(c, A, "+1 (212) 555-0100"),
                a["uri"]: invitee(a, "other@lead.test" if by_phone else A.upper(), "2125550100" if by_phone else "")}
        self.assertEqual(cleaner([c, a], invs)[0], [])

    @settings(max_examples=40, deadline=None)
    @given(st.integers(-160, 300), st.booleans())
    def test_moves_keep_them(self, h, in_google):
        c = event(1, "canceled", h, reason="Rescheduled from connected calendar event" if in_google else None)
        self.assertEqual(cleaner([c], {c["uri"]: invitee(c, A, rescheduled=not in_google)})[0], [])

    def test_calendar_move_beats_another_cancel_of_the_same_lead(self):
        c, m = event(1, "canceled", 5), event(2, "canceled", 9, reason="Rescheduled from connected calendar event")
        self.assertEqual(cleaner([c, m], {c["uri"]: invitee(c, A), m["uri"]: invitee(m, A)})[0], [])

    @settings(max_examples=40, deadline=None)
    @given(st.integers(1, 300), st.sampled_from(["confirmed", "new", ""]))
    def test_upcoming_ghl_appointment_keeps_them(self, h, status):
        c = event(1, "canceled", 5)
        bare = iso(NOW + (h - 6) * H).replace("T", " ").rstrip("Z")   # GHL: Chicago time, no zone
        appts = {"events": [{"startTime": bare, "appointmentStatus": status}]}
        self.assertEqual(cleaner([c], {c["uri"]: invitee(c, A)}, appts=appts)[0], [])

    def test_incomplete_reads_clear_nobody(self):
        c, a = event(1, "canceled", 5), event(2, "active", 9)
        both = {c["uri"]: invitee(c, A), a["uri"]: invitee(a, "b@lead.test")}
        self.assertEqual(cleaner([c, a], both)[0], ["c:" + A])
        self.assertEqual(cleaner([c, a], {c["uri"]: both[c["uri"]]})[0], [])          # active event unread
        self.assertEqual(cleaner([c, a], both, next_page="more")[0], [])              # event list cut off
        self.assertEqual(cleaner([c, a], both, appts={"message": "error"})[0], [])    # GHL appointments unread
        self.assertEqual(cleaner([c, a], both, contact=False)[0], [])                 # no GHL contact

    def test_unread_calendar_move_clears_nobody(self):
        c, m = event(1, "canceled", 5), event(2, "canceled", 9, reason="Rescheduled from connected calendar event")
        self.assertEqual(cleaner([c, m], {c["uri"]: invitee(c, A)})[0], [])

    def test_other_event_types_and_team_bookings_ignored(self):
        o, t = event(1, "canceled", 5, ONE), event(2, "canceled", 5)
        self.assertEqual(cleaner([o, t], {o["uri"]: invitee(o, A), t["uri"]: invitee(t, "x@businessgrowr.com")})[0], [])

    def test_cached_cancel_needs_no_second_read(self):
        c = event(1, "canceled", 5)
        out, sd = cleaner([c], {c["uri"]: invitee(c, A)})
        self.assertEqual(cleaner([c], {}, static=sd)[0], out)

    def test_ghl_rows_unchanged(self):
        ghl = [{"id": "p", "contactId": "past", "startTime": iso(NOW - 5 * H), "appointmentStatus": "confirmed"},
               {"id": "f", "contactId": "future", "startTime": iso(NOW + 5 * H), "appointmentStatus": "confirmed"}]
        self.assertEqual(cleaner([], {}, ghl_events=ghl)[0], ["past"])


if __name__ == "__main__":
    unittest.main()

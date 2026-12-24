"""NOSHOW-CORRECTED-1223: the next-day "what came up yesterday?" text goes only to a lead whose booking is still a no-show.

n8n NOrvG59OWR2mbZQ6. The follow-up was planned from our own log of the first text, so a booking corrected to showed
overnight still got it (found 23 Dec 2026). The gate now reads the booking's status in the same run, right before the send.
"""
import datetime as dt
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import n8n_node  # noqa: E402

WF = "NOrvG59OWR2mbZQ6"
H = 3_600_000
START = int(dt.datetime(2026, 12, 23, 20, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)  # 3 PM ET
DUE = START + 19 * H  # next day 10 AM ET
NOW = DUE + 5 * 60_000
ready = unittest.skipUnless(n8n_node.node_available() and n8n_node.luxon_available(), "node.js or luxon not installed")


def iso(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def appt(status="noshow", **extra):
    return dict({"id": "appt1", "contactId": "c1", "calendarId": "7n3FZdQl7XjeI7Y96Gpi", "startTime": "2026-12-23 14:00:00",
                 "appointmentStatus": status, "appoinmentStatus": status, "deleted": False,
                 "title": "Zztest's DFY Guarantee Demo Call With Jay @ BusinessGrowR"}, **extra)


def l1_row(**extra):
    return dict({"appt_id": "appt1", "step": "L1", "contact_id": "c1", "first": "Zztest", "tz": "America/New_York",
                 "start_iso": "2026-12-23T14:00:00-06:00", "closer": "Jay", "decision": "SEND", "mode": "live",
                 "send_status": "sent 200", "at": iso(START + 2 * H)}, **extra)


def run(contact_appts, now=NOW, calendar=(), log=None, video="", messages=(), slots=(3, 6)):
    """The one decision the workflow makes for this lead (None = nothing planned)."""
    nodes = {"Read Switch": [{"id": 1, "key": "main", "mode": "live", "video_link": video}],
             "List DFY Appts": [{"events": list(calendar)}], "Read Log": [l1_row()] if log is None else log,
             "Calendly Times": [{"collection": [{"status": "available", "start_time": iso(now + h * H)} for h in slots]}]}
    plan = n8n_node.run(n8n_node.code(WF, "Plan"), nodes=nodes, now_ms=now)
    if not plan:
        return None
    nodes.update({"Plan": plan, "Contact Appts": [contact_appts], "Messages": [{"messages": {"messages": list(messages)}}],
                  "Get Contact": [{"contact": {"id": "c1", "firstName": "Zztest", "phone": "+15550100000", "tags": []}}]})
    return n8n_node.run("return [(() => {" + n8n_node.code(WF, "Gate & Compose") + "})()];", nodes=nodes, now_ms=now)[0]


@ready
class CorrectedNoShow(unittest.TestCase):
    def test_still_a_no_show_gets_the_same_text(self):
        r = run({"events": [appt()]})
        self.assertEqual((r["step"], r["decision"], r["route"]), ("L3", "SEND", "text"))
        self.assertIn("what came up yesterday?", r["message"])

    @settings(max_examples=40, deadline=None)
    @given(st.sampled_from(["showed", "Showed", "confirmed", "cancelled", "new", "invalid", "completed"]), st.integers(0, 10 * 60),
           st.booleans())
    def test_corrected_booking_never_texts(self, status, minutes, in_calendar):
        a = appt(status)
        r = run({"events": [a]}, now=DUE + minutes * 60_000, calendar=[a] if in_calendar else [])
        self.assertEqual((r["decision"], r["route"], r["message"]), ("SKIP", "log", ""))

    @settings(max_examples=40, deadline=None)
    @given(st.sampled_from([{}, {"message": "error", "statusCode": 500}, {"events": None}, {"events": []},
                            {"events": [appt("")]}, {"events": [appt(id="another")]}]), st.integers(0, 10 * 60))
    def test_unreadable_status_holds_and_leaves_no_log_row(self, reply, minutes):
        r = run(reply, now=DUE + minutes * 60_000)
        self.assertEqual((r["decision"], r["route"]), ("DEFER", "none"))

    def test_held_text_expires_instead_of_sending_late(self):
        self.assertEqual(run({}, now=DUE + 11 * H)["decision"], "EXPIRED")

    def test_logged_skip_is_final(self):
        self.assertIsNone(run({"events": [appt()]}, log=[l1_row(), l1_row(step="L3", decision="SKIP", send_status="")]))

    def test_deleted_booking_never_texts(self):
        self.assertEqual(run({"events": [appt(deleted=True)]})["decision"], "SKIP")

    def test_video_follow_up_has_the_same_check(self):
        now = START + 5 * H
        for status, want in (("noshow", "SEND"), ("showed", "SKIP")):
            r = run({"events": [appt(status)]}, now=now, video="https://example.com/v")
            self.assertEqual((r["step"], r["decision"]), ("L2", want))

    def test_first_text_unchanged(self):
        now = START + 2 * H
        a = appt(startTime="2026-12-23T14:00:00-06:00", dateUpdated=iso(now - 5 * 60_000))
        for reply in ({"events": [a]}, {"events": []}):
            r = run(reply, now=now, calendar=[a], log=[], slots=(2, 20))
            self.assertEqual((r["step"], r["decision"]), ("L1", "SEND"))


if __name__ == "__main__":
    unittest.main()

"""Client tracker shows (n8n z5BAbNGDA0hAIRnf daily, same nodes in LoTXDjyGLx4Wpg72 hourly), HELD-1224.

24 Dec 2026: held calls the client never marked in GHL counted as 0 showed, and his ads are judged on showed calls.
Rule: an unmarked past call counts as showed only with a Callix recording of that slot where both sides talked.
A GHL mark always wins, a setter dial or one-sided recording never counts, a bad read writes nothing.
"""
import unittest

from hypothesis import given, settings, strategies as st

import n8n_node  # noqa: E402
from n8n_node import iso  # noqa: E402

WF = "z5BAbNGDA0hAIRnf"
NOW = 1798119000000  # 24 Dec 2026, 8:30 AM ET
SLOT = 1797973200000  # 22 Dec 2026, 4:00 PM ET
TITLE = "Zztest's Demo Call"


def event(eid="e1", status="confirmed", start=SLOT, **kw):
    return {"id": eid, "contactId": "c" + eid, "appointmentStatus": status, "startTime": iso(start),
            "endTime": iso(start + 3600000), "dateAdded": iso(start - 86400000), "title": TITLE + " ", "deleted": False, **kw}


def recording(rid="r1", host=400, lead=400, start=SLOT, **kw):
    text = "\n".join(["Host: " + "word " * host] * (host > 0) + ["Lead: " + "word " * lead] * (lead > 0))
    return {"_id": rid, "source": "call", "outcome": "no_close", "scheduledAt": start, "occurredAt": start,
            "title": TITLE, "transcript": text or None, **kw}


def run(events, calls, status=200):
    filler = [event("f%d" % i, "showed", SLOT - 40 * 86400000) for i in range(5)]
    ghl = [{"statusCode": 200, "body": {"events": list(events) + filler}}, {"statusCode": 200, "body": {"submissions": []}}]
    looks = n8n_node.run(n8n_node.code(WF, "Held call lookups"), {"GHL get": ghl}, now_ms=NOW)
    answers = [{"statusCode": status, "body": {"data": list(calls) if k["eventId"] else []}} for k in looks]
    out = n8n_node.run(n8n_node.code(WF, "Count held calls"), {"GHL get": ghl, "Held call lookups": looks}, answers, now_ms=NOW)
    plan = n8n_node.run(n8n_node.code(WF, "Tally + plan writes"), {"GHL urls": [{"k": "events"}, {"k": "subs"}]}, out, now_ms=NOW)[0]
    return {d["ds"]: d for d in plan["summary"]}["2026-12-22"], looks, out, ghl


@n8n_node.needs_luxon
class HeldCalls(unittest.TestCase):
    def test_held_unmarked_call_counts_once_as_showed(self):
        day, looks, _, _ = run([event()], [recording()])
        self.assertEqual((day["R"], day["U"], day["AN"]), (1, 1, 0))
        self.assertEqual(len(looks), 4)  # three 10-minute windows + the always-on read

    @given(st.sampled_from(["showed", "noshow", "cancelled", "invalid"]))
    @settings(max_examples=8, deadline=None)
    def test_a_ghl_mark_always_wins(self, status):
        _, looks, out, ghl = run([event(status=status)], [recording()])
        self.assertEqual(len(looks), 1)
        self.assertEqual(out, ghl)

    def test_what_never_counts(self):
        for bad in (recording(source="dial"), recording(lead=0), recording(lead=49), recording(host=0, lead=0),
                    recording(outcome="no_show"), recording(outcome="non_sales_call"),
                    recording(start=SLOT + 10 * 60000), recording(title="Someone else's Demo Call")):
            day, _, _, _ = run([event()], [bad])
            self.assertEqual((day["U"], day["AN"]), (0, 1), bad["title"] + bad["outcome"])

    def test_one_recording_never_counts_twice(self):
        day, _, _, _ = run([event("e1"), event("e2")], [recording()])
        self.assertEqual((day["R"], day["U"], day["AN"]), (2, 1, 1))

    def test_future_calls_are_not_looked_up(self):
        _, looks, _, _ = run([event(start=NOW + 3600000), event("e2", start=NOW - 600000)], [recording()])
        self.assertEqual([k["eventId"] for k in looks], [""])

    def test_failed_callix_read_writes_nothing(self):
        with self.assertRaises(RuntimeError):
            run([event()], [recording()], status=500)

    def test_a_full_callix_page_writes_nothing(self):
        with self.assertRaises(RuntimeError):
            run([event()], [recording("r%d" % i) for i in range(25)])

    @given(st.integers(0, 120), st.integers(0, 120))
    @settings(max_examples=25, deadline=None)
    def test_both_sides_must_talk(self, host, lead):
        day, _, _, _ = run([event()], [recording(host=host, lead=lead)])
        self.assertEqual(day["U"], int(host >= 50 and lead >= 50))

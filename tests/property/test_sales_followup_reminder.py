"""SALES-REMIND-1 (Andy 24 Dec 2026: "in the future just automate a reminder to sales team channel at 9:55 ET").

n8n xou9RgprQYiIc1Ge posts due follow-up texts to the sales team; closers send them. It never posts a row that is not
due, cancelled or already posted, never leaks a phone or email, and never goes over one Discord message.
"""
import datetime as dt
import os
import sys
import unittest
from zoneinfo import ZoneInfo

from hypothesis import given, settings, strategies as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import n8n_node  # noqa: E402

WF = "xou9RgprQYiIc1Ge"
MON = dt.date(2026, 12, 28)
ready = unittest.skipUnless(n8n_node.node_available() and n8n_node.luxon_available(), "node.js or luxon not installed")


def row(i, **kw):
    return dict({"id": i, "lead_key": f"k{i}", "due_date": "2026-12-28", "closer": "Jay", "who": f"Zztest{i}",
                 "why": "asked for the price", "call_url": f"https://fathom.video/calls/{1000 + i}", "draft_text": f"hey [first name] {i}",
                 "status": "queued", "added_at": "2026-12-28 08:00 ET"}, **kw)


def pick(rows, day=MON):
    now = dt.datetime(day.year, day.month, day.day, 9, 55, tzinfo=ZoneInfo("America/New_York"))
    return n8n_node.run(n8n_node.code(WF, "Pick due follow-ups"), input_items=rows, now_ms=int(now.timestamp() * 1000))


def post(out):
    return next((o for o in out if o["kind"] == "post"), None)


@ready
class Reminder(unittest.TestCase):
    @settings(max_examples=60, deadline=None)
    @given(st.lists(st.tuples(st.integers(1, 6), st.integers(-3, 5), st.sampled_from(["queued", "cancelled", "posted", "blocked", "stopped"]),
                              st.integers(1, 420)), max_size=14), st.integers(0, 4))
    def test_only_newest_due_queued_rows_in_one_message(self, specs, weekday):
        day = MON + dt.timedelta(days=weekday)
        rows = [row(i + 1, lead_key=f"k{k}", call_url="", due_date=(day + dt.timedelta(days=off)).isoformat(), status=status, draft_text="x" * n)
                for i, (k, off, status, n) in enumerate(specs)]
        until = day + dt.timedelta(days=2 if weekday == 4 else 0)
        newest = {r["lead_key"]: r for r in rows}
        stopped = {r["lead_key"] for r in rows if r["status"] == "stopped"}
        due = {r["id"] for r in newest.values() if r["lead_key"] not in stopped and r["status"] == "queued" and r["due_date"] <= until.isoformat()}
        p = post(pick(rows, day))
        self.assertEqual(p is not None, bool(due))
        if p:
            self.assertTrue(p["ids"] and set(p["ids"]) <= due)
            self.assertLessEqual(len(p["content"]), 2000)
            self.assertEqual("more will be in the next one" in p["content"], len(p["ids"]) < len(due))

    def test_a_full_message_leaves_rows_for_the_next_one(self):
        p = post(pick([row(i, draft_text="x" * 450, why="y" * 200) for i in range(1, 7)]))
        self.assertLessEqual(len(p["content"]), 2000)
        self.assertLess(len(p["ids"]), 6)
        self.assertIn("more will be in the next one", p["content"])

    def test_not_due_yet_waits_and_friday_shows_the_weekend(self):
        fri = MON + dt.timedelta(days=4)
        rows = [row(n + 1, due_date=(fri + dt.timedelta(days=n)).isoformat()) for n in range(4)]
        self.assertEqual(post(pick(rows, fri))["ids"], [1, 2, 3])  # Fri, Sat, Sun; not Mon
        self.assertEqual(pick([row(1, due_date=fri.isoformat())]), [])

    def test_bad_rows_are_blocked_not_posted(self):
        for bad in ({"draft_text": "call 704-555-0100"}, {"why": "mail zz@example.com"}, {"who": "<@123>"}, {"who": "@everyone"},
                    {"draft_text": ""}, {"draft_text": "x" * 451}, {"call_url": "http://example.com"},
                    {"call_url": "https://example.com/zz@example.com"}, {"due_date": "12/28/2026"}, {"status": "ready"},
                    {"due_date": "2026-12-20"}):
            out = pick([row(1, **bad), row(2)])
            self.assertEqual(post(out)["ids"], [2], bad)
            self.assertEqual([(o["row_id"], o["status"]) for o in out if o["kind"] == "mark"], [(1, "blocked")], bad)

    def test_one_lead_under_two_keys_is_one_text(self):
        url = "https://fathom.video/calls/77"
        self.assertEqual(post(pick([row(1, lead_key="fathom-77", call_url=url), row(2, lead_key="ab12", call_url=url)]))["ids"], [2])

    def test_stopped_is_final(self):
        """A paid or stopped lead never comes back, whatever row is added later or under which key."""
        url = "https://fathom.video/calls/77"
        self.assertEqual(pick([row(1, lead_key="fathom-77", call_url=url, status="Stopped"), row(2, lead_key="ab12", call_url=url)]), [])

    def test_unchecked_and_late_rows_say_so(self):
        c = post(pick([row(1)]))["content"]
        self.assertNotIn("not re-checked", c)
        self.assertNotIn("was due", c)
        c = post(pick([row(1, status="Queued", added_at="2026-12-24")], MON + dt.timedelta(days=2)))["content"]
        self.assertIn("not re-checked today", c)
        self.assertIn("was due Mon 28 Dec", c)

    def test_marks_only_what_discord_took(self):
        js = n8n_node.code(WF, "Rows that went out")
        nodes = {"Pick due follow-ups": [{"kind": "post", "ids": [3, 5], "day": "2026-12-28"}]}
        out = n8n_node.run(js, nodes=nodes, input_items=[{"id": "m1"}])
        self.assertEqual([(o["row_id"], o["status"]) for o in out], [(3, "posted"), (5, "posted")])
        with self.assertRaises(RuntimeError):
            n8n_node.run(js, nodes=nodes, input_items=[{"message": "failed"}])


if __name__ == "__main__":
    unittest.main()

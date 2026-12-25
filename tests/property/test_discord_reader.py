"""The read-only Discord reader (DISCORD-READ-1225, Andy 25 Dec 2026 "Turn it on now"): it reads only channels of our own
server, whatever is typed, and never lets a failed, partial or mistyped read pass for a full one."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import n8n_node as n8n  # noqa: E402

TEAM, EOD, FORUM, KIRAN, SECTION = ("%d" % (d * 111111111111111111) for d in (2, 3, 4, 5, 1))
SERVER = [{"id": SECTION, "type": 4, "name": "Kiran DFY"}, {"id": TEAM, "type": 0, "name": "💬︱sales-team"},
          {"id": EOD, "type": 0, "name": "sales-eod"}, {"id": FORUM, "type": 15, "name": "ideas"},
          {"id": KIRAN, "type": 0, "name": "communication", "parent_id": SECTION}]
NOW = 1798225400000  # 25 Dec 2026, 2:03 PM ET


def pick(said, server=SERVER):
    return n8n.run(n8n.code("EPVyNUmMSZCfPEY7", "Pick channels"), {"Channels asked for": [{"chatInput": said}]}, server, now_ms=NOW)


def answer(said, posts):
    return n8n.run(n8n.code("EPVyNUmMSZCfPEY7", "Answer"), {"Pick channels": pick(said)}, posts, now_ms=NOW)[0]


def post(mid, channel, text, **more):
    return {"id": mid, "channel_id": channel, "timestamp": "2026-12-21T01:00:14Z", "type": 0, "author": {"username": "jay"},
            "content": text, **more}


@unittest.skipUnless(n8n.node_available() and n8n.luxon_available(), "needs node + luxon")
class Reader(unittest.TestCase):
    def test_only_our_channels(self):
        for bad in ("999999999999999999", "../../users/@me", "{{ $env }}", "", "https://discord.com/api", SECTION, "eo"):
            self.assertFalse(pick(bad)[0]["ok"], bad)
        self.assertEqual([p["id"] for p in pick("#sales-team, kiran")], [TEAM, KIRAN])

    def test_option_next_to_a_comma_keeps_the_channel(self):
        self.assertEqual([p["name"] for p in pick("sales-eod limit=3,sales-team")], ["sales-eod", "sales-team"])

    def test_mistyped_option_reads_nothing(self):
        for bad in ("until=12/20/2026", "since=2026-12-20", "before=1", "until=2026-13-40", "limit=x", "before=99999999999999999999"):
            got = pick("sales-eod " + bad)
            self.assertFalse(got[0]["ok"], bad)
            self.assertIn("Nothing was read", got[0]["problem"])

    def test_until_is_the_end_of_that_new_york_day(self):
        ms = (int(pick("sales-eod until=2026-12-20")[0]["before"]) >> 22) + 1420070400000
        self.assertEqual(ms, 1797829200000)  # 21 Dec, 12:00 AM ET

    def test_forum_is_named_as_not_read(self):
        self.assertIn("NOT read", pick("ideas")[0]["problem"])
        self.assertTrue(answer("ideas sales-eod", [post("9", EOD, "x")])["cant_read"])

    def test_failed_or_partial_read_says_so(self):
        got = answer("sales-eod sales-team", [{"error": {"message": "Missing Access"}}, post("9", TEAM, "hi")])["channels"]
        self.assertEqual([c["checked"] for c in got], [False, True])
        self.assertIn("Missing Access", got[0]["problem"])
        self.assertIn("before=9", got[1]["more"])
        full = answer("sales-eod", [post(str(900 - i), EOD, "y" * 1900) for i in range(100)])
        self.assertLess(len(json.dumps(full)), 45000)
        self.assertIn("older posts were not read", full["channels"][0]["more"])

    def test_empty_read_names_its_date_and_blank_posts_are_explained(self):
        self.assertIn("up to 2026-12-25 14:0", answer("sales-eod", [{}])["channels"][0]["covers"])
        rows = [post("9", EOD, "", type=7), post("8", EOD, "", message_snapshots=[{"message": {"content": "paid"}}])]
        texts = [p["text"] for p in answer("sales-eod", rows)["channels"][0]["posts"]]
        self.assertIn("no text here", texts[0])
        self.assertEqual(texts[1], "[forwarded] paid")
        self.assertEqual(answer("sales-eod", rows)["channels"][0]["posts"][0]["at"], "2026-12-20 20:00")


if __name__ == "__main__":
    unittest.main()

"""Tracker sync cash step ('Installments split', n8n GQvBxNetZZm9cLi0): what counts as month cash in col M.

ADFIRST-1214 (Andy 14 Dec 04:18Z: "yes first purchases from ads count towards ROAS"; 03:57Z: "DFY deals closed that
month only"): col M = DFY cash in the close month + a buyer's FIRST payment of any product when their booking row's
Source is an ad. Later installments go to col AA; upsells, renewals and non-ad first purchases never count.
Same rule as the swarm builder (test_data_head DH-MONTHCASH), so tracker and Callix count the same thing.
"""
import datetime
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import n8n_node  # noqa: E402

WF = "GQvBxNetZZm9cLi0"
NOW = 1797253200000  # 2026-12-14 08:00 ET
D = 86400000
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")


def row(email, source, booked="2026-12-05"):
    r = [""] * 30
    r[0], r[2], r[6], r[7] = email, source, booked, booked
    return r


def whop(email, amt, days_ago, title, pid):
    return {"id": pid, "status": "paid", "total": amt, "currency": "usd", "customer_email": email,
            "paid_at": datetime.datetime.fromtimestamp((NOW - days_ago * D) / 1000, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "product": {"title": title}, "user": {"name": "ZZTEST"}}


def run(rows, pays):
    nodes = {"Config": [{"tab": "Tracker (per booking)", "now": NOW}],
             "Sheet rows": [{"values": rows}],
             "Whop payments": [{"data": pays}],
             "Stripe charges": [{"data": []}]}
    out = n8n_node.run(n8n_node.code(WF, "Installments split"), nodes, input_items=[{"body": {"data": []}, "changes": []}],
                       now_ms=NOW)
    out = out[0]
    out = out.get("json", out)
    return {d["range"].split("!")[1]: d["values"][0] for d in out["body"]["data"]}


@needs_node
class AdFirst(unittest.TestCase):
    def test_ad_first_purchase_counts_upsell_and_non_ad_do_not(self):
        rows = [row("a@example.com", "Meta direct"),            # row 27: ad buyer, first purchase coaching -> counts
                row("b@example.com", "self-reported: friend"),  # row 28: non-ad first purchase -> no cash
                row("c@example.com", "Meta direct")]            # row 29: DFY first, later coaching upsell -> DFY only
        pays = [whop("a@example.com", 1500, 2, "Content Coaching", "p1"),
                whop("a@example.com", 1500, 1, "Content Coaching", "p2"),
                whop("b@example.com", 900, 2, "Coaching", "p3"),
                whop("c@example.com", 6000, 6, "Done-For-You Setup", "p4"),
                whop("c@example.com", 1500, 1, "Content Coaching", "p5")]
        w = run(rows, pays)
        self.assertEqual(w.get("M27:N27"), [1500, "2026-12-12"])
        self.assertNotIn("M28:N28", w)
        self.assertEqual(w.get("M29:N29"), [6000, "2026-12-08"])

    @settings(max_examples=25, deadline=None)
    @given(st.lists(st.tuples(st.sampled_from(["Content Coaching", "Software", "Done-For-You Setup"]),
                              st.integers(100, 12000), st.integers(1, 8)), min_size=1, max_size=5),
           st.sampled_from(["Meta direct", "Whop", "unknown", "self-reported: YouTube"]))
    def test_never_more_than_dfy_month_plus_first_payment(self, ps, source):
        pays = [whop("a@example.com", amt, d, t, "p%d" % i) for i, (t, amt, d) in enumerate(ps)]
        w = run([row("a@example.com", source, "2026-12-01")], pays)
        m = (w.get("M27:N27") or [0])[0]
        first = min(range(len(ps)), key=lambda i: (-ps[i][2], i))
        dfy = sum(a for t, a, d in ps if t.startswith("Done"))
        extra = ps[first][1] if source in ("Meta direct", "Whop") and not ps[first][0].startswith("Done") else 0
        self.assertLessEqual(m, dfy + extra + 0.01)


if __name__ == "__main__":
    unittest.main()

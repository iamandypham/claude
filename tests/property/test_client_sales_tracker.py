"""Client tracker sales step ('Plan cells', n8n lOWBqzOwXKPgIETr): deals, cash and revenue from real payments.

KHOMA-SALES-1222 (22 Dec): the client's tracker said 0 deals and $0 because the columns were hand-typed.
Rules: a buyer's first paid day = 1 new deal; later days = instalment cash, no deal; $0 grants and low-ticket subs
stay out; refunds come off; a value a person typed is never replaced; a bad read writes nothing.
"""
import datetime
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import n8n_node  # noqa: E402

WF = "lOWBqzOwXKPgIETr"
UTC = datetime.timezone.utc
NOW = int(datetime.datetime(2026, 12, 22, 17, tzinfo=UTC).timestamp() * 1000)
needs_node = unittest.skipUnless(n8n_node.node_available() and n8n_node.luxon_available(), "node.js or luxon missing")


def ms(day, hour=20, month=12):
    return int(datetime.datetime(2026, month, day, hour, tzinfo=UTC).timestamp() * 1000)


def whop(pid, email, amount, at, product="Full Setup", refunded=0, status="succeeded", phone=None, proc="whop"):
    return {"externalId": pid, "customerEmail": email, "customerPhone": phone, "amount": amount, "occurredAt": at,
            "productName": product, "refundedAmount": refunded, "status": status, "processor": proc, "currency": "usd"}


def commas(oid, email, amount, iso, refunds=()):
    return {"public_transaction_id": oid, "fan": {"email": email}, "amount": amount, "transaction_date": iso,
            "refunds": [{"amount_gross": r} for r in refunds], "product": {"title": "ATS Program"}}


def sheet(cells=None):
    base = (datetime.date(2026, 12, 1) - datetime.date(1899, 12, 30)).days
    rows = [[base + i] + [""] * 32 for i in range(31)]
    for (day, ix), v in (cells or {}).items():
        rows[day - 1][ix] = v
    return {"statusCode": 200, "body": {"values": rows}}


def run(pays, txns=(), cells=None, static=None, now=NOW, more=False, **over):
    nodes = {"Callix payments": [{"statusCode": 200, "body": {"data": list(pays), "hasMore": False}}],
             "Commas read": [{"statusCode": 200, "body": {"data": {"status": 200, "truncated": False, "body": {"data": {
                 "transactions": list(txns), "pagination": {"has_more": more}}}}}}],
             "Tracker tabs": [{"tab": "Dec 2026"}], "Tracker read": [sheet(cells)]}
    nodes.update(over)
    r = n8n_node.run(n8n_node.code(WF, "Plan cells"), nodes, now_ms=now, static=static, full=True)
    out = r["out"][0]
    return {d["range"].split("!")[1]: d["values"][0][0] for d in out["body"]["data"]}, out, r["staticData"]


DEC = [whop("w0", "s@example.com", 1022, ms(18, 23, 11)), whop("w1", "b@example.com", 600, ms(16)),
       whop("w2", "b@example.com", 500, ms(17, 1)), whop("w3", "j@example.com", 875, ms(18, 1)),
       whop("w4", "s@example.com", 1022, ms(19, 0)), whop("w5", "g@example.com", 0, ms(10)),
       whop("w6", "p@example.com", 99, ms(9), product="Pro")]
WIDTH = {"X": 22, "Z": 24, "AA": 25, "AH": 32}


def apply(cells, w):
    cells = dict(cells or {})
    for a1, v in w.items():
        col = a1.rstrip("0123456789")
        cells[(int(a1[len(col):]) - 5, WIDTH[col])] = v
    return cells


@needs_node
class ClientSales(unittest.TestCase):
    def test_december_shape(self):
        w, out, _ = run(DEC)
        self.assertEqual([w["X21"], w["Z21"]], [1, 1100])  # two payments, one Chicago day, one deal
        self.assertEqual([w["X22"], w["Z22"]], [1, 875])
        self.assertEqual([w["X23"], w["Z23"], w["AA23"]], [0, 1022, 1022])  # instalment: cash, no deal
        self.assertIn("1 instalment $1,022", w["AH23"])
        self.assertEqual([w["X14"], w["Z14"], w["Z15"]], [0, 0, 0])  # low-ticket and $0 grants stay out
        self.assertNotIn("X27", w)  # today stays blank without a sale
        self.assertNotIn("X28", w)
        self.assertEqual(sum(v for k, v in w.items() if k[0] == "Z"), 2997)
        self.assertNotIn("example.com", str(out["body"]))

    def test_second_run_writes_nothing(self):
        w, out, _ = run(DEC)
        again, out2, _ = run(DEC, cells=apply({}, w), static={"owned": out["owned"]})
        self.assertEqual(again, {})
        self.assertEqual(out2["kept"], [])

    def test_typed_value_kept_own_value_corrected(self):
        w, out, _ = run([whop("w3", "j@example.com", 875, ms(18, 1))], cells={(17, 24): 3500})
        self.assertNotIn("Z22", w)
        self.assertEqual(out["kept"][0]["typed"], 3500)
        w, _, _ = run([whop("w3", "j@example.com", 875, ms(18, 1), refunded=875, status="refunded")],
                      cells={(17, 22): 1, (17, 24): 875, (17, 25): 875},
                      static={"owned": {"Dec 2026!X22": 1, "Dec 2026!Z22": 875, "Dec 2026!AA22": 875}})
        self.assertEqual([w["X22"], w["Z22"], w["AA22"]], [0, 0, 0])

    def test_typed_equal_value_is_not_taken_over(self):
        jan = ms(5, month=1) + 365 * 86400000  # 5 Jan 2027
        now = jan + 86400000
        base = (datetime.date(2027, 1, 1) - datetime.date(1899, 12, 30)).days
        rows = [[base + i] + [""] * 32 for i in range(31)]
        rows[4][24] = 875  # a person typed the same cash the job works out
        over = {"Tracker tabs": [{"tab": "Jan 2027"}], "Tracker read": [{"statusCode": 200, "body": {"values": rows}}]}
        _, _, static = run([whop("w3", "j@example.com", 875, jan)], now=now, **over)
        self.assertNotIn("Jan 2027!Z10", static.get("owned", {}))
        w, out, _ = run([whop("w3", "j@example.com", 875, jan, refunded=300, status="partial_refund")], now=now,
                        static=static, **over)
        self.assertNotIn("Z10", w)
        self.assertEqual(out["kept"][0]["typed"], 875)

    def test_late_refund_still_corrects_december(self):
        now = int(datetime.datetime(2027, 1, 20, 17, tzinfo=UTC).timestamp() * 1000)
        w, out, _ = run([whop("w3", "j@example.com", 875, ms(18, 1))])
        w2, _, _ = run([whop("w3", "j@example.com", 875, ms(18, 1), refunded=875, status="refunded")],
                       cells=apply({}, w), static={"owned": out["owned"]}, now=now)
        self.assertEqual([w2["X22"], w2["Z22"], w2["AH22"]], [0, 0, ""])

    def test_commas_not_counted_twice(self):
        t = [commas("ORD-A", "c@example.com", 3500, "2026-12-20T20:00:00.000000Z")]
        w, _, _ = run([whop("ORD-A", "c@example.com", 3500, ms(20), proc="fanbasis"),
                       whop("998877", "c@example.com", 3500, ms(20), proc="fanbasis")], t)
        self.assertEqual([w["X25"], w["Z25"]], [1, 3500])

    def test_bad_reads_write_nothing(self):
        bad = {"statusCode": 500, "body": {}}
        for over in ({"Callix payments": [bad]}, {"Commas read": [bad]}, {"Tracker read": [bad]},
                     {"Callix payments": [{"statusCode": 200, "body": {"data": [], "hasMore": True}}]}):
            with self.assertRaises(RuntimeError):
                run(DEC, **over)
        with self.assertRaises(RuntimeError):
            run(DEC, [commas("ORD-A", "c@example.com", 1, "2026-12-20T20:00:00Z")], more=True)

    @settings(max_examples=60, deadline=None)
    @given(st.lists(st.tuples(st.integers(0, 4), st.integers(1, 21), st.sampled_from([500, 875, 1022, 3500]),
                              st.booleans()), max_size=15))
    def test_cash_adds_up_and_each_buyer_is_one_deal(self, rows):
        pays = [whop("w%d" % i, "u%d@example.com" % b, a, ms(d), refunded=a if r else 0,
                     status="refunded" if r else "succeeded") for i, (b, d, a, r) in enumerate(rows)]
        w, _, _ = run(pays)
        self.assertEqual(sum(v for k, v in w.items() if k.startswith("Z")), sum(a for _, _, a, r in rows if not r))
        self.assertEqual(sum(v for k, v in w.items() if k.startswith("X")), len({b for b, _, _, r in rows if not r}))


if __name__ == "__main__":
    unittest.main()

"""Tracker sync 'Newest lead row' (n8n GQvBxNetZZm9cLi0), LEAD-ROW-1222.

Ads head, 22 Dec 2026: a 23 Dec demo looked missing from the tracker. It was on the lead's November row, so a November ad
got the booking. A returning lead has one lead row per month; the booking belongs on the newest one with a real source.
"""
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import n8n_node  # noqa: E402

WF = "GQvBxNetZZm9cLi0"
TAB = "Tracker (per booking)"
NOW = 1797784200000  # 20 Dec 2026, 11:30 AM ET
EM = "zztest@example.com"
OLD_AD, NEW_AD = "120251878967420295", "120252734230130295"
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")


def lead(day, ad, source="Meta direct", booked="", email=EM, camp="camp"):
    r = [email + "|5550000000"] + [""] * 25
    r[1], r[2], r[3], r[4], r[5], r[6], r[11] = day, source, camp, ad, day, booked, "pending"
    return r


def write(a1, *cells):
    return {"range": "'%s'!%s" % (TAB, a1), "values": [list(cells)]}


def booking(n, r, booked="2026-12-20", ad=None):
    """The three writes 'Build sheet writes' plans when it books a call onto lead row n."""
    return [write("C%d:L%d" % (n, n), r[2], r[3], ad or r[4], r[5], booked, "2026-12-23", 0, "pending", "open", "pending"),
            write("V%d:W%d" % (n, n), "ZZTEST", "Jay"), write("Z%d" % n, "booked onto lead row (auto)")]


def run(rows, data, dry=False):
    nodes = {"Config": [{"tab": TAB, "now": NOW}], "Sheet rows": [{"values": rows}]}
    inp = {"body": {"data": [] if dry else list(data)}, "changes": ["x"], "dry_run": dry}
    if dry:
        inp["planned"] = list(data)
    out = n8n_node.run(n8n_node.code(WF, "Newest lead row"), nodes, input_items=[inp], now_ms=NOW)[0]
    out = out.get("json", out)
    target = out["planned"] if dry else out["body"]["data"]
    return {d["range"].split("!")[1]: d["values"][0] for d in target}, out


@needs_node
class NewestLeadRow(unittest.TestCase):
    def test_returning_lead_books_on_the_newest_row(self):
        for dry in (False, True):
            old, new = lead("2026-11-07", OLD_AD, camp="old"), lead("2026-12-20", NEW_AD, camp="new")
            w, out = run([old, new], booking(27, old), dry)
            self.assertEqual(set(w), {"C28:L28", "V28:W28", "Z28"})
            self.assertEqual(w["C28:L28"], ["Meta direct", "new", NEW_AD, "2026-12-20", "2026-12-20", "2026-12-23", 0,
                                            "pending", "open", "pending"])
            self.assertEqual((len(out["lead_row_moves"]), out["changes"][0]), (1, "x"))

    def test_weak_newer_row_never_takes_a_paid_booking(self):
        for source in ("", "unknown", "self-reported: Instagram Ads"):
            old = lead("2026-11-16", OLD_AD)
            data = booking(27, old)
            w, out = run([old, lead("2026-12-20", "", source)], data)
            self.assertEqual((set(w), out["lead_row_moves"]), ({"C27:L27", "V27:W27", "Z27"}, []))

    def test_later_opt_in_other_person_and_booked_row_are_ignored(self):
        old = lead("2026-11-07", OLD_AD)
        others = [lead("2026-12-21", NEW_AD), lead("2026-12-19", NEW_AD, email="zz2@example.com"),
                  lead("2026-12-18", NEW_AD, booked="2026-12-18")]
        w, _ = run([old] + others, booking(27, old))
        self.assertIn("C27:L27", w)

    def test_old_ad_never_leaks_but_the_calendar_link_ad_may_fill_a_blank(self):
        old, new = lead("2026-11-07", OLD_AD), lead("2026-12-20", "")
        self.assertEqual(run([old, new], booking(27, old))[0]["C28:L28"][2], "")
        self.assertEqual(run([old, new], booking(27, old, ad="120252692177140295"))[0]["C28:L28"][2], "120252692177140295")

    def test_other_writes_untouched(self):
        old, new = lead("2026-11-07", OLD_AD), lead("2026-12-20", NEW_AD)
        extra = [write("F2:G2", "Last n8n sync (ET)", "now"), write("J270", "showed"), write("H127:J127", "2026-12-21", 1, "pending")]
        w, _ = run([old, new], extra + booking(27, old))
        self.assertTrue({"F2:G2", "J270", "H127:J127", "C28:L28"} <= set(w))

    @given(st.lists(st.tuples(st.integers(1, 28), st.sampled_from(["Meta direct", "Whop", "unknown", "self-reported: x"])),
                    min_size=1, max_size=5), st.integers(1, 28))
    @settings(max_examples=60, deadline=None)
    def test_picks_newest_real_row_and_never_loses_a_write(self, leads, day):
        rows = [lead("2026-11-01", OLD_AD)] + [lead("2026-12-%02d" % d, NEW_AD, s) for d, s in leads]
        booked = "2026-12-%02d" % day
        w, _ = run(rows, booking(27, rows[0], booked))
        self.assertEqual(len(w), 3)
        best = max([(d, 28 + i) for i, (d, s) in enumerate(leads) if d <= day and s in ("Meta direct", "Whop")], default=(0, 27))[1]
        self.assertEqual(w["C%d:L%d" % (best, best)][4], booked)


if __name__ == "__main__":
    unittest.main()

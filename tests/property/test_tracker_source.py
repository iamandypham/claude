"""Tracker sync source fallback ('Callix source fallback', n8n GQvBxNetZZm9cLi0), SRC-CALLIX-1221.

Andy 21 Dec 2026: "Can we have the data head, or whatever it is, fix the booking sources so the 30% scale raise can be
fixed?" Rows still Source 'unknown' that GHL attribution can't place get Source (col C) and ad id (col E) from Callix
attribution. It never guesses: no Callix ad id and no Meta/YouTube utm -> the row stays 'unknown'. It never touches
col D, never overwrites a row 'Build sheet writes' already wrote, and a dry run only plans.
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
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")


def run(plan, callix, data=(), dry=False):
    nodes = {"Config": [{"tab": TAB, "now": 1797861600000}],
             "Pending past calls": plan,
             "Callix prospect": [{"data": [c]} if c else {"data": []} for c in callix]}
    inp = {"body": {"data": list(data)}, "changes": [], "dry_run": dry}
    out = n8n_node.run(n8n_node.code(WF, "Callix source fallback"), nodes, input_items=[inp], now_ms=1797861600000)[0]
    out = out.get("json", out)
    rows = out["planned"] if dry else out["body"]["data"]
    return {d["range"].split("!")[1]: d["values"][0][0] for d in rows}, out


def src(row, email="zztest@example.com"):
    return {"kind": "source", "email": email, "row": row}


@needs_node
class CallixSourceFallback(unittest.TestCase):
    def test_ad_from_callix_fills_c_and_e_only(self):
        w, out = run([src(923)], [{"lastAdId": "120252692177140295", "lastUtmCampaign": "profile"}])
        self.assertEqual(w, {"C923": "Meta direct", "E923": "120252692177140295", "X923": "n8n: Callix attribution"})
        self.assertEqual(len(out["callix_sources"]), 1)

    def test_old_account_and_youtube_and_unfilled_macros(self):
        w, _ = run([src(906), src(907), src(926)],
                   [{"firstAdId": "120249893972210593"}, {"firstUtmSource": "youtube", "firstUtmCampaign": "yt_build"},
                    {"lastUtmSource": "fb", "lastUtmMedium": "paid", "lastAdId": "{{ad.id}}"}])
        self.assertEqual((w["C906"], w["E906"]), ("Meta old acct", "120249893972210593"))
        self.assertEqual(w["C907"], "YouTube")
        self.assertNotIn("E907", w)
        self.assertEqual(w["C926"], "Meta, ad unknown")
        self.assertNotIn("E926", w)

    def test_never_guesses(self):
        """Direct visit, organic facebook profile, or no Callix match: nothing written."""
        w, _ = run([src(933), src(946), src(950)],
                   [{"firstUtmSource": ""}, {"lastUtmSource": "facebook", "lastUtmCampaign": "profile"}, None])
        self.assertEqual(w, {})

    def test_skips_other_kinds_and_rows_already_written(self):
        done = {"range": "'" + TAB + "'!C923:E923", "values": [["Meta direct", "x", "1"]]}
        w, _ = run([{"kind": "outcome", "email": "a@example.com", "row": 900}, src(923)],
                   [{"lastAdId": "120252692177140295"}, {"lastAdId": "120252692177140295"}], data=[done])
        self.assertEqual(w, {"C923:E923": "Meta direct"})  # only the existing write; nothing new

    def test_dry_run_only_plans(self):
        w, out = run([src(923)], [{"lastAdId": "120252692177140295"}], dry=True)
        self.assertEqual(w["C923"], "Meta direct")
        self.assertEqual(out["body"]["data"], [])

    @given(st.lists(st.one_of(st.none(), st.text(max_size=20), st.from_regex(r"^1202\d{11}$", fullmatch=True)), min_size=2, max_size=2),
           st.sampled_from(["", "fb", "facebook", "ig", "google", "email"]), st.sampled_from(["", "paid", "organic", "social"]))
    @settings(max_examples=60, deadline=None)
    def test_writes_only_allowed_labels_and_real_ids(self, ids, us, um):
        w, _ = run([src(930)], [{"lastAdId": ids[0], "firstAdId": ids[1], "lastUtmSource": us, "lastUtmMedium": um}])
        if w:
            self.assertIn(w["C930"], {"Meta direct", "Whop", "Meta old acct", "Meta, ad unknown", "YouTube"})
            self.assertNotIn("D930", w)
            if "E930" in w:
                self.assertIn(w["E930"], [i for i in ids if i])


if __name__ == "__main__":
    unittest.main()

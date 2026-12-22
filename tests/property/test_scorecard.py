"""Creative scorecard (n8n eTLE9He5RPz2Mwak, Build scorecard), copied to tests/fixtures/n8n/.

  SC-DERIVE  (Andy 14 Dec 2026 "Apply all." on weekly content loop proposal 3) set-first ad names
             "<SET> | <CODE> words | <date>" are read by framework = the creative code, without renaming live
             ads; a set name (LAL02, US09R, CA10, SCALE, NOFILM-T1 ...) is never a framework; convention names
             "<framework> | <angle> | <proof> | <variant>" keep their tags.
  SC-VOLUME  (Andy 22 Dec 2026 "all", dreaming 262, eval F-069) cash and showed calls decide, CPBC is context: no
             "scale candidate" without 10 bookings plus cash or 3 showed calls; an ad that is off says paused.
"""
import os
import sys
import unittest

from hypothesis import given, settings, strategies as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import n8n_node  # noqa: E402

WF = "eTLE9He5RPz2Mwak"
needs_node = unittest.skipUnless(n8n_node.node_available(), "node.js not installed")
SETS = ["NOFILM-T1", "NOFILM-T2", "PLAN-T1", "CA10", "US09R", "SCALE", "RERUN", "LAL02", "TEST", "AE04"]
CODES = st.from_regex(r"[A-Z]{1,2}[0-9]{1,2}", fullmatch=True)


def run(names, live=(), status=None, rows=(), spend="100"):
    meta = {"data": [{"ad_id": str(i), "ad_name": n, "spend": spend, "actions": []} for i, n in enumerate(names)]}
    nodes = {"Config": [{"since": "2026-11-16", "until": "2026-12-13", "weekOf": "2026-12-14", "runAt": "x"}],
             "Meta ads (read)": [meta], "Read tracker (read)": [{"values": list(rows)}],
             "Ad status (read)": [status if status is not None else {"data": [{"id": i} for i in live]}]}
    return n8n_node.run(n8n_node.code(WF, "Build scorecard"), nodes)


def fw_keys(out):
    return {r["key"] for r in out if r["level"] == "framework"}


@needs_node
class ScDerive(unittest.TestCase):
    @settings(max_examples=60, deadline=None)
    @given(st.sampled_from(SETS), CODES, st.sampled_from(["red block", "plaque keep trading", "navy crypto"]))
    def test_set_first_names_read_by_creative_code(self, s, code, words):
        out = run([f"{s} | {code} {words} | 1207"])
        self.assertEqual(fw_keys(out), {code.upper()})
        self.assertIn("100% framework read from set-first names", out[0]["note"])

    def test_sets_are_never_frameworks_and_convention_kept(self):
        out = run(["R18 | growth-plan-steps | none | T2-v1-1210", "LAL02 | TD01 Owners TCO trim 21s | 1102",
                   "RERUN | TD01 static S2 tweet card | 1127", "KIT | F1_callout_futures | Body J | 1126",
                   "RERUN | Jack 06 recut v3 | 1127"])
        keys = fw_keys(out)
        self.assertEqual(keys, {"R18", "TD01", "S2", "KIT-F1", "untagged"})
        self.assertFalse(keys & {s.upper() for s in SETS})
        self.assertIn("tagged spend share: 80% (20% named in convention, 60% framework read", out[0]["note"])


def booking(ad, showed=False, cash=""):
    r = [""] * 13
    r[2], r[4], r[6], r[9], r[12] = "Meta Direct", ad, "2026-12-01", "Showed" if showed else "No show", cash
    return r


def ad_row(out):
    return [r for r in out if r["level"] == "ad"][0]


@needs_node
class ScVolume(unittest.TestCase):
    def test_k3b(self):
        """The 21 Dec mistake: $221, 3 bookings, 1 showed, $0 cash, paused, yet read as a scale candidate at $74."""
        rows = [booking("0", showed=i == 0) for i in range(3)]
        off = ad_row(run(["PLAN-T1 | K3b x | 1201"], rows=rows, spend="221"))["verdict"]
        self.assertTrue(off.startswith("paused, leave off"), off)
        self.assertIn("$0 cash, 1 showed, 3 booked", off)
        on = ad_row(run(["PLAN-T1 | K3b x | 1201"], live=["0"], rows=rows, spend="221"))["verdict"]
        self.assertTrue(on.startswith("hold, under 10 bookings"), on)

    @settings(max_examples=80, deadline=None)
    @given(st.integers(0, 15), st.integers(0, 15), st.sampled_from([0, 0, 500, 5000]), st.integers(50, 6000), st.booleans())
    def test_scale_needs_volume(self, n, shown, cash, spend, on):
        rows = [booking("0", showed=i < shown, cash=str(cash) if i == 0 else "") for i in range(n)]
        v = ad_row(run(["X | F1 y | 1"], live=["0"] if on else [], rows=rows, spend=str(spend)))["verdict"]
        if v.startswith("scale candidate"):
            self.assertTrue(on and n >= 10 and (cash > 0 or shown >= 3), v)
        if on and n and cash >= spend:
            self.assertFalse(v.startswith("cut"), v)
        self.assertEqual(v.startswith("paused"), not on)

    def test_status_not_read_is_said(self):
        out = run(["X | F1 y | 1"], status={"error": {"message": "x"}})
        self.assertIn("AD STATUS NOT READ", out[0]["note"])
        self.assertFalse(any(r["verdict"].startswith("paused") for r in out))


if __name__ == "__main__":
    unittest.main()

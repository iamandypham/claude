"""COPY-REF (dreaming 200, Andy 11 Dec 2026): a copy of a reference (ad or page) is only shown after a measured
compare, picture and sound, with every mismatch fixed or named. Evals F-054, F-055, F-056."""
import os
import sys
import unittest

from hypothesis import given, strategies as st

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "claude-editor", "scripts"))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "house-rules", "scripts"))
import page_compare  # noqa: E402
import ref_compare  # noqa: E402
from check_render import ref_gate  # noqa: E402

num = st.floats(min_value=0.1, max_value=100, allow_nan=False)
vid = st.fixed_dictionaries({"cuts_per_10s": num, "first3_changes": st.integers(0, 30), "first_sound_s": st.floats(0, 3),
                             "frame_fill": st.floats(0, 1), "stereo_corr": st.floats(-1, 1),
                             "loudness_range_lu": st.floats(0, 20), "onsets_per_s": num, "music_bed": st.booleans()})
block = st.fixed_dictionaries({"width_pct": num, "font_px": st.floats(8, 120), "height_px": st.floats(10, 2000),
                               "top_px": st.floats(0, 3000)})


class Video(unittest.TestCase):
    @given(vid)
    def test_identical_passes(self, m):
        self.assertEqual(ref_compare.compare(m, dict(m)), [])

    @given(vid, st.sampled_from(sorted(ref_compare.TOL)))
    def test_any_big_change_fails_unless_named(self, m, field):
        o = dict(m)
        o[field] = (not m[field]) if isinstance(m[field], bool) else m[field] * 3 + 5
        self.assertIn(field, [b[0] for b in ref_compare.compare(o, m)])
        self.assertNotIn(field, [b[0] for b in ref_compare.compare(o, m, {field: "Andy picked it"})])

    def test_audio_is_checked(self):  # 10 Dec 7:41 PM: only the picture had been compared
        for f in ("stereo_corr", "loudness_range_lu", "onsets_per_s", "music_bed", "first_sound_s"):
            self.assertIn(f, ref_compare.TOL)

    def test_gate(self):
        m = "/x/ad.mp4"
        self.assertTrue(ref_gate({}, m, None)[0])
        self.assertFalse(ref_gate({"reference": "win.mp4"}, m, None)[0])
        good = {"ours": m, "reference": "/r/win.mp4", "passed": True, "named_ok": {}}
        self.assertTrue(ref_gate({"reference": "win.mp4"}, m, good)[0])
        self.assertFalse(ref_gate({"reference": "win.mp4"}, "/x/other.mp4", good)[0])
        self.assertFalse(ref_gate({"reference": "win.mp4"}, m, dict(good, passed=False, mismatches=[["music_bed", 1, 0]]))[0])


class Page(unittest.TestCase):
    @given(st.dictionaries(st.sampled_from(["headline", "vsl", "form", "proof"]), block, min_size=1))
    def test_identical_passes(self, ref):
        self.assertEqual(page_compare.compare(dict(ref), ref), [])

    @given(block, st.sampled_from(page_compare.MEASURES))
    def test_off_by_more_than_10pct_fails(self, b, m):
        o = dict(b)
        o[m] = b[m] * 1.5 + 2
        self.assertTrue(page_compare.compare({"headline": o}, {"headline": b}))
        self.assertEqual(page_compare.compare({"headline": o}, {"headline": b}, {"headline": "reason"}), [])

    def test_headline_case(self):  # 10 Dec 10:53 PM: 1118 px at 30 px over a 960 px VSL vs VSL-width at 45 px
        ref = {"headline": {"width_pct": 66.7, "font_px": 45, "height_px": 110, "top_px": 120}}
        ours = {"headline": {"width_pct": 77.6, "font_px": 30, "height_px": 80, "top_px": 120}}
        self.assertEqual({b[1] for b in page_compare.compare(ours, ref)}, {"width_pct", "font_px", "height_px"})

    def test_missing_block_fails(self):
        self.assertTrue(page_compare.compare({}, {"vsl": {"width_pct": 50, "font_px": 40, "height_px": 100, "top_px": 0}}))


if __name__ == "__main__":
    unittest.main()

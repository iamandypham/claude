"""ref_compare.measure_once(): a reference is measured once per contents, never served stale."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, ".claude", "skills", "claude-editor", "scripts")
sys.path.insert(0, SCRIPTS)
import ref_compare  # noqa: E402


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class MeasureOnce(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.ref, self.cache = os.path.join(self.d, "ref.mp4"), os.path.join(self.d, "cache")
        self.write(b"one")

    def write(self, data):
        with open(self.ref, "wb") as f:
            f.write(data)

    def run_twice(self, change=lambda: None):
        with mock.patch.object(ref_compare, "measure", side_effect=[{"n": 1}, {"n": 2}]) as m, \
                mock.patch.object(ref_compare.inspect, "getsource", lambda f: "code"):
            a = ref_compare.measure_once(self.ref, self.cache)
            change()
            b = ref_compare.measure_once(self.ref, self.cache)
        return m.call_count, a, b

    def test_same_file_is_measured_once(self):
        self.assertEqual(self.run_twice(), (1, {"n": 1}, {"n": 1}))

    def test_new_contents_are_measured_again_even_with_the_old_time_and_size(self):
        t = os.stat(self.ref)
        def swap():
            self.write(b"two")
            os.utime(self.ref, ns=(t.st_atime_ns, t.st_mtime_ns))
        self.assertEqual(self.run_twice(swap)[0], 2)

    def test_links_and_playlists_are_never_cached(self):
        for ref in ("http://127.0.0.1/ref.mp4", os.path.join(self.d, "list.ffconcat")):
            self.ref = ref
            if not ref.startswith("http"):
                self.write(b"file ref.mp4")
            self.assertEqual(self.run_twice()[0], 2, ref)

    def test_broken_cache_file_is_ignored(self):
        def breakit():
            with open(os.path.join(self.cache, os.listdir(self.cache)[0]), "w") as f:
                f.write("{")
        self.assertEqual(self.run_twice(breakit)[0], 2)

    def test_changed_measuring_code_measures_again(self):
        with mock.patch.object(ref_compare, "measure", return_value={}) as m:
            for code in ("v1", "v2"):
                with mock.patch.object(ref_compare.inspect, "getsource", lambda f: code):
                    ref_compare.measure_once(self.ref, self.cache)
        self.assertEqual(m.call_count, 2)


if __name__ == "__main__":
    unittest.main()

"""pf_search.py finds what grep -r finds, side by side, and says when it did not look everywhere."""
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "skills", "house-rules", "scripts")
sys.path.insert(0, SCRIPTS)
import pf_search  # noqa: E402


class Search(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = t.name
        for n in range(60):
            sub = os.path.join(self.d, f"f{n % 7}", "deep")
            os.makedirs(sub, exist_ok=True)
            with open(os.path.join(sub, f"{n}.{'md' if n % 2 else 'json'}"), "w", encoding="utf-8") as f:
                f.write("first line\n" + ("the Setter credit rule\n" if n % 5 == 0 else "nothing\n"))
        with open(os.path.join(self.d, "raw.bin"), "wb") as f:
            f.write(b"\0\1setter credit")

    def run_it(self, *args):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "pf_search.py"), *args], capture_output=True, text=True)

    def test_same_files_as_grep(self):
        ours = self.run_it("setter credit", self.d, "-l", "-i")
        grep = subprocess.run(["grep", "-rIil", "setter credit", self.d], capture_output=True, text=True)
        self.assertEqual(sorted(ours.stdout.split()), sorted(grep.stdout.split()))
        self.assertEqual((ours.returncode, len(ours.stdout.split())), (0, 12))
        self.assertIn("1 pictures, videos and other non-text", ours.stderr)

    def test_name_filter_lines_and_no_match(self):
        r = self.run_it("Setter", self.d, "--name", "*.md")
        self.assertEqual(len(r.stdout.splitlines()), 6)
        self.assertRegex(r.stdout.splitlines()[0], r"\.md:2:the Setter credit rule$")
        self.assertEqual(self.run_it("zzz", self.d).returncode, 1)

    def test_says_what_it_left_out(self):
        with open(os.path.join(self.d, "big.txt"), "w", encoding="utf-8") as f:
            f.write("setter credit" + "x" * 1_100_000)
        r = self.run_it("setter credit", self.d, "--max-mb", "1")
        self.assertIn("1 over 1 MB skipped", r.stderr)
        r = self.run_it("Setter", self.d, os.path.join(self.d, "gone"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("no such file or folder", r.stderr)

    def slow(self, seconds):
        real = pf_search.look

        def look(*a):
            time.sleep(seconds)
            return real(*a)
        return mock.patch.object(pf_search, "look", look)

    def test_reads_side_by_side(self):
        found = []
        with self.slow(0.05):  # 60 files one by one would take 3 s
            start = time.monotonic()
            d = pf_search.search(re.compile("Setter"), [self.d], show=found.append)
        self.assertLess(time.monotonic() - start, 1.5)
        self.assertEqual((d["files"], len(found), d["cut"]), (60, 12, False))

    def test_out_of_time_is_not_a_no(self):
        with self.slow(1):
            d = pf_search.search(re.compile("Setter"), [self.d], seconds=0.2, show=lambda s: None)
        self.assertTrue(d["cut"])

    def test_usage(self):
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "pf_search.py")], capture_output=True, text=True)
        self.assertIn("usage", r.stdout)


if __name__ == "__main__":
    unittest.main()

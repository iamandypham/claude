"""C1 checks each exact set of files once, and a check that runs out of time blocks the commit."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, ".claude", "hooks"))
import project_rules  # noqa: E402


class Stamp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = t.name
        os.mkdir(os.path.join(self.d, "tools"))
        shutil.copy(os.path.join(ROOT, "tools", "check_stamp.py"), os.path.join(self.d, "tools"))
        self.put("tools/check.sh", "exit 0\n")
        self.put("a.txt", "one\n")
        self.sh("git", "init", "-q")
        self.sh("git", "add", "-A")

    def put(self, name, text):
        with open(os.path.join(self.d, name), "w", encoding="utf-8") as f:
            f.write(text)

    def sh(self, *cmd):
        return subprocess.run(cmd, cwd=self.d, capture_output=True, text=True)

    def stamp(self, *args):
        return self.sh(sys.executable, "tools/check_stamp.py", *args)

    def commit(self, code=0, error=None):
        """(block reason, how often check.sh ran)"""
        runs = []

        def run(*a, **k):
            runs.append(a)
            if error:
                raise error
            return subprocess.CompletedProcess(a, code, "FAIL: lint\n", "")
        return project_rules.check("Bash", {"command": "git commit -m x"}, [], "", run=run, cwd=self.d), len(runs)

    def passes(self):
        self.assertEqual(self.stamp("passed", self.stamp("key").stdout.strip()).returncode, 0)

    def test_same_files_are_checked_once(self):
        self.assertEqual(self.commit(), (None, 1))
        self.passes()
        self.assertEqual(self.commit(), (None, 0))

    def test_any_change_is_checked_again(self):
        for name in ("a.txt", "brand-new.txt", "tools/check.sh"):
            self.passes()
            self.put(name, "changed " + name)
            reason, runs = self.commit(code=1)
            self.assertIn("C1", reason, name)
            self.assertEqual(runs, 1, name)
        self.passes()
        os.remove(os.path.join(self.d, "a.txt"))
        self.assertEqual(self.commit()[1], 1)

    def test_edit_while_checking_is_not_stamped(self):
        before = self.stamp("key").stdout.strip()
        self.put("a.txt", "edited while the checks ran\n")
        self.assertEqual(self.stamp("passed", before).returncode, 1)
        self.assertEqual(self.stamp("passed", "").returncode, 1)
        self.assertEqual(self.commit()[1], 1)

    def test_old_or_broken_stamp_is_checked_again(self):
        path = os.path.join(self.d, ".git", "check-passed.json")
        key = self.stamp("key").stdout.strip()
        for text in ('{"%s": 1000}' % key, "not json", "[]", '{"%s": 99999999999}' % key):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(self.commit()[1], 1, text)

    def test_what_is_staged_stays_as_it_was(self):
        self.put("b.txt", "not staged\n")
        before = self.sh("git", "status", "--short").stdout
        self.stamp("key")
        self.assertEqual(self.sh("git", "status", "--short").stdout, before)

    def test_out_of_time_blocks(self):
        reason, _ = self.commit(error=subprocess.TimeoutExpired("sh", 280))
        self.assertIn("C1", reason)
        self.assertIn("280 s", reason)

    def test_real_check_script_stamps_only_a_pass(self):
        with open(os.path.join(ROOT, "tools", "check.sh"), encoding="utf-8") as f:
            text = f.read()
        start, end = text.index("key=$("), text.rindex("exit $bad")
        self.assertLess(start, text.index("lint_repo.py\n"))
        self.assertIn('[ $bad = 0 ] && { python3 tools/check_stamp.py passed "$key"', text[start:end])


if __name__ == "__main__":
    unittest.main()

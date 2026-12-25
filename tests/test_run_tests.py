"""tools/run_tests.py runs every test file and turns a broken or empty one into a failure."""
import contextlib
import importlib.util
import io
import os
import tempfile
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("run_tests", os.path.join(ROOT, "tools", "run_tests.py"))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
GOOD = "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        self.assertTrue(True)\nif __name__ == '__main__':\n    unittest.main()\n"


class RunTests(unittest.TestCase):
    def go(self, files):
        with tempfile.TemporaryDirectory() as d:
            for name, body in files.items():
                os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
                with open(os.path.join(d, name), "w") as f:
                    f.write(body)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, SHARD=""):
                code = R.main(["all", "2"], d)
            return code, out.getvalue()

    def test_finds_the_nested_and_hook_files_too(self):
        code, out = self.go({"tests/test_a.py": GOOD, "tests/sub/__init__.py": "", "tests/sub/test_b.py": GOOD, ".claude/hooks/test_c.py": GOOD})
        self.assertEqual((code, "3 tests in" in out), (0, True), out)

    def test_a_broken_file_fails_and_is_named_last(self):
        code, out = self.go({"tests/test_a.py": GOOD, "tests/test_bad.py": GOOD.replace("(True)", "(False)")})
        self.assertEqual((code, "FAIL: test_bad.py" in out.splitlines()[-2]), (1, True), out)

    def test_a_file_with_no_tests_fails(self):
        self.assertEqual(self.go({"tests/test_empty.py": "x = 1\n"})[0], 1)

    def test_the_pieces_of_a_file_together_are_every_test_once(self):
        loader = unittest.TestLoader()
        tests = [t.id() for t in R.flat(loader.discover(os.path.join(ROOT, "tests"), "test_run_tests.py"))]
        self.assertEqual(sorted(i for k in range(1, R.PIECES + 1) for i in R.part(tests, f"{k}/{R.PIECES}")), sorted(tests))
        for name in R.CUT:
            self.assertEqual([c[-1] for n, c in R.suites() if n == name], [f"{k}/{R.PIECES}" for k in range(1, R.PIECES + 1)], name)

    def test_a_cut_file_that_breaks_fails(self):
        bad = GOOD.replace("(True)", "(False)")
        for body in (bad, "import not_a_module\n", "x = 1\n"):
            with open(R.__file__, encoding="utf-8") as f:
                code, out = self.go({"tests/" + R.CUT[1]: body, "tools/run_tests.py": f.read()})
            self.assertEqual(code, 1, out)

    def test_the_parts_together_are_every_file_once(self):
        found = R.suites()
        for n in (1, 2, 3):
            self.assertCountEqual([s for k in range(1, n + 1) for s in R.part(found, f"{k}/{n}")], found)
        with self.assertRaises(SystemExit):
            R.part(found, "3/2")

    def test_a_part_never_stamps_the_files_as_passed(self):
        with open(os.path.join(ROOT, "tools", "check.sh"), encoding="utf-8") as f:
            text = f.read()
        self.assertLess(text.index("key=$("), text.index('[ -z "$SHARD" ] || key=""'))
        self.assertLess(text.index('[ -z "$SHARD" ] || key=""'), text.index("check_stamp.py passed"))


if __name__ == "__main__":
    unittest.main()

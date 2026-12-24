"""The page check: opens a page like a visitor and names what breaks (Andy 24 Dec 2026: "better design")."""
import contextlib
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("page_look", os.path.join(ROOT, ".claude/skills/taste-critic/scripts/page_look.py"))
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)
HEAD = "<!doctype html><meta name=viewport content='width=device-width'><style>body{margin:0;font:18px sans-serif}button{height:48px;font-size:18px;background:#1d5bff;color:#fff}%s</style>"
GOOD = HEAD % "" + "<h1>See where members leave</h1><p>Answer six questions.</p><button>Start the check</button>"
BAD = (HEAD % ".w{width:900px}.s{font-size:11px;color:#bbb}.l{border-left:4px solid red}h1 em{color:red}.t{letter-spacing:2px;text-transform:uppercase;font-size:12px}"
       + "<div class=t>The problem</div><h1>See where <em>members</em> leave</h1><div class='w l'>01 → go · stop</div><p class=s>Tiny grey words</p>"
       "<div style='height:1500px'></div><button style='height:24px;background:#eee;color:#111'>Go</button>")


def browser():
    r = subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b=>b.close())"], capture_output=True)
    return r.returncode == 0


class Logic(unittest.TestCase):
    def test_verdict(self):
        self.assertEqual(P.verdict({}, {"a": [1], "b": [1]}), 0)
        self.assertEqual(P.verdict({}, {"a": [1], "b": [1], "c": [1]}), 1)
        self.assertEqual(P.verdict({"PL-WIDE": ["x"]}, {}), 1)

    def test_merge_keeps_each_finding_once(self):
        self.assertEqual(P.merge({"a": ["x"]}, {"a": ["x", "y"], "b": ["z"]}), {"a": ["x", "y"], "b": ["z"]})


class InBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not browser():
            raise unittest.SkipTest("no Playwright browser on this machine")

    def look(self, page):
        with tempfile.TemporaryDirectory() as d:
            p, out = os.path.join(d, "p.html"), io.StringIO()
            with open(p, "w") as f:
                f.write(page)
            with contextlib.redirect_stdout(out):
                code = P.main(["page_look.py", p, "--out", os.path.join(d, "look")])
            self.assertTrue(os.path.exists(os.path.join(d, "look", "sheet.png")))
        return code, out.getvalue()

    def test_good_page_passes(self):
        code, out = self.look(GOOD)
        self.assertEqual((code, "MUST" in out), (0, False), out)

    def test_bad_page_names_each_problem(self):
        code, out = self.look(BAD)
        self.assertEqual(code, 1)
        for x in ("PL-WIDE", "PL-SMALL", "PL-CONTRAST", "PL-TAP", "PL-FOLD", "coloured left border", "one styled word", "spaced capitals", "arrow", "quiet main button"):
            self.assertIn(x, out)


if __name__ == "__main__":
    unittest.main()

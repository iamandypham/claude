"""The guide process tools (Andy 25 Dec 2026: "WAY better now save that process")."""
import contextlib
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("guide_kit", os.path.join(ROOT, ".claude/skills/taste-critic/scripts/guide_kit.py"))
K = importlib.util.module_from_spec(spec)
spec.loader.exec_module(K)
HEAD = "<!doctype html><style>*{margin:0}.pg{width:540px;height:720px;position:relative;font:21px sans-serif;page-break-after:always}</style>"
GOOD = HEAD + '<section class="pg"><p style="padding:20px">Two walls</p><svg width="540" height="100" viewBox="0 0 540 100"><text x="20" y="50" font-size="22">7,635.50</text></svg></section>'
BAD = HEAD + ('<section class="pg"><svg width="540" height="200" viewBox="0 0 540 200"><text x="480" y="40" font-size="22">Runs off the page</text>'
              '<text x="20" y="100" font-size="22">First words</text><text x="60" y="104" font-size="22">Second words</text></svg><p style="font-size:14px">Small words</p>'
              '<img alt="" width="200" height="60" style="display:block" src="data:image/gif;base64,R0lGODlhAQABAAAAACw="><p style="margin-top:-30px">These words run off the picture edge</p></section>')


def run(*a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = K.main(["guide_kit.py", *a])
    return code, out.getvalue()


class GuideKit(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)

    def path(self, name, text=None):
        p = os.path.join(self.d.name, name)
        if text is not None:
            with open(p, "w") as f:
                f.write(text)
        return p

    def test_usage_without_arguments(self):
        code, out = run()
        self.assertEqual(code, 2)
        self.assertIn("usage:", out)

    def test_pages(self):
        if subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b=>b.close())"], capture_output=True).returncode:
            self.skipTest("no Playwright browser on this machine")
        code, out = run("pages", self.path("good.html", GOOD), "--out", self.path("a"))
        self.assertEqual(code, 0, out)
        for f in ("page-00.png", "guide.pdf", "sheet.png"):
            self.assertTrue(os.path.exists(os.path.join(self.path("a"), f)), f)
        code, out = run("pages", self.path("bad.html", BAD), "--out", self.path("b"))
        self.assertEqual(code, 1)
        for x in ("GK-CUT page 0: Runs off the page", "GK-OVER page 0: First words / Second words", "GK-TINY page 0: Small words", "GK-OVER page 0: These words run off the picture edge / a picture"):
            self.assertIn(x, out)

    def test_side_and_spread(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("no Pillow on this machine")
        for n, size, colour in (("w.png", (1500, 900), "white"), ("o.png", (360, 1400), "black"), ("l.png", (270, 360), "red"), ("r.png", (270, 360), "blue")):
            Image.new("RGB", size, colour).save(self.path(n))
        book = Image.new("RGBA", (900, 640), (0, 0, 0, 0))
        book.paste((246, 246, 246, 255), (60, 40, 840, 600))
        book.paste((120, 120, 120, 255), (449, 40, 452, 600))
        book.save(self.path("b.png"))
        self.assertEqual(run("side", "Winner=" + self.path("w.png"), "Ours=" + self.path("o.png"), "--out", self.path("s.png"))[0], 0)
        self.assertGreater(Image.open(self.path("s.png")).width, 1300)
        self.assertEqual(run("spread", self.path("b.png"), self.path("l.png"), self.path("r.png"), "--out", self.path("sp.png"))[0], 0)
        im = Image.open(self.path("sp.png")).convert("RGB")
        self.assertGreater(im.getpixel((500, 600))[0], 200)
        self.assertGreater(im.getpixel((1300, 600))[2], 200)


if __name__ == "__main__":
    unittest.main()

"""build_cut.py --draft: a fast look-only render that can never stand in for the master."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, ".claude", "skills", "claude-editor", "scripts")
sys.path.insert(0, SCRIPTS)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class Draft(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        src, words = os.path.join(self.d, "src.mp4"), os.path.join(self.d, "words.json")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=1080x1920:d=6:r=30", "-f", "lavfi",
                        "-i", "sine=f=440:d=6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", src], check=True)
        with open(words, "w") as f:
            json.dump([{"w": "hello", "s": 0.2, "e": 0.6}], f)
        self.cfg = {"work": self.d, "words": words, "src": src, "name": "n", "segments": [[0, 2], [3, 5]], "tail": 0.3,
                    "hook": "The WORST way to grow", "hook_look": "V2", "template": "T3", "surface": "organic"}

    def build(self, **kw):
        conf = os.path.join(self.d, "c.json")
        with open(conf, "w") as f:
            json.dump(dict(self.cfg, **kw), f)
        # fonts aren't installed in CI, and this test is about what gets rendered
        stub = "import runpy,sys;sys.path.insert(0,%r);import design_rules;design_rules.fallbacks=lambda *a:[];" \
               "sys.argv=['build_cut.py',%r,'--draft'];runpy.run_path(%r)" % (SCRIPTS, conf, os.path.join(SCRIPTS, "build_cut.py"))
        return subprocess.run([sys.executable, "-c", stub], capture_output=True, text=True)

    def test_draft_is_small_and_leaves_the_masters_files_alone(self):
        with open(os.path.join(self.d, "caps.ass"), "w") as f:
            f.write("the master's captions")
        before = sorted(os.listdir(self.d) + ["c.json", "draft"])
        r = self.build()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(os.listdir(self.d)), before)
        self.assertEqual(sorted(os.listdir(os.path.join(self.d, "draft"))), ["caps.ass", "cut_words.json", "n_draft.mp4"])
        with open(os.path.join(self.d, "caps.ass")) as f:
            self.assertEqual(f.read(), "the master's captions")
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration", "-of", "json",
                              os.path.join(self.d, "draft", "n_draft.mp4")], capture_output=True, text=True).stdout
        p = json.loads(out)
        self.assertEqual((p["streams"][0]["width"], p["streams"][0]["height"]), (720, 1280))
        self.assertAlmostEqual(float(p["format"]["duration"]), 4.3, delta=0.15)

    def test_draft_still_obeys_the_house_rules(self):
        r = self.build(hook_margin_v=10)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("R-101", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.d, "draft", "n_draft.mp4")))


if __name__ == "__main__":
    unittest.main()

"""check_render.lufs(): loudness is read from the sound alone, never by decoding the picture."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, ".claude", "skills", "claude-editor", "scripts")
sys.path.insert(0, SCRIPTS)
import check_render  # noqa: E402


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class AudioOnlyLoudness(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.src = os.path.join(self.d, "src.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=180x320:d=6:r=30", "-f", "lavfi",
                        "-i", "sine=f=440:d=6", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", self.src], check=True)

    def test_render_check_skips_the_picture_and_reads_the_same_loudness(self):
        real, seen = subprocess.run, []
        with mock.patch.object(check_render.subprocess, "run", lambda c, **k: seen.append(c) or real(c, **k)):
            got = check_render.lufs(self.src)
        self.assertIn("-vn", seen[0])
        err = real(["ffmpeg", "-hide_banner", "-nostats", "-i", self.src, "-af", "ebur128", "-f", "null", "-"],
                   capture_output=True, text=True).stderr
        self.assertIn(f"I: {got:>11.1f} LUFS".split("I:")[1].strip(), err)


if __name__ == "__main__":
    unittest.main()

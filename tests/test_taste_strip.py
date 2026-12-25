"""claude-editor taste_strip.py: one decode for many frames must give the files one ffmpeg per frame gave."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STRIP = os.path.join(ROOT, ".claude", "skills", "claude-editor", "scripts", "taste_strip.py")


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class TasteStrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.d)
        # The AAC sound starts 24 ms before the picture, between two ticks of the picture's clock, so a time on a frame
        # edge picks the wrong frame when it is counted from the wrong zero. The silent copy is timed differently by ffmpeg.
        cls.sound, cls.silent = (os.path.join(cls.d, n) for n in ("sound.mp4", "silent.mp4"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=4",
                        "-f", "lavfi", "-i", "sine=d=4", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                        "-output_ts_offset", "1.3701", cls.sound], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", cls.sound, "-c", "copy", "-an", cls.silent], check=True)
        for name, text in (("window_start.txt", "60"), ("analysis.json", json.dumps({"onsets": [0.5]}))):
            with open(os.path.join(cls.d, name), "w") as f:
                f.write(text)
        real, cls.log = shutil.which("ffmpeg"), os.path.join(cls.d, "starts")
        os.mkdir(os.path.join(cls.d, "bin"))
        with open(os.path.join(cls.d, "bin", "ffmpeg"), "w") as f:
            f.write(f'#!/bin/sh\necho x >> "{cls.log}"\nexec "{real}" "$@"\n')
        os.chmod(f.name, 0o755)

    def strip(self, video, a, b, step, stale=()):
        """Run the tool -> (its frames, frames made one ffmpeg each, ffmpeg starts, sheet)."""
        frames = os.path.join(self.d, "frames")
        shutil.rmtree(frames, ignore_errors=True)
        shutil.copy(video, os.path.join(self.d, "window.mp4"))
        os.mkdir(frames)
        for name in stale:
            Image.new("RGB", (240, 136), "red").save(os.path.join(frames, name))
        open(self.log, "w").close()
        subprocess.run([sys.executable, STRIP, self.d, str(a), str(b), repr(step)], check=True, capture_output=True,
                       env={**os.environ, "PATH": os.path.join(self.d, "bin") + os.pathsep + os.environ["PATH"]})
        with open(self.log) as f:
            starts = len(f.readlines())
        one = tempfile.mkdtemp(dir=self.d)
        times, t = [], a
        while t <= b:
            times.append(t)
            t += step
        with ThreadPoolExecutor() as pool:
            list(pool.map(lambda t: subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-ss", f"{t - 60:.3f}", "-i", video, "-frames:v", "1", "-vf", "scale=240:-2",
                 os.path.join(one, f"s_{t:.2f}.jpg")], capture_output=True), times))
        with Image.open(os.path.join(self.d, f"strip_{int(a)}_{int(b)}.jpg")) as sheet:
            size = sheet.size
        return *({p.name: p.read_bytes() for p in Path(d).iterdir()} for d in (frames, one)), starts, size

    def same(self, got, want):
        self.assertEqual(sorted(got), sorted(want))
        self.assertEqual([n for n in want if got[n] != want[n]], [])

    def test_every_frame_edge(self):
        got, want, starts, _ = self.strip(self.sound, 60.004, 61.1, .04)  # 60.024, 60.224, ... are edges
        self.assertEqual(len(want), 28)
        self.same(got, want)
        self.assertEqual(starts, 1)  # it was 28

    def test_past_the_end_leaves_no_frame_not_even_an_old_one(self):
        got, want, starts, sheet = self.strip(self.silent, 62.5, 64.5, .2, stale=["s_64.30.jpg"])
        self.assertEqual(len(want), 8)
        self.same(got, want)
        self.assertEqual((starts, sheet), (1, (8 * 240, 136 + 14)))

    def test_far_apart_frames_are_not_reached_by_decoding_the_gap(self):
        got, want, starts, _ = self.strip(self.silent, 60, 63, 2.5)
        self.same(got, want)
        self.assertEqual(starts, 2)

    def test_a_step_of_zero_is_refused(self):
        r = subprocess.run([sys.executable, STRIP, self.d, "60", "61", "0"], capture_output=True, text=True, timeout=20)
        self.assertEqual((r.returncode, "STEP_SEC" in r.stderr), (1, True))


if __name__ == "__main__":
    unittest.main()

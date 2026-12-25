"""check_render.pcm(): same samples as before, held as 2 bytes each instead of a tuple of Python ints."""
import os
import subprocess
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, ".claude", "skills", "claude-editor", "scripts")
sys.path.insert(0, SCRIPTS)
import check_render  # noqa: E402


class Pcm(unittest.TestCase):
    RAW = b"\x00\x00\xff\x7f\x00\x80\x01\x00\xff\xff"

    def samples(self, raw):
        with mock.patch.object(check_render.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout=raw)):
            return check_render.pcm("x.mp4")[0]

    def test_values(self):
        self.assertEqual(list(self.samples(self.RAW)), [0, 32767, -32768, 1, -1])
        self.assertEqual(list(self.samples(self.RAW + b"\x05")), [0, 32767, -32768, 1, -1])  # odd last byte is dropped

    def test_two_bytes_a_sample(self):
        self.assertEqual(memoryview(self.samples(self.RAW)).itemsize, 2)

    def test_squares_do_not_overflow(self):
        loud = self.samples(b"\x00\x80" * 1600)
        self.assertAlmostEqual(check_render.rms_db(loud, 16000, 0.05), 0.0, places=3)


if __name__ == "__main__":
    unittest.main()

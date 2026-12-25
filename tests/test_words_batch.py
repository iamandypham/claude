"""words.py: one model load for all the files of a job; the old in.wav out.json [model] call still works."""
import json
import os
import sys
import tempfile
import types
import unittest
import wave
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "claude-editor", "scripts"))
import words  # noqa: E402


class Samples(list):
    """The three numpy calls words.py makes, so this runs without numpy."""
    def astype(self, t): return self
    def __truediv__(self, n): return self


NUMPY = types.SimpleNamespace(int16=0, float32=0, frombuffer=lambda b, dtype: Samples(range(len(b) // 2)))


class Batch(unittest.TestCase):
    def test_arguments(self):
        self.assertEqual(words.pairs(["a.wav", "a.json"]), ([("a.wav", "a.json")], "medium.en"))
        self.assertEqual(words.pairs(["a.wav", "a.json", "small.en"]), ([("a.wav", "a.json")], "small.en"))
        self.assertEqual(words.pairs(["a.wav", "a.json", "b.wav", "b.json"]), ([("a.wav", "a.json"), ("b.wav", "b.json")], "medium.en"))

    def test_no_arguments_prints_usage(self):
        with self.assertRaises(SystemExit) as e:
            words.main([])
        self.assertIn("Usage", str(e.exception))

    def test_a_recording_is_never_the_output(self):
        with self.assertRaises(SystemExit) as e:
            words.main(["a.wav", "b.wav", "a.json", "b.json"])
        self.assertIn("b.wav", str(e.exception))

    def test_two_files_load_the_model_once(self):
        d, args, loads = tempfile.mkdtemp(), [], []
        for i, n in enumerate((160, 320)):
            p = os.path.join(d, f"{i}.wav")
            with wave.open(p, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\0\0" * n)
            args += [p, os.path.join(d, f"{i}.json")]

        class Model:
            def __init__(self, name, **k): loads.append(name)
            def transcribe(self, a, **k):
                word = types.SimpleNamespace(word=str(len(a)), start=0.004, end=0.5)
                return [types.SimpleNamespace(words=[word])], None
        with mock.patch.dict(sys.modules, {"numpy": NUMPY, "faster_whisper": types.SimpleNamespace(WhisperModel=Model)}):
            words.main(args)
        self.assertEqual(loads, ["medium.en"])
        for p, n in ((args[1], "160"), (args[3], "320")):
            with open(p) as f:
                self.assertEqual(json.load(f), [{"w": n, "s": 0.0, "e": 0.5}])


if __name__ == "__main__":
    unittest.main()

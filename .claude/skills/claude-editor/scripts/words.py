"""Word timings for one or more recordings (faster-whisper, on the CPU).

Usage: python3 words.py in.wav out.json [in2.wav out2.json ...] [model]     (model: medium.en unless named)
Pass every file of a job in one call: the model is loaded once, not once per file.
"""
import sys, subprocess, json


def pairs(args):
    """([(wav, json), ...], model); an odd last argument is the model name."""
    model = args[-1] if len(args) % 2 else "medium.en"
    files = args[:len(args) // 2 * 2]
    return list(zip(files[::2], files[1::2])), model


def main(args):
    if len(args) < 2: sys.exit(__doc__)
    todo, name = pairs(args)
    wrong = [d for _, d in todo if not d.endswith(".json")]
    if wrong: sys.exit(f"output must end in .json, got {', '.join(wrong)} (order: in.wav out.json in2.wav out2.json)")
    import numpy as np
    from faster_whisper import WhisperModel
    m = WhisperModel(name, device="cpu", compute_type="int8")
    for src, dst in todo:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], stdout=subprocess.PIPE, check=True).stdout
        a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768  # the model reads samples as 16 kHz mono
        segs, _ = m.transcribe(a, beam_size=5, word_timestamps=True)
        out = [{"w": x.word, "s": round(x.start, 2), "e": round(x.end, 2)} for s in segs for x in s.words]
        with open(dst, "w") as f: json.dump(out, f, indent=0)


if __name__ == "__main__":
    main(sys.argv[1:])

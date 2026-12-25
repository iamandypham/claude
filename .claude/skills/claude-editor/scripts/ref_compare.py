#!/usr/bin/env python3
"""Copy-of-reference gate for video (dreaming 200, Andy 11 Dec 2026; lessons 10 Dec 11:55 AM, 5:16 PM, 7:41 PM).

Measures our render and the reference it copies, picture AND sound, over the full length,
and fails on any mismatch that is not named with --ok. The reference's numbers are kept in
~/.cache/bg-ref-compare, keyed by the file's contents and this measuring code, so a fix-and-rerun measures only
our render. check_render.py refuses a master whose
config has "reference" unless this report exists and passed.

Usage: python3 ref_compare.py ours.mp4 reference.mp4 [--ok FIELD=reason ...] [--sheet out.jpg]
Writes ours.mp4.ref_compare.json. Exit 0 = pass, 1 = unnamed mismatches.
"""
import argparse
import hashlib
import inspect
import json
import math
import os
import subprocess
import sys

# field: (kind, tolerance). "rel" = relative difference, "abs" = absolute difference.
TOL = {
    "cuts_per_10s": ("rel", 0.30),        # pacing
    "first3_changes": ("abs", 1),         # opening burst (first 3 s)
    "first_sound_s": ("abs", 0.25),
    "frame_fill": ("abs", 0.10),          # share of frame rows with picture (not bars/band)
    "stereo_corr": ("abs", 0.15),         # mono vs wide
    "loudness_range_lu": ("abs", 3.0),
    "onsets_per_s": ("rel", 0.35),        # music/effects density
    "music_bed": ("eq", None),            # bed present or not
}


def compare(ours, ref, ok=None):
    """Pure: return list of (field, ours, ref) mismatches not named in ok."""
    ok = ok or {}
    bad = []
    for field, (kind, tol) in TOL.items():
        if field in ok or field not in ours or field not in ref:
            continue
        a, b = ours[field], ref[field]
        if kind == "eq":
            miss = a != b
        elif kind == "abs":
            miss = abs(a - b) > tol
        else:
            miss = abs(a - b) > tol * max(abs(b), 1e-9) if b else abs(a) > tol
        if miss:
            bad.append((field, a, b))
    return bad


def _pcm(path, sr=16000, ch=2):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", str(ch), "-ar", str(sr), "-f", "s16le", "-"],
                       capture_output=True)
    import numpy as np
    if b"does not contain any stream" in r.stderr:  # no sound track = silence
        return np.zeros((sr, ch), np.float32), sr
    r.check_returncode()
    return np.frombuffer(r.stdout, np.int16).astype(np.float32).reshape(-1, ch) / 32768, sr


def measure(path):
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "fps=10,scale=90:160", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    v = np.frombuffer(raw, np.uint8).reshape(-1, 160, 90).astype(np.float32)
    dur = len(v) / 10.0
    diff = np.abs(v[1:] - v[:-1]).mean((1, 2))
    cuts = diff > 12
    row_live = (v.std(2) > 6).mean(0)                    # rows that carry picture, averaged over time
    x, sr = _pcm(path)
    m = x.mean(1)
    L, R = x[:, 0], x[:, 1]
    corr = float(np.corrcoef(L, R)[0, 1]) if L.std() > 0 and R.std() > 0 else 1.0 if L.std() == R.std() else -1.0  # -1: one ear only
    w = int(sr * 0.4)
    st = [20 * math.log10(math.sqrt(float((m[i:i + w] ** 2).mean())) + 1e-9) for i in range(0, len(m) - w, w)]
    st = sorted(s for s in st if s > -70) or [-70.0]
    lra = st[int(len(st) * 0.95) - 1] - st[int(len(st) * 0.10)] if len(st) > 3 else 0.0
    e = np.sqrt((m[: len(m) // 320 * 320].reshape(-1, 320) ** 2).mean(1))
    first = next((i * 0.02 for i, y in enumerate(e) if y > 0.03), -1.0)
    flux = np.maximum(0, np.diff(e))
    onsets = int(((flux[1:-1] > flux[:-2]) & (flux[1:-1] > flux[2:]) & (flux[1:-1] > 0.02)).sum())
    # music bed: sound keeps going through speech gaps (few near-silent 100 ms windows)
    q = e[: len(e) // 5 * 5].reshape(-1, 5).mean(1)
    bed = bool((q < 0.004).mean() < 0.05)
    return {"duration_s": round(dur, 2), "cuts_per_10s": round(10 * cuts.sum() / max(dur, 0.1), 2),
            "first3_changes": int(cuts[:30].sum()), "first_sound_s": round(first, 2),
            "frame_fill": round(float((row_live > 0.5).mean()), 2), "stereo_corr": round(corr, 2),
            "loudness_range_lu": round(lra, 1), "onsets_per_s": round(onsets / max(dur, 0.1), 2), "music_bed": bed}


def sha256(path, start=b""):
    h = hashlib.sha256(start)
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


CACHE = os.path.join(os.path.expanduser("~"), ".cache", "bg-ref-compare")


def measure_once(path, cache=None):
    """measure(path), reused when the same bytes were measured before by the same code and ffmpeg."""
    if not (os.path.isfile(path) and path.lower().endswith((".mp4", ".mov", ".m4v", ".webm", ".mkv"))):
        return measure(path)  # a link or a playlist can change while its own bytes stay the same
    ff = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout
    key = sha256(path, (ff + inspect.getsource(measure) + inspect.getsource(_pcm)).encode())
    kept = os.path.join(cache or CACHE, key + ".json")
    try:
        with open(kept) as f:
            return json.load(f)
    except (OSError, ValueError):
        pass
    m = measure(path)
    try:
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        tmp = f"{kept}.{os.getpid()}"
        with open(tmp, "w") as f:
            json.dump(m, f)
        os.replace(tmp, kept)  # never a half-written file
    except OSError:
        pass  # no cache is only slower
    return m


def sheet(ours, ref, out):
    """First 3 s, 12 frames each, ours above reference."""
    import io
    from PIL import Image
    fw, fh = 180, 320
    S = Image.new("RGB", (fw * 12, fh * 2), (18, 18, 22))
    for r, v in enumerate((ours, ref)):
        for i in range(12):
            png = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{i * 0.25 + 0.02:.2f}", "-i", v, "-frames:v", "1",
                                  "-vf", f"scale={fw}:{fh}", "-f", "image2pipe", "-c:v", "png", "-"],
                                 capture_output=True).stdout
            if png:
                S.paste(Image.open(io.BytesIO(png)).convert("RGB"), (i * fw, r * fh))
    S.save(out, quality=88)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    ap = argparse.ArgumentParser()
    ap.add_argument("ours")
    ap.add_argument("reference")
    ap.add_argument("--ok", action="append", default=[], help="FIELD=reason for a mismatch Andy accepted or we chose")
    ap.add_argument("--sheet")
    a = ap.parse_args()
    ok = dict(x.split("=", 1) for x in a.ok)
    mo, mr = measure(a.ours), measure_once(a.reference)
    bad = compare(mo, mr, ok)
    if a.sheet:
        sheet(a.ours, a.reference, a.sheet)
    rep = {"ours": os.path.abspath(a.ours), "reference": a.reference, "ours_m": mo, "reference_m": mr, "named_ok": ok,
           "mismatches": [list(b) for b in bad], "passed": not bad, "sheet": a.sheet}
    rep["sha256"] = sha256(a.ours)
    json.dump(rep, open(a.ours + ".ref_compare.json", "w"), indent=1)
    print(f"{'field':20} {'ours':>10} {'reference':>10}")
    for k in TOL:
        flag = "MISMATCH" if any(b[0] == k for b in bad) else ("named: " + ok[k] if k in ok else "")
        print(f"{k:20} {str(mo.get(k)):>10} {str(mr.get(k)):>10}  {flag}")
    print("PASS" if not bad else f"FAIL {len(bad)} unnamed mismatch(es): fix them or name them with --ok FIELD=reason")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())

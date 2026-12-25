#!/usr/bin/env python3
"""Self-check a rendered master before the judge sees it.

Usage: python3 check_render.py master.mp4 [--beat 0.4] [--config render_config.json] [--words render_words.json]
Checks:
  - 1080x1920, H.264 High, BT.709 primaries/transfer/matrix
  - integrated loudness -14 +/- 0.5 LUFS (R-105)
  - source size is reported; upscaling is allowed (Andy 20 Dec 2026)  [--config]
  - every cut sits at an audio dip: the 50 ms RMS at the cut is within 3 dB of the
    quietest 50 ms window within +/-250 ms, and 6 dB under the loudest one or below -45 dBFS (R-103)  [--config]
  - no dead air (R-106, Andy 10 + 24 Dec 2026: "there's silences, not paced well"): in a master under 90 s no pause
    over 0.3 s between words, no more than 0.5 s held at the end, pauses 10% of the runtime at most.
    A pause = 20 dB under his speaking level. One planned beat: --beat SECONDS raises the 0.3 s limit once.
  - no word shorter than 60 ms in a re-transcription of the render (R-103) [--words]
  - a config with "reference" (copy of a winner) needs a passed ref_compare.py report for
    this master and that reference (dreaming 200)  [--config]
Exit 0 = pass, 1 = fail. Prints one line per check.
"""
import argparse
import array
import json
import math
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_brief import find  # noqa: E402
from ref_compare import sha256  # noqa: E402

LUFS_TARGET, LUFS_TOL = -14.0, 0.5
WIN, SEARCH, DIP_DB, DIP_FLOOR_DB, SILENCE_DB = 0.05, 0.25, 3.0, 6.0, -45.0
MIN_WORD_S = 0.06
SILENT_DB = -60.0  # quieter than this is no sound at all, so it says nothing about his speaking level
PAUSE_DB, PAUSE_MIN, PAUSE_MAX, END_MAX, QUIET_MAX, SHORT_FORM_S = 20.0, 0.12, 0.3, 0.5, 0.10, 90.0


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,codec_name,profile,color_primaries,color_transfer,color_space:stream_side_data=rotation",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"][0]


def upright(stream):
    """(width, height) as shown: a phone clip is stored sideways with a rotation."""
    w, h = stream["width"], stream["height"]
    return (h, w) if any(d.get("rotation", 0) % 180 for d in stream.get("side_data_list", [])) else (w, h)


def lufs(path):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    return float(m[-1]) if m else None


def pcm(path, sr=16000):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                       capture_output=True)
    if b"does not contain any stream" not in (r.stderr or b""):  # no sound track = no samples
        r.check_returncode()
    raw = r.stdout
    samples = array.array("h", raw[:len(raw) // 2 * 2])  # 2 bytes a sample; a tuple of ints took about 40
    if sys.byteorder == "big":
        samples.byteswap()
    return samples, sr


def rms_db(samples, sr, t):
    a, b = max(0, int((t - WIN / 2) * sr)), int((t + WIN / 2) * sr)
    chunk = samples[a:b]
    if not chunk:
        return -120.0
    r = math.sqrt(sum(x * x for x in chunk) / len(chunk)) / 32768
    return 20 * math.log10(r) if r > 0 else -120.0


def cut_points(segments):
    pts = []
    for i, (a, b) in enumerate(segments):
        if i > 0:
            pts.append(a)
        if i < len(segments) - 1:
            pts.append(b)
    return pts


def check_dips(src, segments):
    samples, sr = pcm(src)
    bad = []
    for t in cut_points(segments):
        here = rms_db(samples, sr, t)
        steps = int(SEARCH / WIN)
        around = [rms_db(samples, sr, t + k * WIN) for k in range(-steps, steps + 1)]
        low, high = min(around), max(around)
        # a dip: as quiet as the quietest nearby window, and clearly quieter than the speech around it
        if here - low > DIP_DB or (high - here < DIP_FLOOR_DB and here > SILENCE_DB):
            bad.append(f"{t:.2f}s ({here:.1f} dB vs quietest {low:.1f} dB)")
    return bad


def pauses(samples, sr, hop=0.01):
    """Pure: [(start, length)] of every stretch of PAUSE_MIN or more that is PAUSE_DB under the speaking level."""
    n = max(1, int(sr * hop))
    env = []
    for i in range(0, len(samples) - n + 1, n):
        r = math.sqrt(sum(x * x for x in samples[i:i + n]) / n)
        env.append(20 * math.log10(r / 32768) if r > 0 else -120.0)
    if not env:
        return []
    heard = sorted(db for db in env if db > SILENT_DB)
    if not heard:
        return [(0.0, round(len(env) * hop, 2))]
    level = heard[int(len(heard) * 0.9) - (len(heard) >= 10)]  # loud speech, not the single loudest click
    out, start = [], None
    for i, db in enumerate(env + [0.0]):
        if db < level - PAUSE_DB:
            start = i if start is None else start
        elif start is not None:
            if (i - start) * hop >= PAUSE_MIN - 1e-9:
                out.append((round(start * hop, 2), round((i - start) * hop, 2)))
            start = None
    return out


def pace_gate(found, dur, beat=None):
    """Pure: (ok, detail). found = pauses(); beat = one planned pause that may be longer than PAUSE_MAX."""
    end = [p for p in found if p[0] + p[1] >= dur - 0.15]
    inner = [p for p in found if p not in end]
    long = sorted((p for p in inner if p[1] > PAUSE_MAX), key=lambda p: -p[1])
    if beat and long and long[0][1] <= beat:
        long = long[1:]
    quiet = sum(p[1] for p in found) / dur if dur else 0
    bad = [f"{a:.1f}s for {d:.2f}s" for a, d in sorted(long)]
    bad += [f"{d:.2f}s of silence at the end" for _, d in end if d > END_MAX]
    if quiet > QUIET_MAX:
        bad.append(f"{quiet:.0%} of the video is pause (max {QUIET_MAX:.0%})")
    top = max((p[1] for p in inner), default=0)
    return not bad, "; ".join(bad) or f"longest pause {top:.2f}s, {quiet:.0%} quiet"


def ref_gate(cfg, master, report, sha=None):
    """Pure: (ok, detail) for the copy-of-reference gate. report = parsed .ref_compare.json or None; sha = the master's now."""
    ref = cfg.get("reference")
    if not ref:
        return True, "no reference"
    if not report:
        return False, f"run ref_compare.py {os.path.basename(master)} {ref} first"
    if os.path.abspath(report.get("ours", "")) != os.path.abspath(master) or \
            os.path.basename(report.get("reference", "")) != os.path.basename(ref):
        return False, "ref_compare report is for another master or reference"
    if sha and report.get("sha256") != sha:
        return False, "the master changed after ref_compare: run ref_compare.py again"
    if not report.get("passed"):
        return False, "unnamed mismatches: " + ", ".join(m[0] for m in report.get("mismatches", []))
    return True, "matched" + (f" (named: {', '.join(report['named_ok'])})" if report.get("named_ok") else "")


def run(master, config=None, words=None, beat=None):
    results = []
    s = probe(master)
    results.append(("size 1080x1920", (s["width"], s["height"]) == (1080, 1920), f"{s['width']}x{s['height']}"))
    results.append(("h264 High", s["codec_name"] == "h264" and s.get("profile") == "High", f"{s['codec_name']} {s.get('profile')}"))
    bt = all(s.get(k) == "bt709" for k in ("color_primaries", "color_transfer", "color_space"))
    results.append(("bt709", bt, f"{s.get('color_primaries')}/{s.get('color_transfer')}/{s.get('color_space')}"))
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", master],
                               capture_output=True, text=True).stdout.strip() or 0)
    results.append(("duration (quote this, not an estimate)", dur > 0, f"{dur:.2f} s"))
    i = lufs(master)
    results.append(("loudness -14+/-0.5 LUFS", i is not None and abs(i - LUFS_TARGET) <= LUFS_TOL,
                    "no sound track" if i is None else f"{i} LUFS"))
    if i is not None and 0 < dur < SHORT_FORM_S:
        samples, sr = pcm(master)
        samples.frombytes(bytes(2 * max(0, int(dur * sr) - len(samples))))  # a sound track that ends early ends in silence
        ok, detail = pace_gate(pauses(samples, sr), dur, beat)
        results.append(("no dead air (R-106)", ok, detail))
    if config:
        cfg = json.load(open(config))
        base = os.path.dirname(os.path.abspath(config))
        src = find(cfg["src"], base)
        w, h = upright(probe(src))
        up = w < 1080 or h < 1920  # upscaling allowed (Andy 20 Dec 2026: "no we can upscale")
        results.append(("source size (upscale allowed)", True, f"source {w}x{h}" + (" upscaled" if up else "")))
        bad = check_dips(src, cfg["segments"])
        rp = master + ".ref_compare.json"
        ok, detail = ref_gate(cfg, master, json.load(open(rp)) if os.path.exists(rp) else None, sha256(master))
        results.append(("copy of reference compared (picture + sound)", ok, detail))
        results.append(("cuts at audio dips", not bad, "; ".join(bad) or f"{len(cfg['segments']) - 1} joins ({len(cut_points(cfg['segments']))} cut points) ok"))
    if words:
        short = [w for w in json.load(open(words)) if w["e"] - w["s"] < MIN_WORD_S]
        results.append(("no clipped words (<60 ms)", not short, ", ".join(f"{w['w']}@{w['s']}" for w in short) or "ok"))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("master")
    ap.add_argument("--config")
    ap.add_argument("--words")
    ap.add_argument("--beat", type=float, help="one planned pause of up to this many seconds is allowed")
    a = ap.parse_args()
    results = run(a.master, a.config, a.words, a.beat)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())

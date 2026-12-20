#!/usr/bin/env python3
"""Self-check a rendered master before the judge sees it (was SKILL.md section 4 prose).

Usage: python3 check_render.py master.mp4 [--config render_config.json] [--words render_words.json]
Checks:
  - 1080x1920, H.264 High, BT.709 primaries/transfer/matrix
  - integrated loudness -14 +/- 0.5 LUFS (R-105)
  - source size is reported; upscaling is allowed (Andy 20 Dec 2026)  [--config]
  - every cut sits at an audio dip: the 50 ms RMS at the cut is within 3 dB of the
    quietest 50 ms window within +/-250 ms, and 6 dB under the loudest one or below -45 dBFS (R-103)  [--config]
  - no word shorter than 60 ms in a re-transcription of the render (R-103) [--words]
  - a config with "reference" (copy of a winner) needs a passed ref_compare.py report for
    this master and that reference (dreaming 200)  [--config]
Exit 0 = pass, 1 = fail. Prints one line per check.
"""
import argparse
import json
import math
import os
import re
import struct
import subprocess
import sys

LUFS_TARGET, LUFS_TOL = -14.0, 0.5
WIN, SEARCH, DIP_DB, DIP_FLOOR_DB, SILENCE_DB = 0.05, 0.25, 3.0, 6.0, -45.0
MIN_WORD_S = 0.06


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,codec_name,profile,color_primaries,color_transfer,color_space",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"][0]


def lufs(path):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    return float(m[-1]) if m else None


def pcm(path, sr=16000):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return struct.unpack(f"<{len(raw)//2}h", raw), sr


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


def ref_gate(cfg, master, report):
    """Pure: (ok, detail) for the copy-of-reference gate. report = parsed .ref_compare.json or None."""
    ref = cfg.get("reference")
    if not ref:
        return True, "no reference"
    if not report:
        return False, f"run ref_compare.py {os.path.basename(master)} {ref} first"
    if os.path.abspath(report.get("ours", "")) != os.path.abspath(master) or \
            os.path.basename(report.get("reference", "")) != os.path.basename(ref):
        return False, "ref_compare report is for another master or reference"
    if not report.get("passed"):
        return False, "unnamed mismatches: " + ", ".join(m[0] for m in report.get("mismatches", []))
    return True, "matched" + (f" (named: {', '.join(report['named_ok'])})" if report.get("named_ok") else "")


def run(master, config=None, words=None):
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
    results.append(("loudness -14+/-0.5 LUFS", i is not None and abs(i - LUFS_TARGET) <= LUFS_TOL, f"{i} LUFS"))
    if config:
        cfg = json.load(open(config))
        base = os.path.dirname(os.path.abspath(config))
        src = cfg["src"] if os.path.isabs(cfg["src"]) else os.path.join(base, cfg["src"])
        ss = probe(src)
        up = ss["width"] < 1080 or ss["height"] < 1920  # upscaling allowed (Andy 20 Dec 2026: "no we can upscale")
        results.append(("source size (upscale allowed)", True, f"source {ss['width']}x{ss['height']}" + (" upscaled" if up else "")))
        bad = check_dips(src, cfg["segments"])
        rp = master + ".ref_compare.json"
        ok, detail = ref_gate(cfg, master, json.load(open(rp)) if os.path.exists(rp) else None)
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
    a = ap.parse_args()
    results = run(a.master, a.config, a.words)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())

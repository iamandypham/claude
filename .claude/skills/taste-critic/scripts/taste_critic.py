#!/usr/bin/env python3
"""Taste critic: every design (ad static, page, graphic, video graphic) is scored against a winning reference
before anyone sees it or it goes live. Hook rule TC1 (project_rules.py) refuses to show or publish a design file
that no passing record covers. Rubric and hard fails: kit/design/taste-critic.md.

usage:
  taste_critic.py init OURS --kind ad-static|page|graphic|video-graphic --reference WINNER_IMAGE --source WHERE
                  [--mobile SHOT_360PX] [--covers FILE ...] [--target ID_OR_URL ...] [--attempt N]
      Writes a record to the critic folder with every file's sha256 and empty scores; prints its path.
      OURS is the image the critic looks at (render, page screenshot, video still). --covers adds every file that
      gets shown or published: for a page, index.html AND every image/css it loads (publish_files checks each one);
      for video, the .mp4. Keep covered files under /mnt/project-files so other threads can verify them. Re-running
      init on a scored image refuses (use --force to start over). --target names a published thing (artifact slug, site/form/
      page id, URL, Meta media id) so a publish call naming it passes. Pages need --mobile (a 360 px wide shot).
  taste_critic.py check RECORD      Prints every problem (rule id first); exit 1 if any. Fill "scores" (winner
      first, then ours, 1-5 each), "hard_fails" ([] or the fails found) and "gaps" before checking.
  taste_critic.py sheet RECORD      Builds the side-by-side sheet (winner | ours, with scores) Andy sees; it is covered
      by the record, so it attaches once the record passes. Run it last, after the scores are final.
  taste_critic.py find FILE         Names the passing record that covers FILE, or exits 1.
  taste_critic.py exempt FILE --why "chart / screenshot / evidence ..." [--target SLUG]   FILE is not a design.

The critic folder is /mnt/project-files/design/critic (env TASTE_CRITIC_DIR overrides). Editing a covered file
after the critic makes its record stale (sha mismatch): re-score it.
"""
import argparse
import datetime
import glob
import hashlib
import io
import json
import os
import re
import sys

CRITIC_DIR = os.environ.get("TASTE_CRITIC_DIR", "/mnt/project-files/design/critic")
KINDS = ("ad-static", "page", "graphic", "video-graphic")
RUBRIC = ("real", "faithful", "legible", "one_idea", "authority")
FLOOR = {"real": 4, "legible": 4}  # Andy 14 Dec: "look like mockups", "text is so tiny"
MAX_ATTEMPTS = 3
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")
NOT_DESIGN = re.compile(r"\b(chart|graph|plot|data|table|screenshot of|evidence|proof|receipt|read-?back|log"
                        r"|frame grab|photo of|report|diagram|transcript)\b", re.I)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(path):
    """sha256 of the file, but of the decoded pixels for raster images: the project-files mount stamps a C2PA
    provenance block into PNG/JPEG files after upload (bytes and size change, pixels don't; found 14 Dec)."""
    if path.lower().endswith(IMAGE_EXT):
        try:
            from PIL import Image
            with Image.open(path) as im:
                im = im.convert("RGBA")
                h = hashlib.sha256(f"{im.width}x{im.height}".encode())
                h.update(im.tobytes())
                return "px:" + h.hexdigest()
        except Exception:
            pass
    return sha256(path)


def text_sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def covered(rec):
    """{path: sha} of every file this record lets through (ours, extra covers, mobile shot, sheet, the winner)."""
    out = dict(rec.get("covers") or {})
    for key in ("asset", "mobile", "sheet"):
        if (rec.get(key) or {}).get("path"):
            out[rec[key]["path"]] = rec[key].get("sha256")
    ref = rec.get("reference") or {}
    if ref.get("path"):
        out[ref["path"]] = ref.get("sha256")
    return out


def totals(rec):
    s = rec.get("scores") or {}
    return tuple(sum(v for v in (s.get(side) or {}).values() if isinstance(v, int)) for side in ("winner", "ours"))


def problems(rec):
    """Every reason this record does not pass (empty list = pass)."""
    out = []
    kind = rec.get("kind")
    cov = covered(rec)
    if not cov:
        out.append("TC-FILES: the record covers no file")
    for path, sha in cov.items():
        if not os.path.exists(path):
            out.append(f"TC-FILES: {path} is missing")
        elif sha != fingerprint(path):
            out.append(f"TC-STALE: {path} changed after the critic; re-score it (init again)")
    if kind == "not-design":
        why = rec.get("why") or ""
        if len(why) < 20 or not NOT_DESIGN.search(why):
            out.append("TC-EXEMPT: an exemption needs a why of 20+ chars naming what it is (chart, data table, "
                       "screenshot of a live system, evidence, report, diagram, transcript); a design is never exempt")
        return out
    if kind not in KINDS:
        return out + [f"TC-KIND: kind must be one of {', '.join(KINDS)} (or not-design via exempt)"]
    ref, asset = rec.get("reference") or {}, rec.get("asset") or {}
    if not str(ref.get("source") or "").strip():
        out.append("TC-REF: name where the winner comes from (ad library id/url, live page url, top reel)")
    if not str(ref.get("path") or "").lower().endswith(IMAGE_EXT):
        out.append("TC-REF: the winner must be an image file the critic looked at")
    if not str(asset.get("path") or "").lower().endswith(IMAGE_EXT):
        out.append("TC-ASSET: ours must be an image (render, page screenshot, video still)")
    if ref.get("sha256") and ref.get("sha256") == asset.get("sha256"):
        out.append("TC-REF: the winner and ours are the same file")
    if kind == "page" and not (rec.get("mobile") or {}).get("path"):
        out.append("TC-MOBILE: a page needs a 360 px wide screenshot (init --mobile) for the Legible score")
    scores = rec.get("scores") or {}
    for side in ("winner", "ours"):
        s = scores.get(side) or {}
        for k in RUBRIC:
            v = s.get(k)
            if not (isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 5):
                out.append(f"TC-SCORE: scores.{side}.{k} must be a whole number 1-5 (score the winner first)")
    if not any(p.startswith("TC-SCORE") for p in out):
        w, o = totals(rec)
        if o < w:
            out.append(f"TC-BAR: ours totals {o}, under the winner's {w}; regenerate with the gap in the prompt")
        for k, floor in FLOOR.items():
            if scores["ours"][k] < floor:
                out.append(f"TC-BAR: ours scores {scores['ours'][k]} on {k}; it needs {floor}+")
    fails = rec.get("hard_fails")
    if not isinstance(fails, list):
        out.append("TC-HARD: list hard fails found ([] when none) after checking each one in the rubric")
    elif fails:
        out.append("TC-HARD: hard fail(s): " + "; ".join(map(str, fails)))
    if not str(rec.get("gaps") or "").strip():
        out.append("TC-GAPS: write what the winner does better (or 'none' with why), for the next prompt")
    attempt = rec.get("attempt")
    if not isinstance(attempt, int) or not 1 <= attempt <= MAX_ATTEMPTS:
        out.append(f"TC-TRIES: attempt must be 1-{MAX_ATTEMPTS}; after {MAX_ATTEMPTS} drop the concept and say so")
    if not (rec.get("sheet") or {}).get("path"):
        out.append("TC-SHEET: build the side-by-side sheet (taste_critic.py sheet RECORD)")
    return out


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def records(critic_dir=None):
    """[(path, record)] for every record in the critic folder."""
    out = []
    for p in sorted(glob.glob(os.path.join(critic_dir or CRITIC_DIR, "*.critic.json"))):
        try:
            out.append((p, load(p)))
        except (OSError, ValueError):
            continue
    return out


def passing(critic_dir=None):
    return [(p, r) for p, r in records(critic_dir) if not problems(r)]


def _entry(path):
    path = os.path.abspath(path)
    return {"path": path, "sha256": fingerprint(path)}


def _write(rec, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=2)
        f.write("\n")


def _record_path(ours, critic_dir):
    os.makedirs(critic_dir, exist_ok=True)
    stem = re.sub(r"[^\w.-]+", "-", os.path.splitext(os.path.basename(ours))[0])[:60]
    return os.path.join(critic_dir, f"{stem}-{fingerprint(ours).replace('px:', '')[:8]}.critic.json")


def init(a, critic_dir):
    rec = {"kind": a.kind, "made": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "asset": _entry(a.ours), "reference": dict(_entry(a.reference), source=a.source),
           "covers": {e["path"]: e["sha256"] for e in map(_entry, a.covers or [])},
           "target": a.target or [], "attempt": a.attempt,
           "scores": {"winner": {k: None for k in RUBRIC}, "ours": {k: None for k in RUBRIC}},
           "hard_fails": None, "gaps": ""}
    if a.mobile:
        rec["mobile"] = _entry(a.mobile)
    path = _record_path(a.ours, critic_dir)
    if os.path.exists(path) and not a.force:
        old = load(path)
        if any(v is not None for side in (old.get("scores") or {}).values() for v in (side or {}).values()):
            raise SystemExit(f"{path} already holds scores for this exact image; edit it, or init --force to start over")
    _write(rec, path)
    return path


def sheet(path):
    """Side-by-side: winner | ours, each with its rubric scores and total."""
    from PIL import Image, ImageDraw, ImageFont
    rec = load(path)
    h = 1000
    panels = []
    for side, src in (("winner", rec["reference"]["path"]), ("ours", rec["asset"]["path"])):
        im = Image.open(src).convert("RGB")
        im = im.resize((max(1, round(im.width * h / im.height)), h))
        panels.append((side, im))
    pad, band = 30, 260
    width = sum(im.width for _, im in panels) + pad * 3
    out = Image.new("RGB", (width, h + band + pad * 2), "white")
    draw = ImageDraw.Draw(out)
    font = ImageFont.load_default(size=30)
    small = ImageFont.load_default(size=24)
    x = pad
    w_total, o_total = totals(rec)
    for side, im in panels:
        out.paste(im, (x, pad))
        s = (rec.get("scores") or {}).get(side) or {}
        total = w_total if side == "winner" else o_total
        label = ("WINNER (reference)" if side == "winner" else "OURS") + f"  total {total}/25"
        draw.text((x, h + pad + 12), label, fill="black", font=font)
        line = "  ".join(f"{k.replace('_', ' ')} {s.get(k)}" for k in RUBRIC)
        draw.text((x, h + pad + 60), line, fill="black", font=small)
        x += im.width + pad
    gaps = str(rec.get("gaps") or "")[:160]
    draw.text((pad, h + pad + 110), "Gap: " + gaps, fill="black", font=small)
    unsheeted = {k: v for k, v in rec.items() if k != "sheet"}
    verdict = "PASS" if not [q for q in problems(unsheeted) if not q.startswith("TC-SHEET")] else "FAIL"
    draw.text((pad, h + pad + 160), f"Critic: {verdict}  ({rec.get('kind')}, attempt {rec.get('attempt')})",
              fill="black", font=font)
    target = os.path.splitext(path)[0].replace(".critic", "") + ".sheet.png"
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    data = buf.getvalue()
    with open(target, "wb") as f:
        f.write(data)
    rec["sheet"] = _entry(target)
    _write(rec, path)
    return target


def find(path, critic_dir=None):
    sha = fingerprint(path)
    for p, r in passing(critic_dir):
        if sha in covered(r).values():
            return p
    return None


def exempt(path, why, critic_dir, target=None):
    e = _entry(path)
    rec = {"kind": "not-design", "why": why, "covers": {e["path"]: e["sha256"]}, "target": target or [],
           "made": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    out = os.path.join(critic_dir, re.sub(r"[^\w.-]+", "-", os.path.basename(path))[:60] + f"-{e['sha256'][:8]}"
                       ".exempt.critic.json")
    os.makedirs(critic_dir, exist_ok=True)
    _write(rec, out)
    return out, problems(rec)


def main(argv):
    if len(argv) < 2:
        print(__doc__.strip())
        return 2
    ap = argparse.ArgumentParser(prog="taste_critic.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("ours")
    i.add_argument("--kind", required=True, choices=KINDS)
    i.add_argument("--reference", required=True)
    i.add_argument("--source", required=True)
    i.add_argument("--mobile")
    i.add_argument("--covers", nargs="*")
    i.add_argument("--target", nargs="*")
    i.add_argument("--attempt", type=int, default=1)
    i.add_argument("--force", action="store_true")
    for name in ("check", "sheet", "find"):
        sub.add_parser(name).add_argument("path")
    e = sub.add_parser("exempt")
    e.add_argument("path")
    e.add_argument("--why", required=True)
    e.add_argument("--target", nargs="*")
    a = ap.parse_args(argv[1:])
    if a.cmd == "init":
        print(init(a, CRITIC_DIR))
        return 0
    if a.cmd == "sheet":
        print(sheet(a.path))
        return 0
    if a.cmd == "find":
        p = find(a.path)
        print(p or "no passing critic record covers this file")
        return 0 if p else 1
    if a.cmd == "exempt":
        out, probs = exempt(a.path, a.why, CRITIC_DIR, a.target)
        print(out)
        for p in probs:
            print(p)
        return 1 if probs else 0
    probs = problems(load(a.path))
    for p in probs:
        print(p)
    print("pass" if not probs else f"{len(probs)} problem(s)")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

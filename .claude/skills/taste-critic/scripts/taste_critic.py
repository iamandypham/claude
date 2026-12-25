#!/usr/bin/env python3
"""Taste critic: every design (ad static, page, graphic, video graphic) is scored against a winning reference
before anyone sees it or it goes live. Hook rule TC1 (project_rules.py) refuses to show or publish a design file
that no passing record covers. Rubric and hard fails: kit/design/taste-critic.md.

usage:
  taste_critic.py init OURS --kind ad-static|page|graphic|video-graphic --reference WINNER_IMAGE --source WHERE --winner "BIG NAME OR RESULT"
                  --graphics "HIGGSFIELD JOB IDS" (or "none: real photos of the client", only when real material does the job; "none: words only" for
                  an ad or graphic with no picture in it, measured from the pixels, ours and the winner's)
                  [--mobile SHOT_360PX] [--covers FILE ...] [--target ID_OR_URL ...] [--attempt N]  (N is raised to the failed tries on file + 1)
      Writes a record to the critic folder with every file's sha256 and empty scores; prints its path.
      OURS is the image the critic looks at (render, page screenshot, video still). --covers adds every file that
      gets shown or published: for a page, index.html AND every image/css it loads (publish_files checks each one);
      for video, the .mp4. Keep covered files under /mnt/project-files so other threads can verify them. Re-running
      init on a scored image refuses (use --force to start over). --target names a published thing (artifact slug, site/form/
      page id, URL, Meta media id) so a publish call naming it passes. Pages need --mobile (a 360 px wide shot).
  taste_critic.py judge RECORD JOB [--round N]   Copies the scores, hard fails and gaps from the consultant's checked verdict.
      The maker never scores its own work (Andy 24 Dec: "an independent judge ... especially for things like design";
      38 of the 39 designs scored by their maker had tied or beaten the winner). Steps: consultant skill.
  taste_critic.py owner-ok RECORD --quote "Andy's words" --message cmsg_ID   He saw it and wants it despite the verdict.
  taste_critic.py check RECORD      Prints every problem (rule id first); exit 1 if any.
  taste_critic.py sheet RECORD      Builds the side-by-side sheet (winner | ours, with scores) Andy sees; it is covered
      by the record, so it attaches once the record passes. Run it last, after the scores are final.
  taste_critic.py exempt FILE --why "chart / screenshot / evidence ..." [--target SLUG]   FILE is not a design.

The critic folder is /mnt/project-files/design/critic (env TASTE_CRITIC_DIR overrides). Editing a covered file
after the critic makes its record stale (sha mismatch): re-score it.
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import sys

CRITIC_DIR = os.environ.get("TASTE_CRITIC_DIR", "/mnt/project-files/design/critic")
KINDS = ("ad-static", "page", "graphic", "video-graphic")
RUBRIC = ("real", "faithful", "legible", "one_idea", "authority")
JUDGED_FROM = "2026-12-25"  # records made from this day (UTC) need the consultant's scores, and score "original"
FLOOR = {"real": 4, "legible": 4, "original": 3}  # Andy 14 Dec: "look like mockups", "text is so tiny"
MAX_ATTEMPTS = 3
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")
NOT_DESIGN = re.compile(r"\b(chart|graph|plot|data|table|screenshot of|evidence|proof|receipt|read-?back|log"
                        r"|frame grab|photo of|report|diagram|transcript)\b", re.I)
# a reason that opens with the design itself: "Landing page hero for the free report", not "Ad spend table" or "evidence: the landing page"
NAMES_DESIGN = re.compile(r"\W*(?:(?!(?:of|on|about|from|per|by|vs|for|in|and|to|no|not|with|that|showing|comparing|listing)\b)[\w-]+\s+){0,3}?"
                          r"(?:ads?|landing pages?|hero|thumbnails?|cover)(?:\s+(?:image|section|creative|design))?"
                          r"\s*(?:$|[,.;:!(]|(?:for|with|about|to|that|showing|of)\b)", re.I)


def judged(rec):
    return str(rec.get("made") or "") >= JUDGED_FROM


def rubric(rec):
    return RUBRIC + ("original",) if judged(rec) else RUBRIC


def _consultant():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "consultant", "scripts"))
    import consultant
    return consultant


def overruled(rec):
    """The owner saw it and said yes, quoted with the id of his message."""
    ok = rec.get("owner_ok") or {}
    return len(str(ok.get("quote") or "")) >= 4 and str(ok.get("message") or "").startswith("cmsg_")


def judge_problems(rec):
    """Why the scores in this record are not an independent judge's (empty = they are)."""
    j = rec.get("judge") or {}
    if not j.get("job"):
        return ["TC-JUDGE: a fresh consultant scores this, not whoever made it: consultant.py (skill consultant), then "
                "taste_critic.py judge RECORD JOB"]
    c = _consultant()
    out = ["TC-JUDGE: " + p for p in c.round_problems(j["job"], j["round"])]
    if out:
        return out
    v, rnd = c.load(os.path.join(j["job"], f"verdict-{j['round']}.json")), c.load(os.path.join(j["job"], f"round-{j['round']}.json"))
    if (rec.get("asset") or {}).get("sha256") not in {w["sha256"] for w in rnd["work"]}:
        out.append("TC-JUDGE: the consultant judged a different version of this image; reveal this one")
    if (rec.get("reference") or {}).get("sha256") != (rnd.get("winner") or {}).get("sha256"):
        out.append("TC-JUDGE: the consultant compared it with a different winner")
    if rec.get("kind") in ("ad-static", "graphic"):
        out += [f"TC-JUDGE: the consultant never saw {p}; reveal it too" for p in unjudged(rec, rnd)]
    if any(rec.get(k) != v.get(k) for k in ("scores", "hard_fails", "gaps")):
        out.append("TC-JUDGE: the scores here are not the consultant's; run judge again, don't edit them")
    if v["verdict"] != "ship":
        out.append(f"TC-JUDGE: the consultant says {v['verdict']}; do its must fixes and reveal the new version")
    return out


def unjudged(rec, rnd=None):
    """Pictures this record lets through that weren't in the consultant's round."""
    j = rec.get("judge") or {}
    path = os.path.join(str(j.get("job")), f"round-{j.get('round')}.json")
    if not rnd and not os.path.exists(path):
        return []
    rnd = rnd or load(path)
    seen = {w["sha256"] for w in rnd["work"]}
    pics = {**(rec.get("covers") or {}), **{e["path"]: e["sha256"] for e in [rec.get("mobile")] if e}}
    return [p for p, sha in pics.items() if p.lower().endswith(IMAGE_EXT) and sha not in seen]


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
                h = hashlib.sha256(f"{im.width}x{im.height}".encode())
                for n in range(1 if im.format == "MPO" else getattr(im, "n_frames", 1)):  # MPO: a phone photo, its 2nd frame is a depth map
                    im.seek(n)
                    h.update(im.convert("RGBA").tobytes())
                return "px:" + h.hexdigest()
        except Exception:
            pass
    return sha256(path)


def text_sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# Andy, 24 Dec 2026: "notice how their graphics are much better than ours, can we implement higgsfield always?"
JOB_ID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
REAL_ART = re.compile(r"none:(?!.*\b(?:drew|(?<!hand.)drawn|css|(?:in|with) code)\b).*(?<!\bno )(?<!\bno real )\b(photos?|screenshots?|footage|recording|scans?|logos?)\b", re.I)


WORDS_ONLY = re.compile(r"none: words only\b", re.I)


def words_only(path, letters=True):
    """None when the image is nothing but lettering in one colour on one flat colour, else what gives it away. letters=False
    skips the shape check and allows soft edges, for a winner saved too small to keep its letters apart."""
    from PIL import Image
    if not path.lower().endswith(IMAGE_EXT):
        return "it isn't a still image"
    im = Image.open(path).convert("RGB")
    n = im.width * im.height
    colours = sorted(im.getcolors(n), reverse=True)
    bg = colours[0][1]
    dist = lambda a, b: sum((x - y) ** 2 for x, y in zip(a, b)) ** .5
    ink = max((c for c in colours if dist(c[1], bg) > 100), default=(0, None))[1]
    if not ink:
        return "no lettering stands out from the background"
    axis, length = [i - b for i, b in zip(ink, bg)], dist(ink, bg)
    odd = near = 0
    for count, c in colours:
        t = min(1, max(0, sum((x - b) * a for x, b, a in zip(c, bg, axis)) / length ** 2))
        if dist(c, [b + t * a for b, a in zip(bg, axis)]) > 30:
            odd += count
        elif .1 < t < .9:
            near += count
    if odd > n * (.0005 if letters else .005):  # a face or an emoji on a tweet card is 0.1% or more
        return f"{odd / n:.2%} of it is in other colours"
    if near > n * (.1 if letters else .2):
        return f"{near / n:.0%} of it is shading"
    if not letters:
        return None
    side = [im.getchannel(i) for i in range(3)]
    k = max(range(3), key=lambda i: abs(axis[i]))
    mid = (bg[k] + ink[k]) / 2
    mask = side[k].point(lambda v: 255 if (v > mid) == (ink[k] > bg[k]) else 0).tobytes()
    boxes, above = [], []  # joined shapes: a letter is small, a drawn box, chart or phone is not
    root = {}

    def find(i):
        while root[i] != i:
            i = root[i]
        return i
    for y in range(im.height):
        row = []
        for m in re.finditer(b"\xff+", mask[y * im.width:(y + 1) * im.width]):
            a, b = m.span()
            i = len(boxes)
            boxes.append([a, y, b, y + 1])
            root[i] = i
            for a2, b2, j in above:
                if a2 < b and a < b2:
                    j, h = find(j), find(i)
                    if j != h:
                        root[h] = j
                        p, q = boxes[j], boxes[h]
                        boxes[j] = [min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]), max(p[3], q[3])]
            row.append((a, b, i))
        above = row
    big = [b for i, b in enumerate(boxes) if root[i] == i and (b[2] - b[0] > im.width * .35 or b[3] - b[1] > im.height * .35)]
    return f"a shape {big[0][2] - big[0][0]} x {big[0][3] - big[0][1]} px is too big to be a letter" if big else None


def art_problem(rec):
    """Why the --graphics answer doesn't hold (None = it does)."""
    art = str(rec.get("graphics") or "")
    if JOB_ID.search(art) or REAL_ART.match(art):
        return None
    if not WORDS_ONLY.match(art):
        return ("the pictures are made in Higgsfield (init --graphics: its job ids), never drawn out of boxes in code. Real photos, screenshots "
                "or footage instead? --graphics \"none: which real material\". No picture at all, like the winner? \"none: words only\"")
    if rec.get("kind") not in ("ad-static", "graphic"):
        return "\"none: words only\" is for ads and graphics; a page or video needs pictures"
    ref, sheet_ = ((rec.get(k) or {}).get("path") for k in ("reference", "sheet"))
    for path in covered(rec):
        if path == sheet_ or not os.path.exists(path):
            continue
        why = words_only(path, letters=path != ref)
        if why:
            return f"\"words only\" doesn't hold for {path}: {why}" + (" (the winner must be words only too)" if path == ref else "")
    return None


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
    return tuple(sum(v for k, v in (s.get(side) or {}).items() if k in rubric(rec) and isinstance(v, int)) for side in ("winner", "ours"))


# a number, a name after the first word, or just a name; "It looks nice" has only its sentence capital
HIGH_PERFORMER = re.compile(r"\d|[^\s.!?]\s+\W*[A-Z]\w|^\W*(?!(?i:.*\b(?:looks?|nice|clean|modern|good|great|beautiful)\b))[A-Z]\S+(?:\s+\S+)?\W*$")


def phone_shot(path):
    from PIL import Image
    try:
        with Image.open(path) as im:
            return im.width in (360, 720, 1080)  # 360 px at 1x, 2x or 3x
    except OSError:
        return False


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
        if len(why) < 20 or not NOT_DESIGN.search(why) or NAMES_DESIGN.match(why):
            out.append("TC-EXEMPT: an exemption needs a why of 20+ chars naming what it is (chart, data table, "
                       "screenshot of a live system, evidence, report, diagram, transcript); a design is never exempt")
        return out
    if kind not in KINDS:
        return out + [f"TC-KIND: kind must be one of {', '.join(KINDS)} (or not-design via exempt)"]
    ref, asset = rec.get("reference") or {}, rec.get("asset") or {}
    if not str(ref.get("source") or "").strip():
        out.append("TC-REF: name where the winner comes from (ad library id/url, live page url, top reel)")
    if judged(rec) and not HIGH_PERFORMER.search(str(ref.get("winner") or "")):
        out.append("TC-WINNER: we only rip from high performers: say why this one is (init --winner: the big name behind it or "
                   "the result it got, like \"Stripe\" or \"392,500 views\"). A page that only looks nice doesn't count; Jeremy AI can name some")
    art = art_problem(rec) if judged(rec) else None
    if art:
        out.append(f"TC-GRAPHICS: {art}")
    if not str(ref.get("path") or "").lower().endswith(IMAGE_EXT):
        out.append("TC-REF: the winner must be an image file the critic looked at")
    if not str(asset.get("path") or "").lower().endswith(IMAGE_EXT):
        out.append("TC-ASSET: ours must be an image (render, page screenshot, video still)")
    if ref.get("sha256") and ref.get("sha256") == asset.get("sha256"):
        out.append("TC-REF: the winner and ours are the same file")
    mobile = (rec.get("mobile") or {}).get("path")
    if kind == "page" and not (mobile and phone_shot(mobile)):
        out.append("TC-MOBILE: a page needs a 360 px wide screenshot (init --mobile) for the Legible score")
    scores = rec.get("scores") or {}
    for side in ("winner", "ours"):
        s = scores.get(side) or {}
        for k in rubric(rec):
            v = s.get(k)
            if not (isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 5):
                out.append(f"TC-SCORE: scores.{side}.{k} must be a whole number 1-5 (score the winner first)")
    if not any(p.startswith("TC-SCORE") for p in out):
        w, o = totals(rec)
        if o < w:
            out.append(f"TC-BAR: ours totals {o}, under the winner's {w}; regenerate with the gap in the prompt")
        for k, floor in FLOOR.items():
            if k in rubric(rec) and scores["ours"][k] < floor:
                out.append(f"TC-BAR: ours scores {scores['ours'][k]} on {k}; it needs {floor}+")
    if judged(rec) and overruled(rec):  # his word beats the scores, not the hard fails
        out = [p for p in out if not p.startswith(("TC-SCORE", "TC-BAR"))]
    elif judged(rec):
        out += judge_problems(rec)
    fails = rec.get("hard_fails")
    if not isinstance(fails, list):
        out.append("TC-HARD: list hard fails found ([] when none) after checking each one in the rubric")
    elif fails:
        out.append("TC-HARD: hard fail(s): " + "; ".join(map(str, fails)))
    if not str(rec.get("gaps") or "").strip():
        out.append("TC-GAPS: write what the winner does better (or 'none' with why), for the next prompt")
    attempt = rec.get("attempt")
    if not (judged(rec) and overruled(rec)) and (not isinstance(attempt, int) or not 1 <= attempt <= MAX_ATTEMPTS):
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


def passing(critic_dir=None, want=None):
    """Records that pass now. want(record) first drops the ones that can't matter, from the record's own text: problems() reads
    every picture a record covers, and doing that for all of them held each design send for 14 s (25 Dec 2026)."""
    return [(p, r) for p, r in records(critic_dir) if (want is None or want(r)) and not problems(r)]


SHOW_GAP = 2  # dreaming 274, Andy "All" 25 Dec 2026: a draft one point under the winner needed a card just to be seen


def showable(shas, critic_dir=None):
    """Records covering any of these fingerprints that Andy may look at in a message though ours totals up to SHOW_GAP under the winner: an independent judge said
    ship, and the missed total is the only problem. Never enough to publish (that takes passing())."""
    out = []
    for p, r in records(critic_dir):
        if not judged(r) or not shas & set(covered(r).values()):
            continue
        probs = problems(r)
        if len(probs) == 1 and probs[0].startswith("TC-BAR: ours totals"):
            w, o = totals(r)
            if w - o <= SHOW_GAP:
                out.append((p, r))
    return out


def _entry(path):
    path = os.path.abspath(path)
    return {"path": path, "sha256": fingerprint(path)}


def write(path, rec):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=2)
        f.write("\n")


def _record_path(ours, critic_dir):
    os.makedirs(critic_dir, exist_ok=True)
    stem = re.sub(r"[^\w.-]+", "-", os.path.splitext(os.path.basename(ours))[0])[:60]
    return os.path.join(critic_dir, f"{stem}-{fingerprint(ours).replace('px:', '')[:8]}.critic.json")


def failed_tries(path, winner, critic_dir):
    """Scored versions of this concept (same file name, same winner) that failed since one last passed."""
    n, stem = 0, path[:-len("-12345678.critic.json")]
    for p, r in sorted(records(critic_dir), key=lambda x: str(x[1].get("made"))):
        if p == path or p[:-len("-12345678.critic.json")] != stem or (r.get("reference") or {}).get("sha256") != winner:
            continue
        if any(v is not None for v in ((r.get("scores") or {}).get("ours") or {}).values()):
            bad = any(q.startswith(("TC-BAR", "TC-HARD", "TC-JUDGE: the consultant says")) for q in problems(r))
            n = n + 1 if bad else 0
    return n


def init(a, critic_dir):
    rec = {"kind": a.kind, "made": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "asset": _entry(a.ours), "reference": dict(_entry(a.reference), source=a.source, winner=a.winner),
           "covers": {e["path"]: e["sha256"] for e in map(_entry, a.covers or [])},
           "target": a.target or [],
           "graphics": a.graphics, "hard_fails": None, "gaps": ""}
    rec["scores"] = {side: {k: None for k in rubric(rec)} for side in ("winner", "ours")}
    if a.mobile:
        rec["mobile"] = _entry(a.mobile)
    path = _record_path(a.ours, critic_dir)
    rec["attempt"] = max(a.attempt, 1 + failed_tries(path, rec["reference"]["sha256"], critic_dir))
    if os.path.exists(path) and not a.force:
        old = load(path)
        if any(v is not None for side in (old.get("scores") or {}).values() for v in (side or {}).values()):
            raise SystemExit(f"{path} already holds scores for this exact image; edit it, or init --force to start over")
    write(path, rec)
    return path


def sheet(path):
    """Side-by-side: winner | ours, each with its rubric scores and total."""
    from PIL import Image, ImageDraw, ImageFont
    rec = load(path)
    h = 1000
    font = ImageFont.load_default(size=30)
    small = ImageFont.load_default(size=24)
    panels = []
    w_total, o_total = totals(rec)
    for side, src in (("winner", rec["reference"]["path"]), ("ours", rec["asset"]["path"])):
        im = Image.open(src).convert("RGB")
        if rec.get("kind") == "page":  # the first screens; a whole page is a thin strip
            im = im.crop((0, 0, im.width, min(im.height, round(im.width * 1.5))))
        im = im.resize((max(1, round(im.width * h / im.height)), h))
        s = (rec.get("scores") or {}).get(side) or {}
        total = w_total if side == "winner" else o_total
        label = ("WINNER (reference)" if side == "winner" else "OURS") + f"  total {total}/{5 * len(rubric(rec))}"
        line = "  ".join(f"{k.replace('_', ' ')} {s.get(k)}" for k in rubric(rec))
        panels.append((im, label, line, round(max(im.width, font.getlength(label), small.getlength(line)))))
    pad = 30
    width = sum(p[3] for p in panels) + pad * 3
    gaps = [""]
    for word in ("Gap: " + str(rec.get("gaps") or "")).split():
        if small.getlength(gaps[-1] + " " + word) > width - pad * 2:
            gaps.append("")
        gaps[-1] = (gaps[-1] + " " + word).strip()
    extra = 30 * (len(gaps) - 1)
    out = Image.new("RGB", (width, h + 260 + extra + pad * 2), "white")
    draw = ImageDraw.Draw(out)
    x = pad
    for im, label, line, wide in panels:
        out.paste(im, (x, pad))
        draw.text((x, h + pad + 12), label, fill="black", font=font)
        draw.text((x, h + pad + 60), line, fill="black", font=small)
        x += wide + pad
    for n, line in enumerate(gaps):
        draw.text((pad, h + pad + 110 + 30 * n), line, fill="black", font=small)
    unsheeted = {k: v for k, v in rec.items() if k != "sheet"}
    verdict = "PASS" if not [q for q in problems(unsheeted) if not q.startswith("TC-SHEET")] else "FAIL"
    draw.text((pad, h + pad + 160 + extra), f"Critic: {verdict}  ({rec.get('kind')}, attempt {rec.get('attempt')})",
              fill="black", font=font)
    target = os.path.splitext(path)[0].replace(".critic", "") + ".sheet.png"
    out.save(target)
    rec["sheet"] = _entry(target)
    write(path, rec)
    return target


def judge(path, job, n=None):
    """Copy the consultant's checked verdict into the record. Any old sheet is dropped: it shows the old scores."""
    c, rec, job = _consultant(), load(path), os.path.abspath(job)
    probs, v = c.check(job, n)
    if probs or not v:
        raise SystemExit("\n".join(probs))
    n = n or max(int(re.search(r"-(\d+)\.json", p)[1]) for p in glob.glob(os.path.join(job, "round-*.json")))
    rec.update({k: v.get(k) for k in ("scores", "hard_fails", "gaps")}, judge={"job": job, "round": n, "verdict": v["verdict"]})
    rec.pop("sheet", None)
    write(path, rec)
    return v["verdict"]


def owner_ok(path, quote, message):
    rec = load(path)
    rec["owner_ok"] = {"quote": quote, "message": message}
    write(path, rec)


def exempt(path, why, critic_dir, target=None):
    e = _entry(path)
    rec = {"kind": "not-design", "why": why, "covers": {e["path"]: e["sha256"]}, "target": target or [],
           "made": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    out = os.path.join(critic_dir, re.sub(r"[^\w.-]+", "-", os.path.basename(path))[:60] + f"-{e['sha256'][:8]}"
                       ".exempt.critic.json")
    os.makedirs(critic_dir, exist_ok=True)
    write(out, rec)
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
    i.add_argument("--graphics", required=True, help="Higgsfield job ids of the pictures in it, or 'none: which real material', or 'none: words only'")
    i.add_argument("--winner", required=True, help="why it counts as a winner: the big name behind it or the result it got")
    i.add_argument("--mobile")
    i.add_argument("--covers", nargs="*")
    i.add_argument("--target", nargs="*")
    i.add_argument("--attempt", type=int, default=1)
    i.add_argument("--force", action="store_true")
    for name in ("check", "sheet"):
        sub.add_parser(name).add_argument("path")
    j = sub.add_parser("judge")
    j.add_argument("path")
    j.add_argument("job")
    j.add_argument("--round", type=int)
    o = sub.add_parser("owner-ok")
    o.add_argument("path")
    o.add_argument("--quote", required=True)
    o.add_argument("--message", required=True)
    e = sub.add_parser("exempt")
    e.add_argument("path")
    e.add_argument("--why", required=True)
    e.add_argument("--target", nargs="*")
    a = ap.parse_args(argv[1:])
    if a.cmd == "init":
        print(init(a, CRITIC_DIR))
        return 0
    if a.cmd == "judge":
        print(judge(a.path, a.job, a.round))
        return 0
    if a.cmd == "owner-ok":
        owner_ok(a.path, a.quote, a.message)
        rec = load(a.path)
        if not overruled(rec):
            print("doesn't count: --message is the id of his message (cmsg_...), --quote his words")
        elif not judged(rec):
            print(f"doesn't count: this record is from before {JUDGED_FROM}; init this version again, then owner-ok that record")
        else:
            print("counts")
            return 0
        return 1
    if a.cmd == "sheet":
        print(sheet(a.path))
        return 0
    if a.cmd == "exempt":
        out, probs = exempt(a.path, a.why, CRITIC_DIR, a.target)
        print(out)
        for p in probs:
            print(p)
        return 1 if probs else 0
    rec = load(a.path)
    probs = problems(rec)
    for p in probs:
        print(p)
    if rec.get("kind") in ("page", "video-graphic") and not any(p.startswith("TC-JUDGE") for p in probs):
        for p in unjudged(rec):
            print(f"note: the consultant never saw {p}")
    print("pass" if not probs else f"{len(probs)} problem(s)")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

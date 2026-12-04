#!/usr/bin/env python3
"""Validate a claude-editor brief + render config before anything renders.

Replaces the prose rules that used to live in SKILL.md / styles/*.md (brief fields,
hook title rules, ad rules 1-5 and 7, R-101, R-104). build_cut.py calls validate()
first and refuses to render on any error.

Usage: python3 check_brief.py render_config.json [brief.json]
Exit 0 = ok (warnings may print), 1 = errors.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STYLES = os.path.join(os.path.dirname(HERE), "styles")

BRIEF_FIELDS = ["1_script", "2_style", "3_voiceover", "4_footage", "5_claims", "6_surface", "7_done"]
LOOKS = {"V1", "V2", "V3", "V4", "legacy"}
TEMPLATES = {f"T{i}" for i in range(1, 11)}
AD_UNSAFE_TEMPLATES = {"T1", "T8"}          # hook-titles.md section 4
LONG_TEMPLATES = {"T8", "T10"}              # may run to ~20 words
EMOJI_OK = ["🤯", "🔥", "❌", "☠️", "‼️", "✅"]
HOOK_TOP_MIN_PX = 285                       # R-101
TAIL_MIN_S = 0.3                            # R-104
# Ad rule 3 (spoken or on screen on any ad)
AD_BANNED = [
    (r"\b(make|makes|made|making|earn|earns|earned|earning)\b", "make/earn (ad rule 3)"),
    (r"\bmoney\b", "money (ad rule 3)"),
    (r"\$?\b15\s*(m|mil|million)\b|\$15m", "$15M (ad rule 3)"),
    (r"\b(19|20)\d\d\b", "dated year (ad rule 3)"),
    (r"\bpast (two|2) years\b", "'past two years' (ad rule 3)"),
    (r"\bguarantee[ds]?\b|\bguaranteed\b", "guarantee (ad rule 3; guarantee lives on images only)"),
]
PER_MONTH = re.compile(r"(\$?\d[\d,.]*\s*k?\b.{0,12}\b(a|per|/)\s*(month|mo)\b|\bmrr\b|\d+k?\s*/\s*mo)", re.I)
# Named clients: naming needs Andy's OK (ad rule 7); some may never open an ad (rules 1, 2).
CLIENTS = {"dodgy", "jack", "ryan", "brittany", "sean", "adeel", "chase", "jae", "mason", "mike", "william", "fifi"}
NOT_IN_OPENING = {"dodgy": "ad rule 1", "jack": "ad rule 2", "ryan": "ad rule 2"}
OPENING_S = 5.0


def _words_in_cut(cfg, base):
    """Words that survive the cut, re-timed to the output (same remap as build_cut.py)."""
    path = cfg.get("words")
    if not path:
        return []
    if not os.path.isabs(path) and not os.path.exists(path):
        path = os.path.join(base, path)
    if not os.path.exists(path):
        return []
    words = json.load(open(path))
    out, off = [], 0.0
    drop = set(cfg.get("drop_starts", []))
    for a, b in cfg["segments"]:
        for x in words:
            mid = (x["s"] + x["e"]) / 2
            if a <= mid <= b and x["s"] not in drop:
                out.append({"w": x["w"].strip(), "t": max(x["s"], a) - a + off})
        off += b - a
    return out


def hook_lines(hook):
    return [l.strip() for l in re.split(r"\\N|\n", hook) if l.strip()]


def check_title(title, template, look, errors, warnings):
    plain = re.sub(r"\*([^*]+)\*", r"\1", title)
    words = [w for w in re.split(r"\s+", plain) if re.search(r"[A-Za-z0-9$]", w)]
    hi = 20 if template in LONG_TEMPLATES else 9
    if not 3 <= len(words) <= hi:
        errors.append(f"hook title has {len(words)} words; must be 3-{hi} (hook-titles rule 2): {title!r}")
    n_ok = sum(plain.count(e) for e in EMOJI_OK)
    rest = plain
    for e in EMOJI_OK:
        rest = rest.replace(e, "")
    other = re.findall("[\U0001F300-\U0001FAFF\u2600-\u27BF]", rest)
    if other:
        errors.append(f"emoji not in the allowed set {EMOJI_OK}: {other}")
    # hook-titles rule 3: one emoji max; the doc's own T2 example pairs the skull and cross, so T2 may.
    if n_ok > 1 and not (template == "T2" and n_ok == 2 and plain.rstrip().endswith("\u2620\ufe0f\u274c")):
        errors.append("more than one emoji in the hook title (hook-titles rule 3)")
    if n_ok and not plain.rstrip().endswith(tuple(EMOJI_OK)):
        errors.append("emoji must sit at the end of the line (hook-titles rule 3)")
    if look in {"V1", "V2", "V3"}:
        caps = [w for w in words if len(re.sub(r"[^A-Za-z]", "", w)) >= 4 and re.sub(r"[^A-Za-z]", "", w).isupper()]
        if len(caps) > 1:
            errors.append(f"more than one ALL-CAPS stress word {caps} (hook-titles rule 4; ALL CAPS is V4 only)")


def validate(cfg, brief=None, base="."):
    errors, warnings = [], []
    for k in ("work", "words", "src", "name", "segments", "hook"):
        if k not in cfg:
            errors.append(f"render config missing '{k}'")
    if errors:
        return errors, warnings
    segs = cfg["segments"]
    if not segs or any(len(s) != 2 or s[0] >= s[1] for s in segs):
        errors.append("segments must be non-empty [start, end] pairs with start < end")
    elif any(segs[i][1] > segs[i + 1][0] for i in range(len(segs) - 1)):
        errors.append("segments overlap or are out of order")
    look = cfg.get("hook_look", "V1")
    if look not in LOOKS:
        errors.append(f"hook_look {look!r} not in {sorted(LOOKS)}")
    if look == "legacy":
        warnings.append("hook_look 'legacy' is only for re-rendering old drafts")
    if cfg.get("hook_margin_v", 310) < HOOK_TOP_MIN_PX:
        errors.append(f"hook_margin_v {cfg['hook_margin_v']} < {HOOK_TOP_MIN_PX}: hook box would cover the face (R-101)")
    if cfg.get("tail", 0.3) < TAIL_MIN_S:
        errors.append(f"tail {cfg['tail']} < {TAIL_MIN_S} s end hold (R-104)")
    he = cfg.get("hook_end", "full")
    if he != "full" and not (isinstance(he, (int, float)) and he > 0):
        errors.append("hook_end must be 'full' or seconds > 0")

    surface = cfg.get("surface")
    if surface not in ("ad", "organic"):
        errors.append("render config needs surface: 'ad' or 'organic' (decides which rules apply)")
    template = cfg.get("template")
    if template is not None and template not in TEMPLATES:
        errors.append(f"template {template!r} not in T1-T10")
    if template is None and look != "legacy":
        errors.append("render config needs template: T1-T10 (styles/hook-titles.md)")

    lines = hook_lines(cfg["hook"])
    title_lines = lines
    if surface == "ad":
        if not lines or not lines[0].lower().startswith("for "):
            errors.append("ad hook must open with the qualifier banner starting 'For' (ad rule 5)")
        elif "$10k+" not in lines[0].lower():
            warnings.append("ad banner has no '$10K+' (ad rule 5 says it should; talking-head example passed without it)")
        title_lines = lines[1:]
        if template in AD_UNSAFE_TEMPLATES:
            errors.append(f"template {template} is not ad-safe (hook-titles section 4: no T1/T8 on ads)")
        if re.search(r"\$\s?\d", " ".join(title_lines)):
            errors.append("no $ figure in an ad hook title (hook-titles section 4)")
    if look != "legacy" and title_lines:
        check_title(" ".join(title_lines), template, look, errors, warnings)
    elif look != "legacy":
        errors.append("hook has no title line")

    names_ok = {n.lower() for n in cfg.get("names_ok", [])}
    words = _words_in_cut(cfg, base)
    spoken = " ".join(w["w"] for w in words)
    opening = " ".join(w["w"] for w in words if w["t"] < OPENING_S)
    if surface == "ad":
        for text, where in ((cfg["hook"], "hook"), (spoken, "spoken words")):
            for rx, why in AD_BANNED:
                m = re.search(rx, text, re.I)
                if m:
                    errors.append(f"{why}: {m.group(0)!r} in {where}")
        if PER_MONTH.search(opening):
            errors.append(f"per-month figure in the first {OPENING_S:.0f} s (ad rule 4): {PER_MONTH.search(opening).group(0)!r}")
        for name, rule in NOT_IN_OPENING.items():
            if re.search(rf"\b{name}\b", opening, re.I):
                errors.append(f"{name.title()} in the first {OPENING_S:.0f} s ({rule})")
    for name in sorted(CLIENTS):
        if re.search(rf"\b{name}\b", spoken + " " + cfg["hook"], re.I) and name not in names_ok:
            errors.append(f"{name.title()} is named; add to names_ok only with Andy's OK (ad rule 7)")

    if brief is not None:
        for k in BRIEF_FIELDS:
            if not str(brief.get(k, "")).strip():
                errors.append(f"brief field {k} is empty")
        style = str(brief.get("2_style", ""))
        stems = [f[:-3] for f in os.listdir(STYLES) if f.endswith(".md") and f != "hook-titles.md"]
        if not any(s in style.lower().replace(" ", "-") for s in stems):
            errors.append(f"brief 2_style must name one of styles/: {stems}")
    return errors, warnings


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    cfg = json.load(open(argv[1]))
    brief = json.load(open(argv[2])) if len(argv) > 2 else None
    errors, warnings = validate(cfg, brief, base=os.path.dirname(os.path.abspath(argv[1])))
    for w in warnings:
        print("WARN", w)
    for e in errors:
        print("ERROR", e)
    print("ok" if not errors else f"{len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

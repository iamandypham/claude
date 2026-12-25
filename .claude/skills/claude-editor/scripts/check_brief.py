#!/usr/bin/env python3
"""Validate a claude-editor brief + render config before anything renders.

Checks brief fields, hook title rules, ad rules 1-5 and 7, R-101, R-104; fonts and contrast via design_rules.py.
build_cut.py calls validate() first and refuses to render on any error.

Usage: python3 check_brief.py render_config.json [brief.json]
       python3 check_brief.py title "<hook title>" "<first words he says>"   (for a cut made outside build_cut.py)
Exit 0 = ok (warnings may print), 1 = errors.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from design_rules import HOOK_LOOKS, check as design_check  # noqa: E402  D-F1 fonts, D-C1 contrast

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "house-rules", "scripts"))
from copy_rules import ad_problems  # noqa: E402

# Edit styles a brief may name (2_style). Kept in code: the check must not depend on prose files.
STYLES = {
    "talking-head-hook": "Andy/Louis on camera 20-45 s: one problem, one cause list, CTA to the free training",
    "vsl-cutdown": "30-60 s from the VSL: strongest result the surface allows first, one mechanism, CTA to full training",
    "motion-text-ad": "code-rendered motion/text ad; headline visible from frame 1 for 2 s+; licensed audio only",
    "screen-share-proof": "client results over an unaltered screen recording; proof added on top only",
}

BRIEF_FIELDS = ["1_script", "2_style", "3_voiceover", "4_footage", "5_claims", "6_surface", "7_done"]
# Hook title templates (Brian Mark patterns, Andy 10 Nov 2026: "only use these styles").
TEMPLATES = {
    "T1": "Money proof: [who] did [sourced $ result]", "T2": "[Common thing] is DEAD", "T3": "The WORST [thing]",
    "T4": "[N] [things] to [result] (list builds on screen)", "T5": "How to build [result] (Full Blueprint)",
    "T6": "Broke [role] vs Rich [role]", "T7": "POV: [avatar moment] / [Avatar] be like...",
    "T8": "Confession: we did [sourced $] and this is the most [feeling] part...", "T9": "Overcoming the [X] objection",
    "T10": "\"[what people say]\" / My [reality]:",
}
AD_UNSAFE_TEMPLATES = {"T1", "T8"}          # hook-titles.md section 4
LONG_TEMPLATES = {"T8", "T10"}              # may run to ~20 words
EMOJI_OK = ["🤯", "🔥", "❌", "☠️", "‼️", "✅"]
HOOK_TOP_MIN_PX = 285                       # R-101
TAIL_MIN_S = 0.3                            # R-104
# Ad rule 3 (spoken or on screen on any ad)
AD_BANNED = [
    (r"\b(make|makes|made|making|earn|earns|earned|earning)\b", "make/earn (ad rule 3)"),
    (r"\bmoney\b", "money (ad rule 3)"),
    (r"\$?\b15\s*(m|mil|million)\b|\$15m|\b15,?000,?000\b|\bfifteen million\b", "$15M (ad rule 3)"),
    # $2000 is a price; 2000 members is a count (only round hundreds: "in 2024 traders" is still a year)
    (r"(?<!\$)\b(?!(19|20)00(\+|\s+(\w+\s+)?(members|people|traders|subscribers|followers|students|users|leads|calls|views|dollars|bucks)\b))"
     r"(19|20)\d\d\b", "dated year (ad rule 3)"),
    (r"\b(past|last) (two|2) years\b", "'past two years' (ad rule 3)"),
    (r"\bguarantee[ds]?\b|\bguaranteed\b", "guarantee (ad rule 3; guarantee lives on images only)"),
]
PER_MONTH = re.compile(r"(\$?\d[\d,.]*\s*k?\b.{0,12}\b((a|per|every|each|/)\s*(month|mo)|monthly)\b|\bmrr\b|\d+k?\s*/\s*mo)", re.I)
# Named clients: naming needs Andy's OK (ad rule 7); some may never open an ad (rules 1, 2).
CLIENTS = {"dodgy", "jack", "ryan", "brittany", "sean", "adeel", "chase", "jae", "mason", "mike", "william", "fifi"}
NOT_IN_OPENING = {"dodgy": "ad rule 1", "jack": "ad rule 2", "ryan": "ad rule 2"}
OPENING_S = 5.0
REPEAT_SHARE = 0.75  # share of the title's own words already in the first spoken line
SMALL_WORDS = set("a an the and or but so to of in on at for with from by as is are was were be been am do does did have has had "
                  "i me my we us our you your he she it its they them their this that these those there here just not no if "
                  "i'm i've you're you've we're it's don't".split())


def title_repeats(title, said):
    """True when the hook title only says again what the first spoken line says (dreaming 270, Andy 22 Dec 2026)."""
    def words(s):
        return {re.sub(r"(?<=\w{3})(ing|ed|es|s)$", "", w) for w in re.findall(r"[a-z0-9$%']+", s.lower().replace("\u2019", "'"))
                if w not in SMALL_WORDS}
    t = words(title)
    def denies(s):
        return bool(re.search(r"\b(not|no|never|don'?t|doesn'?t|can'?t|isn'?t|won'?t|stop)\b", s.lower().replace("\u2019", "'")))
    if denies(title) and not denies(said):  # turning the line around adds something
        return False
    return len(t) >= 2 and len(t & words(said)) / len(t) >= REPEAT_SHARE


def first_line(words):
    """The first spoken sentence, or its first 5 seconds."""
    out = []
    for w in words:
        if w["s"] >= OPENING_S:
            break
        out.append(w["w"])
        if re.search(r"[.?!]$", w["w"]) and len(out) >= 4:
            break
    return " ".join(out)


def find(path, base):
    """A config path: in the config's own folder, else as given."""
    beside = os.path.join(base, path)
    return beside if os.path.exists(beside) else path


def words_in_cut(cfg, base):
    """Words that survive the cut, spelling fixes applied, re-timed to the output. build_cut.py captions these."""
    path = find(cfg["words"] or "", base)
    if not os.path.isfile(path):
        return []
    words = json.load(open(path))
    out, off = [], 0.0
    drop = set(cfg.get("drop_starts", []))
    segs = cfg["segments"]
    for i, (a, b) in enumerate(segs):
        for x in words:
            mid = (x["s"] + x["e"]) / 2
            twice = i > 0 and mid == a == segs[i - 1][1]  # exactly on the join: the segment before has it
            if a <= mid <= b and x["s"] not in drop and not twice:
                out.append({"w": x["w"].strip(), "s": max(x["s"], a) - a + off, "e": min(x["e"], b) - a + off, "seg": i})
        off += b - a
    for heard, right in cfg.get("fixes", {}).items():
        for x in out:
            core = x["w"].strip(".,?!")
            if core.lower() == heard.lower():
                x["w"] = x["w"].replace(core, right)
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
    other = re.findall("[\U0001F000-\U0001FAFF\u2300-\u23FF\u25A0-\u27BF\u2B00-\u2BFF\u20E3]", rest)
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
    if not segs or any(not isinstance(s, (list, tuple)) or len(s) != 2 or s[0] >= s[1] for s in segs):
        errors.append("segments must be non-empty [start, end] pairs with start < end")
        return errors, warnings
    if any(segs[i][1] > segs[i + 1][0] for i in range(len(segs) - 1)):
        errors.append("segments overlap or are out of order")
    if not cfg["words"]:
        warnings.append("no words file: the spoken words were not checked")
    elif not os.path.isfile(find(cfg["words"], base)):
        errors.append(f"words file not found: {cfg['words']} (the spoken words can't be checked)")
    if "accent" in cfg and not re.fullmatch(r"#[0-9A-Fa-f]{6}|&H([0-9A-Fa-f]{2})?[0-9A-Fa-f]{6}&?", str(cfg["accent"])):
        errors.append(f"accent {cfg['accent']!r} is not a colour: write #RRGGBB or &H00BBGGRR")
        cfg = {k: v for k, v in cfg.items() if k != "accent"}
    look = cfg.get("hook_look", "V1")
    if look not in HOOK_LOOKS:
        errors.append(f"hook_look {look!r} not in {sorted(HOOK_LOOKS)}")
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
        errors.append(f"template {template!r} not in {', '.join(f'{k} {v}' for k, v in TEMPLATES.items())}")
    if template is None and look != "legacy":
        errors.append("render config needs template: one of " + "; ".join(f"{k} {v}" for k, v in TEMPLATES.items()))

    lines = hook_lines(cfg["hook"])
    title_lines = lines
    sub = hook_lines(cfg.get("hook_sub") or "")
    if surface == "ad":
        if not lines or not lines[0].lower().startswith("for "):
            errors.append("ad hook must open with the qualifier banner starting 'For' (ad rule 5)")
        elif "$10k+" not in lines[0].lower():
            warnings.append("ad banner has no '$10K+' (ad rule 5 says it should; talking-head example passed without it)")
        title_lines = lines[1:]
        if template in AD_UNSAFE_TEMPLATES:
            errors.append(f"template {template} is not ad-safe (hook-titles section 4: no T1/T8 on ads)")
        if re.search(r"\$\s?\d", " ".join(title_lines + sub)):
            errors.append("no $ figure in an ad hook title (hook-titles section 4)")
    if look != "legacy" and title_lines:
        check_title(" ".join(title_lines), template, look, errors, warnings)
    elif look != "legacy":
        errors.append("hook has no title line")

    errors.extend(design_check(cfg))
    if look in HOOK_LOOKS and not HOOK_LOOKS[look][9]:
        warnings.append(f"hook_look {look} has no outline: contrast against the footage is not checked, look at the title "
                        "in the render; over a bright wall or shirt use V1 or V3 (D-C1)")

    names_ok = {n.lower() for n in cfg.get("names_ok", [])}
    words = words_in_cut(cfg, base)
    # what he says and what the captions show are both checked: a spelling fix can put a word in or take one out
    takes = [words_in_cut(dict(cfg, fixes={}), base)] + ([words] if cfg.get("fixes") else [])
    spoken = "\n".join(" ".join(w["w"] for w in t) for t in takes)
    opening = "\n".join(" ".join(w["w"] for w in t if w["s"] < OPENING_S) for t in takes)
    title = " ".join(lines + sub)
    if look != "legacy" and title_repeats(" ".join(title_lines), first_line(words)):
        errors.append(f"hook title repeats the first spoken line ({first_line(words)!r}): it must add to it (editing-taste, Hooks)")
    if surface == "ad":
        for text, where in ((title, "hook"), (spoken, "spoken words")):
            for rx, why in AD_BANNED:
                m = re.search(rx, text, re.I)
                if m:
                    errors.append(f"{why}: {m.group(0)!r} in {where}")
            errors.extend(f"{p} in {where}" for p in dict.fromkeys(ad_problems(text)))
        for text in (" ".join(title_lines + sub), opening):  # the title is on screen from 0 s
            m = PER_MONTH.search(text)
            if m:
                errors.append(f"per-month figure in the first {OPENING_S:.0f} s (ad rule 4): {m.group(0)!r}")
        for name, rule in NOT_IN_OPENING.items():
            if re.search(rf"\b{name}\b", opening, re.I):
                errors.append(f"{name.title()} in the first {OPENING_S:.0f} s ({rule})")
    for name in sorted(CLIENTS):
        said = r"\bC(hase|HASE)\b" if name == "chase" else rf"(?i)\b{name}\b"  # "to chase leads" is a verb
        if (re.search(said, spoken) or re.search(rf"\b{name}\b", title, re.I)) and name not in names_ok:
            errors.append(f"{name.title()} is named; add to names_ok only with Andy's OK (ad rule 7)")

    if brief is not None:
        for k in BRIEF_FIELDS:
            if not str(brief.get(k, "")).strip():
                errors.append(f"brief field {k} is empty")
        style = str(brief.get("2_style", "")).lower().replace(" ", "-")
        if not any(k in style for k in STYLES):
            errors.append(f"brief 2_style must name one of {sorted(STYLES)}")
    return errors, warnings


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    if argv[1] == "title":
        if len(argv) != 4:
            print(__doc__)
            return 1
        bad = title_repeats(argv[2], argv[3])
        print("ERROR the title repeats the first spoken line; make it add to it" if bad else "ok")
        return int(bad)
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

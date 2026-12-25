#!/usr/bin/env python3
"""Design rules for claude-editor renders: licensed fonts (D-F1), fonts really found (D-F2), contrast (D-C1).

Sources: the graphic-designer and color-theory skills Andy added 14 Dec 2026 (full text in
kit/design/). Their checkable rules live here; check_brief.validate() calls check().

Usage:
  python3 design_rules.py check "<font face>"     is this face allowed in a render?
  python3 design_rules.py contrast <fg> <bg>      WCAG ratio of two colours (#RRGGBB or ASS &HAABBGGRR)
  python3 design_rules.py install [dir]           download every allowed font (default ~/.fonts)
"""
import io
import os
import re
import sys
import urllib.request
import zipfile

# Allowed families: licence, download source, look. A face matches by its longest family prefix.
FONTS = {
    "Montserrat": ("SIL OFL", [
        "https://raw.githubusercontent.com/JulietaUla/Montserrat/master/fonts/ttf/Montserrat-ExtraBold.ttf",
        "https://raw.githubusercontent.com/JulietaUla/Montserrat/master/fonts/ttf/Montserrat-Black.ttf"],
        "house caption and hook font"),
    "Inter": ("SIL OFL", ["zip:https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip"],
              "SF Pro look (Apple-style UI text), free for ads"),
    "Inter Display": ("SIL OFL", [], "SF Pro Display look; comes with the Inter zip"),
    "TeXGyreHeros": ("GUST Font License", [
        "https://mirrors.ctan.org/fonts/tex-gyre/opentype/texgyreheros-bold.otf",
        "https://mirrors.ctan.org/fonts/tex-gyre/opentype/texgyreheros-regular.otf"],
        "Helvetica (Neue 75 Bold) look, free for ads"),
    "Source Serif 4": ("SIL OFL", [
        "https://raw.githubusercontent.com/google/fonts/main/ofl/sourceserif4/SourceSerif4%5Bopsz%2Cwght%5D.ttf"],
        "serif title-box look of IG Edits / CapCut hook titles (variable font, use weight 400)"),
}
# libass picks fonts by their Windows name; a display name it can't find falls back to another font silently.
ALIASES = {"TeX Gyre Heros": "TeXGyreHeros"}
# Fonts Andy named that may not go into a render. Add a family to FONTS only with a licence that covers ads.
BLOCKED = {
    "SF Pro": "Apple licence allows SF fonts only for app UI mockups, not artwork or ads; use Inter",
    "SF Compact": "Apple licence: UI mockups only; use Inter",
    "SF Mono": "Apple licence: UI mockups only",
    "New York": "Apple licence: UI mockups only",
    "Helvetica Neue": "commercial Linotype font with no licence on file (freefonts.co copies are unlicensed); "
                      "use TeXGyreHeros, or buy it and add it to FONTS",
    "Helvetica": "commercial Linotype font with no licence on file; use TeXGyreHeros",
}
MIN_CONTRAST = 4.5     # color-theory: WCAG AA for text; burned-in captions get no "large text" discount
ACCENT = "&H0000D4FF"  # *keyword* yellow (#FFD400)

# Hook title looks (check_brief.py refuses any other). V1 native white box, V2 plain bold white, V3 outline listicle,
# V4 condensed caps (*word* = yellow). "legacy" = the old yellow box, only to re-render old drafts.
# (face, size, primary, outline/box, back, scaleX, scaleY, spacing, borderstyle, outline, shadow)
HOOK_LOOKS = {
    "V1": ("Montserrat ExtraBold", 58, "&H00000000", "&H00FFFFFF", "&H00FFFFFF", 100, 100, 0, 3, 14, 0),
    "V2": ("Montserrat ExtraBold", 66, "&H00FFFFFF", "&H00000000", "&H80000000", 100, 100, 0, 1, 0, 4),
    "V3": ("Montserrat ExtraBold", 72, "&H00FFFFFF", "&H00000000", "&H00000000", 100, 100, 0, 1, 7, 0),
    "V4": ("Montserrat Black", 104, "&H00FFFFFF", "&H00000000", "&H80000000", 100, 125, -2, 1, 0, 3),
    "legacy": ("Montserrat ExtraBold", 64, "&H00000000", "&H0000D7FF", "&H0000D7FF", 100, 100, 1, 3, 18, 0),
}
CAP = ("Montserrat ExtraBold", "&H00FFFFFF", "&H00000000")  # face, fill, outline


def family(face):
    """(family, 'ok'|'blocked'|None) for a face name such as 'Inter ExtraBold'."""
    f = face.strip().lower()
    best = max((k for k in list(FONTS) + list(BLOCKED) if f == k.lower() or f.startswith(k.lower() + " ")),
               key=len, default=None)
    if best is None:
        return None, None
    return best, ("ok" if best in FONTS else "blocked")


def rgb(c):
    c = c.strip()
    if c.startswith("#"):
        h = c[1:]
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"&H([0-9A-Fa-f]{2})?([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})&?", c)
    if not m:
        raise ValueError(f"not a colour: {c!r}")
    return int(m.group(4), 16), int(m.group(3), 16), int(m.group(2), 16)


def luminance(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb(c)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def check(cfg):
    """Errors for a render config: D-F1 fonts, D-C1 contrast."""
    errors = []
    look = cfg.get("hook_look", "V1")
    hl = HOOK_LOOKS.get(look)
    faces = {"font_caps": cfg.get("font_caps", CAP[0])}
    if hl:
        faces["font_hook"] = cfg.get("font_hook", hl[0])
    for key, face in faces.items():
        fam, state = family(face)
        alias = next((a for a in ALIASES if face.lower().startswith(a.lower())), None)
        if alias:
            errors.append(f"{key} {face!r}: write {ALIASES[alias]!r}; libass reads the Windows font name (D-F2)")
        elif state == "blocked":
            errors.append(f"{key} {face!r}: {BLOCKED[fam]} (D-F1)")
        elif state is None:
            errors.append(f"{key} {face!r} is not in the licensed font list {sorted(FONTS)} (D-F1)")
    pairs = [("caption", CAP[1], CAP[2])]
    if hl:
        pairs.append((f"hook {look}", hl[2], hl[3]))
        if re.search(r"\*[^*]+\*", cfg.get("hook", "")):
            pairs.append((f"hook {look} *keyword*", cfg.get("accent", ACCENT), hl[3]))
    for what, fg, bg in pairs:
        r = contrast(fg, bg)
        if r < MIN_CONTRAST:
            errors.append(f"{what} text contrast {r:.1f}:1 < {MIN_CONTRAST}:1 against its outline/box (D-C1)")
    return errors


def probe(ass):
    """The same styles with one line each at 0 s, holding every character that style shows, whenever it shows it."""
    head, _, events = ass.partition("[Events]")
    used, fields = {}, []
    for line in events.splitlines():
        if line.startswith("Format:"):
            fields = [f.strip() for f in line[7:].split(",")]
        elif line.startswith("Dialogue:"):
            d = dict(zip(fields, line[9:].split(",", len(fields) - 1)))
            used.setdefault(d["Style"].strip(), set()).update(re.sub(r"\{[^}]*\}|\\[Nnh]|\s", "", d["Text"]))
    return head + "[Events]\nFormat: Layer, Start, End, Style, Text\n" + "".join(
        f"Dialogue: 0,0:00:00.00,0:00:01.00,{style},A{''.join(sorted(chars))}\n" for style, chars in used.items())


def fallbacks(ass_path, fontsdir):
    """Faces libass would swap for another font (D-F2). Renders one frame of probe() at debug log level."""
    import subprocess
    import tempfile
    with open(ass_path, encoding="utf-8") as f, tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "probe.ass")
        with open(p, "w", encoding="utf-8") as out_file:
            out_file.write(probe(f.read()))
        r = subprocess.run(["ffmpeg", "-v", "debug", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=0.1",
                            "-vf", f"subtitles={p}:fontsdir={fontsdir}", "-frames:v", "1", "-f", "null", "-"],
                           capture_output=True, text=True)
    out = [f"no installed font has the character {chr(int(c, 16))} (D-F2)"
           for c in re.findall(r"failed to find any fallback with glyph 0x([0-9A-Fa-f]+)", r.stderr)]
    if re.search(r"-> [^,]+, \d+, Unifont", r.stderr):
        out.append("an emoji would render in blocky pixels: only the bitmap font Unifont has it here; use another emoji (D-F2)")
    first = {}  # a face's later lines are only the font libass borrows an emoji from
    for face, want, got in re.findall(r"fontselect: (\((.+?), \d+, \d+\)) -> [^,]+, \d+, (\S+)", r.stderr):
        first.setdefault(face, (want, got))
    for want, got in first.values():
        key = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
        if not key(got).startswith(key(want)):
            out.append(f"font {want!r} not found, libass used {got!r} (D-F2; run design_rules.py install)")
    return sorted(set(out))


def install(dest):
    os.makedirs(dest, exist_ok=True)
    for fam, (_, urls, _) in FONTS.items():
        for u in urls:
            if u.startswith("zip:"):
                z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(u[4:]).read()))
                for n in z.namelist():
                    base = os.path.basename(n)
                    if "/otf/" in n.replace("\\", "/") + "/" and base.endswith(".otf") and \
                            re.search(r"-(Bold|ExtraBold|Black|SemiBold)\.otf$", base):
                        open(os.path.join(dest, base), "wb").write(z.read(n))
            else:
                open(os.path.join(dest, os.path.basename(u)), "wb").write(urllib.request.urlopen(u).read())
        print("ok", fam)


def main(argv):
    if len(argv) >= 3 and argv[1] == "check":
        alias = next((a for a in ALIASES if argv[2].lower().startswith(a.lower())), None)
        if alias:
            print(f"write {ALIASES[alias]!r}; libass reads the Windows font name")
            return 1
        fam, state = family(argv[2])
        print({"ok": f"ok: {fam} ({FONTS.get(fam, ('',))[0]})", "blocked": f"blocked: {BLOCKED.get(fam)}",
               None: f"unknown: not in {sorted(FONTS)}"}[state])
        return 0 if state == "ok" else 1
    if len(argv) >= 4 and argv[1] == "contrast":
        r = contrast(argv[2], argv[3])
        print(f"{r:.2f}:1", "ok" if r >= MIN_CONTRAST else f"< {MIN_CONTRAST}")
        return 0 if r >= MIN_CONTRAST else 1
    if len(argv) >= 2 and argv[1] == "install":
        install(os.path.expanduser(argv[2] if len(argv) > 2 else "~/.fonts"))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

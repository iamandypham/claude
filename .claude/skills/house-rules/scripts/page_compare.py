#!/usr/bin/env python3
"""Copy-of-reference gate for pages (dreaming 200, Andy 11 Dec 2026; lessons 11 Dec 10:37 PM, 10:53 PM; eval F-055).

Loads our page and the reference at the same viewport, measures every named block
(width as share of viewport, font size, top, height), writes a side-by-side PNG and a
table, and fails on any block more than 10% off that is not named with --ok.
Run it before calling a copied page or section done; show Andy the PNG + table.

Usage: python3 page_compare.py OURS_URL REF_URL --block headline=h1 --block vsl="iframe,video" \
         [--block form=form] [--viewport 1440x900] [--ok vsl=reason] [--out dir]
A block's value is a CSS selector list; the first visible match on each page is measured.
Exit 0 = pass, 1 = unnamed mismatches or a block missing on one page.
"""
import argparse
import json
import os
import sys

TOL = 0.10                      # relative, per measure
MEASURES = ("width_pct", "font_px", "height_px")
TOP_TOL_PX = 60                 # above-the-fold position may drift a little

JS = """(sels) => { const out = {}; for (const [k, s] of Object.entries(sels)) {
  const el = [...document.querySelectorAll(s)].find(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
  if (!el) { out[k] = null; continue; }
  const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
  out[k] = {width_pct: 100 * r.width / innerWidth, font_px: parseFloat(cs.fontSize), height_px: r.height, top_px: r.top + scrollY};
} return out; }"""


def compare(ours, ref, ok=None):
    """Pure: list of (block, measure, ours, ref) mismatches not named in ok. A missing block is a mismatch."""
    ok = ok or {}
    bad = []
    for block, r in ref.items():
        if block in ok:
            continue
        o = ours.get(block)
        if r is None or o is None:
            bad.append((block, "present", o is not None, r is not None))
            continue
        for m in MEASURES:
            if abs(o[m] - r[m]) > TOL * max(abs(r[m]), 1.0):
                bad.append((block, m, round(o[m], 1), round(r[m], 1)))
        if abs(o["top_px"] - r["top_px"]) > TOP_TOL_PX:
            bad.append((block, "top_px", round(o["top_px"]), round(r["top_px"])))
    return bad


NODE = """const {chromium} = require('playwright'); const [url, sels, vw, vh, png] = process.argv.slice(1);
(async () => { const b = await chromium.launch(); const p = await b.newPage({viewport: {width: +vw, height: +vh}});
  await p.goto(url, {waitUntil: 'networkidle', timeout: 60000});
  const m = await p.evaluate(%s, JSON.parse(sels)); await p.screenshot({path: png}); await b.close();
  console.log(JSON.stringify(m)); })();"""


def shoot(url, sels, vw, vh, png):
    """Measure with Node Playwright (installed in the cloud and on the Mac); Python Playwright is not."""
    import subprocess
    out = subprocess.run(["node", "-e", NODE % JS, url, json.dumps(sels), str(vw), str(vh), png],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out.strip().splitlines()[-1])


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    ap = argparse.ArgumentParser()
    ap.add_argument("ours")
    ap.add_argument("ref")
    ap.add_argument("--block", action="append", required=True)
    ap.add_argument("--viewport", default="1440x900")
    ap.add_argument("--ok", action="append", default=[])
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    sels = dict(x.split("=", 1) for x in a.block)
    ok = dict(x.split("=", 1) for x in a.ok)
    vw, vh = map(int, a.viewport.split("x"))
    os.makedirs(a.out, exist_ok=True)
    po, pr = os.path.join(a.out, "ours.png"), os.path.join(a.out, "reference.png")
    mo, mr = shoot(a.ours, sels, vw, vh, po), shoot(a.ref, sels, vw, vh, pr)
    from PIL import Image
    A, B = Image.open(po), Image.open(pr)
    S = Image.new("RGB", (A.width + B.width + 20, max(A.height, B.height)), (255, 255, 255))
    S.paste(A, (0, 0)); S.paste(B, (A.width + 20, 0))
    side = os.path.join(a.out, "side_by_side.png"); S.save(side)
    bad = compare(mo, mr, ok)
    json.dump({"ours": a.ours, "reference": a.ref, "viewport": a.viewport, "ours_m": mo, "reference_m": mr,
               "named_ok": ok, "mismatches": bad, "passed": not bad, "side_by_side": side},
              open(os.path.join(a.out, "page_compare.json"), "w"), indent=1)
    print(f"{'block':12} {'measure':10} {'ours':>8} {'ref':>8}")
    for k in sels:
        for m in MEASURES + ("top_px",):
            o, r = (mo.get(k) or {}).get(m), (mr.get(k) or {}).get(m)
            flag = "MISMATCH" if any(b[0] == k and b[1] in (m, "present") for b in bad) else ("named: " + ok[k] if k in ok else "")
            print(f"{k:12} {m:10} {o if o is None else round(o, 1)!s:>8} {r if r is None else round(r, 1)!s:>8}  {flag}")
    print(f"side by side: {side}")
    print("PASS" if not bad else f"FAIL {len(bad)} unnamed mismatch(es): fix them or name them with --ok BLOCK=reason")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())

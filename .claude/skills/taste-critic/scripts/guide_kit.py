#!/usr/bin/env python3
"""The free guide and opt-in page process Andy liked on 25 Dec 2026 ("WAY better"), as tools.

The steps stay the same. The look never does: each piece copies its own named high performer (Andy, 25 Dec: "I don't mean the
same format btw, copy an optin page winner"). Steps: kit/design/making.md, "A free guide and its page".

usage:
  guide_kit.py pages GUIDE.html [--out DIR] [--phone 360]
        GUIDE.html holds one <section class="pg"> per page. Saves each page as a sharp picture, guide.pdf and sheet.png, and
        names what breaks: GK-CUT words cut off at a page edge, GK-OVER words on top of words or half on a picture, GK-TINY words under 13 px once
        the page is as wide as a phone. Exit 1 if anything breaks.
  guide_kit.py spread BOOK.png LEFT.png RIGHT.png --out spread.png
        Lays two real pages onto a blank open booklet (a Higgsfield picture on a transparent background), following its curve
        and shading.
  guide_kit.py side LABEL=IMAGE LABEL=IMAGE ... --out side.png [--height 1400]
        Puts the winner, our page and the old page beside each other, top parts lined up, for the owner to compare.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

JS = r"""
const {chromium} = require('playwright');
const [src, out, phone] = [process.argv[2], process.argv[3], +process.argv[4]];
(async () => {
  const b = await chromium.launch(), p = await b.newPage({deviceScaleFactor: 2});
  await p.goto('file://' + src); await p.waitForTimeout(500);
  const size = await p.evaluate(() => { const e = document.querySelector('.pg'); if (!e) return null; const r = e.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; });
  if (!size) { console.log(JSON.stringify({error: 'no <section class="pg">'})); await b.close(); return; }
  await p.setViewportSize({width: size[0], height: size[1]});
  const bad = await p.evaluate(phone => [...document.querySelectorAll('.pg')].map(pg => {
    const P = pg.getBoundingClientRect(), k = phone / P.width, bits = [], res = {cut: [], over: [], tiny: []};
    const w = document.createTreeWalker(pg, NodeFilter.SHOW_TEXT);
    for (let n; n = w.nextNode();) {
      const t = n.textContent.trim(), e = n.parentElement; if (!t || e.closest('style,script,defs')) continue;
      const g = document.createRange(); g.selectNodeContents(n);
      const s = e.closest('svg'), m = s && s.viewBox.baseVal && s.viewBox.baseVal.width ? s.getBoundingClientRect().width / s.viewBox.baseVal.width : 1;
      const f = parseFloat(getComputedStyle(e).fontSize) * m;
      for (const r of g.getClientRects()) if (r.width > 1) {
        const pad = Math.max(0, (r.height - f * .74) / 2), q = {l: r.left, r: r.right, t: r.top + pad, b: r.bottom - pad, s: t.slice(0, 40), e};
        if (q.l < P.left + 2 || q.r > P.right - 2 || q.t < P.top + 2 || q.b > P.bottom - 2) res.cut.push(q.s);
        bits.push(q);
      }
      if (f * k < 13) res.tiny.push(t.slice(0, 30) + ' ' + (f * k).toFixed(1) + ' px');
    }
    bits.forEach((a, i) => bits.slice(i + 1).forEach(c => { const x = Math.min(a.r, c.r) - Math.max(a.l, c.l), y = Math.min(a.b, c.b) - Math.max(a.t, c.t); if (x > 2 && y > 2) res.over.push(a.s + ' / ' + c.s); }));
    for (const m of pg.querySelectorAll('img')) { const r = m.getBoundingClientRect(); bits.forEach(a => { const x = Math.min(a.r, r.right) - Math.max(a.l, r.left), y = Math.min(a.b, r.bottom) - Math.max(a.t, r.top); if (x > 2 && y > 2 && (x < a.r - a.l - 2 || y < a.b - a.t - 2)) res.over.push(a.s + ' / a picture'); }); }
    return res;
  }), phone);
  const all = p.locator('.pg');
  for (let i = 0; i < bad.length; i++) await all.nth(i).screenshot({path: `${out}/page-${String(i).padStart(2, '0')}.png`});
  await p.pdf({path: out + '/guide.pdf', width: size[0] + 'px', height: size[1] + 'px', printBackground: true});
  console.log(JSON.stringify({size, bad})); await b.close();
})();
"""


def sheet(files, out, width=480, cols=6):
    from PIL import Image
    ims = [Image.open(f).convert("RGB") for f in files]
    ims = [i.resize((width, round(i.height * width / i.width)), 3) for i in ims]
    h, cols = max(i.height for i in ims), min(cols, len(ims))
    s = Image.new("RGB", (cols * (width + 16) + 16, -(-len(ims) // cols) * (h + 16) + 16), "#888888")
    for n, i in enumerate(ims):
        s.paste(i, (16 + n % cols * (width + 16), 16 + n // cols * (h + 16)))
    s.save(out)


def pages(a):
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(JS)
    try:
        r = subprocess.run(["node", f.name, os.path.abspath(a.html), out, str(a.phone)], capture_output=True, text=True, timeout=240)
    finally:
        os.unlink(f.name)
    if r.returncode:
        sys.exit("the browser failed: " + r.stderr[-400:])
    d = json.loads(r.stdout)
    if "error" in d:
        sys.exit(d["error"])
    n = 0
    for i, b in enumerate(d["bad"]):
        for k, rule in (("cut", "GK-CUT"), ("over", "GK-OVER"), ("tiny", "GK-TINY")):
            for t in dict.fromkeys(b[k]):
                n += 1
                print(f"{rule} page {i}: {t}")
    sheet([f"{out}/page-{i:02d}.png" for i in range(len(d["bad"]))], out + "/sheet.png")
    print(f"{len(d['bad'])} pages, {n} problems. Look at {out}/sheet.png, then at each page.")
    return 1 if n else 0


def spread(a):
    import numpy as np
    from PIL import Image
    S, e = 2, 26  # drawn at twice the size so the words stay sharp; e = the booklet's own page edge
    bk = Image.open(a.book).convert("RGBA")
    A = np.asarray(bk).astype(float)
    H, W = A.shape[:2]
    xs = np.where((A[..., 3] > 200).sum(0) > H * .5)[0]
    if not len(xs):
        sys.exit("BOOK needs a transparent background with the booklet filling most of the height")
    left, right, lum = xs[0], xs[-1], A[..., :3].mean(2)
    mid = (left + right) // 2
    fold = mid - 60 + int(lum[H // 3:2 * H // 3, mid - 60:mid + 60].mean(0).argmin())
    out = np.asarray(bk.resize((W * S, H * S), 3)).astype(float).copy()
    al = out[..., 3] > 200
    for f, x0, x1 in ((a.left, left + e, fold), (a.right, fold, right - e)):
        pg = Image.open(f).convert("RGB")
        w = (x1 - x0) * S
        im = np.asarray(pg.resize((w, round(w * pg.height / pg.width)), 3)).astype(float)
        for i in range(w):
            c = np.where(al[:, x0 * S + i])[0]
            if len(c) < 100:
                continue
            t, n = c[0], c[-1] - c[0] + 1
            src = im[np.clip((np.arange(n) * len(im) / n).astype(int), 0, len(im) - 1), i]
            out[t:t + n, x0 * S + i, :3] = np.clip(src * np.clip(out[t:t + n, x0 * S + i, :3] / 246., 0, 1.02), 0, 255)
    Image.fromarray(out.astype("uint8")).save(a.out)
    print("saved", a.out)
    return 0


def side(a):
    from PIL import Image, ImageDraw, ImageFont
    cells = []
    for x in a.items:
        label, _, f = x.partition("=")
        if not os.path.exists(f):
            sys.exit(f"{x}: write LABEL=IMAGE, and the image must exist")
        i = Image.open(f).convert("RGB")
        w = 900 if i.width > i.height * .8 or i.width > 1000 else 420
        i = i.resize((w, round(i.height * w / i.width)), 3)
        cells.append((label, i.crop((0, 0, w, min(i.height, a.height)))))
    s = Image.new("RGB", (sum(i.width + 40 for _, i in cells) + 40, max(i.height for _, i in cells) + 130), "#DDDDDD")
    d, x = ImageDraw.Draw(s), 40
    try:
        font = ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-Bold.otf", 34)
    except OSError:
        font = ImageFont.load_default(34)
    for label, i in cells:
        d.text((x, 32), label, "#111111", font)
        s.paste(i, (x, 90))
        x += i.width + 40
    s.save(a.out)
    print("saved", a.out)
    return 0


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    p = argparse.ArgumentParser(usage=__doc__)
    q = p.add_subparsers(dest="cmd", required=True)
    s = q.add_parser("pages")
    s.add_argument("html")
    s.add_argument("--out", default="guide-out")
    s.add_argument("--phone", type=int, default=360)
    s = q.add_parser("spread")
    for x in ("book", "left", "right"):
        s.add_argument(x)
    s.add_argument("--out", default="spread.png")
    s = q.add_parser("side")
    s.add_argument("items", nargs="+")
    s.add_argument("--out", default="side.png")
    s.add_argument("--height", type=int, default=1400)
    a = p.parse_args(argv[1:])
    return {"pages": pages, "spread": spread, "side": side}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv))

#!/usr/bin/env python3
"""See pages the way a visitor does, and count the marks that make a page look AI-made.

usage:
  page_look.py PAGE [PAGE ...] [--out look]
        PAGE is an .html file or a link. Opens each at 1440x900 and 360x740, saves full pictures, and one sheet with every
        page's first screens side by side (sheet.png): use it to choose between rough versions, then LOOK at the full ones.
        Prints what breaks (must fix) and the AI tells (3 or more = redo that part). Exit 1 if anything must be fixed.

Rules: PL-WIDE sideways scroll or no viewport tag, PL-SMALL text under 16 px on a phone, PL-FOLD headline or main action below the first screen,
PL-TAP targets under 44 px, PL-CONTRAST under 4.5:1, PL-JS script errors. The tells come from what designers post about AI pages
(TikTok, X, Bluesky; Nov and Dec 2026), Anthropic's frontend-design skill, and the owner's UI rules of 22 Dec 2026.
A tell can be right for a brief: keep it only if you can say why. A page with no tells can still be dull: this doesn't judge taste.
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys

JS = r"""() => {
const out = {must: {}, tells: {}}, vw = innerWidth, vh = innerHeight, phone = vw < 600;
const add = (k, id, s) => { const a = out[k][id] = out[k][id] || []; s = String(s).trim().replace(/\s+/g, ' ').slice(0, 60); if (!a.includes(s)) a.push(s); };
document.getAnimations().forEach(a => { try { a.finish(); } catch { a.cancel(); } });
const fade = e => { let o = 1; for (; e; e = e.parentElement) o *= getComputedStyle(e).opacity; return o; };
const shut = e => { if (fade(e) > .05) return false; for (; e; e = e.parentElement) if (getComputedStyle(e).position == 'fixed') return true; return false; };
const seen = e => { const r = e.getBoundingClientRect(), c = getComputedStyle(e); return r.width > 1 && r.height > 1 && c.visibility != 'hidden' && +c.opacity > .05 && !e.closest('[aria-hidden=true],[hidden]') && !shut(e); };
const all = [...document.body.querySelectorAll('*')].filter(e => !e.closest('svg,script,style,noscript') && seen(e));
const own = e => [...e.childNodes].filter(n => n.nodeType == 3).map(n => n.textContent).join(' ').trim();
const cv = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
const rgba = c => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); const d = cv.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
const lum = c => { const f = c.slice(0, 3).map(v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
const bg = (e, at = {}) => { for (; e; e = e.parentElement) { const c = getComputedStyle(e); if (c.backgroundImage != 'none') return null; const b = rgba(c.backgroundColor); if (b[3] > .98) { at.e = e; return b; } if (b[3] > .02) return null; } return [255, 255, 255, 1]; };
// what really lies under the text at its middle: a photo or a layer can sit there without being a parent
const under = e => { const g = document.createRange(); g.selectNodeContents(e); e.scrollIntoView({block: 'center', behavior: 'instant'}); const r = g.getClientRects()[0] || e.getBoundingClientRect(), s = document.elementsFromPoint(r.left + r.width / 2, r.top + r.height / 2), n = s.indexOf(e);
  if (n < 0) return bg(e); for (const x of s.slice(n)) { if (fade(x) < .1) continue; if (/^(IMG|VIDEO|CANVAS|PICTURE|IFRAME)$/.test(x.tagName) || x.closest('svg')) return null; const c = getComputedStyle(x), b = rgba(c.backgroundColor); if (c.backgroundImage != 'none') return null; if (b[3] > .98 && (x.contains(e) || fade(x) > .98)) return b; if (b[3] > .02) return null; } return bg(document.body); };
const mix = (x, y, a) => x.slice(0, 3).map((v, i) => v * a + y[i] * (1 - a));
const ratio = (e, b, at) => { const f = rgba(getComputedStyle(e).color), o = fade(e) > .05 ? fade(e) : 1, whole = at && o < 1 ? fade(at) : 1, back = whole < 1 ? bg(at.parentElement) : b; if (!b || !back || f[3] * o <= .05) return null;
  const x = lum(mix(mix(f, b, f[3] * o / whole), back, whole)), y = lum(mix(b, back, whole)); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
const boxed = e => { const c = getComputedStyle(e), r = e.getBoundingClientRect(); return r.width > 120 && r.height > 60 && !/^(BUTTON|INPUT|SELECT|TEXTAREA|A|LABEL|IMG|VIDEO|BODY|HTML)$/.test(e.tagName) && parseFloat(c.borderRadius) > 4 && (parseFloat(c.borderTopWidth) > 0 && rgba(c.borderTopColor)[3] > .05 || c.boxShadow != 'none'); };
if (document.documentElement.scrollWidth > vw + 1) add('must', 'PL-WIDE', document.documentElement.scrollWidth + ' px wide in ' + vw);
const h1 = all.find(e => /^H1$/.test(e.tagName)) || all.find(e => /^H2$/.test(e.tagName));
const act = all.filter(e => e.matches('button,[role=button],input[type=submit],a[class*=btn],a[class*=button],a[class*=cta],a[href^="#"]') && e.getBoundingClientRect().height >= 20 && e.getBoundingClientRect().right > 0 && e.getBoundingClientRect().bottom > 0 && !e.closest('nav,header nav,footer'));
if (!h1) add('must', 'PL-FOLD', 'no headline'); else if (h1.getBoundingClientRect().bottom > vh) add('must', 'PL-FOLD', 'headline ends at ' + Math.round(h1.getBoundingClientRect().bottom) + ' px of ' + vh);
if (act.length && !act.some(e => fade(e) > .05 && e.getBoundingClientRect().bottom <= vh)) add('must', 'PL-FOLD', 'main action at ' + Math.round(act[0].getBoundingClientRect().top) + ' px of ' + vh);
if (phone && !/device-width|initial-scale/.test((document.querySelector('meta[name=viewport i]') || {}).content)) add('must', 'PL-WIDE', 'no viewport tag: real phones shrink it to about a third');
let words = 0; const pale = [];
for (const e of all) {
  const t = own(e), c = getComputedStyle(e), size = parseFloat(c.fontSize), r = e.getBoundingClientRect();
  if (phone && e.matches('button,input:not([type=checkbox]):not([type=radio]):not([type=hidden]),select,[role=button],a[class*=btn],a[class*=button],a[class*=cta]') && r.height < 44) add('must', 'PL-TAP', (e.innerText || e.placeholder || e.type || '') + ' ' + Math.round(r.height) + ' px');
  if (boxed(e)) { let p = e.parentElement; while (p && !boxed(p)) p = p.parentElement; if (p) add('tells', 'card inside a card', e.innerText || e.className); }
  if (/gradient/.test(c.backgroundImage) && r.width * r.height > 2500) { const cs = c.backgroundImage.match(/(rgba?|oklch|oklab|color|hsla?)\([^)]*\)/g) || []; if (new Set(cs.map(x => rgba(x).slice(0, 3).map(v => v >> 4).join())).size > 1) add('tells', 'gradient', e.className || e.tagName); }
  if (parseFloat(c.borderLeftWidth) >= 3 && !parseFloat(c.borderRightWidth) && !parseFloat(c.borderTopWidth)) add('tells', 'coloured left border', e.innerText || e.className);
  if (c.animationIterationCount == 'infinite' && c.animationName != 'none') add('tells', 'endless animation', c.animationName);
  if (phone && size < 15.5 && e.matches('select,textarea,input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=range]):not([type=color]):not([type=image])')) add('must', 'PL-SMALL', Math.round(size * 10) / 10 + ' px in a form field: ' + (e.placeholder || e.name || e.type));
  if (/^H[12]$/.test(e.tagName)) {
    const parts = [...e.querySelectorAll('em,i,span,b,strong,mark')], base = t || !parts.length ? c : getComputedStyle(parts.reduce((a, k) => k.innerText.length > a.innerText.length ? k : a));
    for (const k of parts) { const s = getComputedStyle(k), x = k.innerText || ''; if (x && x.length < e.innerText.length * .6 && (s.color != base.color || s.fontStyle != base.fontStyle || s.fontFamily != base.fontFamily)) add('tells', 'one styled word in the headline', x); }
    const p = e.previousElementSibling; if (p && seen(p) && (p.innerText || '').length > 1 && p.innerText.length < 45 && !/^(IMG|NAV|HEADER|FORM|H\d)$/.test(p.tagName) && parseFloat(getComputedStyle(p).fontSize) < size * .6 && !p.querySelector('img,svg')) add('tells', 'small label above the headline', p.innerText);
  }
  if (!t) continue;
  if (r.top < vh && r.bottom > 0 && fade(e) > .05) words += t.split(/\s+/).length;
  if (phone && size < 15.5 && t.length > 2) add('must', 'PL-SMALL', Math.round(size * 10) / 10 + ' px: ' + t);
  const at = {}, b = bg(e, at), k = ratio(e, b, at.e), least = size >= 24 || size >= 18.6 && +c.fontWeight >= 700 ? 3 : 4.5;
  if (k && k < least && !e.closest(':disabled,[aria-disabled=true]')) pale.push([e, least, t, k, String(b)]);
  if (t.length > 2 && size < 20 && /[A-Za-z]{3}/.test(t) && (c.textTransform == 'uppercase' || t.length > 6 && t == t.toUpperCase()) && parseFloat(c.letterSpacing) > .2) add('tells', 'spaced capitals label', t);
  if (/\S [·•|] \S/.test(t)) add('tells', 'words joined with dots or bars', t);
  if (/[→➜➔↗]/.test(t)) add('tells', 'arrow in text', t);
  if (/^(0\d|step 0\d)\b[.)]?$/i.test(t)) add('tells', 'zero-padded number', t);
  if (/\p{Extended_Pictographic}/u.test(t.replace(/[©®™✓✔✕✗✘→↗]/g, ''))) add('tells', 'emoji or sparkle', t);
  const kids = r.height > 14 && r.height < 44 && r.width < 260 && !e.closest('button,a,input,label,[role=button]');
  if (kids && parseFloat(c.borderRadius) >= r.height / 2 - 1 && (rgba(c.backgroundColor)[3] > .05 || parseFloat(c.borderTopWidth) > 0) && t.length > 2) add('tells', 'pill badge', t);
}
for (const p of all) { const k = [...p.children].filter(e => seen(e) && e.querySelector('h2,h3,h4') && e.querySelector('svg,img')); if (!phone && k.length >= 3 && k.every(e => Math.abs(e.getBoundingClientRect().width - k[0].getBoundingClientRect().width) < 3 && Math.abs(e.getBoundingClientRect().top - k[0].getBoundingClientRect().top) < 3 && e.innerText.length < 260)) add('tells', 'row of matching icon cards', k[0].innerText); }
const long = document.documentElement.scrollHeight / vh; if (phone && long > 7) add('tells', 'long on a phone', Math.round(long * 10) / 10 + ' screens');
const go = act.find(e => e.matches('button,[type=submit]')) || act[0];
if (go) { const f = rgba(getComputedStyle(go).backgroundColor), lo = Math.min(...f.slice(0, 3)), hi = Math.max(...f.slice(0, 3)); if (getComputedStyle(go).backgroundImage == 'none' && (f[3] < .5 || hi - lo < 40)) add('tells', 'quiet main button', (go.innerText || go.value || '') + ': no accent colour'); }
const bb = bg(document.body), hf = h1 && getComputedStyle(h1).fontFamily.toLowerCase();
if (bb && bb[0] > 235 && bb[0] - bb[2] > 8 && bb[0] - bb[2] < 45 && hf && /serif/.test(hf.replace(/sans-serif/g, '')) ) add('tells', 'cream page with a serif headline', hf);
if (words > (phone ? 90 : 130)) add('tells', 'crowded first screen', words + ' words');
const solid = document.createElement('style'); solid.textContent = '*{pointer-events:auto!important}'; document.head.append(solid);  // else elementsFromPoint skips layers
for (const [e, least, t, first, b] of pale) { const u = under(e), k = String(u) == b ? first : ratio(e, u); if (k && k < least) add('must', 'PL-CONTRAST', k.toFixed(1) + ': ' + t); }
scrollTo({top: 0, behavior: 'instant'});
return out; }"""

NODE = """const {chromium} = require('playwright'); const jobs = JSON.parse(process.argv[1]);
(async () => { const b = await chromium.launch(); const res = [];
 for (const j of jobs) { const p = await b.newPage({viewport: {width: j.w, height: j.h}}); const errs = [];
  p.on('pageerror', e => errs.push(String(e).slice(0, 120)));
  try { const got = await p.goto(j.url, {waitUntil: 'load', timeout: 45000}); if (got && got.status() >= 400) throw new Error('HTTP ' + got.status()); await p.waitForTimeout(900);
   await p.screenshot({path: j.fold});
   await p.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 500) { scrollTo({top: y, behavior: 'instant'}); await new Promise(r => setTimeout(r, 60)); } scrollTo({top: 0, behavior: 'instant'}); });
   await p.waitForTimeout(400); await p.screenshot({path: j.full, fullPage: true}); const r = await p.evaluate(%s);
   if (errs.length) r.must['PL-JS'] = errs; res.push(r); } catch (e) { res.push({error: String(e).slice(0, 200)}); }
  await p.close(); }
 await b.close(); console.log(JSON.stringify(res)); })();""" % JS

SIZES = (("desktop", 1440, 900), ("phone", 360, 740))


def merge(a, b):
    """Desktop and phone findings as one: {rule: [samples]}."""
    out = {k: list(v) for k, v in a.items()}
    for k, v in b.items():
        out[k] = out.get(k, []) + [x for x in v if x not in out.get(k, [])]
    return out


def verdict(must, tells):
    return 1 if must or len(tells) >= 3 else 0


def sheet(folds, path):
    from PIL import Image
    row = 620
    ims = [[im.resize((round(im.width * row / im.height), row)) for im in (Image.open(p).convert("RGB") for p in pair)] for pair in folds]
    w = max(sum(i.width for i in r) for r in ims) + 60
    out = Image.new("RGB", (w, (row + 24) * len(ims) + 24), (120, 120, 120))
    for n, r in enumerate(ims):
        x = 20
        for i in r:
            out.paste(i, (x, 24 + n * (row + 24)))
            x += i.width + 20
    out.save(path)


def main(argv):
    if len(argv) < 2:
        print(__doc__.strip())
        return 2
    ap = argparse.ArgumentParser(prog="page_look.py")
    ap.add_argument("pages", nargs="+")
    ap.add_argument("--out", default="look")
    a = ap.parse_args(argv[1:])
    os.makedirs(a.out, exist_ok=True)
    jobs, names = [], []
    for n, p in enumerate(a.pages, 1):
        name = f"{n}-" + re.sub(r"[^a-z0-9]+", "-", re.sub(r"^https?://|\.html?$|/index", "", p.lower()))[-40:].strip("-")
        names.append(name)
        for tag, w, h in SIZES:
            jobs.append({"url": p if re.match(r"https?:", p) else pathlib.Path(p).resolve().as_uri(), "w": w, "h": h,
                         "fold": os.path.abspath(os.path.join(a.out, f"{name}-{tag}-first.png")),
                         "full": os.path.abspath(os.path.join(a.out, f"{name}-{tag}.png"))})
    r = subprocess.run(["node", "-e", NODE, json.dumps(jobs)], capture_output=True, text=True, timeout=60 * len(jobs) + 60)
    if r.returncode:
        print("could not open the browser: " + r.stderr[-400:])
        return 2
    res, bad, folds = json.loads(r.stdout), 0, []
    for n, page in enumerate(a.pages):
        d, m = res[2 * n], res[2 * n + 1]
        print(f"\n## {n + 1}. {page}")
        if "error" in d or "error" in m:
            print("NOT OPENED: " + (d.get("error") or m.get("error")))
            bad = 1
            continue
        folds.append([jobs[2 * n]["fold"], jobs[2 * n + 1]["fold"]])
        must = {}
        for tag, side in (("desktop", d), ("phone", m)):
            for k, v in side["must"].items():
                must.setdefault(k, []).extend(f"[{tag}] {x}" for x in v)
        tells = merge(d["tells"], m["tells"])
        for k, v in must.items():
            print(f"MUST {k}: " + "; ".join(v[:5]) + (f" (+{len(v) - 5} more)" if len(v) > 5 else ""))
        for k, v in tells.items():
            print(f"tell, {k}: " + "; ".join(v[:3]) + (f" (+{len(v) - 3} more)" if len(v) > 3 else ""))
        print(f"{len(must)} to fix, {len(tells)} tells. Pictures: {jobs[2 * n]['full']} and {jobs[2 * n + 1]['full']}")
        bad |= verdict(must, tells)
    if folds:
        sheet(folds, os.path.join(a.out, "sheet.png"))
        print("\nSheet of first screens, in this order: " + os.path.abspath(os.path.join(a.out, "sheet.png")))
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv))

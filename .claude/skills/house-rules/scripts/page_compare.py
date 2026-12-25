#!/usr/bin/env python3
"""Copy-of-reference gate for pages (dreaming 200, Andy 11 Dec 2026; lessons 11 Dec 10:37 PM, 10:53 PM; eval F-055).

Loads our page and the reference at the same viewport, measures every named block
(width as share of viewport, font size, top, height), writes a side-by-side PNG and a
table, and fails on any block more than 10% off that is not named with --ok.
Run it before calling a copied page or section done; show Andy the PNG + table.

Usage: python3 page_compare.py OURS_URL REF_URL --block headline=h1 --block vsl="iframe,video" \
         [--block form=form] [--viewport 1440x900] [--ok vsl=reason] [--out dir] [--still 5]
A block's value is a CSS selector list; the first visible match on each page is measured.
Both pages load at the same time. A page is measured once its network is quiet. A page that never goes quiet
is measured when nothing new has happened for --still seconds (10 while an address has not answered yet). Content
could still come (a 12 s answer does; --still 20 waits for it), so that is never a plain PASS: exit 3, unless you name why
that page may stay busy with --ok busy-ours=reason or busy-reference=reason. An address that never answered can't be named.
Exit 0 = pass, 1 = unnamed mismatches or a block missing on one page, 2 = usage, or a page could not be measured,
3 = the blocks match, but a page was measured before it finished loading.
"""
import argparse
import json
import os
import sys

TOL = 0.10                      # relative, per measure
MEASURES = ("width_pct", "font_px", "height_px")
TOP_TOL_PX = 60                 # above-the-fold position may drift a little
# Seconds. "New" = an address asked for or answered for the first time, or a block that changed.
WAIT = {"still": 5,             # nothing new, and every address has answered at least once (polling)
        "first": 10,            # nothing new, and an address has not answered yet
        "moving": 10,           # no new address, but a block never stands still (animation)
        "missing": 15,          # nothing new, and a block is not on the page yet
        "answer": 30,           # the page itself sent nothing
        "cap": 55,              # measure now, whatever is still loading
        "frozen": 30}           # give up on measuring and the picture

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


NODE = """const {chromium} = require('playwright'); const [url, sels, vw, vh, png, wait] = process.argv.slice(1);
const S = JSON.parse(sels), W = JSON.parse(wait); let t0 = Date.now(); const now = () => (Date.now() - t0) / 1000;
const short = u => u.split(/[?#]/)[0].slice(0, 120), die = m => { console.log(JSON.stringify({error: m})); process.exit(0); };
const measure = %s;
(async () => { const b = await chromium.launch(); const p = await b.newPage({viewport: {width: +vw, height: +vh}});
  const open = new Map(), asked = new Set(), answered = new Set(), broken = []; let news = 0, moved = 0, grew = 0, began = null, was = null, all = false, count = 0, busy = false;
  const key = r => /fetch|xhr/.test(r.resourceType()) ? short(r.url()).replace(/[0-9a-f-]{8,}/gi, '#') : short(r.url());
  const add = (set, k) => { if (!set.has(k)) { set.add(k); news = now(); } };
  const end = r => { open.delete(r); add(answered, key(r)); };
  p.on('request', r => { open.set(r, key(r)); add(asked, key(r)); });
  p.on('requestfinished', end);
  p.on('requestfailed', r => { end(r); const page = r.isNavigationRequest() && r.frame() === p.mainFrame();
    if ((page || /stylesheet|font/.test(r.resourceType())) && !/ERR_ABORTED/.test((r.failure() || {}).errorText)) broken.push(page ? 'the page itself' : short(r.url())); });
  p.on('framenavigated', f => { if (f === p.mainFrame() && began === null) began = now(); });
  t0 = Date.now(); const quiet = p.goto(url, {waitUntil: 'networkidle', timeout: 60000}).then(() => 'quiet', e => ({error: e.message.split('\\n')[0].replace(/^page.goto: /, '').replace(/ at http.*/, '')}));
  // Runs beside the quiet wait, so a page that goes quiet before the limits below is measured exactly when it always was.
  const settled = new Promise(done => { const timer = setInterval(() => { const t = now();
    if (began === null) { if (t > W.answer) done({error: 'no answer after ' + W.answer + ' s'}); return; }
    if (!busy) { busy = true; p.evaluate('[(' + measure + ')(' + sels + '), document.getElementsByTagName("*").length]').then(([m, n]) => {
      const s = JSON.stringify(m); if (s !== was) { was = s; moved = now(); } if (n !== count) { count = n; grew = now(); }
      all = Object.values(m).every(Boolean); }).catch(() => 0).finally(() => { busy = false; }); }
    const first = [...open.values()].some(k => !answered.has(k)), still = t - Math.max(news, moved, began);
    if (t > W.cap || (all ? still > (first ? W.first : W.still) || t - Math.max(news, began) > W.moving : Math.min(still, t - grew) > W.missing)) { clearInterval(timer); done(first ? 'unanswered' : 'polling'); }
  }, 200); });
  const how = await Promise.race([quiet, settled]); if (how.error) die(how.error);
  const notes = [], on = [...open.values()].sort((x, y) => answered.has(x) - answered.has(y))[0] || [...answered].pop();
  if (how !== 'quiet') notes.push('measured after ' + now().toFixed(1) + ' s, before the page went quiet; still busy with ' + on + ' (a slow server? run again with --still 20)');
  if (broken.length) notes.push('the connection broke while loading ' + [...new Set(broken)].slice(0, 3).join(', '));
  setTimeout(() => die('it froze' + (how !== 'quiet' ? ', still busy with ' + on : '')), W.frozen * 1000);
  const m = await p.evaluate(measure, S);
  if (how !== 'quiet' && !await p.evaluate(() => document.body && (window.stop(), 1)))  // stop: a hung font would block the picture
    die('still blank after ' + now().toFixed(1) + ' s, waiting for ' + on);
  await p.screenshot({path: png}); await b.close();
  console.log(JSON.stringify({m, notes, early: how === 'quiet' ? '' : how})); process.exit(0); })().catch(e => die(e.message.split('\\n')[0]));"""


def shoot(url, sels, vw, vh, png):
    """Measure with Node Playwright (installed in the cloud and on the Mac); Python Playwright is not.
    Returns {"m": measures, "notes": [...], "early": "" if the page went quiet, else "polling" or "unanswered"} or {"error": why}."""
    import subprocess
    r = subprocess.run(["node", "-e", NODE % JS, url, json.dumps(sels), str(vw), str(vh), png, json.dumps(WAIT)],
                       capture_output=True, text=True)
    if not r.stdout.strip():
        why = [x for x in r.stderr.splitlines() if "Error" in x] or ["node gave no result"]
        return {"error": why[0].strip()}
    return json.loads(r.stdout.strip().splitlines()[-1])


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
    ap.add_argument("--still", type=float, default=WAIT["still"])
    a = ap.parse_args()
    sels = dict(x.split("=", 1) for x in a.block)
    ok = dict(x.split("=", 1) for x in a.ok)
    vw, vh = map(int, a.viewport.split("x"))
    WAIT.update(still=a.still, first=max(a.still, WAIT["first"]), moving=max(a.still, WAIT["moving"]), missing=max(a.still, WAIT["missing"]))
    os.makedirs(a.out, exist_ok=True)
    po, pr = os.path.join(a.out, "ours.png"), os.path.join(a.out, "reference.png")
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as pool:  # one browser each, so a frozen page cannot block the other
        got = list(pool.map(lambda x: shoot(x[0], sels, vw, vh, x[1]), ((a.ours, po), (a.ref, pr))))
    for url, g in zip((a.ours, a.ref), got):
        if "error" in g:
            print(f"could not measure {url}: {g['error']}")
    if any("error" in g for g in got):
        return 2
    mo, mr = got[0]["m"], got[1]["m"]
    pages = dict(zip(("ours", "reference"), got))
    early = [who for who, g in pages.items() if g["early"] == "unanswered" or (g["early"] and "busy-" + who not in ok)]
    notes = [f"{who}: {n}" for who, g in pages.items() for n in g["notes"]]
    from PIL import Image
    A, B = Image.open(po), Image.open(pr)
    S = Image.new("RGB", (A.width + B.width + 20, max(A.height, B.height)), (255, 255, 255))
    S.paste(A, (0, 0)); S.paste(B, (A.width + 20, 0))
    side = os.path.join(a.out, "side_by_side.png"); S.save(side)
    bad = compare(mo, mr, ok)
    json.dump({"ours": a.ours, "reference": a.ref, "viewport": a.viewport, "ours_m": mo, "reference_m": mr,
               "named_ok": ok, "notes": notes, "mismatches": bad, "passed": not bad and not early, "side_by_side": side},
              open(os.path.join(a.out, "page_compare.json"), "w"), indent=1)
    print(f"{'block':12} {'measure':10} {'ours':>8} {'ref':>8}")
    for k in sels:
        for m in MEASURES + ("top_px",):
            o, r = (mo.get(k) or {}).get(m), (mr.get(k) or {}).get(m)
            flag = "MISMATCH" if any(b[0] == k and b[1] in (m, "present") for b in bad) else ("named: " + ok[k] if k in ok else "")
            print(f"{k:12} {m:10} {o if o is None else round(o, 1)!s:>8} {r if r is None else round(r, 1)!s:>8}  {flag}")
    for n in notes:
        print(f"note: {n}")
    print(f"side by side: {side}")
    if early and not bad:
        print(f"NOT FINISHED: the blocks match, but {' and '.join(early)} had not finished loading. See the note: --still 20 waits longer"
              + "".join(f", --ok busy-{w}=reason names polling" for w in early if pages[w]["early"] == "polling"))
        return 3
    print("PASS" if not bad else f"FAIL {len(bad)} unnamed mismatch(es): fix them or name them with --ok BLOCK=reason")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())

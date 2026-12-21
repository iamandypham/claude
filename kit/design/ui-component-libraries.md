# UI component libraries for page and site builds

Saved 21 Dec 2026 on Andy's ask ("Please save these and use them"). Source: X post by @jackluos3lpo, 21 Dec 2026
(https://x.com/jackluos3lpo/status/2134911869416808690). Its point: don't tell the AI "make it look premium";
hand it the link to the exact component you want. That beats describing the look for half an hour.

## The six

| # | Library | Use it for | License (checked 21 Dec 2026) |
|---|---------|-----------|-------------------------------|
| 1 | React Bits - https://reactbits.dev | Animated text, backgrounds, cursor and hover effects | MIT + Commons Clause (use in our and client sites; don't resell the components) |
| 2 | Aceternity UI - https://ui.aceternity.com | Premium-looking hero sections, cards, glow borders, spotlight, 3D cards | Free components + paid "Pro" set; use free ones only unless Andy buys Pro |
| 3 | Motion Primitives - https://motion-primitives.com | Smooth micro-interactions (text effects, morphing dialogs, tilt, in-view reveals) | Unchecked |
| 4 | Cult UI - https://cult-ui.com | Polished interactive pieces (dynamic island, expandable cards, shimmer buttons) | MIT |
| 5 | Animate UI - https://animate-ui.com | Ready-made animated versions of standard UI (buttons, tabs, accordions, counters) | MIT + Commons Clause |
| 6 | Libraries.dev - https://libraries.dev | A directory of UI libraries and models; the place to browse for more effects | Directory, per-library terms |

All of 1-5 are React + Tailwind (most use Motion/Framer Motion). Copy-paste or shadcn CLI install; no package lock-in.

## How we use them

1. **Prompt with the component link, not adjectives.** In any build prompt (Claude, Codex, the Netlify agent, an
   artifact), name the page section and paste the exact component URL: "Hero: use https://ui.aceternity.com/components/spotlight
   with our headline and brand colours." One link per section.
2. **Where it fits.**
   - Claude artifacts, Netlify sites (e.g. script.businessgrower.com), any React page: use the component as is.
   - GoHighLevel funnel pages (businessgrowr.com): GHL has no React. Port the effect to a plain HTML/CSS/JS custom-code
     block (ask the build for "vanilla HTML + CSS, no React, no build step") and keep it light.
   - Ad statics and reel graphics: use the look as a reference only.
3. **House rules still win.** Brand colours, fonts and contrast pass `design_rules.py`; any design shown or published goes
   through the taste-critic (hook TC1). Callix tracking is checked before any funnel page changes (hook T1).
4. **Conversion first.** One motion effect per section at most. Respect `prefers-reduced-motion`. On a funnel page the
   effect must not slow the first paint, delay the VSL or push the CTA down; check mobile speed before publishing.
   A fancier page is a test, not a win: judge it on bookings and cash, not looks.

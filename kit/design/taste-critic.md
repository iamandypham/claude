# Taste critic: the gate every BG design passes before Andy (or anyone) sees it

Covers ad statics, pages (landing, lead magnet, opt-in, VSL, thank-you, artifacts shown to leads or clients),
graphics (carousels, thumbnails, banners, social posts) and video graphics (titles, overlays, motion ads: score a
still frame and cover the .mp4). Built 14 Dec 2026 from Andy's ad-static critic ("most of these graphics and
designs just suck, compare them deeply to winners") and made required in code the same day after a lead-magnet page
skipped it ("why did you not use taste critic" / "make it in code that we have to use that and its required for
design stuff"). Hook rule TC1 refuses to attach, publish or deploy design output without a passing record from
`.claude/skills/taste-critic/scripts/taste_critic.py`.

## 1. Pick the winner first
A high performer of the same kind: a big name or a proven result (Andy, 24 Dec), never one of ours that has not won.
Looking nice is not a reason. No idea who? Ask Jeremy AI for names, then open them:
- Ad static: a long-running competitor or BG winner (Meta ad library id, or our ad id with its CPBC).
- Page: a live high-converting page in the same job (lead magnet, VSL, application), screenshot at desktop and at
  360 px wide.
- Graphic / video graphic: a top post or reel in the niche (url, views).
Record where it came from (`--source`) and why it is a winner (`--winner`).
Ours needs pictures of the same class: made in Higgsfield (`--graphics`, job ids), or real photos, screenshots or footage.
A winner that is plain words on one flat colour: `--graphics "none: words only"`, measured from both images' pixels. A small face or emoji fails it.

## 2. Render ours as the viewer sees it
- Photo-real ad formats (newspaper, whiteboard, notepad, phone screen, desk, plaque): Higgsfield gpt_image_2_6, 4:5,
  count 2, prompt describes the WINNER's physical object. Small body text generic, never a client name or quote.
- Guarantee and any letter-perfect line: added in code after, Inter Black >= 54 px on 1080 wide (floor 48 px).
- Pages: full-page screenshot at 1440 px and at 360 px wide (Playwright), plus the html it came from (`--covers`).
- Video graphics: a still at the graphic's peak frame, plus the .mp4 (`--covers`).

## 3. Score (winner first, same rubric, 1-5 each)
The independent consultant scores, never the maker (Andy, 24 Dec 2026: "an independent judge ... especially for things
like design"). Why: 38 of the 39 designs their makers had scored tied or beat the winner, 31 on the first try. It
researches the topic before it sees ours (skill consultant, topic design); `taste_critic.py judge RECORD JOB` copies its scores.
1. real: would a viewer take it for a real photo / screenshot / premium live page, not a template or mockup?
2. faithful: same format, density, proof object and focal point as the winner? (Andy: "are they even like the
   winners anymore?")
3. legible: at 360 px wide is the headline readable in one glance? Pages: the mobile shot, no line under 16 px,
   contrast 4.5:1 (design_rules.py D-C1).
4. one_idea: one angle, one proof, one call to action, nothing competing.
5. authority: looks like a high-authority professional brand, subject fully visible, nothing covered or cropped.
6. original: deliberate choices made for this brand, no tell-tale AI or template look (list: kit/consultant/topics.md, design).
   Copying a winner's format is fine; looking like a default template is not.

Hard fails (any one = reject): guarantee under 48 px; a number not in bank.md's cleared figures; any invented quote
or claim, small text included; a misspelt word at full size (AI typos like "buill"); a real newspaper or brand
name; 3M Trading; "you film" / "we script" / "we don't run ads" (we do run ads, Andy 19 Dec); a page with a broken link, a form that does not submit,
or a button off-screen on mobile; a font outside design_rules.py FONTS.

## 4. Gate
- Pass = the consultant says ship, ours totals at least the winner's, and ours scores 4+ on real and legible and 3+ on
  original, no hard fails, attempt 1-3. If Andy saw it and wants it anyway: `owner-ok` with his words and message id.
- Only showing Andy (a file attached to a message): up to 2 points under the winner is fine if the consultant says ship
  and nothing else fails; give both totals in the message. Publishing, sites and ads keep the full bar (Andy, 25 Dec 2026).
- Fail: write the gap into the prompt / layout and regenerate (attempt + 1). After 3 tries drop the concept and say so.
- Then `taste_critic.py sheet` builds winner | ours with scores; Andy sees that sheet, not ours alone.
- Then the copy checks (check_copy.py ad-image on every on-image line), Jeremy for ads (written spec).
- Every Andy correction on a design becomes a rubric line or hard fail here (PR), and a lessons.md row.

## Tools checked 14 Dec
- Higgsfield virality_predictor takes video only, so it does not score statics. Use it on video ads.
- Juice-1 (MagicPath): design-taste model that outputs HTML designs from up to 4 references; not a critic or photo
  renderer; needs Andy's account and spend.

# Making a design that couldn't belong to anyone else

Built 24 Dec 2026 from Anthropic's Opus 5.6 guide ("keeps its work simple unless you ask for more"), its frontend-design skill and
harness write-up, the open Unslop (Damir Sokolovsky, CC BY 4.0) and Hallmark skills, and what designers posted that month.
Removing the AI look is half the job. A clean page that would fit any company is the next template.

1. **Rip from a high performer** (Andy, 24 Dec: "always rip from high performing references no matter what it is, ads sites etc"; big names
   count, a published result isn't needed). Ask Jeremy AI, check the page is live, pick ONE as the base: its section order, first screen and
   length, with our offer, words and pictures. Someone who sees both should spot the match. Then open 5+ real pieces that do this job as pictures, at full and phone size, and one from outside the field.
   For each: the one idea it is built on, and what it left out. Write down type sizes and spacing you measured.
2. **Collect material.** List 10 concrete things from the audience's world: screens they stare at, objects, documents, phrases they
   type, a moment they dread. The design comes from this list, never from "modern" or "premium".
3. **Three directions, one line each:** the idea, what the visitor sees first, why it only fits this subject. They must differ in
   layout and in what the main picture IS, not in colour. At least one should feel risky. If you'd expect the same line for a
   similar company, replace it.
4. **Rough all three** as real first screens with the real headline. Put them side by side with the best reference
   (`page_look.py`), look, pick, and carry the best part of the others over.
5. **Show, don't describe.** The main visual is the thing itself, working if it can: the actual result, a real question to answer, a
   before and after of the visitor's own problem. Draw it properly (SVG, CSS, canvas, or an image tool) with believable detail.
   **Pictures come from Higgsfield, always** (Andy, 24 Dec: "their graphics are much better than ours"): covers, icons, scenes, product
   shots. Code draws only charts and the working parts. How: section Pictures. Label samples as samples. No blank frames, no stock icons standing in for an idea.
   The first screen says one thing: headline, that picture, the action. The action is the loudest thing on it: filled fields and a button in
   the accent colour, not white or outlined. A picture that needs reading time goes under the action on a phone.
6. **Spend the boldness in one place.** One element carries colour, scale and craft. Everything around it is quiet: one text column edge,
   few sizes with big jumps between them, one accent that means something, more space between groups than inside them.
7. **Finish it.** The last section gets the same care as the first screen: its own picture or layout, no run of plain grey text on white.
   Every state works (tap, focus, error, success, slow connection); a preview that sends nothing says so on the success screen, one planned motion at most, reduced motion respected,
   real copy in the audience's words, when and how they get what they asked for, nothing on the page the visitor could act without.
8. **Look again, twice.** Run `page_look.py`, open the full pictures, write the three weakest things you see, fix them. Then remove one thing.

**Length.** Depth and calm both matter. On a phone keep a page near 6 screens (`page_look.py` counts them): fold detail away behind a
tap, show one example instead of three, and cut any section that repeats the first screen.

## Pictures (Higgsfield)

- `balance` first, then `estimate_image_cost`. On 24 Dec: gpt_image_2_6, high, 2k = 2 credits; `auto` = 0.75. Over 40 credits a piece: ask.
- One key picture first, 3 or more different ideas side by side, pick at phone size. Then every other picture takes its job id as
  `image_references` ("use the reference only for its style"), so the set matches.
- Say the object (a softcover book, a printed report, a screen-print poster), the 2 or 3 brand colours as hex, and what is NOT in it. One joke or idea
  per picture that reads in half a second. `background: transparent` for cut-outs.
- A picture of a report, book, app or tool shows the REAL one. Make it first (typeset the pages in code: a wheel, a flow, a decision tree, a filled
  chart, a checklist, each doing a job), then place those pages on a blank booklet or screen from Higgsfield. Never an empty page or a made-up
  cover: it reads as unfinished next to a real book. Loose falling or tumbling people look broken; use an object (a leaking pipe) or standing figures.
- Words: put them in quotes, end with "no other text", then read every letter at full size. Prices, guarantees and labels that change are set in code.
- Real people only: our team or clients who said yes, from real photos. Never an invented face, member, quote or result.
- Give the job ids to `taste_critic.py init --graphics`. Ship as WebP at twice the shown size.

## A free guide and its page (Andy, 25 Dec: "WAY better now save that process")

The steps are fixed. The look is not: "I don't mean the same format btw, copy an optin page winner from Hormozi" (Andy, 25 Dec). Every piece
copies its own named page, chosen for how its visitors arrive. Never start from our last page.

1. **Pick the winner and open it** (Mac mini Chrome when the site refuses the cloud), desktop and phone. Measure its order, headline pattern, fonts, form,
   button, length. A big name can run several opt-ins: take the one whose traffic matches (a comment-keyword reel, an ad, a video link).
2. **Use the client's real guide.** It's the file their opt-in email links to (GoHighLevel custom values `hvco_name_N` and `hvco_drive_link_N`).
   Its pages go in the mock-ups unedited, and the headline promises only what it says. None, or a new one asked for? Make it, from their own material: one idea and one working diagram a page: a map, a flow, a scale, a ladder,
   a decision tree, a dot count, a fill-in card. The same worked numbers run through every page. Include a day it fails, and "yours" boxes.
3. **Shape it for where it's read.** Off a phone link: 540 x 720 pages, words 21 px or more. A letter page is 6 px text on a phone.
   `guide_kit.py pages GUIDE.html` finds cut, overlapping and tiny words, and makes the PDF and the pictures.
4. **Cover for a guide we made, from Higgsfield:** one picture of the idea itself, words set in code. `guide_kit.py spread` puts real pages on a blank booklet.
5. **Build the page on the winner's order,** showing crops of the real guide pages. Every number, quote and photo is the client's own.
   What we can't confirm with the client goes on a short list for the owner, not on the page.
6. **Check it like a visitor:** `page_look.py`, then click through every step with a wrong entry and a right one. A preview says nothing was sent.
7. **Judge:** consultant rounds until "ship", then `taste_critic.py`. Show the owner `guide_kit.py side Winner=.. Ours=.. Today=..`.

## Documents

- Built on a named high performer too: a report, email or script from a big name or with a known result.

- Page one alone lets the reader decide: the answer, how sure, then the ranked actions. As many as fit the period, 7 at most; the rest in a
  "Later" list. Then one table, who does what in which week. Dates live there and nowhere else.
- Each action: what to do, who, hours, the words to send, how to tell it worked, what would prove it wrong.
- Tests a small team can run: one change at a time, or half the clients now and half next month. Never groups that cross.
- Evidence after the actions, one table for one question. Paragraphs of 4 lines at most. Cut every sentence the reader wouldn't miss.
- More than one kind of evidence: your own count, plus a study or data set, plus people talking in other places. A count from one site says so.
- Data you counted ships beside the work. A number from a file the reader can't open says so.

## Scripts (reels, videos, calls)

- Top of the page: what to bring, and the filming order, grouped by set-up. Filmable tomorrow with a phone and one prop. Nothing to print, blur,
  count, look up or get permission for first.
- Each script: the set-up in one line, then one table, a row per beat: seconds, exact words, what we see, text on screen. Then the caption
  and the reply to send.
- Different formats across the set, not a talking head six times: a role play, an angry comment answered, one object that makes the point, a walk.
- Say it out loud. Cut what nobody would say to a friend. The research is why a line is true; a number is spoken only if it is the point.
- Reasons and sources sit in their own file.

House rules win over all of this: brand colours and fonts (`design_rules.py`), the owner's UI rules (short text, no labels above
headlines, no dots or bars between words, no nested borders, one filled button per view), `taste-critic.md` hard fails.
Inter can still have character: weight, width, size jumps and what the letters are doing.

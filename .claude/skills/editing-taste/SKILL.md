---
name: editing-taste
description: Editing taste rules for reels, ads and launch videos (cut-to-cut flow, motion, sound design, launch structure). Use when cutting, reviewing or giving notes on any BG video edit, before render and in the review pass.
---

# Editing taste

Rules, sources and checks: kit/design/editing-taste.md (read it first). 31 rules in 4 groups (pacing and story, motion and visual focus, sound design, launch videos and ads) plus a 7-pass review.

Built 20 Dec 2026 from beegnyc's "teach an AI editor taste" prompt run on his 22 links (Andy's ask). Slite mirror: "SOP: Editing taste skill". BG house rules (claude-editor check_brief.py, design_rules.py, taste-critic) win where they differ.

How to use:
1. Edit first. Then run the review pass one pass at a time: story (sound on), muted, pause and joke, music only, SFX only, cut by cut, launch.
2. After each pass leave timeline notes (marker, what is wrong, rule id, fix) before changing anything you are unsure of. Then fix and run the next pass.
3. In the cut-by-cut pass, look at the last frame of A and first frame of B for every cut and name what pulls the eye into the next shot (motion, shape, eye-line, sound leading). Nothing named = mark it.
4. To study a new reference the same way: scripts/fetch.sh NN VIDEOID CITE_SEC (yt-dlp, run on the Mac; cloud YouTube is bot-blocked), then scripts/analyze.py WORKDIR CITE_SEC (cuts, frames both sides of each cut, loudness, onsets, beats, transcript), scripts/strip.py for a frame strip of one moment. Needs ffmpeg, yt-dlp, librosa, numpy, pillow.
5. When giving Andy notes, cite rule ids (e.g. 3.1 sound leads picture).

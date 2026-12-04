---
name: claude-editor
description: Edit a BG ad video or reel from a brief (Claude edits, a human judges on the BG Creative Review page, every repeatable note becomes a rule). Use for any new cut, recut or variant.
---

# Claude-as-editor

Slite "Claude-as-editor framework" VV0_v7-7j8_ltv and "Rules and lessons learned" pNd6jkZP4XtKih win if they disagree with this file. Andy (or a human editor) judges; nothing is uploaded or posted without Andy's typed go (uploads go through Grokbot). Andy approves the script; copy comes from the messaging bank.

## Make a cut
1. Brief: copy `examples/louis-views-t1_brief.json` (7 fields). Style = one of `styles/` (pick the hook title template with `styles/hook-titles.md`). Clips: `footage-index.csv` (Drive id, names spoken, rule flags; check flags by ear). Every number needs a source; named clients need Andy's OK.
2. Source: `https://drive.usercontent.google.com/download?id=<ID>&export=download&confirm=t`. Never upscale; never alter a screen recording, only add proof on top.
3. Word times: `python3 -I scripts/words.py <16k mono wav> words.json medium.en` (needs faster-whisper).
4. Segments follow the script. Cut where the audio dips, not on Whisper word edges: print the 50 ms RMS around each cut and cut in the lowest window.
5. Render config like `examples/louis-views-t1_v2.json` with `surface` (ad/organic), `template` (T1-T10), `hook_look` (V1-V4), `names_ok`. `python3 scripts/build_cut.py config.json brief.json` refuses a config that breaks a rule (`scripts/check_brief.py` lists them) and renders master + 720p preview. Fonts: Montserrat in ~/.fonts.
6. `python3 scripts/check_render.py <master> --config config.json --words <re-transcribed render words>` must pass. Then look at a frame sheet yourself: captions clear of the face and the bottom 35%; ear-test any added or dropped word; CTA matches the funnel (free training on the next page, never an email opt-in).

## Review page
BG Creative Review https://claude.ai/artifact/DGWHnJjQjhvZSPTn5BNQ36. Upload the preview as an asset (`/_blob/<id>`); add the draft to collection `drafts`, doc_id `<slug>-v<n>`: `{title, version, createdAt, videoUrl, videoAssetId, brief}`. Notes: collection `notes` where draftId == the draft (`{t, check, text, author, rule}`); verdict in `verdicts/<draftId>` (pass/fix/kill).

## Learn
Check each note first and push back with evidence if the check contradicts it. A note that will recur becomes a numbered rule R-1xx in Slite with the why, note id and date; if code can check it, add it to `check_brief.py`/`check_render.py` with a test instead of prose. Write the rule id (or `one-off: <what>`) into the note's `rule` field, render v(n+1), ask again. Log Slite changes in the month's KB Change Log.

Never clone a competitor's ad. Don't run production nonstop: cost per booked call and show rate are the bottleneck, not volume.

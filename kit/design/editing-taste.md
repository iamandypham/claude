# Editing taste rules (read before cutting or reviewing any BG video edit)

How to use:
1. Edit first. Then run the review pass one pass at a time: story (sound on), muted, pause and joke, music only, SFX only, cut by cut, launch.
2. After each pass leave timeline notes (marker, what is wrong, rule id, fix) before changing anything you are unsure of. Then fix and run the next pass.
3. In the cut-by-cut pass, look at the last frame of A and first frame of B for every cut and name what pulls the eye into the next shot (motion, shape, eye-line, sound leading). Nothing named = mark it.
4. To study a new reference the same way: claude-editor/scripts/taste_fetch.sh NN VIDEOID CITE_SEC (yt-dlp, run on the Mac; cloud YouTube is bot-blocked), then taste_analyze.py WORKDIR CITE_SEC (cuts, frames both sides of each cut, loudness, onsets, beats, transcript), taste_strip.py for a frame strip of one moment. Needs ffmpeg, yt-dlp, librosa, numpy, pillow.
5. When giving Andy notes, cite rule ids (e.g. 3.1 sound leads picture).



Built 20 Dec 2026 by running beegnyc's "teach an AI editor taste" prompt (x.com/beegnyc/status/2134363157141582132) on his 22 links: 16 YouTube tutorials + 3 Beech breakdown videos (watched on the Mac mini: cuts, frames both sides of each cut, loudness every 0.1 s, onsets, transcript) and 3 X articles (read in cloud). Andy asked for it on 20 Dec 2026.

Evidence per link: Mac `~/agent/editing-taste-2026-12-20/notes/NN.md` (frames + measurements in `work/NN/`); sources list and notes 17-19 in `/mnt/project-files/content/editing-taste-2026-12-20/`. Slite mirror: "SOP: Editing taste skill".

## BG house rules override these (audit 20 Dec 2026)

These rules came from outside tutorials. Where they clash with BG rules, BG wins:
- **Music and SFX: licensed only.** No music or SFX unless its licence is known (Rules and lessons learned, Slite pNd6jkZP4XtKih; none licensed on BAZOOKA yet). Rules 3.1-3.9 and 4.1 apply only to licensed or our own recorded sound. Until a licensed library exists, use them on voice and room sound (pauses, L-cuts, silence before the hit).
- **Upscaling is allowed** (Andy 20 Dec 2026, 4:37 PM ET: "no we can upscale"; supersedes the old claude-editor "never upscale" rule). Use a face-safe mode on people (4.4).
- **Screen-share proof is never altered**; proof goes on top only. No grade (2.6), texture (4.9), flashes (2.7) or layering (4.4) on a client screen recording.
- **Hooks:** movement in the first half-second, hook title per the hook-titles page, top below 285 px (claude-editor). 4.6 adds to these, it does not replace them.
- **The hook title may not repeat the first spoken line** (Andy 22 Dec 2026). It adds to it: he says "every trader tells me the same thing", the title says "You have a strategy. You don't have a system." `check_brief.py` checks this.
- **No floating titles after the hook** (Andy 22 Dec 2026, on a chip at the top of a plain talking shot: "why would this hook title at the top be here, dogshit"). A label that repeats the spoken line comes off. Fill a dull shot by cropping in until no empty wall shows, or cut to real proof.
- **No blank strips** (Andy 22 Dec 2026: "this frame sucks, random blank space"). Proof fills the frame: the speaker cut out in front of a full-screen chart, not a panel with dead space around it. Look at one still per layout before sending.
- **Cuts at audio dips, 30 ms fades, -14 LUFS, 0.3 s end hold** (claude-editor R-103/R-104/R-105) still apply. Rule 1.3 decides *whether* to keep a pause; R-103 decides *where* the cut goes.
- **No dead air in a short ad** (Andy 10 + 24 Dec 2026: "there's silences, not paced well"). Under 90 s: no pause over 0.3 s, 0.5 s at most held at the end, pauses 10% of the runtime at most. Close them on the voice track first (keep about 0.1 s at each join), then cut the picture to it. `check_render.py` R-106 fails the master; one planned beat = `--beat`.
- **Whole head, centred, true skin colour** (Andy 24 Dec 2026: "the crop of his video kinda sucks", "fix the color grading", "keep stuff centered to hold attention"). Track the head and set the crop per clip: hair and chin in frame, face on the centre line, the same head size across takes, wide and close about 15% apart. Whatever he points at on a chart sits on the centre line too. iPhone HLG goes through a proper HLG to Rec.709 conversion before any grade; match every take to one still. No mirrored or smeared edges.
- **Launch-video rules (4.1-4.4, 4.7) are for client launch videos and longer brand pieces.** Our 20-45 s talking-head ads follow the talking-head-hook style first.
- Numbers below are starting points from what was measured on the Mac, not laws, and were not re-measured in the cloud.

Weak evidence, say so if it matters: 08 (no narration, rule 2.1 partly inferred); 20 gesture cut not seen in the breakdown; 15 dry-attack is the source's takeaway, not the tutorial's demo.

## 1. Pacing and story

**1.1 Compress a routine action into a shot sequence.** Do: 4-6 clips of ~0.5-1 s, each a new angle, each cut mid-motion so the next continues it; keep the same object in view (the mug: grabbed, filled, drunk). Why: 3 s instead of 30, and it hooks. Skip: when the steps must be learned or the action is the point. Check: no routine shot over 3 s without new info; consecutive shots share an object or motion direction. Sources: 01, 02.

**1.2 One shot beats three.** Do: if one shot says it, use one. Why: extra shots dilute the ones that matter. Skip: deliberate rhythm or tension sequences. Check: finish "this shot shows the viewer that ___"; two shots with the same answer, keep the better one. Sources: 04.

**1.3 Cut the pause; put it back when the line changes meaning.** Do: tighten by default, then A/B each tightened line; restore the gap if the emotion changes. Emotion outranks continuity, movement and rhythm. Example measured: "we're going to miss the cutoff", then ~6 s of nothing, one shot running 14.5 s uncut. Skip (keep it cut): pauses that are word-searching, not feeling. Check: A/B with and without the gap. Sources: 04.

**1.4 Set a steady pace, then break it for the punchline.** Do: 3-4 even items, then break at the joke (silent beat, a black card such as "Ummm..." then "Next question", held face, aside). Why: the viewer predicts the tempo; breaking it is the laugh. Skip: serious or instructional moments, fewer than 3 items. Check: a loudness dip of 10 dB+ or a hold right before the payoff. Sources: 03, 02.

**1.5 Win attention back with a surprise, once or twice.** Do: freeze frame with early text, cut to silence, sudden scene change, part of the story. Skip: forced or repeated. Check: 0 breaks in a 60 s+ piece is too few; more than ~3 per minute is too many. Sources: 02, 03.

**1.6 One slow space in a fast edit, then build back.** Do: one held shot or sound drop, then build to the end. Skip: edits under ~15 s. Check: cuts-per-second plot has a clear valley before the final section. Sources: 22, 16, 13.

**1.7 Each beat creates the need for the next.** Do: end each beat on a small problem the next one answers. Skip: reference videos people jump around in. Check: if the beat cards can be shuffled with no loss, the order does no work. Sources: 05.

## 2. Motion and visual focus

**2.1 Cut on motion; keep direction and speed across the cut.** Do: cut mid-move, same screen direction, similar on-screen speed; cutting between places through the same gesture works the same way. Skip: deliberate reveals or hard resets. Check: subject position and pixel speed, last 3 frames of A vs first 3 of B; a jump over ~1/3 frame width with nothing carrying it, or a reversed direction, is a bump. Sources: 02, 01, 08, 22 (20 unverified).

**2.2 Land the action on the beat; cut a little early.** Do: impact on the beat, cut 2-6 frames before it; accent ~1 beat in 4. Why: cutting on every beat is a metronome. Skip: dialogue-led, music with no hits. Check: impact frames within ~1 frame of music onsets. Sources: 02.

**2.3 Move the camera only when motivated: sound, then look, then pan.** Do: a sound 0.3-0.7 s before, eyes move, camera follows; real camera moves over plugin transitions. Skip: energy montages where whips are the rhythm. Check: name what made us look for each move; every transition needs a job (time, world, energy, attention) or becomes a cut. Sources: 06.

**2.4 Match cuts keep the main shape in the same place.** Do: same position and size; fast sequences ~4 frames per image; add rotation and motion blur; start and end on live footage; build it with a guide dot or box. Skip: images that must be read (slower than ~8 frames), shapes that don't match. Check: 50% overlay, centre moves under ~5% of width, size changes under ~15%. Sources: 07, 22.

**2.5 Before/after: same outline, only the change changes.** Do: build the after from the before (pose, size, angle, framing). Skip: when replacement should look obvious. Check: 50% overlay, edges line up except at the change. Sources: 10.

**2.6 Colour aims the eye: mute the rest, lift one hue.** Do: calm desaturated base, raise only the accent; keep grain out of mid-tones. Skip: brand colours that must stay accurate. Check: vectorscope shows one spike; desaturate all but one hue, if it reads better the grade was fighting itself. Sources: 11.

**2.7 Flashes are light, not white frames.** Do: off-white, 0 to 80-90% to 0 over ~3 frames, face shows through; optionally one inverted (Exclusion) frame before it; it must work muted. Skip: calm dialogue; never more than ~3 flashes per second (photosensitive viewers). Check: on the brightest frame the subject is still visible. Sources: 09.

**2.8 Hold the number that matters.** Do: start the counter 1-3 units before the milestone, hit on rollover, near-silence before, hold the final figure 1-1.5 s+. Skip: when the climb is the story. Check: every key number static on screen at least ~1 s. Sources: 22.

## 3. Sound design

**3.1 Sound leads picture.** Do: incoming sound starts 100-450 ms before the cut (L-cut); bridge cuts with one sound. Skip: hard comedic cuts. Check: if sound always starts on or after the cut, move some earlier. Sources: 01, 06, 12, 02.

**3.2 One unbroken sound over several angles of one move.** Do: one sound across 2-3 angles, peak on the peak of the movement. Skip: genuinely separate events. Check: audio must not restart on every cut; SFX peak within a couple of frames of the subject's biggest moment. Sources: 16, 02.

**3.3 A steady pulse under uneven cuts, spaced exactly.** Do: a short muffled click on each cut of a quick sequence, exactly regular. Why: the ear catches a 1-frame error the eye misses. Skip: dialogue, deliberately loose sections. Check: hit intervals; any off by 1 frame+ (33-42 ms) gets fixed. Sources: 14, 12.

**3.4 Drop the music where real sound can carry.** Do: mute music 3-8 s over strong location sound or Foley, bring the next cue back with a build (measured: -27 dB to -6 dB over ~10 s). Skip: bad location audio, short hype montages. Check: find music playing over a strong on-screen sound source and try a music-free gap there; at least one music drop or section change per minute. Sources: 13, 01, 02, 03.

**3.5 Silence before the hit.** Do: 0.5-4 s near-silence before a big moment (measured jumps 12-37 dB). Skip: overuse. Check: a loudness dip in the second before each key moment. Sources: 03, 13, 22, 02.

**3.6 Solo the effects.** Do: mute voice and music; every effect must point at something on screen; add where motion feels dead. Check: name the on-screen event for each effect or cut it. Sources: 12, 16.

**3.7 Sound families have jobs.** Risers build into a moment, whooshes carry motion (start just before, peak at the movement peak), impacts land, clicks snap. Match intensity to the project: airy, neutral whooshes for calm pieces, aggressive ones only for intense ones. Check: every whoosh on visible motion, every impact on a landing, every riser ends on a moment. Sources: 12, 13, 14, 16.

**3.8 Reverb on the tail, not the first hit.** Do: let sounds ending at a cut roll off into reverb; keep the attack dry (send or automated wet after the transient). Skip: deliberate hard stops. Check: no waveform ending at full height (more than 30 dB fall in under 0.1 s); soloed hit not softer than the dry file. Sources: 15.

**3.9 Make a demo change audible and visible.** Do: hold the before state 2-3 s, then show the after. Check: the meter shows the difference (example: -14 dB "too loud", then -24 to -31 dB). Sources: 05.

## 4. Launch videos and ads

**4.1 Audio bed first, footage second.** Cut the song to its highlights (intro, level-up, the crazier section, outro) to fit the length (~50-60 s), add SFX and temp VO, adjust the script to it, share the audio bed with the client, then fill footage. Skip: talk-led pieces. Check: locked audio bed with marked sections before the first picture edit; music changes line up with story beats. Sources: 20, 22, 01, 13.

**4.2 One anchor variable.** Build around one thing with pull (song, voice effect, look) plus 2-3 through-lines start to end. Check: you can name them. Sources: 20, 22.

**4.3 Far more footage than needed; watch it all; choose hard.** Build a footage bank (archive, VAs, generated); with AI footage, curation is the craft. Selects area at the end of the timeline. Check: every clip reviewed before cutting; each AI shot survives next to real footage. Sources: 20, 21, 22.

**4.4 Hide AI shots inside real ones and layer them.** Sandwich between real footage; zooms, film burns, grain (Overlay), SFX; restyle real clips (start frame restyled, then video-to-video) over generating from scratch. Upscale people with a face-safe mode. Check: no AI shot first or alone over ~2 s without a texture layer; no warped faces. Sources: 20, 21, 22, 18.

**4.5 Graphics on their own layer.** Prices, stats, names, logos, UI, lower-thirds are editable layers, never baked into footage. Check: every number, name and logo is an editable layer. Sources: 21.

**4.6 A hook anyone understands from second one.** Simple, no jargon, works muted. Use AI for scenes you couldn't shoot (fire, explosions, impossible places), not two people at a table. Check: first 3 s muted, would a stranger know what this is? Sources: 21, 05, 02.

**4.7 Outside notes at each stage.** Send the audio bed and first cut to someone with a good eye: "what actually sucks?" Check: dated notes at both stages. Sources: 20, 22.

**4.8 Open on the chore, then show the exact control that ends it.** First shot is the task the buyer wants gone, in their world; then the one real screen, button or step that removes it. Simple words, technical terms only the buyer uses. Skip: brand pieces with no single product action. Check: real UI or action (not a description) ends the chore within the first third; a non-buyer could follow every sentence. Sources: 17.

**4.9 Texture only where it stays legible.** Try a physical treatment (print and rescan, paper, archive grain) on screenshots and quotes against the clean version; keep what reads at phone size. Give AI shots the same grain and frame rate as real footage. Skip: prices and offers, keep those clean. Check: 1 s at phone size, key words read. Sources: 18.

**4.10 Bring an earlier shot back, wider.** Reuse a shot with more context to show what changed. Check: a repeated shot must show something its first use didn't. Sources: 19.

**4.11 Restraint: edit for the first-time viewer, not other editors.** Step away, rewatch cold, show a non-editor. Check: "First time watching, does it make sense, would I keep watching?" Sources: 18, 19.

## Review pass (improve pass by pass, leave notes)

One pass at a time. After each, leave timeline notes (marker + what is wrong, which rule, suggested fix) instead of silently changing what you're unsure about. Then fix and run the next pass.

1. Story pass (sound on): 1.2, 1.7, 1.6.
2. Muted pass: 4.6, 2.1, 2.4, 2.5, 2.7, 2.8, 2.6.
3. Pause and joke pass: 1.3, 1.4.
4. Music-only pass: 2.2, 3.4, 3.8.
5. SFX-only pass: 3.6, 3.2, 3.7, 3.3.
6. Cut-by-cut pass: last frame of A vs first frame of B for every cut; what pulls us into the next shot (motion, shape, eye-line, sound leading 3.1)? Nothing, mark it.
7. Launch pass: 4.5, 4.4, 4.2, 4.7, 4.8, 4.11.

Automatable for a render-check script (not yet wired into `claude-editor/scripts/check_render.py`): scene-detect cut list (threshold ~0.28); nearest sound onset and beat per cut; loudness every 0.1 s for dips before hits, music drops and hard stops (30 dB+ fall in under 0.1 s); hit intervals in rhythmic sections (flag 1 frame+ off); frames 2 either side of each cut for overlay; muted first-3-seconds contact sheet; how long the last on-screen number stays static.

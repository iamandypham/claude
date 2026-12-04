# Hook titles: the only styles we use (Andy, 10 Nov 2026: "only use these styles")

Patterns from @therealbrianmark, rewritten for trading Discord owners; never reuse his lines. Every talking-head video gets one. `check_brief.py` enforces length, emoji, caps, position and the ad limits (banner "For ...", no T1/T8, no $ on ads). What it can't check:
- A number in a title must be a sourced BG number that is also spoken. "$20M+" is fine; never invent client figures.
- `hook_end`: single-shot selfie/desk take = "full"; multi-scene = the second of the first cut away.
- Optional bracket sub-line (`hook_sub`): "(Full Blueprint)", "(Step by Step)". Title Case for T4, sentence case otherwise.

## Templates (config `template`)

| ID | Template | His pattern (paraphrased) | Our example |
|---|---|---|---|
| T1 Money proof | [Who] [did / does] [real $ result] 🤯 | role + monthly income + 🤯 | "Trading Discord owner hits [sourced $]/month 🤯" (organic only, needs a proof-library source) |
| T2 Dead | [Common thing] is DEAD ☠️❌ | platform is dead | "Free Discord links are DEAD ☠️❌" |
| T3 Worst | The WORST [thing] [of all time / you can make] ❌ | worst sale of all time | "The WORST way to grow your Discord ❌" |
| T4 Numbered | [N] [Things] to [Result] 🔥 + list builds on screen as spoken | N hooks / ways / formats | "5 Numbers to Know Before You Scale Your Discord 🔥" |
| T5 Blueprint | How to build a [result] [thing] + "(Full Blueprint)" | how to build a 1M business | "How we did $20M+ for trading Discords (Full Blueprint)" |
| T6 Broke vs Rich | Broke [role] ❌ / Rich [role] ✅ (split labels, numbers or behaviour under each) | broke vs rich coach / salesman | "Broke trading educator ❌ / Rich trading educator ✅" |
| T7 POV / be like | POV: [avatar moment] or [Avatar] be like... | POV business owners; entrepreneurs be like | "POV: I run your Discord's funnel for 30 days" |
| T8 Confession | I/we [real $ result] and this is the most [feeling] part of [topic]... | made X last month, most messed-up part | "We've done $20M+ for trading Discords and this is why most launches flop..." |
| T9 Objection | Overcoming [X] Objection 🔥 + line 2 the exact objection in quotes | sales objection + "Can I get a discount?" | "Overcoming the Price Objection 🔥 / "I can't afford your mentorship"" |
| T10 Quote setup | "[What people say to you]" + line 2 "My [reality]:" | "you're so good at AI" / My prompts: | ""Your Discord must run itself"" / "My funnel:" |

Pick the template from the script's first line: a list -> T4; a how-to/system -> T5; a contrarian take -> T2 or T3; a comparison -> T6; a story or confession -> T8; an objection -> T9; a skit -> T7 or T10. Write 3 titles per script (three templates), and the A/B arms decide.

## Looks (config `hook_look`)
V1 black on white rounded boxes (T1, T5, T9, T10). V2 plain bold white, soft shadow (T2, T3, T7, T8). V3 white with thick outline, list builds on the left (T4). V4 tall condensed caps, `*word*` yellow (cinematic/B-roll openers). libass draws no colour emoji: add it in Instagram's text tool or as a PNG overlay, and check the render.

Evidence: our 28 Oct study of 3,348 reels found no text formula beats chance; the one cue that helped is a real money figure or result in line one (T1, T5, T8). These templates are Andy's style call; booked calls judge them, not views.

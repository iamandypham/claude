# Inventory: agent-facing text in iamandypham/claude (base a284039, 4 Dec 2026)

No AGENTS.md, CLAUDE.md, .cursor/rules or architecture/spec docs existed. Agent text = 4 skills + 5 style pages + footage index + README.

| file | bytes before | after | restates code/data (deleted) | mechanically enforceable (now code) | judgment (kept, concise) |
|---|---|---|---|---|---|
| claude-editor/SKILL.md | 5,357 | 2,880 | build_cut.py internals (fades, caption groups, loudnorm, codec, hook keys) | 7 brief fields; hook top >= 285 px (R-101); tail >= 0.3 s (R-104); -14 LUFS (R-105); 1080x1920 h264 High bt709; no upscale; cuts at audio dips + no <60 ms words (R-103); ad rules 1, 2, 3, 4, 5, 7 -> check_brief.py / check_render.py; build_cut now refuses a bad config | roles/approvals; download URL; segment choice; frame-sheet eyeball; CTA matches funnel; review-page API; learn loop |
| styles/hook-titles.md | 7,235 | 3,385 | section 7 (build_cut keys), section 5 superseded list (history, lives in Slite) | rules 2, 3, 4, 8 + ad section 4 (no T1/T8, no $, banner "For") -> check_brief.py | 10 templates + picking; looks; sourced numbers; hook_end choice |
| styles/talking-head-hook.md | 1,368 | 580 | - | 6 of 10 checklist items (title rules, rule 1/2/3/4/5, R-104 hold) | movement in 0.5 s, caption heights, softeners, end on CTA verb |
| styles/motion-text-ad.md | 528 | 448 | "Self-check section 4 passes" | - | 4 items kept |
| styles/screen-share-proof.md | 677 | 568 | same | - | kept |
| styles/vsl-cutdown.md | 652 | 439 | same | "no per-month figure in first 5 s" (check_brief) | kept |
| footage-index.md | 11,649 | 9,383 (CSV data) | the whole table is data generated from transcripts.json -> footage-index.csv | flags are keyword hits (code-like) | - |
| long-task/SKILL.md | 3,185 | 1,369 | most of it restates the project instructions "Long tasks" (always in context) | checks.md table + verdicts + evidence, progress.md 7 labels -> taskfiles.py init/lint | reviewer brief; read progress.md first; retry check |
| flywheel/SKILL.md | 6,333 | 2,409 | | row format, cause/class/area/status enums, repeat must name old row, eval fields, blind Task-only extraction -> lessons.py | survive-this-thread call; repeat -> propose durable change; who may write what; blind eval runner; scoreboard question |
| dream/SKILL.md | 6,433 | 2,989 | | | whole procedure is judgment; STALE facts fixed: memory path /tmp/claude/memory/team/silo (now memory tools), list_thread_sessions/fetch_thread (now list_threads/read_thread), Oct KB log id |
| README.md | 438 | 438 | | | human-facing, kept |
| .claude/settings.json hook matcher | - | - | | BUG: matched 4 retired tool names and missed request_decision, edit_message, update_progress_checklist -> fixed + lint_repo.py check | |
| committed __pycache__ | - | removed | | lint_repo.py + .gitignore | |
| NEW CLAUDE.md | 0 | 658 | | | map of commands; "rules go in code" |

Prose total (excl. footage data and README): 32,206 B -> 15,725 B (-51%).

## Measured: the prose formats were not followed
Run against existing project files on 4 Dec (lint scripts in the PR):
- lessons.md: 169 of 173 rows break the 10-column spec in the flywheel skill.
- evals: 16 of 42 F-*.md files miss a required field (Task/Expected/Pass rule...).
- long-task: 56 of 68 task folders fail checks.md/progress.md lint (most: progress.md missing Open issues / Failed attempts / Decisions; 26 rows with non pass/fail/open verdicts).

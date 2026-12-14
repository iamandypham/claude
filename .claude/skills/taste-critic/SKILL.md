---
name: taste-critic
description: Required before showing or publishing any design - ad static, page, graphic or video graphic. Score a winning reference and ours, pass the bar, build the side-by-side sheet. Hook TC1 blocks without it.
---

# Taste critic

Rubric, hard fails and how to render: kit/design/taste-critic.md (read it first).

1. Get the winner image and render ours (pages: desktop + 360 px shots; video: a still).
2. `python3 .claude/skills/taste-critic/scripts/taste_critic.py init OURS --kind page --reference WINNER --source URL --mobile SHOT --covers index.html --target SLUG`
3. Fill scores (winner first), hard_fails, gaps in the record; `check RECORD` until it passes (3 tries max).
4. `sheet RECORD`; show Andy the sheet. Edit after scoring = re-score.

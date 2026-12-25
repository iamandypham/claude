---
name: taste-critic
description: Build and judge any design - ad static, page, graphic or video graphic. Required before showing or publishing one. Side-by-side roughs, a page check, then an independent judge scores the winner and ours. Hook TC1 blocks without it.
---

Making: kit/design/making.md first; pictures from Higgsfield. Pages: `scripts/page_look.py ROUGH1 ROUGH2 ROUGH3` compares roughs, finds breaks and AI looks; rerun on the final page.

Judging: kit/design/taste-critic.md. `scripts/taste_critic.py`: `init` with the winner, our render and `--graphics` (page: also 360 px), then the consultant skill (`reveal --winner`), `judge RECORD JOB`, `check` (3 tries), `sheet`. Show Andy the sheet. Never score your own.

Free guide, opt-in page: `scripts/guide_kit.py`.

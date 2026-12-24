---
name: taste-critic
description: Build and judge any design - ad static, page, graphic or video graphic. Required before showing or publishing one. Rough versions side by side, a page check, then an independent judge scores a winning reference and ours. Hook TC1 blocks without it.
---

Making: kit/design/making.md first; pictures from Higgsfield. Pages: `scripts/page_look.py ROUGH1 ROUGH2 ROUGH3` compares roughs, finds what breaks or looks AI-made; rerun on the finished page.

Judging: kit/design/taste-critic.md. `scripts/taste_critic.py` (run bare for usage): `init` with the winner, our render and `--graphics` (page: also 360 px), then the consultant skill (`reveal --winner`), `judge RECORD JOB`, `check` (3 tries), `sheet`. Show Andy the sheet. Never score your own.

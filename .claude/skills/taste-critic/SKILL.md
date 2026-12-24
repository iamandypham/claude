---
name: taste-critic
description: Build and judge any design - ad static, page, graphic or video graphic. Required before showing or publishing one. Rough versions side by side, a page check, then an independent judge scores a winning reference and ours. Hook TC1 blocks without it.
---

Making it: kit/design/making.md first. Pages: `scripts/page_look.py ROUGH1 ROUGH2 ROUGH3` shows the roughs side by side and finds what breaks and what looks AI-made; run it again on the finished page.

Judging it: kit/design/taste-critic.md. `scripts/taste_critic.py` (no arguments = usage): `init` with the winner and our render (page: also 360 px), then the consultant skill (`reveal --winner`), `judge RECORD JOB`, `check` (3 tries), `sheet`. Show Andy the sheet. Never score your own work.

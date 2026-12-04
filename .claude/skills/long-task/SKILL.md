---
name: long-task
description: Set up and run a long or live-system task in the BG project - checks.md acceptance table, progress.md handoff, high-effort read-only reviewer, retry check.
---

# Long task

The rule is in the project instructions ("Long tasks"). This skill is the tooling.

1. Folder `/mnt/project-files/<area>/<task>/` (reuse the area's folder). If progress.md exists, read it and open every file it names before trusting its status.
2. `python3 .claude/skills/long-task/scripts/taskfiles.py init <dir> --task "<Andy's outcome>" --check "<requirement in Andy's words>" ...` (never overwrites).
3. Each stage: back up first and record the backup/version id, do one bounded step, put the evidence in checks.md, update progress.md. Before retrying an external write, check whether the first attempt landed.
4. `taskfiles.py lint <dir>` must pass before any reply that calls the task done.
5. Reviewer (Opus 5.5, high, read-only tools) gets output paths, checks.md and sources, not your notes:

> Review this task's outputs against checks.md: <paths>. Open each output and source yourself; do not trust the builder's notes. For each row set verdict, the evidence you opened, and the correction needed. Return the table. Edit nothing. Do not call mcp__hearthbot__ tools.

Apply fixes yourself, rerun the affected checks. The reply names the review method.

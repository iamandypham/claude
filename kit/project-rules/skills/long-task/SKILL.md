---
name: long-task
description: Set up and run a long or live-system task - checks.md acceptance table, progress.md handoff, read-only reviewer, retry check.
---

# Long task

Use for any task that changes a live system or takes more than one sitting. Quick questions skip it.

1. Folder `/mnt/project-files/<area>/<task>/` (reuse the area's folder). If progress.md exists, read it and open every file it names before trusting its status.
2. `python3 .claude/skills/long-task/scripts/taskfiles.py init <dir> --task "<owner's outcome>" --check "<requirement in the owner's words>" ...` (never overwrites).
3. Each stage: back up first and record the backup/version id, do one bounded step, put the evidence in checks.md, update progress.md. Before retrying an external write, check whether the first attempt landed.
4. `taskfiles.py lint <dir>` must pass before any reply that calls the task done.
5. Live-system changes get a reviewer helper (strongest model, high effort, read-only tools). It gets output paths, checks.md and sources, not your notes:

> Review this task's outputs against checks.md: <paths>. Open each output and source yourself; do not trust the builder's notes. For each row set verdict, the evidence you opened, and the correction needed. Return the table. Edit nothing.

Docs and copy get a separate review pass instead. Apply fixes yourself, rerun the affected checks. The reply names the review method.

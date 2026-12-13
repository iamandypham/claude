---
name: flywheel
description: Self-improving loop - log every correction from the owner as a lessons row, spot repeats, turn repeats into evals and durable changes (memory, skill, instruction or a check in code).
---

# Flywheel

Files: `/mnt/project-files/meta/flywheel/lessons.md` (one row per correction), `meta/flywheel/evals/F-NNN.md` (failure library), `meta/flywheel/scoreboard.md` (weekly).

1. When the owner corrects you: fix it, then in the same turn add a row:
   `python3 .claude/skills/flywheel/scripts/lessons.py add <lessons.md> --date YYYY-MM-DD --thread <id> --wrong "<what was wrong>" --words "<owner's words / msg id>" --cause <cause> --class reusable|enforceable --change "<smallest durable change>" --area <kebab-area>`
   Task-only fixes stay in the task's progress.md.
2. Before adding, look for the same mistake: `lessons.py repeats <lessons.md> --cause <cause> --topic "<words>"`. If it is a repeat, stop fixing outputs: propose the durable change (prefer a check in code) and add an eval (`# F-NNN`, Source, Task, Bad output, Expected, Pass rule).
3. `lessons.py lint` and `lessons.py eval-lint <evals dir>` must pass.
4. Archive reports say "Lessons: <n> logged" or "Lessons: none".
5. Claude proposes, the owner picks. The weekly dream run turns lessons into numbered proposals (dream skill).

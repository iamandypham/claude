---
name: flywheel
description: Self-improving loop for the BG project - when Andy corrects a thread, log the lesson, classify it, promote repeats into memory/skills/rules/checks, and keep a failure library that proves fixes hold.
---

# Flywheel: every correction makes the next run better

Files: `/mnt/project-files/meta/flywheel/` (lessons.md, evals/F-NNN.md, evals/runs/, scoreboard.md). Tool: `python3 .claude/skills/flywheel/scripts/lessons.py` (add, repeats, lint, eval-lint, eval-tasks). It enforces the row and eval formats; never hand-write a row.

## When Andy corrects you
Fix the output first. Then ask: should this lesson survive this thread?
- No (true only for this task, e.g. "use this file for this ad"): it goes in the task's progress.md, not lessons.md.
- Yes: `lessons.py repeats <lessons.md> --cause <cause> --topic "<words>"` first. Then `lessons.py add ...` with class `reusable` (memory, skill or instruction wording) or `enforceable` (code can check it: hook, lint, n8n check, eval).
- A repeat (`--repeat-of <date>`): stop fixing outputs. Propose the smallest durable change in one line to Andy (exact text, where it goes), preferring code over prose, and add an eval. You may write it yourself only in a memory topic file your thread created; MEMORY.md, project instructions, skills, hooks, n8n checks and settings wait for Andy's pick.
- Also log when Andy explains the same procedure twice (weak-skill) or a permission/tool limit blocked work.
- A reviewer catch counts when Andy would have caught it. Wording preferences on one draft don't.
- Content areas (`content-*`): also add the rule to its Content Systems page in Slite (index 40ZNnwYJDfZCCg) and log it.

## Failure library
One `evals/F-NNN.md` per real failure with a source (no lead PII). Run it weekly and after a change to MEMORY.md, a skill or the instructions: `lessons.py eval-tasks <evals>` gives the blind task list; a Sonnet helper answers as a fresh thread without reading the flywheel or dreaming folders; you grade against each Pass rule and write `evals/runs/<date>.md`. A failing eval becomes a lesson, never a looser pass rule. A pass shows memory can recall the fix, not how a busy thread behaves: say so.

## Scoreboard (Sunday run)
Is Andy correcting less, and are old failures staying fixed? If not, say "automation, not a flywheel".

Archive reports carry "Lessons: <n> logged" or "Lessons: none".

# Claude Code config for BusinessGrowR (skills, hooks, MCP)

- `sh tools/check.sh` must pass before every commit (CI runs it). A rule code can check goes in a lint or test with the rule's id, not in prose.
- Skills: `.claude/skills/<name>/` with SKILL.md and `scripts/`. Every script prints its usage when run with no arguments.
- Video cuts: `claude-editor/scripts/build_cut.py config.json brief.json` refuses configs that break the house rules (`check_brief.py`); `check_render.py` self-checks a master.
- Long tasks: `long-task/scripts/taskfiles.py init|lint <dir>`. Lessons and evals: `flywheel/scripts/lessons.py add|repeats|lint|eval-lint|eval-tasks`.

# Claude Code config for BusinessGrowR (skills, hooks, MCP)

- `sh tools/check.sh` must pass before every commit (CI runs it). A rule code can check goes in a lint or test with the rule's id, not in prose.
- Tools live in `.claude/skills/<name>/scripts/`. Every script prints its usage when run with no arguments.
- Video cuts: `claude-editor/scripts/build_cut.py config.json brief.json` refuses configs that break the house rules (`check_brief.py`); `check_render.py` self-checks a master.
- Long tasks: `long-task/scripts/taskfiles.py init|lint <dir>`. Lessons and evals: `flywheel/scripts/lessons.py add|repeats|lint|eval-lint|eval-tasks`.
- House rules in code: `house-rules/scripts/` (outreach exclusions, copy checks via `check_copy.py`, CPBC/show-rate math, ET times). Every past fix with deterministic logic has a property test (Hypothesis) in `tests/property/`; n8n Code nodes are copied to `tests/fixtures/n8n/<id>.json` and run there. Map: `tests/property/COVERAGE.md`.
- Video breakdowns (REA tools: rea-video, videomd, capsule-cinema, rea-agents, rea-toon): `sh .claude/skills/rea-tools/scripts/setup_rea.sh install` first; the Mac mini has them under `~/agent/tools/rea`. Remake generation is billed: `--dry-run` only without Andy's go.

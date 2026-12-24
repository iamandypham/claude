# Claude Code config for BusinessGrowR (skills, hooks, MCP)

- `sh tools/check.sh` must pass before every commit (CI runs it). A rule code can check goes in a lint or test with the rule's id, not in prose.
- Your own PR here (work Andy asked for, check.sh + CI green): squash-merge it and report "merged"; don't ask Andy to merge (Andy 9 + 11 Dec). Only PRs that change a live system or that he asked to review wait.
- Tools live in `.claude/skills/<name>/scripts/`. Every script prints usage when run with no arguments.
- Video cuts: `claude-editor/scripts/build_cut.py config.json brief.json` refuses configs that break the house rules (`check_brief.py`); `check_render.py` self-checks a master; taste: `kit/design/editing-taste.md`. Fonts, contrast, design: `design_rules.py` (`install` fetches the licensed fonts; texts in `kit/design/`). Reference copies: `ref_compare.py`/`page_compare.py` first.
- Long tasks: `long-task/scripts/taskfiles.py init|lint <dir>`. Lessons and evals: `flywheel/scripts/lessons.py add|repeats|lint|eval-lint|eval-tasks`.
- House rules in code: `house-rules/scripts/` (outreach exclusions, copy checks via `check_copy.py`, CPBC/show-rate math, ET times). Every past fix has a property test in `tests/property/`; n8n Code nodes run from `tests/fixtures/n8n/<id>.json`. Map: `tests/property/COVERAGE.md`.
- Everything we make is ripped from a high performer (big name or proven result), named with `--winner`. Anything people will read, see or act on: skill `research` (opens and counts sources, social included), then for looks `taste-critic` (`kit/design/making.md`, `page_look.py`).
- Video breakdowns (REA tools): `sh .claude/skills/rea-tools/scripts/setup_rea.sh install` first; Mac mini: `~/agent/tools/rea`. Remakes are billed: `--dry-run` only without Andy's go.
- Rules hooks: `.claude/hooks/project_rules.py` (rule ids: its docstring); PF1 `plan_first.py`; RD1 `read_first.py`. Hooks load only from user settings: the setup script links `~/.claude/settings.json` to this repo's `.claude/settings.json`.

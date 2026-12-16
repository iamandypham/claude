# Claude Code config for BusinessGrowR (skills, hooks, MCP)

- `sh tools/check.sh` must pass before every commit (CI runs it). A rule code can check goes in a lint or test with the rule's id, not in prose.
- Your own PR here (work Andy asked for, check.sh + CI green): squash-merge it yourself and report "merged"; don't ask Andy to merge (Andy 9 + 11 Dec). Only PRs that change a live system or that he asked to review wait.
- Tools live in `.claude/skills/<name>/scripts/`. Every script prints its usage when run with no arguments.
- Video cuts: `claude-editor/scripts/build_cut.py config.json brief.json` refuses configs that break the house rules (`check_brief.py`); `check_render.py` self-checks a master. Fonts, contrast, design: `design_rules.py` (`install` fetches the licensed fonts; texts in `kit/design/`). Copy of a reference: `ref_compare.py` / `page_compare.py` before Andy sees it.
- Long tasks: `long-task/scripts/taskfiles.py init|lint <dir>`. Lessons and evals: `flywheel/scripts/lessons.py add|repeats|lint|eval-lint|eval-tasks`.
- House rules in code: `house-rules/scripts/` (outreach exclusions, copy checks via `check_copy.py`, CPBC/show-rate math, ET times). Every past fix with deterministic logic has a property test (Hypothesis) in `tests/property/`; n8n Code nodes are copied to `tests/fixtures/n8n/<id>.json` and run there. Map: `tests/property/COVERAGE.md`.
- Video breakdowns (REA tools: rea-video, videomd, capsule-cinema, rea-agents, rea-toon): `sh .claude/skills/rea-tools/scripts/setup_rea.sh install` first; the Mac mini has them under `~/agent/tools/rea`. Remake generation is billed: `--dry-run` only without Andy's go.
- Rules hooks: `.claude/hooks/project_rules.py` (rule ids P2 P2b P3 P5 K1-K5 A1 C1 M1 T1 D1 S1 R1 H1 H1c H2 H3 H4 H5 H6 H7 H8 H9 W1-W3 W1b W1c AK1 SC1 DC1 TC1 CL1; each explained in its docstring). Hooks only load from user settings here: the environment setup script links `~/.claude/settings.json` to this repo's `.claude/settings.json`.

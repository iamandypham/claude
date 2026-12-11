# Claude Code config for BusinessGrowR (skills, hooks, MCP)

- `sh tools/check.sh` must pass before every commit (CI runs it). A rule code can check goes in a lint or test with the rule's id, not in prose.
- Your own PR here (work Andy asked for, check.sh + CI green): squash-merge it yourself and report "merged"; don't ask Andy to merge (Andy 9 Dec + 11 Dec "Why wouldn't you merge it yourself?"). Only PRs that change a live system or that he asked to review wait.
- Tools live in `.claude/skills/<name>/scripts/`. Every script prints its usage when run with no arguments.
- Video cuts: `claude-editor/scripts/build_cut.py config.json brief.json` refuses configs that break the house rules (`check_brief.py`); `check_render.py` self-checks a master.
- Long tasks: `long-task/scripts/taskfiles.py init|lint <dir>`. Lessons and evals: `flywheel/scripts/lessons.py add|repeats|lint|eval-lint|eval-tasks`.
- House rules in code: `house-rules/scripts/` (outreach exclusions, copy checks via `check_copy.py`, CPBC/show-rate math, ET times). Every past fix with deterministic logic has a property test (Hypothesis) in `tests/property/`; n8n Code nodes are copied to `tests/fixtures/n8n/<id>.json` and run there. Map: `tests/property/COVERAGE.md`.
- Video breakdowns (REA tools: rea-video, videomd, capsule-cinema, rea-agents, rea-toon): `sh .claude/skills/rea-tools/scripts/setup_rea.sh install` first; the Mac mini has them under `~/agent/tools/rea`. Remake generation is billed: `--dry-run` only without Andy's go.
- Rules hooks: `.claude/hooks/project_rules.py` (P2 send_later, P3 create_trigger, P5 archive report, K1 KB log row, A1 outbound sends, C1 commit, K2 negative claims need a named check, K3 Slite create-note needs an index read or search first). Hooks only load from user settings here: the environment setup script links `~/.claude/settings.json` to this repo's `.claude/settings.json` (project-level hooks don't fire in cloud threads, checked 9 Dec).

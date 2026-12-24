# claude

Claude Code project config for BusinessGrowR: rules in code, skills, and the tests that keep them true.

| Where | What |
| --- | --- |
| `CLAUDE.md` | What every agent reads first. `AGENTS.md` is the same file for agents that look for that name. |
| `.claude/hooks/` | Rules that can't be skipped: plan first (`plan_first.py`), house rules (`project_rules.py`), read first, weekday check. |
| `.claude/skills/` | `research` finds, opens and counts sources. `taste-critic` builds and judges designs. `consultant` is the independent judge. `long-task`, `dream` and `flywheel` run and improve the work. `claude-editor` cuts video. `house-rules` holds the math, copy and outreach checks. `rea-tools` breaks down other people's ads. |
| `kit/design/` | How to make a design (`making.md`), how it is judged (`taste-critic.md`), type, contrast and color. |
| `kit/project-rules/` | The same rules packed for another repo or project (`install.sh`). |
| `evals/` | Tests that decided what text stays. Read the newest before adding prose. |
| `tests/`, `tools/check.sh` | Every enforced rule. `sh tools/check.sh` runs all of it; CI runs it on each push. |

Every script prints its usage when run with no arguments.

## Setup

- `pip install -r tests/requirements.txt && npm install --prefix tests`, then `sh tools/check.sh`.
- `.mcp.json`: Apify's hosted MCP, only the `apify/instagram-scraper` actor. It reads `APIFY_TOKEN` from the environment
  (cloud environment settings; never commit it).

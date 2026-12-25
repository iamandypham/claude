# Project rules kit

Reusable project-management rules for Claude projects: paste-ready instructions plus hooks and skills that make the rules impossible to skip. Extracted from a working project in Dec 2026, with its names, ids and clients stripped.

| File | What it is |
|---|---|
| `INSTRUCTIONS.md` | Paste-ready project instructions. Replace each `<...>`. |
| `hooks/pm_rules.py` | PreToolUse hook. Blocks a tool call that breaks a rule and says what to do instead (rules P2 P2b P3 P5 K1 K2 K3 A1 C1 D1 W1 W2, plus your own gates G* and banned phrases B*). Its own bugs don't block, but it says it crashed. |
| `hooks/pm_rules.json` | Per-project settings: owner name, knowledge-base tools, outbound-message tools, gates, banned phrases. |
| `.claude/hooks/weekday_check.py` (repo root, copied by `install.sh` with `crash.py`) | Blocks a thread message whose weekday doesn't match its date ("Mon 13 Oct" when it's a Tuesday). Time zone: `PM_TZ` env, default America/New_York. |
| `.claude/hooks/plan_first.py` (repo root, copied by `install.sh`) | Rule PF1: every task shows a full plan (what it researches, creative angles, references, steps) before the first change, then carries on without waiting. Rule HO1: finished work passes the source check before it is handed over (needs `Stop` in settings.json). |
| `.claude/hooks/session_log.py` (repo root, copied by `install.sh`) | Keeps a log of the session for `pm_rules.py`, because some cloud sessions write no messages to the transcript the hook reads. |
| `.claude/skills/research` (repo root, copied by `install.sh`) | Finds, opens and counts sources; HO1 runs its `check`. |
| `hooks/test_pm_rules.py` | Tests for the hook. |
| `.claude/skills/long-task` (repo root, copied by `install.sh`) | checks.md / progress.md for live-system or multi-sitting tasks (`taskfiles.py init|lint`). |
| `skills/flywheel` (`lessons.py` from the repo root, copied by `install.sh`) | Lessons log and eval library for corrections (`lessons.py add|repeats|lint|eval-lint|eval-tasks`). |
| `skills/dream` | Weekly review that turns lessons into proposals. |
| `tools/check.sh` | Commit gate the C1 rule runs. Add a line per test. |
| `settings.json` | The hook wiring for `.claude/settings.json`. |

## Install in another project

1. Attach a GitHub repo to the Claude project (Project settings, repositories).
2. From a checkout of this repo: `sh kit/project-rules/install.sh /path/to/that-repo`. It never overwrites a file; if the repo already has `.claude/settings.json`, merge the hook entries from `settings.json` by hand.
3. Edit `.claude/hooks/pm_rules.json` in that repo:
   - `owner`: the name used in block messages.
   - `kb`: your knowledge-base write tools, the change-log tool and row pattern, the create tool and search tools. The defaults are Slite. Empty lists turn K1/K3 off.
   - `send_tools`: regex of tools that message customers (rule A1; empty turns it off).
   - `gates`: "don't call X until Y ran this session", e.g. read tracking before publishing a funnel, read the pixel before loading ads, back up a workflow before editing it. Each: `id`, `write` (tool regex), `read` (tool regex), optional `input` (regex on the call's input), `message`.
   - `banned_phrases`: wording that may not go out in thread messages, cards or `send_tools` (`id`, `regex`, `message`).
   - `routine_guard`: text every scheduled-task prompt must contain (e.g. a claim-run step), or empty.
4. Run `sh tools/check.sh` and commit.
5. Make cloud threads load the hooks. Threads start in `/home/user`, not the repo, so project-level settings don't fire there; user-level ones do. In the cloud environment's setup script add:
   ```sh
   mkdir -p ~/.claude && ln -sf "$HOME/<repo-folder>/.claude/settings.json" ~/.claude/settings.json
   ```
   `$CLAUDE_PROJECT_DIR` in the hook commands must then point at the repo; if threads start outside it, change the commands to the repo's absolute path (e.g. `/home/user/<repo-folder>/.claude/hooks/pm_rules.py`).
6. Paste `INSTRUCTIONS.md` (below its line) into the project's instructions and fill the placeholders.
7. Test it live once: in a new thread, ask Claude to `send_later` a check for itself. The hook should block it with "P2".

## Adding a rule

When the owner states a rule that code can check: add it to `pm_rules.py` (or as a gate/banned phrase in `pm_rules.json` when that's enough) with an id, a test in `test_pm_rules.py`, and the id in brackets next to the rule in the instructions. Keep each block message short and say what to do instead.

## Rule ids

P2 thread schedules its own later check · P2b reminder bound to a session over the token limit · P3 scheduled task not fresh-session / missing guard · P5 resolve without archive report (Lessons:, Board:) · K1 KB write without change-log row · K2 negative claim with no named check · K3 new KB page without a search · A1 customer message in a session no person wrote in · C1 commit with failing check.sh · D1 cards not handed to / resolved by the coordinator · W1 resolve without a wrap-up line · W2 promised check time with no posted result.

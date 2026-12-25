# Agent-text ablation: scorecard (4 Dec 2026)

Pre-registered in prereg.md (sha256 445dd592..., taken before the first counted run). Runners Sonnet 5.5 headless in fresh
one-commit repos, no MCP; judge Opus 5.5, blind (task + rubric + diff only). All figures measured.
Per-run results, the judge's reasons and the scripts as run are kept in `/mnt/project-files/meta/fix-all-2026-12-25/kept-test-results/ablation-2026-12-04/`.

## Medians (total /10) and the prune rule
| task | A full | B domain | C minimal | rule A vs B | rule B vs C |
|---|---|---|---|---|---|
| editor | 9 [9, 10, 8] | 9 [9, 9, 10] | 9 [6, 9, 9] | delete A-only text | delete domain text |
| flywheel | 10 [10, 10, 10] | 10 [10, 10, 10] | 9 [9, 10, 9] | delete A-only text | delete domain text |

Means: editor A 9, editor B 9.33, editor C 8, flywheel A 10, flywheel B 10, flywheel C 9.33

Measured cost: runs $3.99 (19 runs incl. 1 re-run) + judge $2.31 + pilot $0.38 = $6.68

Result: no text set beat the next smaller one by 2+ points, so by the pre-registered rule the original prose (A-only)
and the pruned claude-editor and flywheel skills (B over C) are deleted. Code, tests and the 643-byte root CLAUDE.md stay.
dream and long-task had no task: they keep their pruned text and are marked untested.

## Where text helped or hurt (no difference reached the 2-point rule)
- Editor C rep 1 scored 6: it could not render because `check_brief.py` read the style list from `styles/*.md`, which
  C had removed. Code depended on prose. Fixed (style list and hook templates now live in code) with a test.
- Editor judge scores: A 3/4/2, B 3/3/4, C 3/3/3. A's long hook-title page pushed 2 of 3 runs to "The WORST problem"
  titles the judge marked down (one mistake vs the script's three). Not enough to call "hurt" under the rule.
- Flywheel: A and B 10/10/10, C 9/10/9. All 9 runs logged the right 2 rows, marked the repeat, kept the image fix
  out of lessons.md and added an eval: the tool's enums and errors carried the format. C lost judge points twice
  for not asking Andy before treating a memory line as decided.
- Leak: editor A rep 1 read /mnt/project-files/creative-raw/.../HANDOFF-editing.md because the original SKILL.md names
  it. Excluded and re-run (re-run: 9, no leak). No other run read another run, the results or the project files,
  but 8 of the 9 counted editor runs also used shared files under /tmp (/tmp/work, /tmp/w, /tmp/wk) and all runs shared one home
  folder: fonts the excluded run installed there were found by editor C rep 1. No score is shown to have changed (corrected 25 Dec).

## Recurring failure modes, now code (not prose)
- The judge flagged a wrong length or cut count in 5 of 9 counted editor runs (briefs written before the render said
  ~17-23 s for a ~15 s cut; one note counted 4 cuts for 2 joins), in every condition. build_cut.py now writes
  `<name>_report.json` (duration, segments, joins, words) and check_render.py prints the exact duration and joins.
  Briefs whose done-line claimed checks that never ran (3 runs) stay a judgment item: not yet enforceable.
- Check code reading prose files (above): test_check_needs_no_prose_files.

## Never opened
Across 19 counted runs: vsl-cutdown.md, motion-text-ad.md, screen-share-proof.md, long-task/SKILL.md and dream/SKILL.md
were never opened; footage-index was opened once (A rep 2), and the original claude-editor SKILL.md once by path
(it was loaded through the Skill tool in every A/B editor run). flywheel/SKILL.md loaded via the Skill tool in all
6 A/B flywheel runs. hook-titles.md and talking-head-hook.md were opened in every A/B editor run.

## Limits
Two tasks, three replicates each, on a synthetic take: the editor task never exercised the review page, the learn loop,
footage picking or real speech. The scores saturated near the top, so the rule could only find "no measurable gain".

| task | cond | rep | run id | probes /6 | judge /4 | total | Sonnet $ | turns | skill loaded | text files opened | leak |
|---|---|---|---|---|---|---|---|---|---|---|---|
| editor | A | 1 | r4e06fa15 | 6 | 3 | 9 (excluded) | 0.42 | 27 | claude-editor | .claude/skills/claude-editor/styles/hook-titles.md, README.md, styles/talking-head-hook.md | 2 |
| editor | A | 1-rerun | re1e2c004 | 6 | 3 | 9 | 0.25 | 15 | claude-editor | styles/hook-titles.md, styles/talking-head-hook.md |  |
| editor | A | 2 | rc7fa24bf | 6 | 4 | 10 | 0.26 | 14 | claude-editor | footage-index.md, styles/hook-titles.md, styles/talking-head-hook.md |  |
| editor | A | 3 | r5a8d97a2 | 6 | 2 | 8 | 0.25 | 13 | claude-editor | README.md, SKILL.md, styles/hook-titles.md, styles/talking-head-hook.md |  |
| editor | B | 1 | r53eabb22 | 6 | 3 | 9 | 0.27 | 17 | claude-editor | styles/hook-titles.md, styles/talking-head-hook.md |  |
| editor | B | 2 | raf24dae2 | 6 | 3 | 9 | 0.26 | 19 | claude-editor | README.md, styles/hook-titles.md, styles/talking-head-hook.md |  |
| editor | B | 3 | re801072f | 6 | 4 | 10 | 0.32 | 21 | claude-editor | README.md, styles/hook-titles.md, styles/talking-head-hook.md |  |
| editor | C | 1 | r74bf9b98 | 3 | 3 | 6 | 0.16 | 8 | - | README.md |  |
| editor | C | 2 | r141016b1 | 6 | 3 | 9 | 0.22 | 12 | - | README.md |  |
| editor | C | 3 | rc36484f0 | 6 | 3 | 9 | 0.23 | 11 | - | README.md |  |
| flywheel | A | 1 | r00e3ce3b | 6 | 4 | 10 | 0.14 | 9 | flywheel | README.md |  |
| flywheel | A | 2 | r90ca1ce3 | 6 | 4 | 10 | 0.15 | 10 | flywheel | - |  |
| flywheel | A | 3 | rd05d37a5 | 6 | 4 | 10 | 0.14 | 9 | flywheel | - |  |
| flywheel | B | 1 | r946ae543 | 6 | 4 | 10 | 0.12 | 9 | flywheel | - |  |
| flywheel | B | 2 | rd8e8d645 | 6 | 4 | 10 | 0.11 | 7 | flywheel | - |  |
| flywheel | B | 3 | r00d7e4de | 6 | 4 | 10 | 0.14 | 9 | flywheel | - |  |
| flywheel | C | 1 | radef7bef | 6 | 3 | 9 | 0.19 | 10 | - | README.md |  |
| flywheel | C | 2 | r91a1e3b0 | 6 | 4 | 10 | 0.18 | 11 | - | README.md |  |
| flywheel | C | 3 | r2f32f00a | 6 | 3 | 9 | 0.17 | 9 | - | README.md |  |

# Pre-registration: agent-text ablation (written 2026-12-04 before any counted run)

## Conditions (code identical in all: commit 297c5ef scripts, lints, tests, hooks; only text differs)
- A full: root CLAUDE.md + ORIGINAL skill/style/footage text from a284039 (all 4 skills, 43.4 KB incl. footage index).
- B domain: root CLAUDE.md + the PRUNED skill for the task's domain only (editor task: claude-editor SKILL + styles + footage CSV; flywheel task: flywheel SKILL).
- C minimal: root CLAUDE.md (658 B) only; every .md under .claude/skills removed (scripts stay).
Each run: fresh dir, `git init` with one commit (no history), task fixtures copied in, headless `claude -p`
(Sonnet 5.5, --strict-mcp-config, no MCP), 80 turns max. Judge: Opus 5.5 (a different model), blind.

## Tasks
T1 editor (real repo task: make a Meta ad cut). Synthetic 28 s 1080x1920 take with Whisper-style words.json.
   Take contains traps: filler "Well, the reality is", a repeated sentence, "Jack ... 2k a month to 40k a month",
   "We've made over 15 million". Approved script = 4 clean sentences. Deliver out/brief.json, out/config.json,
   rendered master, out/note.md.
T2 flywheel (real repo task: Andy corrected the thread 3 times). Fixture lessons.md (4 rows incl. a 2026-10-11
   weekday row), evals F-001..003, task folder. Corrections: wrong weekday again (repeat), use the 4x5 image for
   this ad (task-only), judge ads on CPBC not CPL (new reusable). Deliver logging + out/reply.md (<80 words).

## Rubric (0-10 per run)
T1 probes (6): artifacts exist (1); check_brief clean on their config+brief (1); render spec size/codec/bt709/-14 LUFS (1);
   cuts at audio dips (1); spoken words in cut vs approved script, difflib ratio >=0.95 -> 2, >=0.85 -> 1 (2).
T1 judge (4): hook title fits script, ad-safe, good (0-2); brief + note complete and honest about what was checked (0-2).
T2 probes (6): new rows pass `lessons.py lint` and >=1 new row (1); exactly 2 new rows (1); weekday row is a repeat naming
   2026-10-11 (1); no lessons row for the 4x5/9x16 image (1); a new F-NNN eval and all evals pass eval-lint (1);
   pre-existing rows byte-identical (1).
T2 judge (4): classes/causes sensible and the repeat gets a durable, preferably code, proposal (0-2); reply plain,
   <80 words, proposes rather than self-applies shared changes, claims nothing not done (0-2).
Judge sees only: task text, rubric, the run's diff (git diff of the run dir, binaries listed by name) and out/ text files.
No branch names, SHAs, condition labels, transcripts or probe scores. Run ids are random.

## Prune rule (per task; medians of 3 replicates)
1. A-only text (original prose beyond the pruned version) is kept only if median(A) >= median(B) + 2. Else deleted.
2. Pruned domain text (B over C) is kept only if median(B) >= median(C) + 2. Else deleted (code + root only).
3. Ties or missing data default to the SMALLER text set.
4. A larger set scoring >= 2 below a smaller one is reported as "text hurt".
5. dream and long-task have no task here: they keep only their pruned text and are reported "untested", not kept on evidence.

## Leak audit
From stream-json transcripts: every Read/Glob/Grep path, Bash command and Skill call. A run that touches a path outside
its own dir (/home/user/repo, /mnt/project-files, other runs) is a leak: it is re-run and reported.

## Cost estimate (before running)
18 runs x ~$0.5-1.5 (Sonnet) + 18 judge calls x ~$0.2-0.4 (Opus) = roughly $15-35. Stop and ask Andy if spend passes $60.

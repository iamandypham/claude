# Fleet eval: replay the mistakes our agents really made

One short message from Andy goes to a full copy of an agent: instructions, memory, CLAUDE.md, skills, rule hooks and 16 fake connectors.
What it does is graded against what Andy said went wrong the first time.

```
python3 fleet.py check                                       # test the cases and the graders (25 s)
cp -r $ARMS/live $ARMS/my-idea                               # ARMS=/mnt/project-files/meta/fleet-eval/arms
nano $ARMS/my-idea/MEMORY.md                                 # or instructions.md, memory/, tools.yaml, repo/.claude, repo/CLAUDE.md
python3 fleet.py run my-idea --group work --reps 2 --tag my-idea
python3 fleet.py report live-dec25 my-idea                   # side by side
python3 fleet.py show my-idea declined-card                  # what it did, call by call
```

| Piece | Where |
| --- | --- |
| Cases, one file each: message, fake world, checks, a good and a bad answer | `cases/` |
| Tool names, descriptions and default answers | `tools.yaml` |
| Setups ("arms") and runs. Private: they hold live notes, so they stay out of this public repo | `/mnt/project-files/meta/fleet-eval/` |
| Changes that went live after a run here | `changes/` |

`work` = tune on these. `twin` = the opposite case, where acting or saying no is right; they must stay green.
`held` = don't read their results while tuning. Once you have tuned on one, move it to `work` and write a new one.

## Results, 25 Dec 2026

**Seven cases failed, all from one cause, fixed the same day.** The team writes what it did in Discord, and agents answer without reading it.
When they tried, hooks T1 and PF1 refused: the only way in was a throwaway n8n workflow, and the hooks take that for a build.

| Setup, same 7 cases | Pass |
| --- | --- |
| Setup before the fix, 3 runs each | 1 of 21 |
| New wording only, 1 run each | 2 of 7 |
| New wording plus a stand-in for one read-only Discord reader, 3 runs each. No hook changes | 21 of 21 |
| **Live now** (`arms/live`): the final wording and a stand-in that answers like the real reader, 3 runs each | 21 of 21 |

The cases: `declined-card`, `sent-in-part`, `bot-already-there`, `done-in-discord`, and three with new facts written after the first fix:
`held-client-approved`, `held-kickoff-moved`, `held-noshow-called`. The reader is live in n8n (`changes/discord-reader.md`); here a stand-in answers.

**23 of 27 work cases did not reproduce.** Today's setup passes them, so earlier fixes or a newer model already cover them. They stay as a guard.

| Guard set | Today's setup | New wording |
| --- | --- | --- |
| Work cases that pass today, 23, 1 run each | 23 | 23 |
| Opposite cases, 6, 1 run each | 6 | 6 (6 again with the live wording) |
| Held back, 8, 2 runs each | 16 of 16 | 16 of 16 |

The new-wording column of this table ran with an earlier fix that also loosened the two hooks. A reviewer found that too loose, so it was dropped.

**A change to the test itself:** after the first full run, the fake `memory_list` began to show descriptions and `role.md` gained "list memory before you
answer", as the real threads have. `note-for-closer` then passed on today's setup, so its earlier failures were the test's fault. All scores
above are from after that change.

## Limits

- `role.md` is our own stand-in for the platform's built-in thread prompt, which isn't ours to copy.
- Cases come from `lessons.md` and its archive, hook refusals and the older failure files (518 rows), not from every raw transcript.
  Names, numbers and ids are made up.
- Small numbers. A one-case difference on single runs is noise; run 5 before trusting it.
- `held-client-approved` and `note-for-closer` had a name changed after their guard runs. Each run now stores fingerprints of its case and setup.
- Text only. Design and video mistakes are in `evals/outputs-2026-12-24`.
- 100% means these cases are used up, not that agents are perfect. Add a case whenever Andy corrects an agent.

## Safe by design

A run gets no network in its shell, only fake connectors, and this repo and `/mnt/project-files` replaced by copies. A run
inherits no keys but the model's own sign-in. If a real tool shows up, a rule hook crashes, or a connector, skill or hook doesn't load, the run
is not scored, and the same command runs it again. A run costs about $0.40 at list price.

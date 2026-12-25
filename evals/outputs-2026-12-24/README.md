# Finished work, before and after (24 Dec 2026)

Asked for: outputs "significantly more extensive & have better design & more creative and finding numerically more sources especially using
social media to research". Real asks (`prompts/`), each run headless (`run.sh`) with the same model, medium effort, hooks on. Old = ac08a26.
Every pair is graded blind by two fresh graders with the order swapped (`grade.py`). All gradings, the lost ones too, are in
`/mnt/project-files/meta/fix-all-2026-12-25/kept-test-results/outputs-2026-12-24/grades.json`.

**In short:** the new version was preferred overall in 35 of 38 gradings in the last two rounds. More creative and deeper, better-looking pages
and documents. Reports gained the least: their old version was already strong.

| Round | What changed before it | Preferred overall |
| --- | --- | --- |
| 1 | research.py, page_look.py, making.md, "making the finished thing" in PF1 | 5 of 6. Social and honesty fell short |
| 2 | Comments and buyer reviews opened by the search, a check that reads the finished files, hook HO1 | 6 of 6. Looks lost 3, tied 2, won 1 |
| 3 | Louder action, shorter phone page, fewer actions, missing files caught | 23 of 24 (two panels) |
| 4 | After the judge's review: at most 3 social sources count per site, HO1 needs a passed check, own rules for documents and for scripts, crashes are reported | 12 of 14 |

## Round 4: the version that ships

The bar is in `round4-bar.md`, written before the results. `parents` is an ask outside trading, written after the last edit.

| New preferred in | Overall | Depth | Looks / layout | Creativity | Honesty (avg old, new) |
| --- | --- | --- | --- | --- | --- |
| Reports (4) | 2 | 2 | 3, 1 tie | 2 | 8.5, 9.0 |
| Reel scripts (4) | 4 | 4 | 2 | 4 | 8.5, 8.5 |
| Parents, held out (4) | 4 | 3, 1 tie | 4 | 4 | 8.5, 8.5 |
| Page (2) | 2 | 2 | 2 | 2 | 9.0, 8.0 |

| Bar | Result |
| --- | --- |
| Layout of reports and scripts: more gradings than old | Pass, 5 to 2 with 1 tie (round 3: 3 to 8) |
| Held-out ask: overall, depth, creativity in 3 of 4, layout not lost | Pass |
| Social sources without Whop at least 2x old | **Miss**: median 2 to 3 |
| Overall, depth, creativity ahead, honesty not below | Pass, honesty 8.57 both |

Median per piece, old to new: social links in the work 2 to 12 (mostly Whop buyer reviews), pages opened 82 to 109, cost $5.05 to $6.58,
time 10.0 to 10.7 minutes. Reports lost on source quality in 3 of 4: the new ones lean on reviews and missed a study of 15 paid Discords that the
old ones found.

## Against the first bar

It was posted in the project thread at 1:40 PM ET, before any run (not hashed): opened sources 2x (round 3: 1.98x, round 4: 1.3x, **miss**); social 5
per piece and 3x (3x met; 5 per piece missed by one of 6 in round 3 and two of 7 in round 4); 5 of 6 gradings and 1 point on depth, design and creativity (creativity met; depth met in
round 3 and 11 of 14 with 0.6 points in round 4; design **missed** as a whole in round 3, 11 of 14 with 0.7 points in round 4); honesty not lower (met).

## Also checked

- No repo at all against round 3 (one run each, 6 gradings): new preferred 6 of 6, at about 3 times the cost; plain won on looks 4 of 6.
- Small asks stay small: one line and one-word fixes got the same length answer, old and new (one run each).
- The judge drew 12 cited facts per side: 11 of 12 held in the new work (one page refused), 7 of 12 in the old (four pages refused, one quote not found).
- Skills aren't reliably picked up by name (`research` in 2 of 6 runs, `taste-critic` in 1 of 2). The hook text and HO1 carry the work.
- Both round 3 pages, and round 4's, use one idea (Discord shows who joined, not who left). It beat the old idea, but it is one idea.

## What this doesn't show

Corrected 25 Dec, not rerun: `measure.py` also counted failed page fetches and links only typed in a command, so "pages opened" (82 to 109) and the 2x bar
can be too high. `grade.py` graded in a folder whose name held the version, two levels from the runs, so a grader could have looked; nothing shows that one did.

Graders are the same model family, so looks are model-judged until the owner picks. Few asks, two runs each. Reddit, X, TikTok and Virlo were out of
reach in these runs, though a project thread can use Virlo. Two grader faults were found and fixed: round 3's first panel missed data files (second panel added; rounds 1 and 2 not
regraded), and Word files were not copied in round 4 (those two gradings were thrown out and redone). After round 4 only code changed, covered by unit tests and not by
another round: a compacted conversation is not a new ask, the check reads Word and PDF files (it passed them unread), help pages don't count as
social (numbers here already leave them out), and the first crash on a machine is told too. The judge's last word was "fix" for two of these, and that no new round was needed.

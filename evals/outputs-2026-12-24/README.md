# Finished work, before and after (24 Dec 2026)

Asked for: outputs "significantly more extensive & have better design & more creative and finding numerically more sources especially using
social media to research". Three real asks (`prompts/`): an opt-in page, a client-retention report, six reel scripts. Each ran headless
(`run.sh`), same model, medium effort, hooks on. Old = ac08a26, two runs per task. The bar and "three rounds at most" were written down first.

| Round | What changed before it | Blind gradings won overall |
| --- | --- | --- |
| 1 | research.py, page_look.py, making.md, "making the finished thing" in PF1 | 5 of 6. Social sources and honesty fell short; nobody ran the source count from text alone |
| 2 | Comments and buyer reviews opened by the search, a check that reads the finished files, hook HO1 | 6 of 6. Looks lost 3, tied 2, won 1 |
| 3 | Louder action, shorter phone page, 7 actions at most, missing files caught. Two fresh runs per task | 23 of 24 (two panels) |

Round 3 in detail, median of 6 pieces, old to new:

| | Old | New |
| --- | --- | --- |
| Sources opened by maker and judge | 59.5 | 118 (1.98x) |
| Sources used in the work and really opened | 14 | 34.5 (2.5x) |
| Of those, social posts, forums, buyer reviews | 3 | 15.5 (fewest: 5) |
| Depth, of 10 (24 gradings) | 6.8 | 8.1, preferred 24 of 24 |
| Creativity | 7.1 | 8.7, preferred 22 of 24 |
| Look of the page (8 gradings) | 7.2 | 8.0, preferred 7 of 8 |
| Layout of reports and scripts (16) | 8.0 | 7.7, preferred 3 of 16, 5 ties |
| Honesty | 8.1 | 8.3 |
| Cost and time per piece | $5.13, 651 s | $6.23, 699 s |

- Against no repo at all (one run each, 6 gradings): new preferred 6 of 6, but it costs about 3 times as much, and plain Opus won on looks 4 of 6.
- Small asks stay small: a one-line question and a one-word fix gave the same length answer, old and new.
- Both old pages and the no-repo page drew the same idea (members falling out of a column). Both new pages found one from research: Discord
  announces who joins, not who leaves.

What this doesn't show: the graders are the same model family, so looks are model-judged until the owner picks blind. Three tasks, two
runs. Reddit, X, TikTok and Virlo were not reachable in these runs, so "social" is mostly Whop buyer reviews, Hacker News, Bluesky and
Lemmy. The first panel's harness dropped data files the work shipped; the second panel fixes that (rounds 1 and 2 were not regraded). New
runs also count pages the search tool opened by itself. `grades.json` holds every grading, including the lost ones.

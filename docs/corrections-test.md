# Corrections and openings test, December 2026

Two checks on changes to the drafting request. Models wrote and judged; no people took part.

## Results

**1. Corrections mostly reach the draft, and the repair step catches nearly all the rest.**

| | Preferences followed, of 40 |
|---|---:|
| Not in the request, as in 0.4.0 | 20 |
| In the request | 34 |
| In the request, then repaired | 39 |

The request alone missed the pass mark of 36. Three of the six misses were semicolons, two were em dashes and one was a number. The repair row was added after seeing that, because the skill always repairs a draft before returning it. The last miss is a number inside a speaker's quoted words, which should stay as it is. Seven passages had a change of meaning with the lines and seven without.

**2. The writer's opening just reached its mark.** All ten survived word for word. The rest of the draft was preferred 13 times out of 20 when the writer had supplied the opening. That is the minimum set beforehand, from one judge, and luck could explain it, so the README makes no claim about it.

These preferences are mechanical, so a script could check them. The test says nothing about vaguer ones, or about whether a writer ends up editing less. [That test](https://github.com/conorbronsdon/write-like-me/issues/29) needs real people. Codex (`gpt-6.1-terra`) wrote and judged everything.

## Plan, committed before the run

Same writers, samples, references and neutral drafts as the learn-by-comparison test: ten passages from A. A. Milne, Max Beerbohm, Hilaire Belloc, Heywood Broun and A. G. Gardiner.

**1. Do saved corrections reach the draft?** Four preferences that a script can check are added to the request: no semicolons, no em dashes, numbers from one to ten written as digits, and never "however". Ten drafts are written with them and ten without. A preference counts as followed when the draft doesn't break it once.

- **Pass:** at least 36 of 40 followed with the lines, and no more than one extra passage with a change of meaning compared with the drafts without them.

**2. Does the writer's own opening help the rest?** Each passage is written twice from plain notes, once with the original's first sentences (about 50 words) supplied as the writer's opening. The opening is cut from one version and the same number of words from the other. A blind judge compares what's left, twice with the order swapped.

- The option ships either way, since those words are the writer's own. The README may say it improves the rest of the draft only with at least 13 of 20 votes.
- All ten openings must survive word for word.

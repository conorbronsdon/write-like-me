# Corrections test, December 2026

Do preferences saved in the profile reach the draft? Models wrote and judged; no people took part.

## Results

**Telling the subagent about saved preferences works: drafts followed 39 of 40, against 20 of 40 without.**

| | Followed, leaving out quoted words | Followed, counting everything | Passages with a change of meaning, of ten |
|---|---:|---:|---:|
| Not in the request, as in 0.4.0 | 20 | 20 | 7 |
| First run | 39 | 34 | 7 |
| Second run, with the wording the skill uses now | 39 | 34 | 8 |

The first run missed its pass mark of 36, because the plan counted everything. Five of its six misses were inside someone's quoted words, where the original should stay as it is. The second run's plan left quoted words out before it ran, and it passed. The one miss left is a semicolon.

These preferences are mechanical, so a script could check them. The test says nothing about vaguer ones, or about whether a writer ends up editing less. [That test](https://github.com/conorbronsdon/write-like-me/issues/29) needs real people. Codex (`gpt-6.1-terra`) wrote and judged everything.

## Plan, committed before the run

The plan was committed on another branch, together with a test of a separate feature that is left out here.

Ten passages, rewritten first as neutral AI drafts, with four samples per writer from A. A. Milne, Max Beerbohm, Hilaire Belloc, Heywood Broun and A. G. Gardiner.

Four preferences that a script can check are added to the request: no semicolons, no em dashes, numbers from one to ten written as digits, and never "however". Ten drafts are written with them and ten without. A preference counts as followed when the draft doesn't break it once.

- **Pass:** at least 36 of 40 followed with the lines, and no more than one extra passage with a change of meaning compared with the drafts without them.

## Second run, planned after the first

Review of the first run changed the lines: they now say the preferences win over the samples and don't apply inside quotes. The same ten passages are drafted again with the new wording and scored the same way, leaving out quoted words. The pass mark stays at 36 of 40, with no more than one extra passage with a change of meaning. It is one run, reported either way.

## The writer's own opening

A separate check, planned on the same day. Ten passages were written twice from plain notes, once with the original's first sentences (40 to 68 words) supplied as the writer's opening. All ten openings came back word for word. With the opening cut off both versions, a blind judge preferred the rest of the draft with the opening 13 times out of 20. That is exactly the mark set beforehand, from one judge, and luck could explain it. So the option is there because those words are the writer's own, and the README makes no claim that it improves the rest.

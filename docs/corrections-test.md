# Corrections test, December 2026

Do preferences saved in the profile reach the draft? Models wrote and judged; no people took part.

## Results

**Finished drafts follow saved preferences, 40 of 40, and so did 0.4.0's.** Telling the subagent about them improves the first draft, from 20 to 39 of 40, so there is less to repair.

The first two runs scored first drafts, before the skill's repair steps:

| | Followed, leaving out quoted words | Followed, counting everything | Passages with a change of meaning, of ten |
|---|---:|---:|---:|
| Not in the request, as in 0.4.0 | 20 | 20 | 7 |
| First run | 39 | 34 | 7 |
| Second run, with the wording the skill uses now | 39 | 34 | 8 |

The first run missed its pass mark of 36, because the plan counted everything. Five of its six misses were inside someone's quoted words, where the original should stay as it is. The second run's plan left quoted words out before it ran, and it passed. The one miss left is a semicolon.

These preferences are mechanical, so a script could check them. The test says nothing about vaguer ones, or about whether a writer ends up editing less. [That test](https://github.com/conorbronsdon/write-like-me/issues/29) needs real people. Codex (`gpt-6.1-terra`) wrote every draft and did all the judging, except for DeepSeek's votes on voice in the finished-drafts test.

## Finished drafts, 0.4.0 against this version

The first two runs left out the repair steps, which made the gain look bigger than it is. A third test ran each version to the end: its own request to the subagent, then a repair with its whole SKILL.md and the same profile. It used the same ten passages.

| | 0.4.0 | This version |
|---|---:|---:|
| Preferences followed, listed under Never | 40 of 40 | 40 of 40 |
| Preferences followed, listed under Learned preferences | 40 of 40 | 40 of 40 |
| Changes of meaning in total, listed under Never | 10 | 6 |
| Changes of meaning in total, listed under Learned preferences | 10 | 5 |
| Changes of meaning in total, no saved preferences | 11 | 12 |
| Blind votes on voice, no saved preferences, Codex | 11 | 9 |
| Blind votes on voice, no saved preferences, DeepSeek | 11 | 9 |

[The plan](#finished-drafts-planned-before-the-third-run) asked this version to follow at least 36 of 40 and to beat 0.4.0. It tied, so it missed that mark. The Learned preferences rows were added afterwards to check whether the heading mattered, and it didn't. On voice the mark was 8 votes of 20 from each judge, to rule out a clear loss. The differences in meaning are small enough to be chance.

## Plan, committed before the run

The plan was committed on another branch, together with a test of a separate feature that is left out here.

Ten passages, rewritten first as neutral AI drafts, with four samples per writer from A. A. Milne, Max Beerbohm, Hilaire Belloc, Heywood Broun and A. G. Gardiner.

Four preferences that a script can check are added to the request: no semicolons, no em dashes, numbers from one to ten written as digits, and never "however". Ten drafts are written with them and ten without. A preference counts as followed when the draft doesn't break it once.

- **Pass:** at least 36 of 40 followed with the lines, and no more than one extra passage with a change of meaning compared with the drafts without them.

## Second run, planned after the first

Review of the first run changed the lines: they now say the preferences win over the samples and don't apply inside quotes. The same ten passages are drafted again with the new wording and scored the same way, leaving out quoted words. The pass mark stays at 36 of 40, with no more than one extra passage with a change of meaning. It is one run, reported either way.

## Finished drafts, planned before the third run

This plan was saved to a file before the run, but not committed, so you have only our word for the order. Each version's draft and repair are separate calls, and the script's checks are done by reading.

- **No saved preferences:** this version wins at least 8 of 20 blind votes on voice from Codex, and at least 8 of 20 from DeepSeek. Its changes of meaning total no more than 0.4.0's plus three.
- **Four saved preferences, under Never:** this version follows at least 36 of 40, leaving out quoted words, and more than 0.4.0.

Any miss means no release until it is explained. The miss here has an explanation: 0.4.0's repair steps already caught every break.

## The writer's own opening

A separate check, planned on the same day. Ten passages were written twice from plain notes, once with the original's first sentences (40 to 68 words) supplied as the writer's opening. All ten openings came back word for word. With the opening cut off both versions, a blind judge preferred the rest of the draft with the opening 13 times out of 20. That is exactly the mark set beforehand, from one judge, and luck could explain it. So the option is there because those words are the writer's own, and the README makes no claim that it improves the rest.

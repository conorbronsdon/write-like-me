# Corrections test, December 2026

Do preferences saved in the profile reach the draft? Models wrote and judged; no people took part.

## Results

**Corrections mostly reach the draft, and the repair step catches nearly all the rest.**

| | Preferences followed, of 40 |
|---|---:|
| Not in the request, as in 0.4.0 | 20 |
| In the request | 34 |
| In the request, then repaired | 39 |

The request alone missed the pass mark of 36. Three of the six misses were semicolons, two were em dashes and one was a number. The repair row was added after seeing that, because the skill always repairs a draft before returning it. The last miss is a number inside a speaker's quoted words, which should stay as it is. Seven passages had a change of meaning with the lines and seven without.

These preferences are mechanical, so a script could check them. The test says nothing about vaguer ones, or about whether a writer ends up editing less. [That test](https://github.com/conorbronsdon/write-like-me/issues/29) needs real people. Codex (`gpt-6.1-terra`) wrote and judged everything.

## Plan, committed before the run

The plan was committed on another branch, together with a test of a separate feature that is left out here.

Ten passages, rewritten first as neutral AI drafts, with four samples per writer from A. A. Milne, Max Beerbohm, Hilaire Belloc, Heywood Broun and A. G. Gardiner.

Four preferences that a script can check are added to the request: no semicolons, no em dashes, numbers from one to ten written as digits, and never "however". Ten drafts are written with them and ten without. A preference counts as followed when the draft doesn't break it once.

- **Pass:** at least 36 of 40 followed with the lines, and no more than one extra passage with a change of meaning compared with the drafts without them.

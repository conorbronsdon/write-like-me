# Learn-by-comparison test, December 2026

Does telling the drafting subagent what a model misses about a writer make its draft sound more like them? **The test didn't meet its pass mark, so the skill doesn't do it.** Models judged, not people.

## Result

| | With the lines | Without |
|---|---:|---:|
| Codex votes (decides the result; 13 needed) | 11 | 9 |
| DeepSeek votes (second opinion) | 7 | 13 |
| Passages with a change of meaning, of ten | 8 | 7 |
| Changes of meaning in total | 22 | 26 |

It missed the pass mark, and the second judge preferred the drafts without it.

Why isn't clear, and the test didn't check. One guess: some of the lines describe a single moment more than a habit, such as "Give a comic judgment a blunt finish" from Milne. Another: the request already includes four of the writer's samples, so a few extra lines may have little to add.

## What it can't show

- **It ran a simpler version of the step.** One model read the attempts and picked the habits. It didn't run the `overlap` and `diff` checks, and nothing confirmed that each habit met the step's evidence rule. The model also saw all four samples together, so it could have counted the piece being compared as support. The full step might do better or worse.
- Twenty votes on ten passages is a small test, and two votes on one passage aren't independent. It could miss a small gain.
- The writers worked a century ago, and the model may know these books.
- Codex (`gpt-6.1-terra`) wrote every draft, at low effort. Another model may do better or worse.
- It tested the lines in the drafting request only, not whether they help a writer review their own profile.

The step as tested is in commit `6a97438`. Try it again with a different way of finding the habits, not by rewording the request.

## Plan, committed before the run

- **Writers.** A. A. Milne, Max Beerbohm, Hilaire Belloc, Heywood Broun and A. G. Gardiner, from one Project Gutenberg book each. None was used in the [earlier voice test](voice-test.md).
- **Excerpts.** Eight per writer, about 450 to 760 words, cut by a script at fixed points in the book. Four are samples, two are the judge's references, two are test passages. Each test passage is first rewritten as a polished, neutral AI draft.
- **Without.** The skill's drafting request with the four samples.
- **With.** The same request and samples, plus up to five "what a model misses" lines from calibrate step 4, run on two of the four samples.
- **Not included.** The skill's repair steps, in either version. This isolates the request.
- **Votes.** Ten passages, each pair judged twice with the order swapped: 20 votes from Codex. DeepSeek repeats the 20 votes as a second opinion and doesn't decide the result.
- **Changes of meaning.** Counted per passage against the neutral draft, by a judge that doesn't know which version it's reading.
- **Pass mark.** "With" gets at least 13 of 20 Codex votes, and has at most one more passage with a change of meaning than "without".
- **If it fails.** The lines stay out of the drafting request. One run, no tuning, published either way.

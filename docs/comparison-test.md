# Learn-by-comparison test, December 2026

Does telling the drafting subagent what a model misses about a writer make its draft sound more like them? A model judges, not people.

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

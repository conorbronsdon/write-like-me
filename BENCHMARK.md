# Blind voice benchmark

Can readers recognize the original? Which edited version sounds more like the writer? Use separate groups so a reader never sees the same piece twice. The local tool prepares offline ballots, measures drift and scores answers. It makes no model calls.

## Run the fictional demonstration

From the Write Like Me directory, with Python 3.9 or later, run

```bash
python3 scripts/voice_benchmark.py build examples/benchmark/study.json voice-study
```

The output directory must be new. Open an HTML file to see the reading experience. Each packet has two references and a randomized A/B comparison for each case. Readers select A, B or “Can’t tell”, can explain their choice and download a JSON file. There is no online submission.

| Comparison | Passages | Reported fraction among decisive choices |
|---|---|---|
| Recognition, generic | Original and generic edit | Original correctly identified |
| Recognition, personalized | Original and personalized edit | Original correctly identified |
| Voice preference | Generic and personalized edits | Personalized edit chosen |
| Voice preference against a plain prompt (optional) | Prompted and personalized edits | Personalized edit chosen, with a pass or fail |

Randomly assign **one HTML file per reader**, without showing the directory listing, filenames of source texts, key or measurements. The HTML contains the actual writing. Only share material you have permission to share. Keep responses and identifying comments private. Collect returned files in a separate folder, then run

```bash
python3 scripts/voice_benchmark.py score voice-study/private-key.json responses/*.answers.json
```

Keep the original key. Rebuilding randomizes packet IDs, case order and left/right positions. The scorer rejects duplicate and unknown packets, invalid choices and incomplete ballots. Missing packets appear in the difference between prepared and returned counts. “Can’t tell” has its own count and an all-unsure group has a null rate. A correct recognition means a reader identified the original, regardless of which passage they liked more.

## Set up a study with your writing

1. Copy [the manifest](examples/benchmark/study.json). Use UTF-8 prose paths relative to it. Choose one register. Reserve original pieces **before** calibration. Use the remaining pieces for measurements and choose at least two distinct references for readers. This version shows every reference supplied in the manifest. Keep the ballot manageable.
2. For a rewrite test, give each model the same original, factual constraints and editing brief in fresh sessions. Run once without personalization and once with a profile built only from the references. For a drafting test give both conditions the same factual outline, withholding the original prose. Run drafting and rewriting as separate studies. Strip labels and model commentary uniformly. Record model versions, prompts, dates and generation settings privately.
3. Add every model under each case's `models` with paths for `generic` and `personalized`. Use unique case IDs. The tool detects exact normalized overlaps, not partial quotation or training contamination. If two passages that readers would compare are identical, the builder stops. When only one model ties on a case, put the other models in a separate study so their results for that case aren't lost. Record such ties separately and disclose exclusions. Never regenerate just one condition until it wins.
4. Review every candidate, including any `prompted` one, for changed facts, certainty and attribution. Run Avoid AI Writing's `node detector/validate.js --residual-policy warn ORIGINAL CANDIDATE` from that project with absolute file paths. Record errors separately. A voice preference cannot excuse an invented fact.
5. Set `--readers 5` to prepare five packets per comparison per model, or choose another number in advance. Two models at that setting need 30 distinct readers, or 40 with the plain-prompt comparison. Allocate packets randomly across comparable readers. Keep humans and model judges in separate studies. Decide how to handle prior familiarity and missing responses before collecting answers.
6. Report every comparison by model with their denominators, uncertainty counts and comments. Compare recognition rates against 50% chance and each other, alongside direct preference. A lower recognition rate alone does not establish quality. Votes across pieces by the same reader are correlated. These descriptive totals give no statistical significance or evidence of generalization by themselves.

## Test against a strong plain prompt

Beating a generic edit is a low bar. A model given your raw samples and a good prompt may already sound like you. This comparison asks whether the profile adds anything to that, so include it before claiming the skill helps.

1. For each case and model, start a fresh session **without** the skill or the profile. Give it the full text of the same samples the profile was built from, and exactly the brief the personalized condition got: the original for a rewrite study, or only the shared outline for a drafting study. Never show it a held-out original in a drafting study. Use this prompt:

   > Here are pieces I wrote. Study how I write: how I open and close, sentence rhythm, word choice, punctuation, how certain I sound, and what I never do. Then rewrite the draft below so it reads as if I wrote it. Keep every fact, name, number, quote and caveat. Don't add claims, promises or stories, and don't reuse sentences from my samples. Reply with only the rewrite.

2. Save the result and add its path as `prompted` beside `generic` and `personalized`. Every case and model needs one, or none do. Give both conditions the same number of attempts. For a drafting study, change "rewrite the draft below" to "write a piece from the outline below".
3. Set the pass mark in the manifest before you build:

   ```json
   "pass_mark": {"share": 0.6, "min_decisive": 20}
   ```

   `share` is the fraction of decisive votes the personalized edit needs, above 0.5. `min_decisive` is how many decisive votes you need before the result counts. The numbers above show the format; choose your own. `build` refuses a minimum that the readers and cases can't reach, and copies the mark into the private key, so later manifest edits don't change the result.

With this comparison there are four packets per model per reader slot, so two models at `--readers 5` need 40 distinct readers.

`score` adds `passed` to this comparison for each model: `true`, `false`, or `null` when there are too few decisive votes. `null` is not a pass. Cases left out because the prompted and personalized edits were identical are ties: the skill added nothing there, and the score can't see them. List them beside the result. Before claiming a pass, add half of each excluded case's planned votes to each side and check that the share still meets the mark. Publish a fail as plainly as a pass. The mark is a decision rule and does not show statistical significance.

## What the example showed

The two fictional references total 365 words. The third essay is excluded from measurement calibration. The edited passages are illustrative, and their creation was not blinded. The low-confidence ranges make this a workflow demonstration only.

| Feature | Generic | Personalized | Reference range |
|---|---:|---:|---:|
| Words per sentence | 16.27 | 9.00 | 6.96–11.79 |
| Sentences per paragraph | 2.20 | 3.40 | 2.70–5.25 |
| Contractions per 1,000 words | 5.59 | 78.43 | 23.75–49.40 |

The original itself falls outside three measured ranges. The generic edit misses six and the personalized edit misses four. Sentence length and paragraph length return to range, while sentence-length spread, first person and contractions move farther out. The validator also flags “Try defending any of it in a meeting” for review because the original states the negative explicitly. Check that rhetorical change with the writer.

No human votes are included. [A model-judged test](https://github.com/conorbronsdon/write-like-me/blob/main/docs/voice-test.md) against a plain prompt is reported separately. The test suite uses synthetic responses to verify scoring.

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

Randomly assign **one HTML file per reader**, without showing the directory listing, filenames of source texts, key or measurements. The HTML contains the actual writing. Only share material you have permission to share. Keep responses and identifying comments private. Collect returned files in a separate folder, then run

```bash
python3 scripts/voice_benchmark.py score voice-study/private-key.json responses/*.answers.json
```

Keep the original key. Rebuilding randomizes packet IDs, case order and left/right positions. The scorer rejects duplicate and unknown packets, invalid choices and incomplete ballots. Missing packets appear in the difference between prepared and returned counts. “Can’t tell” has its own count and an all-unsure group has a null rate. A correct recognition means a reader identified the original, regardless of which passage they liked more.

## Set up a study with your writing

1. Copy [the manifest](examples/benchmark/study.json). Use UTF-8 prose paths relative to it. Choose one register. Reserve original pieces **before** calibration. Use the remaining pieces for measurements and choose at least two distinct references for readers. This version shows every reference supplied in the manifest. Keep the ballot manageable.
2. For a rewrite test, give each model the same original, factual constraints and editing brief in fresh sessions. Run once without personalization and once with a profile built only from the references. For a drafting test give both conditions the same factual outline, withholding the original prose. Run drafting and rewriting as separate studies. Strip labels and model commentary uniformly. Record model versions, prompts, dates and generation settings privately.
3. Add every model under each case's `models` with paths for `generic` and `personalized`. Use unique case IDs. The tool detects exact normalized overlaps, not partial quotation or training contamination. If outputs are identical the builder stops. Record such ties separately and disclose exclusions. Never regenerate just one condition until it wins.
4. Review both candidates for changed facts, certainty and attribution. Run Avoid AI Writing's `node detector/validate.js --residual-policy warn ORIGINAL CANDIDATE` from that project with absolute file paths. Record errors separately. A voice preference cannot excuse an invented fact.
5. Set `--readers 5` to prepare five packets per comparison per model, or choose another number in advance. Two models at that setting need 30 distinct readers. Allocate packets randomly across comparable readers. Keep humans and model judges in separate studies. Decide how to handle prior familiarity and missing responses before collecting answers.
6. Report all three comparisons by model with their denominators, uncertainty counts and comments. Compare recognition rates against 50% chance and each other, alongside direct preference. A lower recognition rate alone does not establish quality. Votes across pieces by the same reader are correlated. These descriptive totals give no statistical significance or evidence of generalization by themselves.

## What the example showed

The two fictional references total 365 words. The third essay is excluded from measurement calibration. The edited passages are illustrative, and their creation was not blinded. The low-confidence ranges make this a workflow demonstration only.

| Feature | Generic | Personalized | Reference range |
|---|---:|---:|---:|
| Words per sentence | 16.27 | 9.00 | 6.96–11.79 |
| Sentences per paragraph | 2.20 | 3.40 | 2.70–5.25 |
| Contractions per 1,000 words | 5.59 | 78.43 | 23.75–49.40 |

The original itself falls outside three measured ranges. The generic edit misses six and the personalized edit misses four. Sentence length and paragraph length return to range, while sentence-length spread, first person and contractions move farther out. The validator also flags “Try defending any of it in a meeting” for review because the original states the negative explicitly. Check that rhetorical change with the writer.

No human votes or comparative model runs are included. The test suite uses synthetic responses to verify scoring.

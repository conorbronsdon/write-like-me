# The scripts

Your agent runs these for you. Run them yourself if you want the numbers without an agent, or a check in CI.

Everything here is Python 3.9+ with no packages to install, and nothing leaves your computer. Run the commands from the skill's folder, as the examples here do. To work on your own files from another folder, give the script's full path instead, such as `python3 ~/.claude/skills/write-like-me/scripts/voice_stats.py`. On Windows, use `py` in place of `python3`.

| You want to | Go to |
|---|---|
| Measure your writing and check a draft | [Profile and compare](#profile-and-compare) |
| See the check as a chart | [Voice fingerprint](#voice-fingerprint) |
| See whether an edit hurt your voice | [Did cleanup change my voice?](#did-cleanup-change-my-voice) |
| Find lines copied from old posts | [Keep old posts out of new drafts](#keep-old-posts-out-of-new-drafts) |
| Use dictated or transcribed samples | [Voice notes and transcripts](#voice-notes-and-transcripts) |
| Turn your repeat edits into rules | [Learn from edits you actually made](#learn-from-edits-you-actually-made) |
| Enforce your profile in avoid-ai-writing | [Inspect your own edits](#inspect-your-own-edits) |
| Check a Substack draft | [Substack](substack.md) |

## Profile and compare

```bash
python3 scripts/voice_stats.py profile examples/samples/*.md --out voice.json
python3 scripts/voice_stats.py compare examples/off-voice-draft.md --profile voice.json
```

```text
note: draft is 113 words; measurements are noisy under 150.
note: low-confidence profile.
drift: Sentence length, mean (words): draft 12.56, profile 8.88 (range 5.96–11.79)
drift: Sentence length, spread (std dev): draft 1.71, profile 6.2 (range 3.64–8.94)
drift: Contractions per 1,000 words: draft 8.85, profile 40.08 (range 23.75–51.81)
drift: First person (I/me/my) per 1,000 words: draft 0.0, profile 53.44 (range 33.85–70.68)
drift: Second person (you/your) per 1,000 words: draft 0.0, profile 24.81 (range 4.49–58.1)
5 drifting; this profile allows up to 2 (the writer's typical held-out sample, or one if that is lower), so this is more than expected.
```

(The example samples total 524 words, so `profile` also marks this profile low confidence.)

`compare` lists every feature outside your range. Your own new pieces usually have some drift, so it exits 1 only when a draft drifts on more features than your samples usually do when held out. The allowance is never less than one. With fewer than three written samples, any drift exits 1. Files and piped text must be UTF-8. It's Python 3.9+ with no dependencies. The numbers point to rhythm and register; the skill reads for the rest (openings, closings, signature moves, what you never do).

When you build a profile, `profile` also holds each sample out and checks it against the others. A sample that drifts on three or more features, and clearly more than the rest, gets a warning, because it may be a different register. In testing on one writer's 16 real samples (essays, columns, an About page), it flagged only the About page. It catches one odd sample out; it can't tell that a corpus is half essays and half LinkedIn posts. That's why the skill sorts samples by register first.

## Voice fingerprint

Generate a private, offline dashboard for a draft and its revision. This example uses two fictional reference essays, so the report warns about limited evidence.

```bash
python3 scripts/voice_stats.py profile examples/samples/01-the-migration.md examples/samples/02-on-hiring.md --register "Engineering essays" --out voice-essays.json
python3 scripts/voice_dashboard.py examples/benchmark/personalized.md --before examples/tools-edited.md --profile voice-essays.json --out voice-dashboard.html
```

Open `voice-dashboard.html` in your browser. Filter to **Outside range** to see where the edit deserves a second look. Here contractions go from 5.59 to 78.43 per 1,000 words, crossing the full 23.75–49.4 range. Read the sentences before deciding to change them.

Use your own profile for the same audience and omit `--before` for a single draft. Reports include the register name, counts and measurements. They omit draft text, common opening words and file paths. Keep the report private if your register label or measurements are sensitive. Choose a fresh HTML filename each time. The dashboard command exits 0 on successful generation even if a measure drifts.

The same possible overcorrection appears in `compare --before` and as `overcorrection` on each changed feature in JSON. This warning is independent of distance. A feature can cross the whole range yet end closer to it. Only new or worsened drift affects the comparison exit code.

## Did cleanup change my voice?

Save the original and the edited draft. Use the same register you calibrated for the piece.

```bash
python3 scripts/voice_stats.py compare edited.md --before original.md --profile voice.json
```

Try it with the [fictional profile](../examples/voice.md) and an intentionally overedited version of one sample.

```bash
python3 scripts/voice_stats.py profile examples/samples/*.md --out voice-demo.json
python3 scripts/voice_stats.py compare examples/tools-edited.md --before examples/samples/03-tools.md --profile voice-demo.json
```

Expect exit 1. Average sentence length rises from 7.95 to 16.27 words. Paragraphs contain fewer sentences and contractions nearly disappear. This illustrates the report using a calibration sample. It does not test performance on unseen writing.

The report shows which features moved outside your range, which came back, and which stayed outside. A change from 14 to 12 words per sentence improves a draft with an upper bound of 11. A change from 10 to 12 introduces drift. Both end at 12, but only the second makes this feature worse.

Add `--json` for a per-feature report without excerpts or sample paths. Exit 1 means the edit introduced or worsened at least one drift. Exit 0 includes unchanged drift. Exit 2 means bad input. Both drafts use the shorter draft's one-use tolerance for rates. Treat short drafts and low-confidence profiles as prompts for review.

With [avoid-ai-writing](https://github.com/conorbronsdon/avoid-ai-writing), pass the Markdown profile to the agent for a cleanup, then run the comparison above on the result.

```text
/avoid-ai-writing --mode rewrite --file original.md --voice-profile voice.md
```

The Markdown file carries evidence and preferences. The JSON file holds measurements for the local script. A comparison can't tell whether a claim is true or whether a joke landed.

## Keep old posts out of new drafts

A profile quotes your writing, so a model can lift a line or a story from an old post into a new one. `overlap` lists any run of eight or more words a draft shares with your samples. Pass your brief as `--source` to allow wording you supplied.

```bash
python3 scripts/voice_stats.py overlap draft.md samples/*.md --source brief.md
```

It exits 1 when it finds a run, 0 when it finds none and 2 on bad input. It matches wording only. A fact retold in new words needs a read, which the skill also does.

## Voice notes and transcripts

Pass dictated or transcribed samples with `--transcript`. They count toward contractions and first and second person. Punctuation, sentence length and paragraphs come from your written samples, because a transcript's are the transcriber's.

```bash
python3 scripts/voice_stats.py profile essays/*.md --transcript talk.md --out voice.json
```

`profile` also leaves out a sample that mostly repeats another, such as the web copy of a newsletter, so copies don't raise the confidence label. A heavily reworded copy isn't caught, so leave those out yourself. Strip shared footers from very short posts, or two different posts can look like copies.

## Learn from edits you actually made

Ask “What do I keep changing in my newsletter drafts?” Give the skill the AI drafts and the corresponding versions you personally edited. Keep each register separate. The first file in each pair is the draft.

```bash
python3 scripts/voice_stats.py learn --register newsletter \
  draft1.md sent1.md draft2.md sent2.md draft3.md sent3.md
```

For example, if you split long sentences in all three pieces, the skill can show a paragraph with one such edit and ask whether to make that a preference. You can approve it, narrow it to a particular situation, or decline. Only the agent's `refine` step changes the Markdown profile after approval. The command leaves your profile alone.

### Accumulate evidence over time

To remember a pair for the next session, choose a private local file. Repeat the first command with each new pair. The second command reviews the same history.

```bash
python3 scripts/voice_stats.py learn --register newsletter --history edits.voice.sqlite3 draft.md sent.md
python3 scripts/voice_stats.py learn --register newsletter --history edits.voice.sqlite3 --json
```

Without `--history`, the evidence lasts for one invocation. The optional SQLite file stores register labels, hashes of normalized prose and numeric changes. Keep it private. Someone with a copy of a draft could check its hash. Deleting the file discards all registers in that history. A repeated draft or final counts once per register, with the first pair retained. To correct a pair, rebuild a fresh history from the desired pairs.

A feature must move in the same direction in every pair, with at least three pairs. Length changes must exceed 10% of the larger value. Rate changes must exceed both 1.5 per thousand and the rate of one use in the shorter piece. One contrary or unchanged pair can therefore suppress a suggestion. Use `diff` to examine exceptions. The totals and median change describe your edits. They don't set writing quotas.

## Inspect your own edits

```bash
python3 scripts/voice_stats.py diff ai-draft.md what-i-sent.md [more pairs ...]
```

To find where a draft breaks a rule you confirmed, check it against `voice.md`:

```bash
python3 scripts/voice_stats.py rules draft.md voice.md
```

It reads every section except Probably never, Noticed once and the change log, and only rules with "writer said" or "writer edited" as evidence. It can check em dashes, semicolons, colons, exclamation marks, ellipses, and exact wording in double quotes, such as `Never use the word "leverage"`. It doesn't match other forms, so list "leveraging" too if you mean it. It skips block quotes, inline and fenced code (not indented code), and a colon between two digits, as in 3:30. A hit inside quotation marks is listed separately and doesn't count as a break, since it may be someone else's words. In a passage inside single quotes, a plural possessive such as `the dogs' food` can look like the closing quote, so read each hit before you change it. A rule with a condition, such as "no exclamation marks except in greetings", is listed for you to check by reading, and so is wording that ends in a comma or full stop, since that mark may not be part of the ban, and a confirmed rule whose evidence mentions "provisional". It exits 1 if it finds a break.

To have avoid-ai-writing enforce your profile, export it as a `--style` config. Em dashes, semicolons, or colons you confirmed you never use become hard `"never"` rules there; absences seen only in your samples are left out.

```bash
python3 scripts/voice_stats.py export-style voice.json --md voice.md --out style.json
```

<div align="center">

# write-like-me

**Your agent needs to stop sounding like AI. Make it sound like you.**

[![GitHub stars](https://img.shields.io/github/stars/conorbronsdon/write-like-me?style=social)](https://github.com/conorbronsdon/write-like-me/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Podcast](https://img.shields.io/badge/Podcast-Chain_of_Thought-purple?style=flat-square)](https://chainofthought.show/?utm_source=github&utm_medium=referral&utm_campaign=repo-readme&utm_content=write-like-me)
[![X](https://img.shields.io/badge/X-@ConorBronsdon-1DA1F2?logo=x)](https://x.com/ConorBronsdon)

</div>

## TL;DR

A portable agent skill ([SKILL.md](SKILL.md)) that learns your voice from your own writing and holds the agent to it. Install for Claude Code:

```bash
git clone https://github.com/conorbronsdon/write-like-me ~/.claude/skills/write-like-me
```

For Codex and Cursor, which both read `~/.agents/skills/`:

```bash
git clone https://github.com/conorbronsdon/write-like-me ~/.agents/skills/write-like-me
```

Then:

1. **Calibrate once:** "build my voice profile from these posts" (point it at 3 to 10 pieces you wrote, 1,500+ words total). It writes `voice.md`.
2. **Write:** "draft the launch post in my voice."
3. **Check:** "does this sound like me?" It reports where the draft drifts and why.

Works with Claude Code, Cursor, Codex, OpenClaw, Hermes Agent, and anything that reads the [agentskills.io](https://agentskills.io) format. Companion to [avoid-ai-writing](https://github.com/conorbronsdon/avoid-ai-writing?utm_source=github&utm_medium=referral&utm_campaign=repo-readme&utm_content=write-like-me).

---

## Why this exists

Removing AI patterns gets you neutral prose. It reads as if nobody wrote it, which is better than reading like a model but still isn't you.

Most "write in my voice" prompts fail the same way. You paste three posts, the model writes "conversational, authoritative, punchy" into its notes, and every draft comes out conversational, authoritative, and punchy in exactly the way the model already writes. Adjectives don't constrain a model. Evidence does.

So every rule this skill writes into your profile has to cite one of four things:

- **A measurement** of your samples: how much your sentence lengths vary, how often you use em dashes, questions, contractions, "I," "you."
- **A verbatim quote** from your samples showing the habit.
- **Your own edits.** Give it an AI draft and the version you actually sent, and `diff` shows which way you push text: shorter sentences in 3 of 3 pairs, "leverage" cut every time.
- **Your own answer** to a question the samples couldn't settle ("you never use emoji; is that a rule?"). Until you answer, a habit that's only missing from your samples stays marked *provisional*: absent from six posts might just be chance.

A rule with none of those gets cut.

## What a check looks like

> **Mostly off voice. Sentences are too even (spread 1.7 vs. your 6.2), and there's no "I" or "you" anywhere; your samples average 53 and 25 per 1,000 words.**

The measurement half is a script you can run yourself:

```bash
python3 scripts/voice_stats.py profile examples/samples/*.md --out voice.json
python3 scripts/voice_stats.py compare examples/off-voice-draft.md --profile voice.json
```

```text
note: draft is 113 words; measurements are noisy under 150.
drift: Sentence length, mean (words): draft 12.56, profile 8.88 (range 5.96–11.79)
drift: Sentence length, spread (std dev): draft 1.71, profile 6.2 (range 3.64–8.94)
drift: Contractions per 1,000 words: draft 8.85, profile 40.08 (range 23.75–51.81)
drift: First person (I/me/my) per 1,000 words: draft 0.0, profile 53.44 (range 33.85–70.68)
drift: Second person (you/your) per 1,000 words: draft 0.0, profile 24.81 (range 4.49–58.1)
```

(The example samples total 524 words, so `profile` also marks this profile low confidence.)

`compare` lists every feature outside your range. Your own new pieces usually have some drift, so it exits 1 only when a draft drifts on more features than your samples usually do when held out. The allowance is never less than one. With fewer than three written samples, any drift exits 1. Files and piped text must be UTF-8. It's Python 3.9+ with no dependencies. The numbers point to rhythm and register; the skill reads for the rest (openings, closings, signature moves, what you never do).

When you build a profile, `profile` also holds each sample out and checks it against the others. A sample that drifts on three or more features, and clearly more than the rest, gets a warning, because it may be a different register. In testing on one writer's 16 real samples (essays, columns, an About page), it flagged only the About page. It catches one odd sample out; it can't tell that a corpus is half essays and half LinkedIn posts. That's why the skill sorts samples by register first.

### Keep old posts out of new drafts

A profile quotes your writing, so a model can lift a line or a story from an old post into a new one. `overlap` lists any run of eight or more words a draft shares with your samples. Pass your brief as `--source` to allow wording you supplied.

```bash
python3 scripts/voice_stats.py overlap draft.md samples/*.md --source brief.md
```

It exits 1 when it finds a run, 0 when it finds none and 2 on bad input. It matches wording only. A fact retold in new words needs a read, which the skill also does.

### Voice notes and transcripts

Pass dictated or transcribed samples with `--transcript`. They count toward contractions and first and second person. Punctuation, sentence length and paragraphs come from your written samples, because a transcript's are the transcriber's.

```bash
python3 scripts/voice_stats.py profile essays/*.md --transcript talk.md --out voice.json
```

`profile` also leaves out a sample that mostly repeats another, such as the web copy of a newsletter, so copies don't raise the confidence label. A heavily reworded copy isn't caught, so leave those out yourself. Strip shared footers from very short posts, or two different posts can look like copies.

### Check a Substack draft locally

With [substack-mcp](https://github.com/conorbronsdon/substack-mcp) configured
and a measured newsletter profile, pipe a draft directly into the checker.

```sh
substack-mcp export 42 | python3 scripts/check_substack.py - --profile voice.json --publication default
```

Replace 42 with your draft ID. For a named publication use the same key in
both commands, for example `export 42 --publication weekly` and
`--publication weekly`. To work from a saved export, replace `-` with its
JSON path. The export reads Substack. The checker runs locally and never sends
the draft to a model or saves a copy. Keep any saved export private.

Only the converted body is measured. Metadata, the original editor JSON
and paywall markers are excluded. A mismatched key, partial conversion or
unavailable body stops the comparison. Review such drafts manually before
comparing a cleaned Markdown file. The script prints JSON using the same measurements as `compare --json`.
Exit codes match `compare`: 1 when the draft drifts on more features than your samples usually do, 0 otherwise and 2 for input errors.

### Inspect your own edits

```bash
python3 scripts/voice_stats.py diff ai-draft.md what-i-sent.md [more pairs ...]
```

To have avoid-ai-writing enforce your profile, export it as a `--style` config. Em dashes, semicolons, or colons you confirmed you never use become hard `"never"` rules there; absences seen only in your samples are left out.

```bash
python3 scripts/voice_stats.py export-style voice.json --md voice.md --out style.json
```

## See your voice fingerprint

Generate a private, offline dashboard for a draft and its revision. This example uses two fictional reference essays, so the report warns about limited evidence.

```bash
python3 scripts/voice_stats.py profile examples/samples/01-the-migration.md examples/samples/02-on-hiring.md --register "Engineering essays" --out voice-essays.json
python3 scripts/voice_dashboard.py examples/benchmark/personalized.md --before examples/tools-edited.md --profile voice-essays.json --out voice-dashboard.html
```

Open `voice-dashboard.html` in your browser. Filter to **Outside range** to see where the edit deserves a second look. Here contractions go from 5.59 to 78.43 per 1,000 words, crossing the full 23.75–49.4 range. Read the sentences before deciding to change them.

Use your own profile for the same audience and omit `--before` for a single draft. Reports include the register name, counts and measurements. They omit draft text, common opening words and file paths. Keep the report private if your register label or measurements are sensitive. Choose a fresh HTML filename each time. The dashboard command exits 0 on successful generation even if a measure drifts.

The same possible overcorrection appears in `compare --before` and as `overcorrection` on each changed feature in JSON. This warning is independent of distance. A feature can cross the whole range yet end closer to it. Only new or worsened drift affects the comparison exit code.

## Can readers hear the difference?

The [blind benchmark](BENCHMARK.md) creates offline reader ballots, keeps the answer key separate and reports recognition and voice preference by model. It can also test the skill against a [strong plain prompt](BENCHMARK.md#test-against-a-strong-plain-prompt) given the same samples, with a pass mark you set first. Try the fictional example with Python 3.9+.

```bash
python3 scripts/voice_benchmark.py build examples/benchmark/study.json voice-study
```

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

## Did cleanup change my voice?

Save the original and the edited draft. Use the same register you calibrated for the piece.

```bash
python3 scripts/voice_stats.py compare edited.md --before original.md --profile voice.json
```

Try it with the [fictional profile](examples/voice.md) and an intentionally overedited version of one sample.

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

## Modes

- `calibrate`: samples in, `voice.md` (plus `voice.json`) out. Shows you the profile and asks what's wrong with it.
- `write`: draft new text from the profile.
- `edit`: rewrite existing text into your voice without changing any fact, number, name, or caveat.
- `check`: report drift; no rewriting unless asked.
- `refine`: after a draft misses, change one rule, test it on one paragraph, and log it in the profile.

Calibrate can also run a **blind test**: it holds out one of your samples, writes a passage on the same topic, and asks a fresh judge which one you wrote. The judge's reason is usually a rule the profile missed.

Installing the skill does nothing until you ask it to calibrate. It reads only what you point it at.

The profile format is in [templates/voice.md](templates/voice.md). Keep it in your project, or at `~/.config/write-like-me/voice.md` to use it everywhere. With more than one register, name them `voice.newsletter.md`, `voice.linkedin.md`, and so on; the skill picks the one that fits the task.

## Where it fits

| Step | Skill | Job |
|---|---|---|
| 1 | fact-check (coming soon) | Are the claims true? |
| 2 | **write-like-me** | Does it sound like you? |
| 3 | [avoid-ai-writing](https://github.com/conorbronsdon/avoid-ai-writing?utm_source=github&utm_medium=referral&utm_campaign=repo-readme&utm_content=write-like-me) | Does it sound like a model? |

avoid-ai-writing's built-in voice profiles (casual, professional, technical, warm, blunt) are registers anyone can pick. This skill's profile is yours alone. Where they disagree (you love em dashes, avoid-ai-writing flags them), your profile wins, and the change summary says so.

## Use your profile with Substack

Choose the Markdown profile calibrated from your own newsletter samples.
In [Substack MCP builds with voice support](https://github.com/conorbronsdon/substack-mcp/pull/226),
run these commands from the directory containing your profile.

```sh
substack-mcp voice list .
substack-mcp voice config ./voice.newsletter.md
```

Use `./voice.md` for a single profile. With no directory, `voice list`
looks in `~/.config/write-like-me/`. The commands work offline. The second
checks your chosen file and prints settings without the profile text.
Merge the returned `env` entries into your local stdio server configuration
and restart it. Keep existing settings and credentials private.

For multiple publications, use your exact keys from `substack://publications`
and generate one mapping instead of setting a default.

```sh
substack-mcp voice config --map weekly=./voice.newsletter.md --map studio=./voice.studio.md
```

Select the `write_in_my_voice` prompt and your publication. The client
receives the selected profile, including reference excerpts, and can send
it to its model provider. Only configure files you intend to share there.

Try “Check draft 42 against my newsletter profile and suggest three edits.”
The optional [managing-editor](https://github.com/conorbronsdon/managing-editor) skill
can also use a selected profile when
you request voice matching. For a measured drift check, keep using
`voice_stats.py compare` locally with the corresponding `voice.json`.

## Limits

- The numbers are weak evidence of who wrote something. I tested them on 17 of my own political posts from 2019 and 2020. With six in the profile, `compare` failed 17% of my other posts and 53% of plain AI drafts on similar topics. With ten, it was 9% and 21%. Across 36 mixed posts it barely told them apart (23% and 30% with six). Use the numbers to find sentences to reread, not to decide whether a draft sounds like you.
- It calibrates only from writing you did yourself. Imitating a named third party is out of scope.
- Under 1,500 words of samples, the profile is marked low confidence. Under about 150 words, a draft's measurements are noisy and the skill says so.
- One register per profile. A newsletter voice and a legal-memo voice need separate profiles. Pooling them makes the ranges so wide that `check` stops catching drift.
- The blind test is one judge and a few trials. It is a sanity check, not a measurement of how convincing the output is.

## More from me

- [avoid-ai-writing](https://github.com/conorbronsdon/avoid-ai-writing?utm_source=github&utm_medium=referral&utm_campaign=repo-readme&utm_content=write-like-me): audit and rewrite AI writing patterns.
- [What I'm building](https://conorbronsdon.com/builds/?utm_source=github&utm_medium=referral&utm_campaign=repo-readme&utm_content=write-like-me): agent skills, MCP servers, creator tools.
- [Chain of Thought](https://chainofthought.show/?utm_source=github&utm_medium=referral&utm_campaign=repo-readme&utm_content=write-like-me): conversations with the people shipping AI systems.

Authored by [Conor Bronsdon](https://conorbronsdon.com/?utm_source=github&utm_medium=referral&utm_campaign=repo-readme&utm_content=write-like-me) · [GitHub](https://github.com/conorbronsdon) · [X](https://x.com/ConorBronsdon) · [LinkedIn](https://www.linkedin.com/in/conorbronsdon/)

---

## Disclaimer

*This is an independent personal project, not affiliated with, sponsored by, or endorsed by any company. All views expressed are my own.*

## License

MIT

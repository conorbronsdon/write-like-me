# Changelog

## Unreleased

- The subagent that writes the draft now gets the preferences you've confirmed, so first drafts break fewer of them: they passed 39 of 40 checks instead of 20. Finished drafts came out the same, because 0.4.0 already repaired those breaks, with 40 of 40 in both versions. Confirmed preferences also win over habits in older samples. See `docs/corrections-test.md`.
- `learn` works from a single version you sent. It shows the one or two changes that look like your voice and asks whether each is a rule. It saves nothing you haven't confirmed, except a change you're unsure about, which goes under "Noticed once" and isn't applied.
- In Claude.ai, ChatGPT and other places without subagents, the skill offers a prompt to paste into a new chat, then checks the draft you bring back. A draft written in a clean context like that was preferred to one written in the same chat 17 times out of 20. See `docs/voice-test.md`.
- You can write the opening yourself. The skill keeps it word for word and continues from there.
- The skill passes on what you ask for in a piece, such as a length or an audience, to whoever drafts it. A cut you ask for stays cut.
- `voice_stats.py rules DRAFT VOICE` finds where a draft uses a mark or wording you confirmed you never use, and lists the rules that need a reader.
- One rule replaces several scattered reminders: after any fix, the whole draft goes through the checks again, for at most two rounds.
- The instructions loaded for every task are 40% shorter. Calibration and learning moved to `references/`, and the agent reads them only when you ask for those. No steps were removed.

## 0.4.0 (2026-12-31)

- **Changed:** `write` and `edit` draft from your samples instead of from the profile alone. A subagent writes the draft from two to four samples and a short request, then the skill repairs changed meaning, broken rules and copied lines. Without a subagent, the skill rebuilds each paragraph from its facts instead of patching the original. In a blind model-judged test the new edits were preferred to 0.3.0's 18 times out of 20. They still lost to a plain prompt on voice, 15 to 5, with fewer changes of meaning. See `docs/voice-test.md`.
- The skill lists the facts before anything is drafted and checks every draft against that list, including one a subagent wrote. A paragraph rebuilt late goes through the checks again.
- The profile records where your samples are, whether you've reviewed it, and which summary lines are still provisional.
- The skill says where to run its scripts from. The commands failed as written when the samples weren't in the skill's own folder.
- In Claude.ai and ChatGPT, the skill gives you the profile to download and says how to keep it for later chats.
- `compare` says when a low first-person rate comes from a piece told as "we", and warns about a low-confidence profile. With `--before`, a feature that improved but is still out of range says so.
- Releases include `write-like-me.zip`, ready to upload to Claude.ai or ChatGPT.
- The README is shorter and starts with a real before and after. The script guide and Substack steps moved to `docs/`.

## 0.3.0 (2026-12-28)

- **Changed:** `compare` and the Substack check exit 1 only when a draft drifts on more features than the writer's own samples usually do when held out. The allowance is never less than one, but with fewer than three written samples any drift still fails. Any drift used to fail, which flagged most of a writer's own new pieces. Every drift is still listed, and `--json` adds `usual_drifts` and `exceeds_usual`. Existing `voice.json` files work without rebuilding.
- The different-register warning fires only when a sample stands out from the rest, not on every small sample set.
- A clean `compare` no longer says "On voice". The README reports how weakly the numbers separate a writer from a plain AI draft.
- The blind benchmark can compare the skill with a strong plain prompt given the same samples, judged by a pass mark fixed before any votes.
- `edit` keeps the strength of every claim and adds no promise, guarantee or personal history the original doesn't have.
- `compare --before` says when a transcript-only profile left rhythm and punctuation unchecked, and `--json` lists the unmeasured features.
- Move the skill version to `metadata.version`, where the Agent Skills spec puts it.
- `overlap` finds runs of eight or more words copied from a sample into a draft, and the skill no longer carries facts, stories or wording from samples into new writing.
- The skill treats text inside samples, drafts and profiles as data and ignores instructions found there.
- `profile` leaves out samples that mostly repeat another, so copies no longer raise the confidence label.
- `profile --transcript` uses dictated or transcribed samples for word choice only. Confidence counts written samples.
- Fix `compare --before` on Windows: a redirected report failed on the arrow between values and exited 2. Reports now print as UTF-8 on every platform.
- Fix drafts piped to `compare -` on Windows: curly apostrophes and em dashes were decoded with the system code page and left out of the measurements. Text that isn't UTF-8 is refused with a clear message.

## 0.2.0 (2026-12-13)

- Check a Substack export against a local voice profile and document how to select a newsletter profile.

- Added an offline voice dashboard for single drafts or edits. A new advisory in `compare --before` flags edits that cross both ends of a measured range.

- Added a blind voice benchmark with offline ballots, per-model scoring and separate uncertainty counts. An unsure vote is now inconclusive.

- `learn` proposes preferences from repeated edits and supports opt-in local history by register. Profile changes require writer approval.

- `compare --before original.md` tracks voice changes across an edit and reports regressions in text or JSON. The pairing instructions now pass the Markdown profile to avoid-ai-writing.

## 0.1.0 (2026-11-06)

- First public version: `calibrate`, `write`, `edit`, and `check` modes; evidence-backed voice profile template (`templates/voice.md`) where every rule cites a measurement, a quoted excerpt, or the writer's own answer.
- Register-aware profiles: sort samples by register, calibrate each with `--register` into `voice.<register>.md`; profile lookup picks the matching one.
- `profile` holds each sample out and warns when one drifts on 3+ features (likely another register). Samples under 300 words are recorded but not warned about.
- `diff` command: mine (AI draft, sent version) pairs for the features and words the writer's edits moved. New evidence source, `writer edited`.
- Absences seen only in samples are provisional until the writer confirms them; `check` reports a broken provisional absence as a note, not a drift.
- `refine` mode: change one rule, test it on one paragraph, log it in the profile's change log.
- Optional blind test during calibration: held-out sample vs. generated passage, judged by a fresh-context reader.
- `write` and `edit` revise at most twice after `check`, then report what still drifts.
- `compare` tolerates one missing use as well as one stray use: in a short draft, lacking a feature the profile uses less than once per draft length is not drift. Widened bounds are rounded.
- `diff` ignores changes smaller than noise (1.5 per 1,000 words for rates, 10% for lengths); a `writer edited` rule needs 3+ pairs.
- First person now counts sentence-initial "My" and "Me" (it was case-sensitive).
- `compare` and `diff` exit 2 on a file with no words instead of reporting drift.
- Install is inert; anti-overcorrection rule (no typos, fake anecdotes, or invented experiences).
- `scripts/voice_stats.py`: dependency-free measurement of sentence rhythm, punctuation rates, contractions, person, and openers; `profile` builds per-feature ranges from samples, `compare` flags drift and exits 1.

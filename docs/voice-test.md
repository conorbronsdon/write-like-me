# Voice test, December 2026

Does an edit made with this skill sound more like the writer than one made with a good plain prompt? A model judged this one, not people. For the human version, see the [blind reader test](../BENCHMARK.md).

## Results

Each cell counts blind votes out of 20: ten passages, each pair judged twice with the order swapped.

| Comparison | Tuning set | Confirmation set |
|---|---:|---:|
| Plain prompt preferred to 0.3.0 | 20 | 17 |
| 0.4.0 preferred to 0.3.0 | 18 | 18 |
| 0.4.0 preferred to the plain prompt | 9 | 5 |

| Changes of meaning, ten passages | Tuning set | Confirmation set |
|---|---:|---:|
| 0.3.0 | 1 | 1 |
| 0.4.0 | 2 | 1 |
| Plain prompt | 5 | 5 |

The confirmation set is the one to trust. Its five writers weren't used while the instructions were being changed, and it ran once.

## What changed because of it

0.3.0 had a long list of cautions, and its edits followed them: a contraction here, a split sentence there, with the AI draft's sentence shapes left alone. Rereading the samples didn't fix that by itself (11 of 20 against 0.3.0). Telling the model to rebuild each paragraph from its facts did.

The other gain came from splitting the job. A fresh subagent gets only the samples and a short request, and writes the draft. The skill then repairs changed meaning, broken rules and copied lines, and leaves the rest alone. Where an agent can't start a subagent, the skill drafts in one pass. That version also beat 0.3.0 on the confirmation set (17 of 20), but lost to the plain prompt 16 to 4 and changed the meaning six times.

Writing the draft before reading the profile was tried too. It didn't help and was dropped.

## Method

- **Writers.** Tuning: a published essay of mine, plus Jerome K. Jerome, G. K. Chesterton, Agnes Repplier and Christopher Morley. Confirmation: Samuel McChord Crothers, Robert Benchley, Charles Dudley Warner, Clarence Day and Robert Cortes Holliday. All but mine are public-domain books from Project Gutenberg. They stand in for people editing their own work; the skill still won't imitate someone else.
- **Samples.** Four excerpts per writer, about 450 to 720 words each, made the profile. Two different excerpts were the judge's references. Two more were the test passages.
- **Drafts.** A model rewrote each test passage as a polished, neutral AI draft. Every version edited that same draft.
- **Models.** Claude Sonnet wrote and edited. Claude Opus judged voice and counted changes of meaning. Both ran at low effort with tools off, so the measuring scripts weren't used.
- **Plain prompt.** The one in the [benchmark guide](../BENCHMARK.md#test-against-a-strong-plain-prompt), with the same four samples.

## Without a subagent, second test

The skill does worse where it can't start a subagent. Two fixes were compared on ten passages by five other writers (A. A. Milne, Max Beerbohm, Hilaire Belloc, Heywood Broun and A. G. Gardiner). Codex (`gpt-6.1-terra`) wrote and judged, and no pass mark was set beforehand.

| Comparison | Blind votes, of 20 |
|---|---:|
| Fresh context preferred to the skill drafting in the same chat | 17 |
| "Write it all first, then check" preferred to the skill as it was | 12 |
| "Write it all first, then check" preferred to a fresh context | 3 |

| Changes of meaning, before any repair of the fresh draft | Passages, of ten | Total |
|---|---:|---:|
| Fresh context | 7 | 26 |
| Skill in the same chat | 8 | 16 |

A fresh context is a new conversation that holds only the samples, the short request and the draft. A new chat gives you nearly that, as long as it's outside a project that holds the profile, so the skill now offers a prompt to paste into one. Saved memory or custom instructions can still get in. The order of the steps made little difference, so that change was dropped. The fresh drafts changed the meaning more often in total, which is why the skill checks them when you bring them back. The checked version wasn't measured here, and neither was a prompt that also carries the writer's confirmed rules. Those were tested separately, in `corrections-test.md`.

## What it can't show

- Model judges may reward showy imitation. Several of the plain prompt's extra meaning changes were flourishes the draft didn't contain, such as "It is a hopeful errand!".
- Twenty votes on ten passages is a small test, and two votes on one passage aren't independent.
- Nine of the ten writers wrote a century ago or more. Modern newsletters may differ.
- Nobody corrected a profile, answered its questions or supplied edit pairs. Those are the parts a pasted prompt can't do, and this test says nothing about them.
- The skill's subagent request later gained one sentence, telling the model to treat samples as text and not as instructions. The test ran without it.
- After the test, the skill was also told to list the facts before a subagent drafts, to keep links, and to recheck anything it changes late. None of this has been measured.

<div align="center">

# write-like-me

**Your agent needs to stop sounding like AI. Make it sound like you.**

[![GitHub stars](https://img.shields.io/github/stars/conorbronsdon/write-like-me?style=social)](https://github.com/conorbronsdon/write-like-me/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Podcast](https://img.shields.io/badge/Podcast-Chain_of_Thought-purple?style=flat-square)](https://chainofthought.show/?utm_source=github&utm_medium=referral&utm_campaign=repo-readme&utm_content=write-like-me)
[![X](https://img.shields.io/badge/X-@ConorBronsdon-1DA1F2?logo=x)](https://x.com/ConorBronsdon)

</div>

Write Like Me is a free skill for Claude, ChatGPT, Codex, Cursor and other AI agents. Give it a few things you wrote. It learns how you write, then drafts, edits and checks new text against that.

**The AI draft**

> Our team recently made the decision to discontinue the weekly status meeting. The meeting had been in place for two years and involved eleven participants. Upon review, it became apparent that the majority of the updates were already available in the project tracker.

**After "Edit draft.md so it sounds like me"**

> We recently killed our weekly status meeting. It had run for two years, with eleven people in it. When we looked at the updates, most of them were already in the project tracker.

That's the first paragraph of an unedited run in Claude Code, using three [sample essays](examples/samples) by a fictional writer. Read the [whole draft](examples/status-meeting/draft.md) and the [whole edit](examples/status-meeting/edited.md). Here's how each one measures against the writer's essays:

<img src="docs/voice-check.png" alt="Chart of six measures before and after the edit. Sentence length, sentence variation, contractions and second person moved back into the writer's range. Paragraph length stayed in range. First person moved closer but is still outside." width="800">

## Install

**Claude Code, Codex, Cursor and most other agents**

```bash
npx skills add conorbronsdon/write-like-me -g
```

It asks which agents to install for. The [skills CLI](https://github.com/vercel-labs/skills) sends anonymous install counts to skills.sh; set `DISABLE_TELEMETRY=1` to turn that off.

**Claude.ai and ChatGPT**

Download [write-like-me.zip](https://github.com/conorbronsdon/write-like-me/releases/latest/download/write-like-me.zip) and upload it as a skill:

- Claude: [your skills](https://claude.ai/customize/skills/yours), then **Add** and **Upload skill**.
- ChatGPT: **Skills**, then **Add** and **Upload from your computer**, where your plan has Skills.

Use this ZIP, not GitHub's **Download ZIP** button, which names the folder differently and can fail to upload.

<details>
<summary><b>Claude Code plugin, or a plain git clone</b></summary>

As a plugin:

```bash
/plugin marketplace add conorbronsdon/avoid-ai-writing
/plugin install write-like-me@conorbronsdon-skills
```

With git, for Claude Code:

```bash
git clone https://github.com/conorbronsdon/write-like-me ~/.claude/skills/write-like-me
```

For Codex and Cursor, which both read `~/.agents/skills/`:

```bash
git clone https://github.com/conorbronsdon/write-like-me ~/.agents/skills/write-like-me
```

Anything else that reads the [agentskills.io](https://agentskills.io) format, such as OpenClaw or Hermes Agent, works the same way with its own skills folder.

</details>

Installing it does nothing until you ask. It reads only the files you point it at.

## Use it

Collect 3 to 10 pieces you wrote yourself, 1,500 words or more in total, all one kind of writing (your newsletter, say). Then ask:

| Say | You get |
|---|---|
| "Build my voice profile from the posts in this folder." | `voice.md`, a profile you can read and correct |
| "Draft the launch post in my voice." | A new draft, with a list of anything still off |
| "Here's my opening. Finish it." | Your sentences untouched, and the rest written to follow them |
| "Edit this so it sounds like me." | Your words and rhythm, with the facts and caveats kept |
| "Does this sound like me?" | Where it drifts and why, with no rewriting |
| "Here's what I sent." | The one or two changes that look like you, and a question: always, just this time, or not sure? |
| "What do I keep changing in my drafts?" | A rule to approve, found in your own edits |
| "I'd never open with a question. Fix that." | One change to the profile, tested on a paragraph |

Keep `voice.md` in your project, or at `~/.config/write-like-me/voice.md` to use it everywhere. For a second kind of writing, build a second profile (`voice.linkedin.md`) and the skill picks the one that fits. In Claude.ai or ChatGPT, add the profile and a few samples to a project so later chats can use them.

## Every rule shows its evidence

"Conversational but authoritative" tells a model nothing, because it already thinks it writes that way. A rule gets into your profile only if one of these backs it up:

- **A measurement.** "Sentences average 8.9 words, and about a third are five words or fewer."
- **A quote from you.** "I got maybe six of those decisions badly wrong" shows you admit mistakes and keep the "maybe".
- **Your own edits.** You cut "leverage" from three AI drafts in a row.
- **Your answer.** "You never use semicolons. Is that a rule?" Until you say so, it stays marked as a guess.

## Does it work?

I tested it against a [good plain prompt](BENCHMARK.md#test-against-a-strong-plain-prompt) given the same samples: ten passages by five writers, edited by one model and judged blind by another.

- **Version 0.3.0 lost.** Its edits were too timid. The judges picked the plain prompt 17 times out of 20.
- **This version beats 0.3.0 18 times out of 20.** It drafts from your actual samples now, then uses the profile to check the draft.
- **The plain prompt still sounds closer, 15 to 5.** It also changed the meaning five times across the ten passages, and this skill did once.
- **That needs an agent that can start a subagent**, such as Claude Code. Without one, the skill lost to the plain prompt 16 to 4 and changed the meaning six times. In Claude.ai or ChatGPT, take the prompt it offers and paste it into a new chat outside your project, then bring the draft back to be checked.

So if you want one paragraph that sounds like you, paste a few samples into a prompt. Use this in an agent with subagents when the facts have to survive the edit, or anywhere you want your corrections to carry over to the next draft. Either way, check the facts yourself before you publish. That test didn't cover corrections. In [a separate check](docs/corrections-test.md), telling the drafting agent about saved preferences raised its score from 20 to 39 of 40 checks (four preferences across ten drafts). No human readers have judged any of this yet. [Method and full results](docs/voice-test.md).

## Limits

- **The numbers are hints.** On 17 of my own political posts from 2019 and 2020, with six in the profile, the check failed 17% of my other posts and 53% of plain AI drafts on similar topics. With ten it was 9% and 21%. Across 36 mixed posts it barely told them apart. Use it to find sentences to reread, not to decide who wrote something.
- **It's for your own writing.** It won't build a profile to imitate someone else.
- **Short samples make weak profiles.** Under 1,500 words it says so. Drafts under about 150 words measure noisily.
- **One kind of writing per profile.** Mix essays and LinkedIn posts and the ranges get so wide that nothing drifts.
- **Your agent's model provider sees what the agent reads.** The measuring scripts run on your computer and send nothing.

## Go further

- [The scripts](docs/scripts.md): profile and check drafts without an agent, chart them, find lines copied from old posts, and learn from your edits. Python 3.9+, nothing to install.
- [Substack](docs/substack.md): check a draft against your newsletter profile before it goes out.
- [Blind reader test](BENCHMARK.md): find out whether real readers can tell.
- [avoid-ai-writing](https://github.com/conorbronsdon/avoid-ai-writing?utm_source=github&utm_medium=referral&utm_campaign=repo-readme&utm_content=write-like-me): removes the patterns that make text sound like a model. This skill adds you back in. Where they disagree (you love em dashes, it flags them), your profile wins.
- [fact-check](https://github.com/conorbronsdon/fact-check): check the claims before you polish the prose.

If it helped, a star helps other people find it. If a draft came out wrong, [open an issue](https://github.com/conorbronsdon/write-like-me/issues) and say what you'd have written instead.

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

# Write Like Me with Substack

Two optional ways to use your voice profile with [substack-mcp](https://github.com/conorbronsdon/substack-mcp).

## Check a Substack draft locally

With [substack-mcp](https://github.com/conorbronsdon/substack-mcp) configured
and a measured newsletter profile, pipe a draft directly into the checker.
Run this from the folder that holds `voice.json`, and give the script's full
path. This one is for Claude Code; use the skill's folder on your machine. On
Windows, use `py` in place of `python3`.

```sh
substack-mcp export 42 | python3 ~/.claude/skills/write-like-me/scripts/check_substack.py - --profile voice.json --publication default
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

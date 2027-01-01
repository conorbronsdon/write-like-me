import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import voice_stats  # noqa: E402
from voice_stats import (build_profile, compare, edit_diff, export_style, infer_quotes, measure,  # noqa: E402
                         usual_drifts)

PUNCHY = ("I tried it. It broke. So I read the logs for an hour, and the answer was "
          "sitting in line three the whole time — a typo in a config file nobody "
          "had touched since March. Fixed. ") * 20
# Two more pieces in PUNCHY's rhythm with their own words.
PUNCHY_2 = ("I called them. Nobody answered. Then I drove to the office in the rain, and the door was "
            "propped open with a chair all day — a broken lock on a building nobody "
            "had checked since August. Typical. ") * 20
PUNCHY_3 = ("I wrote one. They hated it. But I kept the second draft for a year, and the opening was "
            "better than anything we sent them later — a plain line about a bridge nobody "
            "had crossed since winter. Lucky. ") * 20
EVEN = ("The system processes incoming requests in a consistent manner. "
        "The team reviews each result against the documented criteria. "
        "The process ensures quality across every stage of delivery. ") * 20


class Measure(unittest.TestCase):
    def test_counts_words_and_sentences(self):
        m = measure("One two three. Four five? Six!")
        self.assertEqual(m["words"], 6)
        self.assertEqual(m["sentences"], 3)
        self.assertEqual(m["sentence_mean"], 2.0)

    def test_spread_separates_varied_from_even(self):
        self.assertGreater(measure(PUNCHY)["sentence_spread"], 5)
        self.assertLess(measure(EVEN)["sentence_spread"], 1)

    def test_punctuation_rates(self):
        m = measure("I can't stop — really; it's fine (mostly). Is it? Yes! " * 10)
        for key in ("em_dash_per_1k", "semicolon_per_1k", "paren_per_1k",
                    "question_per_1k", "exclaim_per_1k", "contraction_per_1k",
                    "first_person_per_1k"):
            self.assertGreater(m[key], 0, key)

    def test_ignores_code_frontmatter_urls_headings(self):
        text = ("---\ntitle: x; y\n---\n# Heading; here\n\n```\na; b; c — d\n```\n\n"
                "See [docs](https://e.com/a;b) and `x;y` now.\n")
        m = measure(text)
        self.assertEqual(m["semicolon_per_1k"], 0)
        self.assertEqual(m["em_dash_per_1k"], 0)
        self.assertEqual(m["colon_per_1k"], 0)

    def test_byte_order_mark_does_not_hide_frontmatter(self):
        body = "I went home. It was late.\n"
        fm = "---\ntitle: A: b\ndate: 2024: x\n---\n"
        m = measure("\ufeff" + fm + body)
        self.assertEqual(m["words"], 6)
        self.assertEqual(m["colon_per_1k"], 0)
        self.assertEqual(m, measure(fm + body))

    def test_byte_order_mark_without_frontmatter_keeps_text(self):
        m = measure("\ufeffNote: I went home.\n---\nIt was late.\n")
        self.assertEqual(m["words"], 7)
        self.assertEqual(m["colon_per_1k"], 142.86)

    def test_first_person_counts_sentence_initial_my_and_me(self):
        m = measure("My team shipped it. Me too. I agree.")
        self.assertAlmostEqual(m["first_person_per_1k"], 3000 / 8, places=1)

    def test_lowercase_i_is_not_first_person(self):
        self.assertEqual(measure("Press i to insert text here.")["first_person_per_1k"], 0)

    def test_paragraph_mean(self):
        self.assertEqual(measure("A b. C d.\n\nE f.")["paragraph_mean"], 1.5)

    def test_empty(self):
        self.assertEqual(measure("")["words"], 0)


class ProfileAndCompare(unittest.TestCase):
    def setUp(self):
        self.profile = build_profile({"a": PUNCHY, "b": PUNCHY_2, "c": PUNCHY_3})

    def test_low_confidence_when_small(self):
        self.assertEqual(build_profile({"a": "Short text here."})["confidence"], "low")

    def test_on_voice_draft_has_no_drift(self):
        self.assertEqual(compare(PUNCHY, self.profile)["drifts"], [])

    def test_off_voice_draft_drifts_on_rhythm(self):
        feats = {d["feature"] for d in compare(EVEN, self.profile)["drifts"]}
        self.assertIn("sentence_spread", feats)
        self.assertIn("first_person_per_1k", feats)

    def test_zero_rate_tolerates_one_stray_use(self):
        prof = build_profile({"a": EVEN, "b": EVEN, "c": EVEN})
        draft = EVEN + "One more; really."
        feats = {d["feature"] for d in compare(draft, prof)["drifts"]}
        self.assertNotIn("semicolon_per_1k", feats)

    def test_short_draft_missing_one_expected_use_is_not_drift(self):
        # Profile uses parentheses at ~4 per 1,000 words; a 150-word draft
        # would expect well under one, so having none is not drift.
        text = ("We moved the service in a weekend and it held. (Mostly.) " +
                "The tests caught two bugs before launch and the rest were small. " * 20)
        prof = build_profile({"a": text, "b": text, "c": text})
        draft = "The tests caught two bugs before launch and the rest were small. " * 12
        feats = {d["feature"] for d in compare(draft, prof)["drifts"]}
        self.assertNotIn("paren_per_1k", feats)

    def test_long_draft_missing_a_frequent_feature_still_drifts(self):
        feats = {d["feature"] for d in compare(EVEN * 3, self.profile)["drifts"]}
        self.assertIn("first_person_per_1k", feats)
        self.assertIn("em_dash_per_1k", feats)

    def test_ranges_are_rounded(self):
        res = compare("One two three four five. " * 7, self.profile)
        for d in res["drifts"]:
            for v in d["range"]:
                self.assertEqual(v, round(v, 2))

    def test_short_flag(self):
        self.assertTrue(compare("Too short.", self.profile)["short"])

    def test_register_label_stored(self):
        self.assertEqual(build_profile({"a": PUNCHY}, "newsletter")["register"], "newsletter")


class UsualDrift(unittest.TestCase):
    """The writer's own held-out samples set how much drift is normal."""

    def profile(self, *counts, transcripts=0):
        prof = build_profile({"a": PUNCHY, "b": PUNCHY_2, "c": PUNCHY_3})
        prof["samples"] = {str(i): {"words": 500, "holdout_drifts": ["x"] * n} for i, n in enumerate(counts)}
        for i in range(transcripts):
            prof["samples"][f"t{i}"] = {"words": 500, "holdout_drifts": ["x"] * 9, "transcript": True}
        return prof

    def test_baseline_is_the_typical_sample(self):
        for counts, usual in (((0, 0, 0), 1), ((1, 2, 6), 2), ((1, 2, 3, 6), 3), ((4, 4, 5), 4),
                              ((9, 9), None), ((), None)):
            self.assertEqual(usual_drifts(self.profile(*counts)), usual, counts)

    def test_transcripts_do_not_set_the_baseline(self):
        self.assertEqual(usual_drifts(self.profile(1, 1, 2, transcripts=4)), 1)
        self.assertIsNone(usual_drifts(self.profile(1, 1, transcripts=4)))

    def test_profile_without_holdout_data_fails_on_any_drift(self):
        prof = self.profile(1, 1, 1)
        for sample in prof["samples"].values():
            del sample["holdout_drifts"]
        result = compare(EVEN, prof)
        self.assertEqual((result["usual_drifts"], result["exceeds_usual"]), (None, True))
        self.assertFalse(compare(PUNCHY, prof)["exceeds_usual"])

    def test_only_more_than_usual_exceeds(self):
        n = len(compare(EVEN, self.profile())["drifts"])
        self.assertGreater(n, 1)
        for prof, exceeds in ((self.profile(n, n, n), False), (self.profile(n - 1, n - 1, n - 1), True),
                              (self.profile(n, n), True)):
            result = compare(EVEN, prof)
            self.assertEqual((len(result["drifts"]), result["exceeds_usual"]), (n, exceeds))
        self.assertFalse(compare(PUNCHY, self.profile())["exceeds_usual"])

    def test_cli_exit_code_and_wording(self):
        n = len(compare(EVEN, self.profile())["drifts"])
        with tempfile.TemporaryDirectory() as d:
            draft, prof = os.path.join(d, "d.md"), os.path.join(d, "voice.json")
            with open(draft, "w", encoding="utf-8") as fh:
                fh.write(EVEN)
            for held, usual, code, says in ((n, n, 0, "within the expected variation"), (n - 1, n - 1, 1, "more than expected"),
                                            (0, 1, 1, "more than expected")):
                with open(prof, "w", encoding="utf-8") as fh:
                    json.dump(self.profile(held, held, held), fh)
                r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "voice_stats.py"),
                                    "compare", draft, "--profile", prof],
                                   capture_output=True, encoding="utf-8")
                self.assertEqual((r.returncode, r.stdout.count("drift: ")), (code, n))
                self.assertIn(f"{n} drifting", r.stdout)
                self.assertIn(f"allows up to {usual} (the writer's typical held-out sample, or one if that is lower)", r.stdout)
                self.assertIn(says, r.stdout)


class Registers(unittest.TestCase):
    """Holdout check: a sample in another register must warn; one register must not."""

    def test_mixed_register_warns_on_the_odd_sample(self):
        prof = build_profile({"a": PUNCHY, "b": PUNCHY_2, "c": PUNCHY_3, "memo": EVEN})
        self.assertEqual(len(prof["warnings"]), 1)
        self.assertIn("memo", prof["warnings"][0])
        self.assertGreaterEqual(len(prof["samples"]["memo"]["holdout_drifts"]), 3)

    def test_one_register_does_not_warn(self):
        prof = build_profile({"a": PUNCHY, "b": PUNCHY_2, "c": PUNCHY_3})
        self.assertEqual(len(prof["samples"]), 3)
        self.assertEqual(prof["warnings"], [])

    def test_short_odd_sample_records_drift_but_does_not_warn(self):
        short_even = EVEN[:len(EVEN) // 4]  # about 70 words: too noisy to warn on
        prof = build_profile({"a": PUNCHY, "b": PUNCHY_2, "c": PUNCHY_3, "memo": short_even})
        self.assertEqual(prof["warnings"], [])
        self.assertTrue(prof["samples"]["memo"]["holdout_drifts"])

    def test_a_sample_must_stand_out_from_the_rest_to_warn(self):
        # One sample's drifts, then the other three's: steady, scattered, two odd ones.
        for odd, others, warned in ((3, (0, 0, 0), ["odd"]), (3, (0, 0, 1), ["odd"]), (2, (0, 0, 0), []),
                                    (3, (1, 1, 1), []), (3, (3, 3, 3), []), (4, (1, 1, 4), ["2", "odd"])):
            held = {str(i): ["x"] * n for i, n in enumerate(others)}
            held["odd"] = ["x"] * odd
            samples = {"0": PUNCHY, "1": PUNCHY_2, "2": PUNCHY_3, "odd": EVEN}
            with mock.patch("voice_stats.holdout", return_value=held):
                warnings = build_profile(samples)["warnings"]
            self.assertEqual([w.split()[0] for w in warnings], warned, (odd, others))

    def test_written_samples_and_transcripts_are_judged_among_their_own_kind(self):
        texts = {"0": PUNCHY, "1": PUNCHY_2, "2": PUNCHY_3, "odd": EVEN}
        held = {"0": [], "1": [], "2": [], "odd": ["x"] * 3}
        for spoken, warned in ((("0", "1", "2"), 0), (("0", "1"), 0), (("0",), 1), ((), 1), (("odd",), 0),
                               (("0", "1", "odd"), 1)):
            with mock.patch("voice_stats.holdout", return_value=held):
                prof = build_profile(texts, transcripts=set(spoken))
            self.assertEqual(len(prof["warnings"]), warned, spoken)

    def test_two_samples_skip_holdout(self):
        self.assertEqual(build_profile({"a": PUNCHY, "b": EVEN})["warnings"], [])


AI_DRAFT = ("In today's landscape, teams must leverage robust tooling to navigate complexity. "
            "This comprehensive approach ensures seamless delivery and empowers developers. ") * 5
SENT = ("Teams need better tools. I've watched three migrations stall on one config bug. "
        "Fix that first. ") * 5


class EditDiff(unittest.TestCase):
    def test_reports_direction_and_pair_counts(self):
        res = edit_diff([(AI_DRAFT, SENT), (AI_DRAFT, SENT)])
        self.assertEqual(res["pairs"], 2)
        self.assertEqual(res["features"]["first_person_per_1k"]["pairs_up"], 2)
        self.assertEqual(res["features"]["sentence_mean"]["pairs_down"], 2)
        self.assertIn(("leverage", 2), res["words_cut"])
        self.assertIn(("config", 2), res["words_added"])

    def test_stopwords_and_unchanged_features_are_not_reported(self):
        res = edit_diff([(AI_DRAFT, SENT)])
        cut = {w for w, _ in res["words_cut"]}
        self.assertNotIn("to", cut)
        self.assertNotIn("semicolon_per_1k", res["features"])

    def test_one_word_edits_are_noise(self):
        long_s = "The deploy finished and the team went home early that day " * 3
        pairs = [(long_s + "quickly.", long_s + "."), (long_s + "honestly.", long_s + ".")]
        self.assertEqual(edit_diff(pairs)["features"], {})

    def test_identical_pair_reports_nothing(self):
        res = edit_diff([(SENT, SENT)])
        self.assertEqual(res["features"], {})
        self.assertEqual(res["words_cut"], [])


# Vendored from avoid-ai-writing at commit 465d00e0a6004851564e4ca1781eec11d582652e:
#   examples/prose.json -> tests/fixtures/avoid-ai-writing-prose.json (verbatim)
#   scripts/check-style.js KNOWN -> STYLE_MECHANICS below
# https://github.com/conorbronsdon/avoid-ai-writing/tree/465d00e0a6004851564e4ca1781eec11d582652e
STYLE_EXAMPLE = os.path.join(HERE, "fixtures", "avoid-ai-writing-prose.json")
STYLE_MECHANICS = {
    "quotes": ["straight", "curly"],
    "headings": ["sentence", "title"],
    "latinAbbrev": ["parentheses", "never", "any"],
    "emDash": ["sparing", "deliberate", "never"],
    "colons": ["never", "any"],
    "semicolons": ["never", "any"],
    "spellNumbersUpTo": int,
    "serialComma": bool,
}

VOICE_MD = """# Voice profile: Sam

## Summary (hold this in mind while drafting)

1. Says the point first, then the evidence.
2. Short punches between long explanations; spread 9.8 words.
3. States positions flatly; rarely hedges.
4. Names the specific tool, person, and number.
5. No em dashes.

## Never (hard rules: confirmed)
{never}

## Probably never (provisional: absent from the samples, not yet confirmed)
{probably}
"""
NO_DASH = PUNCHY.replace(" — ", ", ").replace("I tried", "I'd tried")  # 0 em dashes
ONE_DASH = NO_DASH + " Then — finally — done. "  # 2 dashes in 723 words
LOW_DASH = NO_DASH * 2 + " Then — done. "  # 1 dash in 1,442 words


def voice_md(never="", probably=""):
    return VOICE_MD.format(never=never, probably=probably)


class RuleCheck(unittest.TestCase):
    SAID = " Evidence: writer said it, 2026-12-31."

    def found(self, rule, draft, heading="Never (hard rules: confirmed)", said=None):
        md = f"## {heading}\n- {rule}{self.SAID if said is None else said}\n"
        return [b["found"] for b in voice_stats.broken_rules(draft, md)["broken"]]

    def test_each_mark_and_quoted_word_is_found(self):
        for rule, draft, hit in (
                ("Semicolons.", "It rained; we left.", ";"),
                ("Em dashes.", "It rained — we left.", "—"),
                ("Em dashes.", "It rained -- we left.", "--"),
                ("Never use a semicolon.", "It rained; we left.", ";"),
                ("Avoid using semicolons.", "It rained; we left.", ";"),
                ("No em dashes, no semicolons.", "It rained; we left.", ";"),
                ('Never use "...".', "Well... it rained.", "..."),
                ("**Colons.**", "One thing: rain.", ":"),
                ("Colons.", "Rules:3 of them.", ":"),
                ("Exclamation marks.", "It rained!", "!"),
                ("Em dashes.", "It rained&mdash;we left.", "—"),
                ("Semicolons.", "It rained&#59; we left.", ";"),
                ("Ellipses.", "It rained...", "..."),
                ('The word "leverage".', "We Leverage rain.", "Leverage"),
                ("“don't worry”.", "Oh, don’t worry about it.", "don’t worry")):
            with self.subTest(rule=rule, draft=draft):
                self.assertEqual(self.found(rule, draft), [hit])

    def test_quotes_code_and_lookalikes_are_left_alone(self):
        rule = 'Never use semicolons, em dashes, colons, exclamation marks or "leverage"'
        for draft in ('She said "rain; leverage" twice.', "She said “rain — now” twice.",
                      "> rain; leverage\n\nWe left.", "Run `a;b` now.", "```\na;b\n```\nWe left.",
                      "Pass --json at 3:30.", "We leveraged it.", "See [it](https://a.b/c;d).",
                      "| a | b |\n|:--|--:|\n| c | d |", "<!-- a; b -->\nWe left.", "AT&amp;T called.",
                      "---\ntitle: Notes; more\n---\n\nWe left.", "![Chart](c.png) shows it.",
                      "See [docs].\n\n[docs]: https://a.b", "'Stop; now,' she said.",
                      "‘Don’t; now,’ she said.", "> Someone said this\ncontinues; here\n\nWe left.",
                      "'" + "It rained and " * 100 + "stopped; now,' she said."):
            with self.subTest(draft=draft):
                self.assertEqual(self.found(rule, draft), [])

    def test_a_hit_inside_quotes_is_listed_apart(self):
        for draft in ('We call it "leverage" here.', "We call it ‘leverage’ here.", "We call it 'leverage' here."):
            with self.subTest(draft=draft):
                res = voice_stats.broken_rules(draft, f'## Never\n- "leverage".{self.SAID}\n')
                self.assertEqual((res["broken"], [q["found"] for q in res["quoted"]]), ([], ["leverage"]))

    def test_prose_near_a_lookalike_is_still_checked(self):
        for draft in ("We shipped R&D; they cheered.", "He is 5'11\" tall; she is 5'6\" tall.",
                      "It's late; the dogs' bowl is empty.", "Get 'em; it's the dogs' turn.",
                      "> Quoted.\n\nOurs; yes.", "> Quoted.\n- Ours; yes.",
                      "Show `<!--` here; go on. <!-- a; b -->", "```\n<!--\n```\nOurs; yes. <!-- c -->"):
            with self.subTest(draft=draft):
                self.assertEqual(self.found("Semicolons.", draft), [";"])

    def test_a_provisional_rule_the_writer_spoke_to_is_left_to_a_reader(self):
        for note in ("writer said they were unsure; provisional.", "writer said, once provisional.",
                     "writer edited 2 of 2; no longer provisional."):
            res = voice_stats.broken_rules("a; b", f"## Never\n- Semicolons. Evidence: {note}\n")
            self.assertEqual((res["broken"], res["checked"]), ([], []))
            self.assertEqual(res["manual"], [f"Semicolons. Evidence: {note}"])

    def test_quoted_terms_keep_their_edges(self):
        self.assertEqual(self.found('Never use "C++".', "We ship C++11. We like C++."), ["C++"])
        self.assertEqual(self.found('Never use "@handle".', "me@handle or @handle"), ["@handle"])
        self.assertEqual(self.found('Never use the word "evidence:".', "The evidence: none."), ["evidence:"])

    def test_link_targets_are_skipped_but_not_the_prose_beside_them(self):
        for draft in ("[doc]: ./a;b", "[mail]: mailto:me@example.com", "Write to <mailto:a;b@example.com>."):
            self.assertEqual(self.found("Semicolons.", draft), [])
            self.assertEqual(self.found("Colons.", draft), [])
        self.assertEqual(self.found("Semicolons.", "[^1]: One; two."), [";"])
        for text in ("We won![1]", "We won![1](https://a.com)", "We won![1][ref]", "**We won!**[1](https://a.com)", "We won! ![alt](a.png)", "We won! (![alt](a.png))"):
            self.assertEqual(self.found("Exclamation marks.", text), ["!"], text)
        self.assertEqual(self.found("Exclamation marks.", "![alt](a.png) ![alt][ref]"), [])

    def test_punctuation_after_a_url_counts_and_inside_one_does_not(self):
        url = "https://example.com/a;b"
        self.assertEqual(self.found("Semicolons.", f"Visit {url}; then leave."), [";"])
        self.assertEqual(self.found("Exclamation marks.", f"Visit {url}!"), ["!"])
        self.assertEqual(self.found("Em dashes.", f"Visit {url}—then leave."), ["—"])
        for draft in (f"Visit {url} now.", f"Visit [it]({url}) now.", f"Visit [it]({url}).", f"({url})", f"<{url}>"):
            self.assertEqual(self.found("Semicolons.", draft), [], draft)

    def test_any_script_and_a_lone_heading_are_checked(self):
        with tempfile.TemporaryDirectory() as d:
            draft, voice = Path(d, "d.md"), Path(d, "v.md")
            voice.write_text("## Never\n- Em dashes. Evidence: writer said.\n", encoding="utf-8")
            for text, code in (("今日は雨—明日は晴れ。", 1), ("今日は雨。", 0), ("# Rain—wind", 1), ("...", 2)):
                draft.write_text(text, encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(voice_stats.main(["rules", str(draft), str(voice)]), code)

    def test_no_profile_layout_loses_a_confirmed_rule(self):
        said = "Evidence: writer said, 2026-12-31."
        parsed = ("- {0}. {2}\n- {1}. {2}", "1. {0}. {2}\n2. {1}. {2}", "{0}. {2}\n{1}. {2}", "- {0}.\n  {2}\n- {1}.\n  {2}",
                  "- {0}.\n  - {2}\n- {1}.\n  - {2}", "- **{0}.** **Evidence:** writer said.\n- **{1}.** *Evidence*: writer said.",
                  "- {0} ({2})\n- {1} ({2})", "- {0} — {2}\n- {1} — {2}", "### Marks\n- {0}. {2}\n\n### More\n- {1}. {2}")
        listed = ("- {0} (writer said)\n- {1} (writer said)", "{0} (writer said)\n{1} (writer said)",
                  "| Rule | Evidence |\n|---|---|\n| {0} | writer said |\n| {1} | writer said |")
        for layout in parsed + listed:
            checks, manual = voice_stats.written_rules("## Never\n" + layout.format("Semicolons", "Em dashes", said) + "\n")
            self.assertEqual(len(checks), 2 if layout in parsed else 0, layout)
            kept = " ".join([rule for rule, _ in checks] + manual)
            self.assertTrue("Semicolons" in kept and "Em dashes" in kept, layout)
        ways = ("{0}. " + said, "{0} (writer said)", "{0}.\n" + said, "- {0}. " + said, "- {0} (writer said)",
                "- {0}.\n  " + said, "- {0}.\n  - " + said, "{0}. Writer edited 3 of 3.", "- {0}. Evidence: writer said in\n  June.")
        for first in ways:
            for second in ways:
                for gap in ("\n", "\n\n"):
                    text = "## Never\n" + first.format("Semicolons") + gap + second.format("Em dashes") + "\n"
                    checks, manual = voice_stats.written_rules(text)
                    kept = " ".join([rule for rule, _ in checks] + manual)
                    self.assertTrue("Semicolons" in kept and "Em dashes" in kept, text)

    def test_everyday_markdown_never_hides_a_hit(self):
        for text in ("*{}*", "**{}**", "_{}_", "__{}__", "***{}***", "~~{}~~", "[{}](https://a.com)", "[{}][ref]",
                     "<b>{}</b>", "({})", "{}, so", "{}.", "{}—so", "—{}", "{}/so", "{}-ish", "{}&nbsp;so", "{}[1]", "{}[^1]"):
            self.assertEqual(self.found('Never use "very".', f"It is {text.format('very')} good"), ["very"], text)
        for mark, rule in ((";", "Semicolons."), ("!", "Exclamation marks."), ("—", "Em dashes."), (":", "Colons.")):
            for text in ("one{} two", "**one**{} two", "[one](u){} two", "[one][ref]{} two", "*one{}* two", "# one{} two",
                         "- one{} two", "- [ ] one{} two", "1. one{} two", "| one{} two | b |", "one[1]{} two", "`x`{} two"):
                self.assertEqual(self.found(rule, text.format(mark)), [mark], (rule, text))

    def test_inline_code_of_any_width_is_skipped(self):
        for text in ("Use ``a;b`` here.", "Use `` a`;b `` here.", "Use `a;b` here.", "Use ```a;b``` here."):
            self.assertEqual(self.found("Semicolons.", text), [], text)
        self.assertEqual(self.found("Semicolons.", "Use ``a`` here; then `b`."), [";"])

    def test_formatting_inside_a_phrase_does_not_hide_it(self):
        for text in ("at the **end of the day**", "*at the end* of the day", "at the _end_ of the day",
                     "at the [end of the day](https://a.com)", "__At the end__ of the day", "at the end of the ~~day~~", "at the <b>end</b> of the day",
                     "at the **[end](https://a.com)** [1] of the day"):
            self.assertEqual(len(self.found('The phrase "at the end of the day".', text)), 1, text)
        for mark in ("[1]", "[^1]", "[^note]", "[1](https://a.com)", "[1, 2]", "[1–3]", "[1][2]", "[Smith 2020]", "[a]"):
            self.assertEqual(self.found('Never use "very".', f"This is very{mark} good."), ["very"], mark)
        for text in ("See [2024](https://a.com).", "([2024](https://a.com))", "**[2024](https://a.com)**", "[2024][ref]"):
            self.assertEqual(self.found('Never use "2024".', text), ["2024"], text)
        for text in ("at the end[1, 2] of the day", "at the end [1] of the day", "at the end [^1] of the day",
                     "at the end[1](https://a.com) of the day", "at the end [1](https://a.com)[2](https://b.com) of the day",
                     "at the [end](https://a.com)[1](https://b.com) of the day"):
            self.assertEqual(len(self.found('The phrase "at the end of the day".', text)), 1, text)
        self.assertEqual(self.found("Semicolons.", "It rained.[1; 2]"), [])
        self.assertEqual(self.found('Never use "snake_case".', "Use snake_case here."), ["snake_case"])

    def test_noticed_once_is_not_a_rule(self):
        res = voice_stats.broken_rules("a; b", "## Noticed once\n- Semicolons. Evidence: writer edited.\n")
        self.assertEqual((res["broken"], res["checked"], res["manual"]), ([], [], []))

    def test_a_confirmed_rule_is_never_dropped_for_its_layout(self):
        for said in (" **Evidence:** writer said.", " evidence: Writer said."):
            self.assertEqual(self.found("Semicolons.", "a; b", said=said), [";"])
        for nested in ("  - Evidence: writer said.", "    * **Evidence:** writer said."):
            res = voice_stats.broken_rules("a; b", f"## Never\n- Semicolons.\n{nested}\n- Em dashes.\n{nested}\n")
            self.assertEqual((len(res["checked"]), len(res["broken"])), (2, 1))
        res = voice_stats.broken_rules("Evidence shows we delve.", '## Never\n- Never use "delve". Evidence: writer said.\n'
                                       '- "Evidence". Evidence: writer said.\n')
        self.assertEqual([hit["found"] for hit in res["broken"]], ["delve", "Evidence"])
        for gap in ("\n", "\n\n"):
            res = voice_stats.broken_rules("a; b — c", "## Never\nSemicolons. Evidence: writer said." + gap
                                           + "Em dashes. Evidence: writer said.\n")
            self.assertEqual([hit["found"] for hit in res["broken"]], [";", "—"])
        res = voice_stats.broken_rules("a; b", "## Never\nSemicolons. Evidence: writer said.\n")
        self.assertEqual(len(res["broken"]), 1)
        for rule in ("Semicolons (writer said)", 'Semicolons ("writer said")'):
            self.assertEqual(voice_stats.broken_rules("a; b", f"## Never\n- {rule}\n")["manual"], [rule])

    def test_numbered_rules_and_the_word_provisional(self):
        md = f"## Summary\n1. Never use semicolons.{self.SAID}\n2) Short words win.{self.SAID}\n"
        res = voice_stats.broken_rules("a; b", md)
        self.assertEqual(([b["found"] for b in res["broken"]], res["manual"]), ([";"], ["Short words win."]))
        self.assertEqual(self.found('The word "provisional".', "A provisional plan."), ["provisional"])

    def test_stray_marks_stay_fast(self):
        start = time.perf_counter()
        for mark in ("'a ", "‘", "“", '"', "> a\nb\n", "|-", "&a", "a 'b", "<!--", "`", "```\n"):
            self.found('Semicolons, "a b".', mark * 20000)
        self.assertLess(time.perf_counter() - start, 20)

    def test_headings_and_lists_are_checked(self):
        self.assertEqual(self.found("Semicolons", "# Rain; wind\n\n- one; two"), [";", ";"])

    def test_only_confirmed_rules_count(self):
        self.assertEqual(self.found("Semicolons.", "a; b", said=" Evidence: absent from 5 of 5."), [])
        self.assertEqual(self.found("Never use semicolons.", "a; b", heading="Probably never"), [])

    def test_other_headings_count_but_the_change_log_does_not(self):
        rule = "Never use semicolons."
        self.assertEqual(self.found(rule, "a; b", heading="Closings"), [";"])
        self.assertEqual(self.found(rule, "a; b", heading="Change log"), [])

    def test_a_preference_is_a_ban_only_when_it_says_so(self):
        for rule in ("Use semicolons.", "Semicolons."):
            self.assertEqual(self.found(rule, "a; b", heading="Learned preferences"), [])
        self.assertEqual(self.found("Never use semicolons.", "a; b", heading="Learned preferences"), [";"])

    def test_rules_it_cannot_check_are_listed_not_guessed(self):
        for rule in ("Exclamation marks, except in greetings.", 'Never use "utilize", use "use".',
                     'Never open with "so".', "Semicolons in newsletters.", 'Never use "No."', 'Never use "so," or "it"'):
            with self.subTest(rule=rule):
                res = voice_stats.broken_rules('Use it; so utilize it!', f"## Never\n- {rule}{self.SAID}\n")
                self.assertEqual((res["broken"], res["manual"]), ([], [rule]))

    def test_a_rule_that_wraps_keeps_its_evidence(self):
        self.assertEqual(self.found('The phrase "at the end\n  of the day".', "At the end of the day, rain."),
                         ["At the end of the day"])

    def test_cli_reports_and_exits_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft, voice = Path(tmp, "d.md"), Path(tmp, "voice.md")
            voice.write_text(f"## Never\n- Semicolons.{self.SAID}\n- Hype.{self.SAID}\n", encoding="utf-8")
            for text, code in (("It rained; we left.", 1), ("It rained.", 0)):
                draft.write_text(text, encoding="utf-8")
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(voice_stats.main(["rules", str(draft), str(voice)]), code)
                self.assertIn("check by reading: Hype.", out.getvalue())


class ExportStyle(unittest.TestCase):
    def mech(self, samples, md=None):
        return export_style(build_profile(samples), md)["style"]["mechanics"]

    def test_confirmed_em_dash_absence_exports_never(self):
        md = voice_md(never="- Em dashes. Evidence: writer said (2026-11-01).")
        self.assertEqual(self.mech({"a": NO_DASH}, md)["emDash"], "never")

    def test_writer_edited_absence_exports_never(self):
        md = voice_md(never="- Semicolons. Evidence: writer edited: cut in 3 of 3 pairs.\n"
                            "- Colons in prose. Evidence: writer said.")
        mech = self.mech({"a": NO_DASH}, md)
        self.assertEqual(mech["semicolons"], "never")
        self.assertEqual(mech["colons"], "never")
        self.assertNotIn("emDash", mech)

    def test_provisional_absence_exports_nothing(self):
        md = voice_md(probably="- Em dashes. Evidence: 0 of 3 samples.\n"
                               "- Semicolons. Evidence: 0 of 3 samples.")
        mech = self.mech({"a": NO_DASH}, md)
        self.assertNotIn("emDash", mech)
        self.assertNotIn("semicolons", mech)

    def test_never_without_confirming_evidence_is_not_exported(self):
        md = voice_md(never="- Em dashes. Evidence: 0 of 3 samples.")
        res = export_style(build_profile({"a": NO_DASH}), md)
        self.assertNotIn("emDash", res["style"]["mechanics"])
        self.assertEqual(len(res["notes"]), 1)
        self.assertIn("emDash", res["notes"][0])

    def test_semicolon_rule_does_not_imply_colons(self):
        md = voice_md(never="- Semicolons. Evidence: writer said.")
        self.assertNotIn("colons", self.mech({"a": NO_DASH}, md))

    def test_low_nonzero_rate_exports_sparing(self):
        prof = build_profile({"a": LOW_DASH})
        self.assertEqual(prof["pooled"]["em_dash_per_1k"], 0.69)
        self.assertEqual(export_style(prof)["style"]["mechanics"]["emDash"], "sparing")

    def test_normal_rate_exports_no_em_dash_key(self):
        prof = build_profile({"a": ONE_DASH})
        self.assertEqual(prof["pooled"]["em_dash_per_1k"], 2.77)
        self.assertNotIn("emDash", export_style(prof)["style"]["mechanics"])
        self.assertNotIn("emDash", self.mech({"a": PUNCHY}))

    def test_zero_rate_alone_is_not_never(self):
        self.assertNotIn("emDash", self.mech({"a": NO_DASH}))

    def test_summary_becomes_register(self):
        style = export_style(build_profile({"a": NO_DASH}, "newsletter"), voice_md())["style"]
        self.assertEqual(style["register"][0], "Says the point first, then the evidence.")
        self.assertEqual(len(style["register"]), 5)
        self.assertEqual(style["name"], "Voice profile: Sam")
        self.assertEqual(style["genre"], "newsletter")

    def test_unfilled_template_summary_is_skipped(self):
        with open(os.path.join(ROOT, "templates", "voice.md"), encoding="utf-8") as fh:
            style = export_style(build_profile({"a": NO_DASH}), fh.read())["style"]
        self.assertNotIn("register", style)
        self.assertEqual(style["mechanics"], {"quotes": "straight"})

    def test_quotes_inferred_from_samples(self):
        self.assertEqual(infer_quotes("He said “no” and didn’t."),
                         {"double": "curly", "single": "curly"})
        self.assertEqual(infer_quotes("He's 5'11\" tall."), {"double": None, "single": "straight"})
        self.assertEqual(self.mech({"a": "It’s “fine,” she said. " * 30})["quotes"], "curly")
        self.assertEqual(self.mech({"a": NO_DASH})["quotes"], "straight")

    def test_mixed_quote_styles_export_nothing(self):
        self.assertNotIn("quotes", self.mech({"a": "It's “fine,” she said. " * 30}))

    def test_old_profile_without_quotes_still_exports(self):
        prof = build_profile({"a": LOW_DASH})
        del prof["quotes"]
        res = export_style(prof)
        self.assertEqual(res["style"]["mechanics"], {"emDash": "sparing"})
        self.assertIn("quotes", res["notes"][0])

    def test_output_matches_avoid_ai_writing_shape(self):
        with open(STYLE_EXAMPLE, encoding="utf-8") as fh:
            example = json.load(fh)
        md = voice_md(never="- Em dashes, semicolons and colons. Evidence: writer said.")
        style = export_style(build_profile({"a": NO_DASH}, "newsletter"), md)["style"]
        self.assertEqual(style["mechanics"], {"emDash": "never", "semicolons": "never",
                                              "colons": "never", "quotes": "straight"})
        self.assertLessEqual(set(style), set(example))
        for key in style:
            self.assertIs(type(style[key]), type(example[key]), key)
        self.assertTrue(all(isinstance(r, str) for r in style["register"]))
        self.assertLessEqual(set(example["mechanics"]), set(STYLE_MECHANICS))
        for key, value in style["mechanics"].items():
            allowed = STYLE_MECHANICS[key]
            if isinstance(allowed, list):
                self.assertIn(value, allowed, key)
            else:
                self.assertIs(type(value), allowed, key)


class CLI(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "voice_stats.py"), *args],
                              capture_output=True, encoding="utf-8")

    def test_published_review_example(self):
        from pathlib import Path
        from voice_stats import review_edit
        root = Path(ROOT) / "examples"
        samples = {p.name: p.read_text(encoding="utf-8") for p in (root / "samples").glob("*.md")}
        profile = build_profile(samples)
        result = review_edit(samples["03-tools.md"], (root / "tools-edited.md").read_text(encoding="utf-8"), profile)
        changes = {item["feature"]: item for item in result["changes"]}
        self.assertEqual(set(changes), {"sentence_mean", "paragraph_mean", "contraction_per_1k"})
        self.assertTrue(all(item["status"] == "introduced" for item in changes.values()))
        self.assertEqual(changes["sentence_mean"]["before"], 7.95)
        self.assertEqual(changes["sentence_mean"]["after"], 16.27)
        style = export_style(profile, (root / "voice.md").read_text(encoding="utf-8"))["style"]
        self.assertEqual(len(style["register"]), 5)
        self.assertNotIn("never", style["mechanics"].values())

    def test_review_edit(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            original, edited, profile = [Path(folder) / f for f in ("a", "b", "profile")]
            original.write_text(PUNCHY, encoding="utf-8")
            edited.write_text(EVEN, encoding="utf-8")
            profile.write_text(json.dumps(build_profile({"a": PUNCHY})), encoding="utf-8")

            def review(a, b, *extra):
                return self.run_cli("compare", b, "--profile", profile, "--before", a, *extra)

            r = review(original, edited, "--json")
            self.assertEqual(r.returncode, 1, r.stderr)
            report = json.loads(r.stdout)
            self.assertTrue(report["regressed"])
            self.assertEqual({c["status"] for c in report["changes"]}, {"introduced"})
            self.assertNotIn("requests", r.stdout)
            self.assertIn("resolved:", review(edited, original).stdout)
            same = review(edited, edited)
            self.assertEqual(same.returncode, 0)
            self.assertIn("unchanged:", same.stdout)
            original.write_text("A short draft.", encoding="utf-8")
            self.assertIn("noisy", review(original, edited).stdout)
            original.write_text("", encoding="utf-8")
            self.assertEqual(review(original, edited).returncode, 2)

    def test_review_distance_and_shared_tolerance(self):
        from voice_stats import review_edit
        profile = build_profile({"sample": "A sentence. " * 2})
        a, b = "One two three four. " * 100, "One two three four five six. " * 100
        for x, y, status in [(a, b, "worsened"), (b, a, "improved")]:
            changes = review_edit(x, y, profile)["changes"]
            self.assertEqual(next(c["status"] for c in changes
                                  if c["feature"] == "sentence_mean"), status)
        short = "One two three? "
        review = review_edit(short, short * 100, profile)
        self.assertFalse(any(c["feature"] == "question_per_1k" for c in review["changes"]))

    def test_round_trip_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for i, text in enumerate([PUNCHY, PUNCHY, PUNCHY]):
                p = os.path.join(d, f"s{i}.md")
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(text)
                paths.append(p)
            prof = os.path.join(d, "voice.json")
            r = self.run_cli("profile", *paths, "--out", prof)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(prof, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["version"], 2)
            self.assertEqual(self.run_cli("compare", paths[0], "--profile", prof).returncode, 0)
            even = os.path.join(d, "even.md")
            with open(even, "w", encoding="utf-8") as fh:
                fh.write(EVEN)
            r = self.run_cli("compare", even, "--profile", prof)
            self.assertEqual(r.returncode, 1)
            self.assertIn("drift:", r.stdout)

    def test_diff_cli(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "ai.md"), os.path.join(d, "sent.md")
            for p, text in ((a, AI_DRAFT), (b, SENT)):
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(text)
            r = self.run_cli("diff", a, b)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("words cut: ", r.stdout)
            self.assertIn("leverage", r.stdout)
            self.assertEqual(self.run_cli("diff", a).returncode, 2)
            empty = os.path.join(d, "empty.md")
            open(empty, "w", encoding="utf-8").close()
            self.assertEqual(self.run_cli("diff", a, empty).returncode, 2)

    def test_empty_draft_is_2(self):
        with tempfile.TemporaryDirectory() as d:
            prof, empty = os.path.join(d, "v.json"), os.path.join(d, "e.md")
            with open(prof, "w", encoding="utf-8") as fh:
                json.dump(build_profile({"a": PUNCHY}), fh)
            open(empty, "w", encoding="utf-8").close()
            r = self.run_cli("compare", empty, "--profile", prof)
            self.assertEqual(r.returncode, 2)
            self.assertIn("no words", r.stderr)

    def test_profile_warning_goes_to_stderr(self):
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for i, text in enumerate([PUNCHY, PUNCHY_2, PUNCHY_3, EVEN]):
                p = os.path.join(d, f"s{i}.md")
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(text)
                paths.append(p)
            r = self.run_cli("profile", *paths, "--out", os.path.join(d, "v.json"))
            self.assertEqual(r.returncode, 0)
            self.assertIn("s3.md", r.stderr)
            self.assertIn("different register", r.stderr)

    def test_export_style_cli(self):
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for i in range(3):
                p = os.path.join(d, f"s{i}.md")
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(NO_DASH)
                paths.append(p)
            prof = os.path.join(d, "voice.json")
            self.assertEqual(self.run_cli("profile", *paths, "--out", prof).returncode, 0)
            # The .md beside voice.json is read by default.
            with open(os.path.join(d, "voice.md"), "w", encoding="utf-8") as fh:
                fh.write(voice_md(never="- Em dashes. Evidence: writer said.",
                                  probably="- Semicolons. Evidence: 0 of 3 samples."))
            out = os.path.join(d, "style.json")
            r = self.run_cli("export-style", prof, "--out", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(out, encoding="utf-8") as fh:
                style = json.load(fh)
            self.assertEqual(style["mechanics"], {"emDash": "never", "quotes": "straight"})
            self.assertEqual(len(style["register"]), 5)
            empty_md = os.path.join(d, "empty.md")
            open(empty_md, "w", encoding="utf-8").close()
            r = self.run_cli("export-style", prof, "--md", empty_md)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)["mechanics"], {"quotes": "straight"})
            self.assertEqual(self.run_cli("export-style", empty_md).returncode, 2)
            self.assertEqual(self.run_cli("export-style", "nope.json").returncode, 2)

    def run_ansi(self, script, *args, **kw):
        """Run with the stream encoding a redirected Windows shell uses."""
        env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
        return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", script), *args],
                              capture_output=True, env=env, **kw)

    def test_edit_report_prints_under_an_ansi_code_page(self):
        with tempfile.TemporaryDirectory() as d:
            a, b, prof = (os.path.join(d, n) for n in ("a.md", "b.md", "voice.json"))
            for path, text in ((a, PUNCHY), (b, EVEN), (prof, json.dumps(build_profile({"a": PUNCHY})))):
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)
            r = self.run_ansi("voice_stats.py", "compare", b, "--before", a, "--profile", prof)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("\u2192", r.stdout.decode("utf-8"))

    def test_piped_draft_measures_like_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            draft, prof = os.path.join(d, "a.md"), os.path.join(d, "voice.json")
            text = "She\u2019d gone \u2014 “early,” he said. " * 40
            for path, body in ((draft, text), (prof, json.dumps(build_profile({"a": EVEN})))):
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(body)
            args = ("--profile", prof, "--json")
            piped = self.run_ansi("voice_stats.py", "compare", "-", *args, input=text.encode("utf-8"))
            saved = self.run_ansi("voice_stats.py", "compare", draft, *args)
            report = json.loads(saved.stdout.decode("utf-8"))
            self.assertEqual(json.loads(piped.stdout.decode("utf-8")), report)
            # 40 dashes, 40 contractions, 5 words a sentence.
            self.assertEqual(report["draft"]["em_dash_per_1k"], 200.0)
            self.assertEqual(report["draft"]["contraction_per_1k"], 200.0)

    def test_other_encodings_are_refused_by_name(self):
        with tempfile.TemporaryDirectory() as d:
            old, prof = os.path.join(d, "old.md"), os.path.join(d, "voice.json")
            with open(prof, "w", encoding="utf-8") as fh:
                json.dump(build_profile({"a": EVEN}), fh)
            for blob in ("She\u2019d gone.".encode("cp1252"), "Hello world.".encode("utf-16-le"),
                         "Hello world.".encode("utf-16")):
                with open(old, "wb") as fh:
                    fh.write(blob)
                for source, name in (("-", b"piped text"), (old, b"old.md")):
                    r = self.run_ansi("voice_stats.py", "compare", source, "--profile", prof, input=blob)
                    self.assertEqual(r.returncode, 2)
                    self.assertIn(name + b" is not UTF-8", r.stderr)

    def test_missing_file_is_2(self):
        self.assertEqual(self.run_cli("compare", "nope.md", "--profile", "nope.json").returncode, 2)

    def test_example_profile_and_draft(self):
        ex = os.path.join(ROOT, "examples")
        samples = sorted(os.path.join(ex, "samples", f) for f in os.listdir(os.path.join(ex, "samples")))
        with tempfile.TemporaryDirectory() as d:
            prof = os.path.join(d, "voice.json")
            self.assertEqual(self.run_cli("profile", *samples, "--out", prof).returncode, 0)
            r = self.run_cli("compare", os.path.join(ex, "off-voice-draft.md"), "--profile", prof)
            self.assertEqual(r.returncode, 1, r.stdout)


if __name__ == "__main__":
    unittest.main()

"""Repeated samples, transcripts, and sample wording copied into a draft."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from test_voice_stats import EVEN, PUNCHY, PUNCHY_2, PUNCHY_3  # noqa: E402
from voice_dashboard import render  # noqa: E402
from voice_stats import (FEATURES, SURFACE_FEATURES, build_profile, compare, export_style,  # noqa: E402
                         overlap)

SAMPLES = {p.name: p.read_text(encoding="utf-8")
           for p in sorted((ROOT / "examples/samples").glob("*.md"))}
MIGRATION = SAMPLES["01-the-migration.md"]
# Long run-on speech with no punctuation, as a transcriber might leave it.
SPOKEN = "so I went and I looked at it and you know it's fine and we kept going with it " * 30


class Cli(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def write(self, name, text):
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts/voice_stats.py"), *args],
                              capture_output=True, encoding="utf-8")


class Duplicates(Cli):
    def test_copies_do_not_raise_confidence(self):
        one = build_profile({"a": PUNCHY})
        many = build_profile({str(i): PUNCHY for i in range(10)})
        self.assertEqual(many["confidence"], "low")
        self.assertEqual(many["duplicates"], {str(i): "0" for i in range(1, 10)})
        self.assertEqual(many["pooled"], one["pooled"])

    def test_edited_copy_and_excerpt_match_the_longer_piece(self):
        web = MIGRATION.replace("month", "week") + "\nThanks for reading the web edition.\n"
        half = MIGRATION[len(MIGRATION) // 2:]
        prof = build_profile({"half": half, "letter": MIGRATION, "web": web})
        self.assertEqual(prof["duplicates"], {"half": "web", "letter": "web"})
        self.assertEqual(list(prof["samples"]), ["web"])

    def test_excerpt_shorter_than_the_window_still_matches(self):
        prof = build_profile({"long": "One two three four five six.", "short": "One two three four."})
        self.assertEqual(prof["duplicates"], {"short": "long"})

    def test_separate_pieces_are_kept_even_with_a_shared_footer(self):
        footer = "\nThanks for reading. Reply to this email and tell me what I missed.\n"
        prof = build_profile({k: v + footer for k, v in SAMPLES.items()})
        self.assertEqual(prof["duplicates"], {})
        self.assertEqual(len(prof["samples"]), 3)

    def test_three_long_pieces_still_reach_normal_confidence(self):
        prof = build_profile({"a": PUNCHY, "b": PUNCHY_2, "c": PUNCHY_3})
        self.assertEqual((prof["duplicates"], prof["confidence"]), ({}, "normal"))

    def test_cli_names_the_dropped_file(self):
        a, b = self.write("post.md", MIGRATION), self.write("copy.md", MIGRATION)
        r = self.run_cli("profile", a, b)
        self.assertEqual(r.returncode, 0)
        self.assertIn(f"{b} repeats {a}", r.stderr)
        self.assertEqual(list(json.loads(r.stdout)["samples"]), [a])


class Transcripts(Cli):
    ESSAYS = {"a": PUNCHY, "b": PUNCHY_2, "c": PUNCHY_3}

    def test_transcript_moves_words_but_not_rhythm_or_punctuation(self):
        essays = build_profile(self.ESSAYS)
        mixed = build_profile({**self.ESSAYS, "talk": SPOKEN}, transcripts={"talk"})
        for key in SURFACE_FEATURES:
            self.assertEqual(mixed["pooled"][key], essays["pooled"][key], key)
            self.assertEqual(mixed["ranges"][key], essays["ranges"][key], key)
        self.assertEqual(mixed["pooled"]["top_openers"], essays["pooled"]["top_openers"])
        self.assertNotEqual(mixed["pooled"]["second_person_per_1k"],
                            essays["pooled"]["second_person_per_1k"])
        self.assertEqual(mixed["unmeasured"], [])
        self.assertTrue(mixed["samples"]["talk"]["transcript"])
        # Unmarked, the same file does distort the rhythm.
        unmarked = build_profile({**self.ESSAYS, "talk": SPOKEN})
        self.assertNotEqual(unmarked["ranges"]["sentence_mean"], essays["ranges"]["sentence_mean"])

    def test_transcript_does_not_raise_confidence(self):
        samples = {"a": PUNCHY, "b": PUNCHY_2, "talk": SPOKEN * 5}
        self.assertEqual(build_profile(samples)["confidence"], "normal")
        self.assertEqual(build_profile(samples, transcripts={"talk"})["confidence"], "low")

    def test_transcripts_alone_leave_rhythm_unmeasured(self):
        prof = build_profile({"talk": SPOKEN}, transcripts={"talk"})
        self.assertEqual(prof["unmeasured"], SURFACE_FEATURES)
        self.assertEqual(set(prof["ranges"]), set(FEATURES) - set(SURFACE_FEATURES))
        drifts = {d["feature"] for d in compare(EVEN, prof)["drifts"]}
        self.assertEqual(drifts, {"contraction_per_1k", "first_person_per_1k", "second_person_per_1k"})
        self.assertEqual(export_style(prof)["style"]["mechanics"], {})
        html = render(prof, EVEN)
        self.assertEqual(html.count('<li class="metric '), 3)
        self.assertIn("rhythm and punctuation are not measured", html)

    def test_undeclared_missing_range_still_fails(self):
        prof = build_profile(self.ESSAYS)
        del prof["ranges"]["sentence_mean"]
        with self.assertRaises(KeyError):
            compare(EVEN, prof)

    def test_written_copy_wins_over_a_word_for_word_transcript(self):
        for names in (("essay", "talk"), ("talk", "essay")):
            prof = build_profile({n: MIGRATION for n in names}, transcripts={"talk"})
            self.assertEqual(prof["duplicates"], {"talk": "essay"})
            self.assertEqual(prof["unmeasured"], [])

    def test_one_file_passed_both_ways_is_a_transcript(self):
        talk = self.write("talk.md", SPOKEN)
        other = str(self.folder / "." / ".." / self.folder.name / "talk.md")
        r = self.run_cli("profile", other, "--transcript", talk)
        prof = json.loads(r.stdout)
        self.assertEqual((list(prof["samples"]), prof["duplicates"]), ([talk], {}))
        self.assertEqual(prof["unmeasured"], SURFACE_FEATURES)

    def test_essay_read_aloud_keeps_the_written_essay(self):
        aloud = "Welcome back everyone, here is this week's essay. " + MIGRATION.replace(".", ",")
        prof = build_profile({"essay": MIGRATION, "talk": aloud}, transcripts={"talk"})
        self.assertEqual(prof["duplicates"], {"talk": "essay"})
        self.assertEqual(prof["unmeasured"], [])

    def test_long_talk_that_quotes_an_essay_is_kept(self):
        prof = build_profile({"essay": MIGRATION, "talk": MIGRATION + PUNCHY + PUNCHY_2 + PUNCHY_3
                              + SAMPLES["02-on-hiring.md"] + SAMPLES["03-tools.md"]}, transcripts={"talk"})
        self.assertEqual(prof["duplicates"], {})
        self.assertEqual(len(prof["samples"]), 2)

    def test_cli(self):
        talk, prof = self.write("talk.md", SPOKEN), str(self.folder / "voice.json")
        r = self.run_cli("profile", "--transcript", talk, "--out", prof)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("transcripts only", r.stderr)
        draft = self.write("d.md", EVEN)
        r = self.run_cli("compare", draft, "--profile", prof)
        self.assertEqual(r.returncode, 1)
        self.assertIn("were not checked", r.stdout)
        edit = self.run_cli("compare", draft, "--before", talk, "--profile", prof)
        self.assertEqual(edit.returncode, 1)
        self.assertIn("were not checked", edit.stdout)
        essays = str(self.folder / "essays.json")
        self.run_cli("profile", self.write("essay.md", MIGRATION), "--out", essays)
        for args in ((), ("--before", talk)):
            r2 = self.run_cli("compare", draft, *args, "--profile", essays)
            self.assertNotIn("were not checked", r2.stdout)
            for source, expected in ((prof, SURFACE_FEATURES), (essays, [])):
                r3 = self.run_cli("compare", draft, *args, "--profile", source, "--json")
                self.assertEqual(json.loads(r3.stdout)["unmeasured"], expected)
        self.assertNotIn("Sentence length", r.stdout)
        self.assertEqual(self.run_cli("profile").returncode, 2)


class Overlap(Cli):
    COPIED = "Nobody's error rate drops to zero after a migration. Ours did."

    def test_reports_the_copied_sentence_as_the_draft_spells_it(self):
        draft = "We ship on Friday. " + self.COPIED.replace("'", "\u2019") + " Finance has the budget."
        found = overlap(draft, SAMPLES)
        self.assertEqual(found, [{"text": "Nobody\u2019s error rate drops to zero after a migration. Ours did",
                                  "words": 11, "samples": ["01-the-migration.md"]}])

    def test_wording_from_the_source_is_allowed(self):
        self.assertEqual(overlap("Friday. " + self.COPIED, SAMPLES, "Brief: " + self.COPIED), [])

    def test_a_copied_line_of_common_words_is_reported(self):
        line = "I was the one who was there for you when you were not"
        self.assertEqual([f["words"] for f in overlap(f"Well. {line}.", {"s": line})], [13])

    def test_short_phrases_are_not_copies(self):
        self.assertEqual(overlap("The error rate drops to zero after lunch.", SAMPLES), [])
        self.assertEqual(overlap("Look, it is what it is.", {"s": "It is what it is for now."}), [])

    def test_separate_pieces_do_not_overlap(self):
        for name, text in SAMPLES.items():
            rest = {k: v for k, v in SAMPLES.items() if k != name}
            self.assertEqual(overlap(text, rest), [], name)

    def test_headings_count_in_the_draft_sample_and_source(self):
        title = "Copper lanterns swung above seven quiet market stalls"
        for draft in (f"# {title}\n\nWe ship Friday.", f"{title}. We ship Friday."):
            for sample in (f"## {title}\n\nOther words.", title):
                self.assertEqual(overlap(draft, {"s": sample})[0]["text"], title)
            self.assertEqual(overlap(draft, {"s": title}, f"# {title}\n"), [])

    def test_inline_code_does_not_hide_a_copied_sentence(self):
        plain = "Copper lanterns swung above seven quiet market stalls"
        coded = plain.replace("seven", "`seven`")
        for draft, sample in ((coded, plain), (plain, coded), (f"`{plain}`", plain)):
            self.assertEqual([f["words"] for f in overlap(draft, {"s": sample})], [8])
        self.assertEqual(overlap(f"Run this:\n\n```\n{plain}\n```\n", {"s": plain}), [])

    def test_a_run_names_only_samples_that_hold_all_of_it(self):
        draft = "copper lanterns swung above seven quiet market stalls today"
        first, second = draft.rsplit(" ", 1)[0], draft.split(" ", 1)[1]
        found = overlap(draft, {"a": first, "b": second})
        self.assertEqual([(f["text"], f["samples"]) for f in found], [(first, ["a"]), (second, ["b"])])
        found = overlap(draft, {"a": first, "whole": draft, "copy": draft})
        self.assertEqual([(f["text"], f["samples"]) for f in found], [(draft, ["copy", "whole"])])

    def test_run_at_the_exact_threshold(self):
        sample = {"s": "Copper lanterns swung above seven quiet market stalls yesterday"}
        eight = "copper lanterns swung above seven quiet market stalls"
        self.assertEqual(overlap(eight + " today", sample)[0]["words"], 8)
        self.assertEqual(overlap("Copper lanterns swung above seven quiet market carts", sample), [])

    def test_cli_exit_codes(self):
        sample, draft = self.write("s.md", MIGRATION), self.write("d.md", self.COPIED)
        r = self.run_cli("overlap", draft, sample)
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"copied from {sample}", r.stdout)
        r = self.run_cli("overlap", draft, sample, "--source", draft, "--json")
        self.assertEqual((r.returncode, json.loads(r.stdout)), (0, {"overlaps": []}))
        title = self.write("t.md", "# " + self.COPIED)
        self.assertEqual(self.run_cli("overlap", title, sample).returncode, 1)
        self.assertEqual(self.run_cli("overlap", self.write("e.md", ""), sample).returncode, 2)
        self.assertEqual(self.run_cli("overlap", draft, "nope.md").returncode, 2)


if __name__ == "__main__":
    unittest.main()

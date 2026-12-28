import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from voice_benchmark import build, load, save, prepare, score, render  # noqa: E402


class Benchmark(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.manifest = self.folder / "study.json"
        self.out = self.folder / "study"
        self.key = self.out / "private-key.json"
        sample = ROOT / "examples/benchmark/study.json"
        spec = load(sample)
        path = lambda name: str(sample.parent / name)
        spec["references"] = list(map(path, spec["references"]))
        case = spec["cases"][0]
        case["original"] = path(case["original"])
        texts = {k: path(v) for k, v in case["models"]["illustrative edits"].items()}
        case["models"] = {"secret_model": texts, "second_model": texts}
        save(self.manifest, spec)

    def test_blinding_and_scoring(self):
        build(self.manifest, self.out, 2)
        self.assertEqual(len(load(self.key)), 12)
        answers = []
        for token, packet in load(self.key).items():
            html = (self.out / (token + ".html")).read_text(encoding="utf-8")
            for value in ("secret_model", "second_model", "03-tools.md", "personalized.md"):
                self.assertNotIn(value, html)
            side = next(s for s in "AB" if packet["trials"][0][s] == "personalized") if (
                packet["arm"] == "preference") else "unsure"
            path = self.folder / (token + ".json")
            save(path, {"packet": token, "answers": [{"choice": side, "reason": "cadence"}]})
            answers.append(path)
        result = score(self.key, answers)
        self.assertEqual(len(result["comments"]), 12)
        self.assertEqual(len(result["results"]), 6)
        self.assertEqual(len(result["by_case"]), 6)
        self.assertEqual({c["case"] for c in result["by_case"]}, {"tools"})
        for row in result["results"]:
            if row["arm"] == "preference":
                self.assertEqual(row["personalized_preference"], 1)
            else:
                self.assertIsNone(row["recognition_accuracy"])
                self.assertEqual(row["unsure"], 2)
        with self.assertRaises(ValueError):
            score(self.key, answers * 2)
        with self.assertRaises(FileExistsError):
            build(self.manifest, self.out, 1)

    def add_prompted(self, mark, models=("secret_model", "second_model")):
        prompted = self.folder / "prompted.md"
        prompted.write_text("I keep three tools on my desk and I'd fight you for two of them.", encoding="utf-8")
        spec = load(self.manifest)
        variants = spec["cases"][0]["models"]
        spec["cases"][0]["models"] = {m: {**v, **({"prompted": str(prompted)} if m in models else {})}
                                      for m, v in variants.items()}
        if mark is not None:
            spec["pass_mark"] = mark
        save(self.manifest, spec)

    def vote(self, choices):
        """Return one ballot per choice from secret_model's prompt comparison."""
        packets = [(t, p) for t, p in load(self.key).items()
                   if p["arm"] == "preference_vs_prompt" and p["model"] == "secret_model"]
        files = []
        for (token, packet), choice in zip(packets, choices):
            side = next((s for s in "AB" if packet["trials"][0][s] == choice), "unsure")
            files.append(self.folder / (token + ".json"))
            save(files[-1], {"packet": token, "answers": [{"choice": side}]})
        return next(r for r in score(self.key, files)["results"]
                    if (r["model"], r["arm"]) == ("secret_model", "preference_vs_prompt"))

    def test_prompt_comparison_is_judged_by_the_mark_set_at_build(self):
        self.add_prompted({"share": 0.6, "min_decisive": 5})
        build(self.manifest, self.out, 6)
        self.assertEqual(len(load(self.key)), 48)
        for token, packet in load(self.key).items():
            html = (self.out / (token + ".html")).read_text(encoding="utf-8")
            self.assertNotIn("prompted", html)
            self.assertEqual("sounds more like the reference writer" in html,
                             packet["arm"].startswith("preference"))
        judged = {r["arm"] for r in score(self.key, [])["results"] if "passed" in r}
        self.assertEqual(judged, {"preference_vs_prompt"})
        # Loosening the manifest after the build changes nothing.
        self.add_prompted({"share": 0.51, "min_decisive": 1})
        row = self.vote(["personalized"] * 3 + ["prompted"] * 2)
        self.assertEqual((row["personalized_preference"], row["passed"]), (0.6, True))
        self.assertEqual(row["pass_mark"], {"share": 0.6, "min_decisive": 5})
        row = self.vote(["personalized"] * 3 + ["prompted"] * 3)
        self.assertEqual((row["personalized_preference"], row["passed"]), (0.5, False))
        row = self.vote(["personalized"] * 4 + ["unsure"] * 2)
        self.assertEqual((row["decisive"], row["personalized_preference"], row["passed"]), (4, 1, None))

    def test_only_compared_passages_must_differ(self):
        self.add_prompted({"share": 0.6, "min_decisive": 1})
        spec = load(self.manifest)
        for twin, allowed in (("generic", True), ("personalized", False), ("original", False)):
            for paths in spec["cases"][0]["models"].values():
                paths["prompted"] = spec["cases"][0]["original"] if twin == "original" else paths[twin]
            save(self.manifest, spec)
            if allowed:
                self.assertEqual(len(prepare(self.manifest)[0]), 2)
            else:
                with self.assertRaises(ValueError, msg=twin):
                    prepare(self.manifest)

    def test_pass_mark_is_not_rounded_up(self):
        self.add_prompted({"share": 0.66667, "min_decisive": 3})
        build(self.manifest, self.out, 3)
        row = self.vote(["personalized"] * 2 + ["prompted"])
        self.assertEqual((row["personalized_preference"], row["passed"]), (0.6667, False))

    def test_other_comparisons_carry_no_verdict(self):
        build(self.manifest, self.out, 1)
        rows = score(self.key, [])["results"]
        self.assertEqual({r["arm"] for r in rows},
                         {"recognize_generic", "recognize_personalized", "preference"})
        self.assertFalse(any("passed" in r for r in rows))

    def test_bad_pass_marks_are_refused_before_anything_is_written(self):
        good = {"share": 0.6, "min_decisive": 1}
        original = self.manifest.read_text(encoding="utf-8")
        for mark in (None, {}, {"share": 0.6}, {**good, "share": 0.5}, {**good, "share": 1.1},
                     {**good, "share": True}, {**good, "share": "0.6"}, {**good, "min_decisive": 0},
                     {**good, "min_decisive": 1.5}, {**good, "min_decisive": 2}):
            self.manifest.write_text(original, encoding="utf-8")
            self.add_prompted(mark)
            with self.assertRaises(ValueError, msg=str(mark)):
                build(self.manifest, self.out, 1)
            self.assertFalse(self.out.exists())
        for mark, models in ((good, ()), (good, ("secret_model",)), (None, ("secret_model",))):
            self.manifest.write_text(original, encoding="utf-8")
            self.add_prompted(mark, models)
            with self.assertRaises(ValueError):
                build(self.manifest, self.out, 1)

    def test_recognition_and_incomplete_returns(self):
        build(self.manifest, self.out, 1)
        token, packet = next(iter(load(self.key).items()))
        answer = self.folder / "answer.json"
        side = next(s for s in "AB" if packet["trials"][0][s] == "original")
        save(answer, {"packet": token, "answers": [{"choice": side}]})
        rows = score(self.key, [answer])["results"]
        self.assertEqual(rows[0]["recognition_accuracy"], 1)
        self.assertEqual(sum(r["returned"] for r in rows), 1)
        for t, a in [(token, []), (token, [{"choice": "invalid"}]), ("fake", [{"choice": "B"}])]:
            save(answer, {"packet": t, "answers": a})
            with self.assertRaises(ValueError):
                score(self.key, [answer])

    def test_score_prints_reader_comments_under_an_ansi_code_page(self):
        build(self.manifest, self.out, 1)
        token = next(iter(load(self.key)))
        answer = self.folder / "answer.json"
        save(answer, {"packet": token, "answers": [{"choice": "A", "reason": "rhythm \u2192 mine"}]})
        env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
        r = subprocess.run([sys.executable, ROOT / "scripts/voice_benchmark.py", "score", self.key, answer],
                           capture_output=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("rhythm \u2192 mine", r.stdout.decode("utf-8"))

    def test_overlap_and_escaping(self):
        spec = load(self.manifest)
        spec["references"].append(spec["cases"][0]["original"])
        save(self.manifest, spec)
        with self.assertRaises(ValueError):
            prepare(self.manifest)
        html = render("abc", ["<em>"], [("<br>", "other")], False)
        self.assertIn("&lt;em&gt;", html)
        self.assertIn("&lt;br&gt;", html)

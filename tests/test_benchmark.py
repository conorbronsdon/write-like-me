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

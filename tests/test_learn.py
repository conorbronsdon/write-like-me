import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "voice_stats.py"
sys.path.insert(0, str(SCRIPT.parent))
from voice_stats import learn  # noqa: E402


def pair(i):
    return (f"Project {i} uses the old queue and it still works. " * 20,
            f"Project {i} uses the old queue. It still works. " * 20)


class Learn(unittest.TestCase):
    def test_requires_three_distinct_consistent_edits(self):
        pairs = [pair(i) for i in range(3)]
        result = learn(pairs, "blog")
        item = next(p for p in result["proposals"] if p["feature"] == "sentence_mean")
        self.assertEqual(item["direction"], "decrease")
        self.assertIn("3 of 3", item["evidence"])
        self.assertLess(item["median_change"], 0)
        for batch in [pairs[:2], pairs + [pair(4)[::-1]], pairs + [("No change.", "No change.")],
                      pairs[:2] + [(pairs[0][0] + "  ", "A different final.")],
                      pairs[:2] + [("Another draft.", pairs[0][1])]]:
            self.assertEqual(learn(batch, "blog")["proposals"], [])

    def test_stray_punctuation_is_noise(self):
        pairs = [(f"Can we ship {i}.", f"Can we ship {i}?") for i in range(3)]
        self.assertFalse(learn(pairs, "blog")["proposals"])

    def test_history_is_explicit_private_and_register_specific(self):
        with tempfile.TemporaryDirectory() as folder:
            db = str(Path(folder) / "test.voice.sqlite3")
            for i in range(3):
                report = learn([pair(i)], "essays", db)
                self.assertEqual(report["pairs"], i + 1)
            self.assertTrue(report["proposals"])
            self.assertEqual(learn([], "emails", db)["pairs"], 0)
            self.assertEqual(learn([pair(0)], "essays", db)["duplicates"], 1)
            self.assertNotIn(b"old queue", Path(db).read_bytes())
            self.assertNotIn("Project", json.dumps(report))
            with self.assertRaises(ValueError):
                learn([pair(5), ("", "empty")], "essays", db)
            self.assertEqual(learn([], "essays", db)["pairs"], 3)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as folder:
            def run(*args):
                return subprocess.run([sys.executable, SCRIPT, "learn", "--register", "essay", *args],
                                      cwd=folder, text=True, capture_output=True)
            files = []
            for i in range(3):
                for text in pair(i):
                    path = Path(folder) / str(len(files))
                    path.write_text(text)
                    files.append(path)
            r = run("--json", *files)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(json.loads(r.stdout)["proposals"])
            self.assertIn("Profile unchanged", run(*files).stdout)
            self.assertEqual(run(*files[:-1]).returncode, 2)
            self.assertEqual(run("--history", "voice.md", *files).returncode, 2)
            self.assertEqual(run("--history", "missing.voice.sqlite3").returncode, 2)
            self.assertEqual(run().returncode, 2)
            self.assertEqual(set(Path(folder).iterdir()), set(files))

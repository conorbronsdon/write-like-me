import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from voice_dashboard import LABELS, render  # noqa: E402
from voice_stats import FEATURES, build_profile, review_edit  # noqa: E402


class VoiceDashboard(unittest.TestCase):
    def setUp(self):
        self.typical = "The bridge opened this morning. " * 60
        self.profile = build_profile({"private-path.md": self.typical}, "Newsletters")

    def test_possible_overcorrection_both_directions(self):
        lower = "Bridge. " * 200
        upper = "The bridge opened for traffic just this morning. " * 30
        for before, after in [(lower, upper), (upper, lower)]:
            result = review_edit(before, after, self.profile)
            change = next(i for i in result["changes"] if i["feature"] == "sentence_mean")
            self.assertTrue(change["overcorrection"])
            self.assertIn("Possible overcorrection", render(self.profile, after, before))
        for before, after in [(lower, self.typical), (upper, upper), (self.typical, upper)]:
            self.assertNotIn("Possible overcorrection", render(self.profile, after, before))

    def test_rate_tolerance(self):
        profile = build_profile({"test": "Is it open? It is open. " * 100})
        # One missing question and one extra question fall within the shared tolerance.
        self.assertNotIn("Possible overcorrection", render(profile, "Is it open?", "It is open."))
        self.assertIn("Possible overcorrection",
                      render(profile, "Is it open? " * 100, "It is open. " * 100))

    def test_single_draft_keeps_text_and_paths_out(self):
        self.profile["register"] = "Essay <script>alert('x')</script>"
        html = render(self.profile, "Unpublished opening sentence.")
        self.assertEqual(set(LABELS), set(FEATURES))
        self.assertEqual(html.count('<li class="metric '), len(FEATURES))
        for excluded in ["Unpublished", "private-path", "bridge", "<script>alert", "Overshot"]:
            self.assertNotIn(excluded, html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("below 150 words", html)
        self.assertIn("Limited profile", html)

    def test_invalid_profile(self):
        with self.assertRaises(ValueError):
            render(self.profile, " ")
        self.profile["pooled"]["sentence_mean"] = float("nan")
        with self.assertRaises(ValueError):
            render(self.profile, self.typical)

    def test_benchmark_example_and_cli(self):
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            samples = ROOT / "examples/samples"
            profile = build_profile({s.name: s.read_text(encoding="utf-8") for s in samples.glob("0[12]*.md")})
            (tmp / "voice.json").write_text(json.dumps(profile), encoding="utf-8")
            args = [ROOT / "examples/benchmark/personalized.md", "--before",
                    ROOT / "examples/tools-edited.md", "--profile", "voice.json"]

            def run(*cmd):
                return subprocess.run([sys.executable, *cmd], cwd=tmp, capture_output=True, encoding="utf-8")

            dashboard = ROOT / "scripts/voice_dashboard.py"
            result = run(dashboard, *args, "--out", "report.html")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = (tmp / "report.html").read_text(encoding="utf-8")
            self.assertIn("5.59 to 78.43", report)
            self.assertEqual(report.count('class="metric outside"'), 4)
            self.assertEqual(run(dashboard, *args, "--out", "report.html").returncode, 2)
            self.assertEqual(run(dashboard, *args, "--out", "voice.json").returncode, 2)
            stats = ROOT / "scripts/voice_stats.py"
            result = run(stats, "compare", *args)
            self.assertEqual(result.returncode, 1)
            self.assertIn("possible overcorrection", result.stdout)
            data = json.loads(run(stats, "compare", *args, "--json").stdout)
            self.assertEqual([c["feature"] for c in data["changes"] if c["overcorrection"]],
                             ["contraction_per_1k"])

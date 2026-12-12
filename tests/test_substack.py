import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/voice_stats.py"
PASSAGE = "Example words from the writer. Try a second sentence."
BUNDLE = dict(format_version=1, draft_id=42, publication="weekly", status="converted",
              unsupported_nodes=[], title="ignore this title", source_prosemirror="private source",
              markdown=PASSAGE + "\n\n<!-- paywall -->\n\n" + PASSAGE)


class Substack(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.profile = Path(temp.name) / "voice.json"
        samples = sorted((ROOT / "examples/samples").glob("*.md"))
        subprocess.run([sys.executable, str(SCRIPT), "profile", *samples, "--out", self.profile],
                       check=True, capture_output=True)

    def run_check(self, data, *options, source="-"):
        return subprocess.run([sys.executable, str(SCRIPT), "compare", source, "--profile", self.profile,
                               "--json", *options], input=data, capture_output=True)

    def test_stdin_and_saved_export_equal_prose(self):
        plain = self.run_check((PASSAGE + "\n\n" + PASSAGE).encode())
        self.assertIn(plain.returncode, (0, 1))
        blob = json.dumps(BUNDLE).encode()
        saved = self.profile.with_name("export.json")
        saved.write_bytes(blob)
        for source in ["-", saved]:
            result = self.run_check(blob, "--substack-export", "weekly", source=source)
            self.assertEqual(result.returncode, plain.returncode, result.stderr)
            self.assertEqual(json.loads(result.stdout), json.loads(plain.stdout))
            self.assertNotIn(b"private source", result.stdout + result.stderr)

    def test_invalid_or_incomplete_exports_never_fall_back_to_raw_json(self):
        cases = [dict(status="partial"), dict(status="unavailable"), dict(markdown=None),
                 dict(publication="other"), dict(format_version=True), dict(draft_id=False),
                 dict(unsupported_nodes=[{"type": "embed"}]), dict(markdown="")]
        inputs = [json.dumps(dict(BUNDLE, **changes)).encode() for changes in cases]
        for blob in inputs + [b"{", b"[]", b"\xff", b" " * (5 * 1024 * 1024 + 1)]:
            result = self.run_check(blob, "--substack-export", "weekly")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
            self.assertNotIn(b"private source", result.stderr)

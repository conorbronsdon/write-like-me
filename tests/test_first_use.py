"""What a new user hits first: readable check output and a skill package that uploads."""
import re
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from test_safeguards import Cli, SAMPLES

ROOT = Path(__file__).resolve().parents[1]
WE_DRAFT = ("We moved our service last week. It's fine. We didn't lose a thing, and our team slept. "
            "You'd expect more trouble from a job that size, but we'd planned for it. ") * 3
WE_NOTE = 'this draft says "we" or "our"'


class CheckNotes(Cli):
    def setUp(self):
        super().setUp()
        self.profile = str(self.folder / "voice.json")
        made = self.run_cli("profile", *(self.write(k, v) for k, v in SAMPLES.items()), "--out", self.profile)
        self.assertEqual(made.returncode, 0, made.stderr)

    def check(self, text, *extra):
        return self.run_cli("compare", self.write("draft.md", text), "--profile", self.profile, *extra).stdout

    def test_we_piece_is_explained(self):
        self.assertIn(WE_NOTE, self.check(WE_DRAFT))
        before = self.write("before.md", WE_DRAFT.replace("We ", "Teams "))
        self.assertIn(WE_NOTE, self.check(WE_DRAFT, "--before", before))

    def test_no_note_without_we_or_without_low_first_person(self):
        self.assertNotIn(WE_NOTE, self.check(WE_DRAFT.replace("We ", "They ").replace("we", "they").replace("our", "their")))
        self.assertNotIn(WE_NOTE, self.check(WE_DRAFT.replace("We ", "I ")))

    def test_the_country_is_not_us(self):
        self.assertNotIn(WE_NOTE, self.check("The US market grew. Sellers in the US noticed. " * 6))

    def test_improved_says_it_is_still_outside(self):
        long = " ".join(["word"] * 40) + ". "
        mid = " ".join(["word"] * 25) + ". "
        out = self.check(mid * 8, "--before", self.write("before.md", long * 5))
        self.assertIn("improved, still outside: Sentence length, mean", out)

    def test_low_confidence_is_noted(self):
        self.assertIn("low-confidence profile", self.check(WE_DRAFT))
        full = str(self.folder / "full.json")
        parts = [self.write(f"{i}.md", " ".join(f"w{i}x{n}" + ("." if n % 9 == 8 else "") for n in range(600)))
                 for i in range(3)]
        self.assertEqual(self.run_cli("profile", *parts, "--out", full).returncode, 0)
        out = self.run_cli("compare", self.write("d.md", WE_DRAFT), "--profile", full).stdout
        self.assertNotIn("low-confidence profile", out)


class Package(unittest.TestCase):
    """The ZIP must hold one folder named after the skill, with every file SKILL.md points to."""

    def test_zip_layout_and_references(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "write-like-me.zip"
            subprocess.run(["bash", str(ROOT / "scripts/package.sh"), "HEAD", str(out)], check=True, cwd=ROOT)
            with zipfile.ZipFile(out) as z:
                names = set(z.namelist())
                skill = z.read("write-like-me/SKILL.md").decode("utf-8")
        self.assertEqual({n.split("/")[0] for n in names}, {"write-like-me"})
        self.assertIn("name: write-like-me\n", skill)
        refs = set(re.findall(r"\]\(((?!http|#)[^)]+)\)", skill)) | set(re.findall(r"\bscripts/\w+\.py\b", skill))
        self.assertIn("templates/voice.md", refs)
        self.assertEqual({r for r in refs if f"write-like-me/{r}" not in names}, set())
        self.assertFalse([n for n in names if "/tests/" in n or "/.github/" in n])


if __name__ == "__main__":
    unittest.main()

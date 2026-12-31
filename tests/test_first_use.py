"""What a new user hits first: readable check output and a skill package that uploads."""
import os
import posixpath
import re
import shutil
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


def usable_bash():
    """On Windows, "bash" can be the WSL launcher, which can't open a Windows path. Only Git's will do."""
    bash = shutil.which("bash")
    if bash and os.name == "nt":
        kind = subprocess.run([bash, "-c", "uname -s"], capture_output=True, text=True, errors="replace").stdout
        return bash if kind.startswith(("MINGW", "MSYS")) else None
    return bash


class Package(unittest.TestCase):
    """The ZIP must hold one folder named after the skill, with every file its Markdown points to."""

    def test_zip_layout_and_references(self):
        bash = usable_bash()
        if os.name == "nt" and not bash:
            self.skipTest("needs Git Bash first on PATH")
        # A throwaway commit of uncommitted edits, so the test packs the files being tested. Empty when clean.
        edits = subprocess.run(["git", "stash", "create"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "write-like-me.zip"
            subprocess.run([bash, str(ROOT / "scripts/package.sh"), edits or "HEAD", str(out)], check=True, cwd=ROOT)
            with zipfile.ZipFile(out) as z:
                names = set(z.namelist())
                skill = z.read("write-like-me/SKILL.md").decode("utf-8")
                pages = {n: z.read(n).decode("utf-8") for n in names if n.endswith(".md")}
        self.assertEqual({n.split("/")[0] for n in names}, {"write-like-me"})
        self.assertIn("name: write-like-me\n", skill)
        refs = set(re.findall(r"\]\(((?!http|#)[^)]+)\)", skill)) | set(re.findall(r"\bscripts/\w+\.py\b", skill))
        self.assertIn("templates/voice.md", refs)
        self.assertEqual({r for r in refs if f"write-like-me/{r}" not in names}, set())
        links = {(page, target.split("#")[0]) for page, text in pages.items()
                 for target in re.findall(r"""(?:\]\(|(?:src|href)=")((?!https?:|mailto:|#)[^)"\s]+)""", text)}
        self.assertIn(("write-like-me/README.md", "docs/voice-check.png"), links)
        found = lambda path: path in names or path.rstrip("/") + "/" in names
        self.assertEqual({(p, t) for p, t in links
                          if not found(posixpath.normpath(posixpath.join(posixpath.dirname(p), t)))}, set())
        self.assertFalse([n for n in names if "/tests/" in n or "/.github/" in n])


if __name__ == "__main__":
    unittest.main()

"""Tests for the tutor setup: tutor.json, shared/languages/, and the copies sync.py makes in every tutor."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, SHARED, TUTOR

sys.path.insert(0, str(SHARED))  # for aurora/ and sync.py
sys.dont_write_bytecode = True
import sync  # noqa: E402
from aurora import tutor as aurora_tutor  # noqa: E402

TUTORS = sync.tutors()


class TestCopies(unittest.TestCase):
    def test_every_tutor_has_up_to_date_copies(self):
        # Each tutor's vocab.py and notebook.py, and vocab.md and notebook.md next to a CLAUDE.md, are copies.
        self.assertIn(TUTOR, TUTORS)
        self.assertIn(ROOT / "Madrigal-Spanish-Tutor", TUTORS)
        self.assertIn(ROOT / "Hatherall-German-Tutor", TUTORS)
        self.assertEqual([str(dst.relative_to(ROOT)) for _, dst in sync.stale()], [],
                         "copies differ from shared/: run shared/sync.py")
        for t in TUTORS:
            for name in ("vocab.py", "notebook.py"):
                self.assertTrue(os.access(t / name, os.X_OK), f"{t / name} isn't executable")

    def test_guides_only_where_a_claude_md_imports_them(self):
        self.assertEqual(sync.copies(TUTOR), sync.LAUNCHERS)            # the test tutor has no CLAUDE.md
        for t in TUTORS:
            with self.subTest(tutor=t.name):
                has = (t / "CLAUDE.md").exists()
                self.assertEqual([(t / g).exists() for g in sync.GUIDES], [has] * len(sync.GUIDES))
                if has:
                    lines = (t / "CLAUDE.md").read_text().splitlines()
                    self.assertIn("@vocab.md", lines)
                    self.assertIn("@notebook.md", lines)

    def test_every_tutor_has_a_known_language(self):
        for d in TUTORS:
            with self.subTest(tutor=d.name):
                t = aurora_tutor.load(d / "vocab.py")
                self.assertEqual(t.dir, d.resolve())
                self.assertTrue(t.language)

    def test_language_tutors_load_their_language(self):
        for name, lang, language in [("Madrigal-Spanish-Tutor", "es", "Spanish"),
                                     ("Hatherall-German-Tutor", "de", "German")]:
            with self.subTest(tutor=name):
                t = aurora_tutor.load(ROOT / name / "vocab.py")
                self.assertEqual((t.lang, t.language), (lang, language))

    def test_help_names_the_language(self):
        r = subprocess.run([str(TUTOR / "vocab.py"), "--help"], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Vocabulary store for the Spanish tutor", r.stdout)
        r = subprocess.run([str(TUTOR / "notebook.py"), "--help"], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("The Spanish tutor's notebook page.", r.stdout)


class TestLoad(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.languages = self.dir / "languages"
        self.languages.mkdir()
        (self.languages / "xx.json").write_text('{"name": "Testish"}')
        self.launcher = self.dir / "vocab.py"

    def config(self, text):
        (self.dir / "tutor.json").write_text(text)

    def load(self):
        return aurora_tutor.load(self.launcher, languages=self.languages)

    def error(self):
        with self.assertRaises(SystemExit) as cm:
            self.load()
        return str(cm.exception.code)

    def test_reads_the_language(self):
        self.config('{"language": "xx"}')
        t = self.load()
        self.assertEqual((t.dir, t.launcher, t.lang, t.language),
                         (self.dir.resolve(), self.launcher.resolve(), "xx", "Testish"))

    def test_bad_configs(self):
        self.assertIn("tutor.json not found", self.error())
        for text, message in (("{", "isn't valid JSON"), ("[]", "JSON object"), ("{}", '"language"'),
                              ('{"language": "x\\"y"}', '"language"'), ('{"language": "ES"}', '"language"'),
                              ('{"language": "zz"}', "zz.json not found")):
            with self.subTest(text=text):
                self.config(text)
                self.assertIn(message, self.error())
        (self.languages / "yy.json").write_text('{"name": " "}')
        self.config('{"language": "yy"}')
        self.assertIn('"name"', self.error())

    def test_every_language_file_has_a_name(self):
        for p in sorted((SHARED / "languages").glob("*.json")):
            with self.subTest(language=p.stem):
                self.assertTrue(json.loads(p.read_text(encoding="utf-8"))["name"].strip())

    def test_unknown_tool(self):
        with self.assertRaises(SystemExit) as cm:
            aurora_tutor.run(self.dir / "other.py")
        self.assertIn("no shared tool called 'other'", str(cm.exception.code))


class TestSync(unittest.TestCase):
    """sync.py in a throwaway repo: a copy of shared/ (its sources and sync.py) and one tutor."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "shared" / "tests" / "tutor").mkdir(parents=True)
        for name in ("sync.py", "launcher.py", "vocab.md", "notebook.md"):
            shutil.copy(SHARED / name, self.root / "shared" / name)
        self.tutor = self.root / "X-Tutor"
        self.tutor.mkdir()
        (self.tutor / "tutor.json").write_text('{"language": "es"}')
        (self.tutor / "CLAUDE.md").write_text("@vocab.md\n@notebook.md\n")
        self.git = shutil.which("git")

    def sync(self, *args):
        return subprocess.run([sys.executable, str(self.root / "shared" / "sync.py"), *args],
                              capture_output=True, text=True, timeout=60)

    def commit(self):
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "x"]):
            subprocess.run([self.git, *cmd], cwd=self.root, env=env, check=True, capture_output=True)

    def test_makes_the_copies(self):
        r = self.sync()
        self.assertEqual(r.returncode, 0, r.stderr)
        for name, src in sync.copies(self.tutor).items():
            self.assertEqual((self.tutor / name).read_bytes(), (self.root / "shared" / src).read_bytes())
        self.assertFalse((self.root / "shared" / "tests" / "tutor" / "vocab.md").exists())
        self.assertTrue(os.access(self.root / "shared" / "tests" / "tutor" / "vocab.py", os.X_OK))
        self.assertIn("All copies are up to date.", self.sync().stdout)
        self.assertEqual(self.sync("--check").returncode, 0)

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_an_edited_source_replaces_the_old_copy(self):
        self.sync()
        self.commit()
        (self.root / "shared" / "notebook.md").write_text("new instructions\n")
        self.assertEqual(self.sync("--check").returncode, 1)
        r = self.sync()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.tutor / "notebook.md").read_text(), "new instructions\n")

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_a_copy_edited_by_hand_is_left_alone(self):
        self.sync()
        self.commit()
        (self.tutor / "notebook.md").write_text("edited in the tutor\n")
        (self.root / "shared" / "vocab.md").write_text("new vocab instructions\n")
        r = self.sync()
        self.assertEqual(r.returncode, 1)
        self.assertIn("edited by hand, left alone: X-Tutor/notebook.md", r.stderr)
        self.assertEqual((self.tutor / "notebook.md").read_text(), "edited in the tutor\n")
        self.assertEqual((self.tutor / "vocab.md").read_text(), "new vocab instructions\n")  # the rest is copied
        r = self.sync("--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.tutor / "notebook.md").read_bytes(),
                         (self.root / "shared" / "notebook.md").read_bytes())

    def test_without_git_a_differing_copy_counts_as_edited(self):
        self.sync()
        (self.tutor / "vocab.md").write_text("edited\n")
        r = self.sync()
        self.assertEqual(r.returncode, 1)
        self.assertEqual((self.tutor / "vocab.md").read_text(), "edited\n")

    def test_bad_arguments(self):
        r = self.sync("--nope")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("sync.py --check", r.stderr)

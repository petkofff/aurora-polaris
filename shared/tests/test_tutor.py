"""Tests for the tutor setup: tutor.json, shared/languages/, and the copies sync.py makes in every tutor."""
import json
import os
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
        # Each tutor's vocab.py, notebook.py, vocab.md and notebook.md are copies; run shared/sync.py.
        self.assertIn(TUTOR, TUTORS)
        self.assertIn(ROOT / "Madrigal-Spanish-Tutor", TUTORS)
        self.assertEqual([str(dst.relative_to(ROOT)) for _, dst in sync.stale()], [],
                         "copies differ from shared/: run shared/sync.py")
        for t in TUTORS:
            for name in ("vocab.py", "notebook.py"):
                self.assertTrue(os.access(t / name, os.X_OK), f"{t / name} isn't executable")

    def test_claude_md_imports_the_copies(self):
        for t in TUTORS:
            if (t / "CLAUDE.md").exists():
                with self.subTest(tutor=t.name):
                    lines = (t / "CLAUDE.md").read_text().splitlines()
                    self.assertIn("@vocab.md", lines)
                    self.assertIn("@notebook.md", lines)

    def test_every_tutor_has_a_known_language(self):
        for d in TUTORS:
            with self.subTest(tutor=d.name):
                t = aurora_tutor.load(d / "vocab.py")
                self.assertEqual(t.dir, d.resolve())
                self.assertTrue(t.language)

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

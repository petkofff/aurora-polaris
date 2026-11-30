import importlib.util
import sqlite3
import sys
import unittest
from contextlib import closing

from helpers import SHARED, VocabTestCase


class TestInit(VocabTestCase):
    seed = False

    def test_creates_empty_db_with_default_intervals(self):
        out = self.ok("init")
        self.assertEqual(out, f"ready: {self.db}\n")
        self.assertEqual(self.count(), 0)
        self.assertEqual([tuple(r) for r in self.sql("SELECT box, days FROM intervals ORDER BY box")],
                         [(1, 1), (2, 3), (3, 7), (4, 14), (5, 30)])

    def test_creates_missing_parent_db_file_only_via_init(self):
        self.fails("due")
        self.assertFalse(self.db.exists())

    def test_init_creates_missing_parent_folder(self):
        db = self.tmp / "learner" / "nested" / "vocab.db"
        self.ok("init", db=db)
        self.assertTrue(db.exists())

    def test_only_init_creates_parent_folder(self):
        db = self.tmp / "learner" / "vocab.db"
        self.fails("due", db=db)
        self.assertFalse(db.parent.exists())


class TestInitOnExistingDb(VocabTestCase):
    def test_keeps_words(self):
        before = self.snapshot()
        self.ok("init")
        self.assertEqual(self.snapshot(), before)

    def test_keeps_custom_intervals(self):
        self.sql("UPDATE intervals SET days = 5 WHERE box = 2")
        self.ok("init")
        self.assertEqual(self.sql("SELECT days FROM intervals WHERE box = 2")[0][0], 5)


class TestSchemaConstraints(VocabTestCase):
    def assertRejected(self, query, params=()):
        with self.assertRaises(sqlite3.IntegrityError):
            self.sql(query, params)

    def test_box_range(self):
        self.assertRejected("UPDATE vocab SET box = 7 WHERE word = 'el tren'")
        self.assertRejected("UPDATE vocab SET box = 0 WHERE word = 'el tren'")

    def test_mastered_iff_no_date(self):
        self.assertRejected("UPDATE vocab SET box = 6 WHERE word = 'el tren'")
        self.assertRejected("UPDATE vocab SET next_review = NULL WHERE word = 'el tren'")
        self.assertRejected("UPDATE vocab SET next_review = '2026-11-01' WHERE word = 'el café'")

    def test_word_unique_and_required(self):
        self.assertRejected("INSERT INTO vocab (word, english, added, box, next_review)"
                            " VALUES ('el tren', 'x', '2026-10-31', 1, '2026-11-01')")
        self.assertRejected("INSERT INTO vocab (word, english, added, box, next_review)"
                            " VALUES (NULL, 'x', '2026-10-31', 1, '2026-11-01')")

    def test_interval_must_be_positive(self):
        self.assertRejected("UPDATE intervals SET days = 0 WHERE box = 1")


# The schema before the tools were shared (version 0): the word column was called "spanish".
OLD_SCHEMA = """
    CREATE TABLE vocab (id INTEGER PRIMARY KEY, spanish TEXT NOT NULL UNIQUE, english TEXT NOT NULL,
        type TEXT NOT NULL DEFAULT '', lesson TEXT NOT NULL DEFAULT '', added TEXT NOT NULL,
        box INTEGER NOT NULL DEFAULT 1 CHECK (box BETWEEN 1 AND 6), next_review TEXT,
        notes TEXT NOT NULL DEFAULT '', CHECK ((box = 6) = (next_review IS NULL)));
    CREATE INDEX vocab_next_review ON vocab(next_review);
    CREATE TABLE intervals (box INTEGER PRIMARY KEY CHECK (box BETWEEN 1 AND 5),
        days INTEGER NOT NULL CHECK (days > 0));
    INSERT INTO intervals VALUES (1, 1), (2, 3), (3, 7), (4, 14), (5, 9);
    INSERT INTO vocab VALUES (1, 'el tren', 'the train', 'noun m.', '4', '2026-10-07', 1, '2026-10-08', 'a note');
"""
COLUMNS = ["id", "word", "english", "type", "lesson", "added", "box", "next_review", "notes"]


def load_vocab_module():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("aurora_vocab", SHARED / "aurora" / "vocab.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestMigrate(VocabTestCase):
    seed = False

    def make_db(self, script, user_version=0):
        with closing(sqlite3.connect(self.db)) as con, con:
            con.executescript(script)
            con.execute(f"PRAGMA user_version = {user_version}")

    def version(self):
        return self.sql("PRAGMA user_version")[0][0]

    def columns(self):
        return [r["name"] for r in self.sql("PRAGMA table_info(vocab)")]

    def test_init_creates_the_latest_version(self):
        self.ok("init")
        self.assertEqual(self.version(), 1)
        self.assertEqual(self.columns(), COLUMNS)

    def test_upgrades_a_version_0_database(self):
        self.make_db(OLD_SCHEMA)
        self.assertIn("el tren | the train | noun m. | L4 | box 1, due 2026-10-08 — a note", self.ok("due"))
        self.assertEqual(self.version(), 1)
        self.assertEqual(self.columns(), COLUMNS)
        self.assertEqual(self.sql("SELECT days FROM intervals WHERE box = 5")[0][0], 9)  # kept, not reset
        self.ok("review", "el tren", "right")
        self.assertEqual(self.state("el tren"), (2, "2026-11-03"))

    def test_an_up_to_date_database_is_left_alone(self):
        self.make_db(OLD_SCHEMA)
        self.ok("due")
        before = self.db.read_bytes()
        self.ok("stats")
        self.ok("export")
        self.assertEqual(self.db.read_bytes(), before)

    def test_a_version_0_database_that_already_has_word_is_only_stamped(self):
        # Made by vocab.py between the rename and the versions: new columns, but user_version 0.
        self.ok("init")
        self.sql("PRAGMA user_version = 0")
        self.ok("add", "el tren", "the train", "noun m.", "4")
        self.assertEqual(self.version(), 1)
        self.assertEqual(self.columns(), COLUMNS)

    def test_a_database_from_a_newer_vocab_py_is_refused(self):
        self.ok("init")
        self.sql("PRAGMA user_version = 99")
        before = self.db.read_bytes()
        for cmd in (("due",), ("add", "el tren", "the train", "noun m.", "4"), ("init",)):
            with self.subTest(cmd=cmd):
                err = self.fails(*cmd)
                self.assertIn("has schema version 99, but this vocab.py knows only up to 1", err)
        self.assertEqual(self.db.read_bytes(), before)

    def test_a_failed_upgrade_changes_nothing(self):
        # All the steps and the new version are one transaction: a failing step rolls back the rename too.
        self.make_db(OLD_SCHEMA)
        vocab = load_vocab_module()

        def broken(con):
            con.execute("ALTER TABLE vocab ADD COLUMN extra TEXT")
            raise RuntimeError("step 2 failed")

        vocab.MIGRATIONS = [vocab.rename_spanish_to_word, broken]
        vocab.SCHEMA_VERSION = 2
        with closing(sqlite3.connect(self.db)) as con:
            con.row_factory = sqlite3.Row
            with self.assertRaises(RuntimeError):
                vocab.migrate(con)
        self.assertEqual(self.version(), 0)
        self.assertIn("spanish", self.columns())
        self.assertNotIn("extra", self.columns())

    def test_applies_the_missing_migrations_in_order(self):
        # Only one real migration exists, so use three that record when they run.
        vocab = load_vocab_module()
        ran = []
        vocab.MIGRATIONS = [lambda con, n=n: ran.append(n) for n in (1, 2, 3)]
        vocab.SCHEMA_VERSION = 3
        for start, expected in ((0, [1, 2, 3]), (1, [2, 3]), (2, [3]), (3, [])):
            with self.subTest(start=start):
                ran.clear()
                self.make_db("CREATE TABLE IF NOT EXISTS vocab (id INTEGER PRIMARY KEY)", user_version=start)
                with closing(sqlite3.connect(self.db)) as con:
                    self.assertFalse(vocab.migrate(con))
                self.assertEqual(ran, expected)
                self.assertEqual(self.version(), 3)

    def test_every_migration_has_a_docstring_with_its_number(self):
        vocab = load_vocab_module()
        self.assertEqual(vocab.SCHEMA_VERSION, len(vocab.MIGRATIONS))
        for n, step in enumerate(vocab.MIGRATIONS, 1):
            self.assertTrue((step.__doc__ or "").startswith(f"{n}: "), step.__name__)


class TestFold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vocab = load_vocab_module()

    def test_strips_accents_and_lowercases(self):
        f = self.vocab.fold
        self.assertEqual(f("Él AVIÓN"), "el avion")
        self.assertEqual(f("niño pingüino"), "nino pinguino")
        self.assertEqual(f("¿Qué?"), "¿que?")
        self.assertEqual(f("Straße SCHÖN"), "strasse schon")

    def test_caseless_keeps_accents(self):
        c = self.vocab.caseless
        self.assertEqual(c("Schön"), "schön")
        self.assertEqual(c("Maße"), "maße")
        self.assertEqual(c("avio\u0301n"), "avión")
        self.assertEqual(c(None), "")

    def test_none_is_empty(self):
        self.assertEqual(self.vocab.fold(None), "")

    def test_contains_escapes_like_wildcards(self):
        c = self.vocab.contains
        self.assertEqual(c("Año"), "%ano%")
        self.assertEqual(c("50%_x"), "%50\\%\\_x%")
        self.assertEqual(c("a\\b"), "%a\\\\b%")


if __name__ == "__main__":
    unittest.main()

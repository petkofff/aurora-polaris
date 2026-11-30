"""Tests for the ocr-book skill's script (scripts/bookocr.py).

The pipeline test makes a small scanned "book" (two spreads of English text, no text layer),
runs every step in a temporary folder and checks the searchable PDF. It needs poppler,
ImageMagick 7, Tesseract with English, Pillow and reportlab, and is skipped without them."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "bookocr.py"

spec = importlib.util.spec_from_file_location("bookocr", SCRIPT)
bookocr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bookocr)


def have_pipeline():
    if not all(shutil.which(t) for t in ("pdfimages", "pdftotext", "pdfinfo", "magick", "tesseract", "fc-match")):
        return False
    if any(importlib.util.find_spec(m) is None for m in ("PIL", "reportlab")):
        return False
    return "eng" in bookocr.tesseract_langs() and bookocr.font_file() is not None


class TestCorrected(unittest.TestCase):
    """Mapping corrections in text/ onto the hOCR word boxes."""

    def words(self, text):
        return [[(0, 0, 10, 10), w] for w in text.split()]

    def test_same_count(self):
        out, n = bookocr.corrected(self.words("Ubung eins t00"), "Ubung eins t00", "Übung eins too")
        self.assertEqual(out, ["Übung", "eins", "too"])
        self.assertEqual(n, 2)

    def test_split_word_stays_in_its_box(self):
        out, _ = bookocr.corrected(self.words("Esist gut"), "Esist gut", "Es ist gut")
        self.assertEqual(out, ["Es ist", "gut"])

    def test_more_words_spread_over_the_old_boxes(self):
        out, _ = bookocr.corrected(self.words("a bc d"), "a bc d", "a b c x d")
        self.assertEqual(out, ["a", "b c x", "d"])

    def test_deleted_words_leave_empty_boxes(self):
        out, _ = bookocr.corrected(self.words("word | _ next"), "word | _ next", "word next")
        self.assertEqual(out, ["word", "", "", "next"])

    def test_hocr_and_text_that_differ_are_left_alone(self):
        self.assertEqual(bookocr.corrected(self.words("a b"), "a c", "a d"), (None, 0))


class TestPageNames(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        (self.work / "img").mkdir()
        rows = "".join(f"i{k:04d}\t{k}\t-\t-\t300\n" for k in range(1, 11))
        (self.work / "img" / "index.tsv").write_text("image\tpdf_page\tside\tspine\tdpi\n" + rows)

    def names(self, **cfg):
        (self.work / "ocr.json").write_text(json.dumps({"first_number": 1, **cfg}))
        return bookocr.page_names(self.work)

    def test_front_matter_drop_and_missing(self):
        n = self.names(first_page=3, drop=["5"], missing=[4])
        self.assertEqual(n["i0001"], "f001")
        self.assertEqual(n["i0002"], "f002")
        self.assertEqual([n["i0003"], n["i0004"], n["i0006"]], ["p001", "p002", "p003"])
        self.assertNotIn("i0005", n)
        self.assertEqual(n["i0007"], "p005")          # page 4 is missing from the scan

    def test_ranges_and_first_number(self):
        n = self.names(first_page="i0001", first_number=7, drop=["2-3"])
        self.assertEqual(list(n.values())[:2], ["p007", "p008"])
        self.assertEqual(len(n), 8)


@unittest.skipUnless(have_pipeline(), "needs poppler, ImageMagick 7, Tesseract (eng), Pillow, reportlab")
class TestPipeline(unittest.TestCase):
    PAGES = [
        "Title page of the test book",
        "The quick brown fox jumps over the lazy dog near the river bank",
        "Seven wizards quickly packed boxes with heavy liquor jugs today",
        "Every morning the baker sells fresh bread to the people of the town",
    ]

    @classmethod
    def setUpClass(cls):
        from PIL import Image, ImageDraw, ImageFont
        from reportlab.pdfgen import canvas
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        font = ImageFont.truetype(bookocr.font_file(), 26)
        pdf = canvas.Canvas(str(cls.dir / "scan.pdf"))
        for s in range(2):                               # two spreads at 150 dpi, four pages
            spread = Image.new("L", (1700, 1200), 255)
            d = ImageDraw.Draw(spread)
            for side in range(2):
                k = 2 * s + side
                x0 = 80 + side * 870
                words = cls.PAGES[k].split()
                for row in range(0, len(words), 4):
                    d.text((x0, 200 + row * 18), " ".join(words[row:row + 4]), fill=0, font=font)
                if k:
                    d.text((x0 + 350, 1100), str(k), fill=0, font=font)
            d.rectangle((845, 0, 855, 1200), fill=120)  # the fold
            f = cls.dir / f"spread{s}.png"
            spread.save(f, dpi=(150, 150))
            pdf.setPageSize((1700 * 72 / 150, 1200 * 72 / 150))
            pdf.drawImage(str(f), 0, 0, 1700 * 72 / 150, 1200 * 72 / 150)
            pdf.showPage()
        pdf.save()
        cls.work = cls.dir / "work"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_cmd(self, *args, stdin=None, ok=True):
        r = subprocess.run([sys.executable, str(SCRIPT), "--work", str(self.work), *args],
                           capture_output=True, text=True, input=stdin, timeout=300, cwd=self.dir)
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def test_pipeline(self):
        r = self.run_cmd("check", "scan.pdf", ok=False)
        self.assertIn("a scan without a text layer", r.stdout)
        r = self.run_cmd("extract", "scan.pdf", "--lang", "eng", "--dicts", "en_US")
        self.assertIn("2 scans -> 4 page images", r.stdout)
        self.assertIn("2 spreads split", r.stdout)
        self.assertEqual(self.run_cmd("number", ok=False).returncode, 1)   # first_page not set yet
        cfg = json.loads((self.work / "ocr.json").read_text())
        cfg.update(first_page=2, bookmarks={"p002": "Chapter two"})
        (self.work / "ocr.json").write_text(json.dumps(cfg))
        r = self.run_cmd("number")
        self.assertIn("1 front-matter pages, 3 book pages (p001…p003)", r.stdout)
        self.run_cmd("ocr")
        self.assertIn("lazy", (self.work / "text" / "p001.txt").read_text())

        # a correction: dry run first, then applied with a backup and a log
        text = (self.work / "text" / "p002.txt").read_text()
        r = self.run_cmd("replace", "p002", stdin="wizards\n=>\nWIZARDS\n")
        self.assertIn("WIZARDS", (self.work / "text" / "p002.txt").read_text())
        self.assertEqual((self.work / "check" / "pre-replace" / "p002.txt").read_text(), text)
        self.assertIn("p002", (self.work / "check" / "replace.log").read_text())
        r = self.run_cmd("replace", "p002", stdin="nowhere\n=>\nx\n", ok=False)
        self.assertIn("0 matches", r.stderr)

        passfile = self.dir / "upper.py"
        passfile.write_text("def fix_page(text, name):\n    return text.replace('baker', 'BAKER')\n")
        r = self.run_cmd("pass", "upper", str(passfile))
        self.assertIn("Dry run", r.stdout)
        self.assertNotIn("BAKER", (self.work / "text" / "p003.txt").read_text())
        self.run_cmd("pass", "upper", str(passfile), "--apply")
        self.assertIn("BAKER", (self.work / "text" / "p003.txt").read_text())
        loop = self.dir / "loop.py"
        loop.write_text("def fix_page(text, name):\n    return text.replace('fox', 'foxx')\n")
        r = self.run_cmd("pass", "loop", str(loop), "--apply", ok=False)
        self.assertIn("matches its own output", r.stdout)
        self.assertNotIn("foxx", (self.work / "text" / "p001.txt").read_text())

        out = self.dir / "book.pdf"
        r = self.run_cmd("build", "--out", str(out))
        self.assertIn("4 pages", r.stdout)
        page2 = subprocess.run(["pdftotext", "-f", "3", "-l", "3", str(out), "-"],
                               capture_output=True, text=True).stdout
        self.assertIn("WIZARDS", page2)                  # the corrected text is in the PDF
        self.assertIn("quickly packed", page2)          # with real spaces between words
        r = self.run_cmd("verify", "--sample", "1")
        self.assertRegex(r.stdout, r"Round trip: .*\((9[5-9]|100)\.\d%\)")
        if shutil.which("qpdf"):                         # front matter i, then 1, 2, 3; a bookmark
            info = json.loads(subprocess.run(["qpdf", "--json", "--json-key=pagelabels",
                                              "--json-key=outlines", str(out)],
                                             capture_output=True, text=True).stdout)
            styles = [(l["index"], l["label"].get("/S"), l["label"].get("/St"))
                      for l in info["pagelabels"]]
            self.assertEqual(styles, [(0, "/r", 1), (1, "/D", 1)])
            self.assertEqual([(o["title"], o["destpageposfrom1"]) for o in info["outlines"]],
                             [("Chapter two", 3)])

if __name__ == "__main__":
    unittest.main()

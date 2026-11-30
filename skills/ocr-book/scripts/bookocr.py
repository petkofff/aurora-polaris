#!/usr/bin/env python3
"""Make a scanned book searchable: page images, OCR, corrections, and a PDF with an invisible
text layer. Every step works in one folder (default learner/ocr/) and can be re-run.

  bookocr.py check [PDF] [--lang L] [--dicts D…]
                                    tools installed? does the PDF already have a text layer?
  bookocr.py extract PDF --lang L [--dicts D…]
                                    page images into img/, two-page spreads split at the gutter
  bookocr.py thumbs                 numbered thumbnail sheets of img/, to find page 1 and duplicates
  bookocr.py number                 name the images (f001… front matter, p001… printed pages)
  bookocr.py ocr [NAME…] [--redo]   prepare and OCR the pages (text/ holds the working text)
  bookocr.py build [--out PDF]      build the searchable PDF from the images and text/
  bookocr.py verify [--sample N]    how much of text/ the PDF gives back; pick fresh pages to check
  bookocr.py status                 what has been done so far

  bookocr.py measure                words no dictionary knows, and other suspects -> check/candidates.tsv
  bookocr.py sheets [--kind K…]     contact sheets of the suspects -> check/sheets/, review.tsv
  bookocr.py review [--apply]       apply the decisions in check/sheets/review.tsv
  bookocr.py pass NAME SCRIPT [--apply] [--show N]
                                    run a correction pass: SCRIPT defines fix_page(text, name)
  bookocr.py replace NAME           exact replacements on one page, read from stdin:
                                    old => new blocks separated by --- lines

Changes to text/ are dry runs unless --apply: then each touched page is backed up once to
check/pre-<pass>/ and every change is logged to check/<pass>.log. ocr/ keeps the first OCR, untouched.

Options for every command: --work DIR (default learner/ocr).
Needs poppler (pdfimages, pdftoppm, pdftotext), ImageMagick 7 (magick), Tesseract with the book's
language, hunspell dictionaries, and Python 3.10+ with Pillow and reportlab.
"""
import collections
import concurrent.futures as cf
import datetime
import difflib
import glob
import html
import html.parser
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

WORK = Path("learner/ocr")
DPI = 300                     # resolution of the processed images and the hOCR coordinates
SPINE_PAD = 120               # white pixels added on the spine side, at 300 dpi
JOBS = max(1, min(4, (os.cpu_count() or 2) - 1))
LETTER = r"[^\W\d_]"          # any letter, in any script


def die(msg):
    sys.exit(f"error: {msg}")


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


# ---------------------------------------------------------------- configuration

def config_path(work):
    return work / "ocr.json"


def load_config(work):
    p = config_path(work)
    if not p.exists():
        die(f"{p} not found: run 'extract PDF' first (or pass --work)")
    return json.loads(p.read_text(encoding="utf-8"))


def save_config(work, cfg):
    config_path(work).write_text(json.dumps(cfg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def installed_dicts():
    r = run(["hunspell", "-D"], input="")
    out = r.stdout + r.stderr
    return {Path(line.strip()).name for line in out.splitlines() if line.strip().startswith("/")}


def tesseract_langs():
    out = run(["tesseract", "--list-langs"])
    if out.returncode:
        return set()
    lines = (out.stdout + out.stderr).splitlines()   # "List of available languages in …:", then one per line
    return {l.strip() for l in lines[1:] if l.strip()}


# ---------------------------------------------------------------- check

TOOLS = [("pdfimages", "poppler (poppler-utils)"), ("pdftoppm", "poppler (poppler-utils)"),
         ("pdftotext", "poppler (poppler-utils)"), ("magick", "ImageMagick 7"),
         ("tesseract", "tesseract"), ("hunspell", "hunspell")]


def text_layer(pdf):
    """Average letters per page that pdftotext finds on a few pages spread through the PDF."""
    info = run(["pdfinfo", str(pdf)]).stdout
    m = re.search(r"^Pages:\s+(\d+)", info, re.M)
    n = int(m.group(1)) if m else 1
    sample = sorted({max(1, min(n, round(n * f))) for f in (0.1, 0.3, 0.5, 0.7, 0.9)})
    letters = 0
    for p in sample:
        t = run(["pdftotext", "-f", str(p), "-l", str(p), str(pdf), "-"]).stdout
        letters += len(re.findall(LETTER, t))
    return n, letters // len(sample)


def cmd_check(a):
    ok = True
    for tool, pkg in TOOLS:
        if not shutil.which(tool):
            print(f"MISSING  {tool}  (install {pkg})"); ok = False
    for mod, pkg in (("PIL", "Pillow"), ("reportlab", "reportlab")):
        if importlib.util.find_spec(mod) is None:
            print(f"MISSING  Python module {mod}  (pip install {pkg}, or the distribution's "
                  f"python-{pkg.lower()} package)"); ok = False
    if shutil.which("tesseract"):
        have = tesseract_langs()
        for want in (a.lang or "").split("+"):
            if want and want not in have:
                print(f"MISSING  Tesseract language '{want}'  (tesseract-data-{want}, "
                      f"tesseract-ocr-{want}, or {want}.traineddata in the tessdata folder)"); ok = False
        print(f"Tesseract languages: {' '.join(sorted(have)) or 'none'}")
    if shutil.which("hunspell"):
        have = installed_dicts()
        for d in a.dicts or []:
            if d not in have:
                print(f"MISSING  hunspell dictionary {d}  (only needed for the correction steps)")
    if not font_file():
        print("NOTE     no TrueType font found with fc-match; the PDF falls back to Helvetica, "
              "which can't hold letters outside Western European")
    if a.pdf:
        pdf = Path(a.pdf)
        if not pdf.exists():
            die(f"{pdf} not found")
        n, per_page = text_layer(pdf)
        verdict = "has a text layer" if per_page >= 200 else \
            "has almost no text: a scan without a text layer" if per_page < 20 else \
            "has little text: check a page with pdftotext"
        print(f"{pdf}: {n} pages, {per_page} letters per page on average; {verdict}")
    print("All tools found." if ok else "Install the missing tools, then run check again.")
    return 0 if ok else 1


# ---------------------------------------------------------------- extract

def image_list(pdf):
    """[(page, num, width, height, ppi)] of the real images (not masks) on each page."""
    rows = []
    for line in run(["pdfimages", "-list", str(pdf)]).stdout.splitlines()[2:]:
        f = line.split()
        if len(f) >= 14 and f[2] == "image":
            rows.append((int(f[0]), int(f[1]), int(f[3]), int(f[4]), int(round(float(f[12])))))
    return rows


def gutter(im):
    """x of the fold in a two-page spread: the column in the middle third with the least
    vertical detail (no text crosses the fold; a spine shadow is smooth)."""
    from PIL import Image
    small = im.convert("L").resize((400, 300), Image.BILINEAR)
    px = small.load()
    energy = [sum(abs(px[x, y + 1] - px[x, y]) for y in range(299)) for x in range(400)]
    lo, hi = int(400 * 0.35), int(400 * 0.65)
    smooth = {x: sum(energy[x - 2:x + 3]) for x in range(lo, hi)}
    best = min(smooth.values())
    x = min((x for x, e in smooth.items() if e <= best * 1.02), key=lambda x: abs(x - 200))
    return round(x * im.width / 400)


def fingerprint(im):
    from PIL import ImageOps
    t = ImageOps.autocontrast(im.convert("L").resize((32, 32)))
    return list(t.tobytes())


def cmd_extract(a):
    from PIL import Image
    pdf = Path(a.pdf).resolve()
    if not pdf.exists():
        die(f"{pdf} not found")
    work = a.work
    if (work / "img").exists() and any((work / "img").iterdir()) and not a.force:
        die(f"{work / 'img'} already has images; use --force to extract again "
            "(numbering and OCR then need re-running)")
    tmp = work / "scan"
    shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
    shutil.rmtree(work / "img", ignore_errors=True); (work / "img").mkdir()
    rows = image_list(pdf)
    pages = collections.Counter(r[0] for r in rows)
    n_pages, _ = text_layer(pdf)
    if rows and set(pages.values()) == {1} and len(pages) == n_pages:
        print(f"Extracting the scanner's own images ({n_pages} pages)…", flush=True)
        r = run(["pdfimages", "-png", "-p", str(pdf), str(tmp / "s")])
        if r.returncode:
            die(r.stderr.strip())
        ppi = {(p, num): dpi for p, num, _, _, dpi in rows}
        files = []
        for f in sorted(tmp.glob("s-*.png")):
            p, num = map(int, f.stem.split("-")[1:3])
            if (p, num) in ppi:
                files.append((f, ppi[(p, num)]))
    else:
        print(f"Pages hold several images or none: rendering {n_pages} pages at {DPI} dpi…", flush=True)
        r = run(["pdftoppm", "-r", str(DPI), "-gray", "-png", str(pdf), str(tmp / "s")])
        if r.returncode:
            die(r.stderr.strip())
        files = [(f, DPI) for f in sorted(tmp.glob("s-*.png"))]
    index, prints, k = [], [], 0
    for src_no, (f, dpi) in enumerate(files, 1):
        with Image.open(f) as im:
            im.load()
            if im.width > 1.15 * im.height:
                g = gutter(im)
                parts = [(im.crop((0, 0, g, im.height)), "left", "east"),
                         (im.crop((g, 0, im.width, im.height)), "right", "west")]
            else:
                parts = [(im, "-", "-")]
            for part, side, spine in parts:
                k += 1
                name = f"i{k:04d}"
                part.save(work / "img" / f"{name}.png")
                prints.append(fingerprint(part))
                index.append([name, src_no, side, spine, dpi])
        f.unlink()
    shutil.rmtree(tmp, ignore_errors=True)
    notes = []
    for i, row in enumerate(index):
        fp = prints[i]
        mean = sum(fp) / len(fp)
        if (sum((v - mean) ** 2 for v in fp) / len(fp)) ** 0.5 < 6:
            notes.append(f"{row[0]}: looks blank")
        for j in (i - 1, i - 2):
            if j >= 0 and sum(abs(x - y) for x, y in zip(fp, prints[j])) / len(fp) < 6:
                notes.append(f"{row[0]}: looks like a duplicate of {index[j][0]}")
    with open(work / "img" / "index.tsv", "w", encoding="utf-8") as fh:
        fh.write("image\tpdf_page\tside\tspine\tdpi\n")
        for row in index:
            fh.write("\t".join(map(str, row)) + "\n")
    cfg = json.loads(config_path(work).read_text(encoding="utf-8")) if config_path(work).exists() else {}
    cfg["pdf"] = str(pdf)
    cfg.setdefault("title", pdf.stem)
    cfg["tesseract"] = a.lang
    cfg["dicts"] = a.dicts or cfg.get("dicts", [])
    for key, val in (("first_page", None), ("first_number", 1), ("drop", []), ("missing", []),
                     ("skip_checks", []), ("bookmarks", {})):
        cfg.setdefault(key, val)
    save_config(work, cfg)
    spreads = sum(1 for r in index if r[2] == "left")
    dpis = sorted({r[4] for r in index})
    print(f"{len(files)} scans -> {len(index)} page images in {work / 'img'} "
          f"({spreads} spreads split at the gutter); resolution {', '.join(map(str, dpis))} dpi")
    if min(dpis) < 140:
        print("WARNING: below 150 dpi, OCR will make many errors")
    for n in notes:
        print("  " + n)
    print(f"Next: 'thumbs', then set first_page (and drop, missing) in {config_path(work)}, then 'number'")
    return 0


# ---------------------------------------------------------------- thumbs

def label_font(size):
    from PIL import ImageFont
    f = font_file("monospace")
    return ImageFont.truetype(f, size) if f else ImageFont.load_default()


def cmd_thumbs(a):
    from PIL import Image, ImageDraw
    work = a.work
    imgs = sorted((work / "img").glob("i*.png"))
    if not imgs:
        die("no images: run 'extract' first")
    out = work / "check" / "thumbs"
    shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
    names = page_names(work, quiet=True)
    font, cols, rows, th = label_font(18), 8, 4, 300
    per = cols * rows
    for s in range(0, len(imgs), per):
        chunk = imgs[s:s + per]
        tw = round(th * 0.7)
        sheet = Image.new("RGB", (cols * (tw + 10), rows * (th + 34)), "white")
        d = ImageDraw.Draw(sheet)
        for k, f in enumerate(chunk):
            with Image.open(f) as im:
                im.thumbnail((tw, th))
                x, y = (k % cols) * (tw + 10), (k // cols) * (th + 34)
                sheet.paste(im.convert("RGB"), (x, y + 30))
            label = f.stem + (f" {names[f.stem]}" if f.stem in names else "")
            d.text((x + 2, y + 4), label, fill="black", font=font)
        sheet.save(out / f"thumbs{s // per + 1:02d}.png")
    print(f"{(len(imgs) + per - 1) // per} sheets of {per} in {out}")
    return 0


# ---------------------------------------------------------------- number

def image_index(work):
    p = work / "img" / "index.tsv"
    if not p.exists():
        die("no img/index.tsv: run 'extract' first")
    rows = [l.rstrip("\n").split("\t") for l in p.read_text(encoding="utf-8").splitlines()[1:]]
    return {r[0]: {"spine": r[3], "dpi": int(r[4])} for r in rows}


def parse_images(items):
    """Image numbers from a list of ints, 'i0012' names or 'a-b' ranges."""
    out = set()
    for it in items:
        s = str(it).lstrip("i")
        if "-" in s:
            lo, hi = s.split("-")
            out |= set(range(int(lo.lstrip("i")), int(hi.lstrip("i")) + 1))
        else:
            out.add(int(s))
    return out


def page_names(work, quiet=False):
    """{image: page name}: images before first_page are front matter f001…, the rest are printed
    pages p001… numbered from first_number, skipping dropped images and missing page numbers."""
    cfg = load_config(work)
    imgs = sorted(image_index(work))
    if not cfg.get("first_page"):
        if quiet:
            return {}
        die(f"set first_page in {config_path(work)}: the image (e.g. 13 for i0013) that shows printed page "
            f"{cfg.get('first_number', 1)}")
    first = int(str(cfg["first_page"]).lstrip("i"))
    drop, missing = parse_images(cfg.get("drop", [])), set(map(int, cfg.get("missing", [])))
    n = int(cfg.get("first_number", 1))
    width = max(3, len(str(n + len(imgs) + len(missing))))
    out, front = {}, 0
    for im in imgs:
        k = int(im[1:])
        if k in drop:
            continue
        if k < first:
            front += 1; out[im] = f"f{front:03d}"
        else:
            while n in missing:
                n += 1
            out[im] = f"p{n:0{width}d}"; n += 1
    return out


def cmd_number(a):
    work = a.work
    names = page_names(work)
    idx = image_index(work)
    with open(work / "pages.tsv", "w", encoding="utf-8") as fh:
        fh.write("name\timage\tspine\tdpi\n")
        for im, name in names.items():
            fh.write(f"{name}\t{im}\t{idx[im]['spine']}\t{idx[im]['dpi']}\n")
    front = [n for n in names.values() if n.startswith("f")]
    body = [n for n in names.values() if n.startswith("p")]
    print(f"{len(front)} front-matter pages, {len(body)} book pages "
          f"({body[0] if body else '-'}…{body[-1] if body else '-'}); written to {work / 'pages.tsv'}")
    done = [n for n in names.values() if (work / "ocr" / f"{n}.hocr").exists()]
    if (work / "ocr").exists() and set(p.stem for p in (work / "ocr").glob("*.hocr")) - set(names.values()):
        print("WARNING: ocr/ holds pages under other names: numbering changed after OCR. "
              "Run 'ocr --redo' on all pages, or restore the old numbering.")
    elif done:
        print(f"{len(done)} pages already OCRed under these names")
    return 0


def pages(work):
    p = work / "pages.tsv"
    if not p.exists():
        die("no pages.tsv: run 'number' first")
    rows = [l.split("\t") for l in p.read_text(encoding="utf-8").splitlines()[1:] if l.strip()]
    return {r[0]: {"image": r[1], "spine": r[2], "dpi": int(r[3])} for r in rows}


def body_pages(work):
    return [n for n in pages(work) if n.startswith("p")]


# ---------------------------------------------------------------- ocr

def prepare_cmd(src, dst, dpi, spine):
    scale = [] if dpi >= 250 else ["-resize", f"{round(DPI / dpi * 100)}%"]
    cmd = ["magick", str(src), "-colorspace", "gray", *scale, "-deskew", "40%", "-normalize",
           # flatten uneven lighting (the shadow at the spine): divide by a heavily blurred copy
           "(", "+clone", "-blur", "0x30", ")", "-compose", "divide_src", "-composite", "-normalize"]
    if spine in ("east", "west"):
        cmd += ["-background", "white", "-gravity", spine, "-splice", f"{SPINE_PAD}x0", "+gravity"]
    return cmd + ["-density", str(DPI), "-units", "PixelsPerInch", str(dst)]


def ocr_one(work, name, info, lang, redo):
    proc, hocr = work / "proc" / f"{name}.png", work / "ocr" / f"{name}.hocr"
    jpg, text = work / "pdf" / f"{name}.jpg", work / "text" / f"{name}.txt"
    if redo:
        for f in (proc, hocr, jpg, work / "ocr" / f"{name}.txt"):
            f.unlink(missing_ok=True)
    if not proc.exists():
        r = run(prepare_cmd(work / "img" / f"{info['image']}.png", proc, info["dpi"], info["spine"]))
        if r.returncode:
            return f"{name}: magick failed: {r.stderr.strip()[:300]}"
    if not hocr.exists():
        env = dict(os.environ, OMP_THREAD_LIMIT="1")
        r = run(["tesseract", str(proc), str(work / "ocr" / name), "-l", lang, "--dpi", str(DPI),
                 "txt", "hocr"], env=env)
        if r.returncode or not hocr.exists():
            return f"{name}: tesseract failed: {r.stderr.strip()[:300]}"
    if not jpg.exists():
        r = run(["magick", str(proc), "-resize", "50%", "-quality", "70", str(jpg)])
        if r.returncode:
            return f"{name}: jpeg failed: {r.stderr.strip()[:300]}"
    if redo or not text.exists():
        shutil.copyfile(work / "ocr" / f"{name}.txt", text)
    return None


def cmd_ocr(a):
    work = a.work
    cfg, pg = load_config(work), pages(work)
    lang = cfg["tesseract"]
    if lang.split("+")[0] not in tesseract_langs():
        die(f"Tesseract has no '{lang}' language data installed")
    todo = a.names or list(pg)
    unknown = [n for n in todo if n not in pg]
    if unknown:
        die(f"no such page: {', '.join(unknown)}")
    if a.redo and not a.names:
        die("--redo needs page names: it replaces their working text in text/ with a fresh OCR")
    if a.redo:
        changed = [n for n in todo if (work / "text" / f"{n}.txt").exists() and
                   (work / "text" / f"{n}.txt").read_bytes() != (work / "ocr" / f"{n}.txt").read_bytes()]
        if changed:
            print(f"Corrections in text/ on {', '.join(changed)} are replaced by the new OCR")
    for d in ("proc", "ocr", "pdf", "text"):
        (work / d).mkdir(exist_ok=True)
    print(f"OCR of {len(todo)} pages, {JOBS} at a time, language {lang}…", flush=True)
    errors, done = [], 0
    with cf.ThreadPoolExecutor(JOBS) as ex:
        for err in ex.map(lambda n: ocr_one(work, n, pg[n], lang, a.redo), todo):
            done += 1
            if err:
                errors.append(err); print(err, flush=True)
            if done % 20 == 0 or done == len(todo):
                print(f"  {done}/{len(todo)}", flush=True)
    print(f"OCR done: {len(todo) - len(errors)} pages, {len(errors)} failed")
    return 1 if errors else 0


# ---------------------------------------------------------------- hOCR

WORD_RE = re.compile(r"<span class='ocrx_word'[^>]*?bbox (\d+) (\d+) (\d+) (\d+)[^>]*>(.*?)</span>", re.S)


class Hocr(html.parser.HTMLParser):
    """Words with their boxes. Each word gets its line's top and bottom, so a small word (a, =)
    with a low box stays on its line; lines taller than 1.6 rows keep the words' own boxes."""
    LINES = ("ocr_line", "ocr_textfloat", "ocr_header", "ocr_caption")

    def __init__(self, text):
        super().__init__()
        self.words, self.cur, self.line = [], None, None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls, title = a.get("class"), a.get("title", "")
        if cls in self.LINES:
            self.line = list(map(int, re.search(r"bbox (\d+) (\d+) (\d+) (\d+)", title).groups()))
            xs = re.search(r"x_size ([\d.]+)", title)
            if xs and self.line[3] - self.line[1] > 1.6 * float(xs.group(1)):
                self.line = None
        if cls == "ocrx_word":
            b = list(map(int, re.search(r"bbox (\d+) (\d+) (\d+) (\d+)", title).groups()))
            if self.line:
                b[1], b[3] = self.line[1], self.line[3]
            self.cur = [b, ""]

    def handle_data(self, d):
        if self.cur is not None:
            self.cur[1] += d

    def handle_endtag(self, tag):
        if tag == "span" and self.cur is not None:
            self.cur[1] = self.cur[1].strip()
            if self.cur[1]:
                self.words.append(self.cur)
            self.cur = None


def word_boxes(path):
    """[(bbox, text)] straight from the hOCR (each word's own box)."""
    return [(tuple(map(int, m[:4])), html.unescape(re.sub("<[^>]+>", "", m[4])))
            for m in WORD_RE.findall(path.read_text(encoding="utf-8"))]


# ---------------------------------------------------------------- build

def font_file(family="sans"):
    names = {"sans": ["Noto Sans", "DejaVu Sans", "Liberation Sans", "Arial"],
             "monospace": ["Noto Sans Mono", "DejaVu Sans Mono", "Liberation Mono", "Courier New"]}[family]
    if not shutil.which("fc-match"):
        return None
    for n in names:
        f = run(["fc-match", "-f", "%{file}", n]).stdout.strip()
        if f.lower().endswith(".ttf") and Path(f).exists():
            return f
    return None


def corrected(words, orig, fixed):
    """The hOCR word texts with the corrections orig -> fixed applied, one entry per hOCR box;
    an entry holding several words (spaces) is spread over its box. None if hOCR and text differ."""
    o, f = orig.split(), fixed.split()
    if [w[1] for w in words] != o:
        return None, 0
    out = list(o)
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, o, f, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        new = f[j1:j2]
        if op == "insert":
            k = max(i1 - 1, 0); out[k] = (out[k] + " " + " ".join(new)).strip(); continue
        k = i2 - i1
        if len(new) == k:
            out[i1:i2] = new
        elif len(new) > k:       # one new word per old box, in order; the rest share the last box
            out[i1:i2] = new[:k - 1] + [" ".join(new[k - 1:])]
        else:
            out[i1:i2] = new + [""] * (k - len(new))
    return out, sum(a != b for a, b in zip(out, o))


def cmd_build(a):
    from PIL import Image
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.pdfdoc import PDFPageLabels, PDFPageLabel
    work = a.work
    cfg, pg = load_config(work), pages(work)
    missing = [n for n in pg if not (work / "ocr" / f"{n}.hocr").exists()]
    if missing:
        die(f"{len(missing)} pages not OCRed yet (first: {missing[0]}): run 'ocr'")
    out = Path(a.out) if a.out else work / (Path(cfg["pdf"]).stem + " - searchable.pdf")
    if out.resolve() == Path(cfg["pdf"]).resolve():
        die("the output would overwrite the scan; choose another --out")
    ff = font_file()
    if ff:
        pdfmetrics.registerFont(TTFont("TextLayer", ff)); font = "TextLayer"
    else:
        font = "Helvetica"
    pt = 72 / DPI
    c = canvas.Canvas(str(out), pageCompression=1)
    c.setTitle(cfg.get("title") or out.stem)
    labels = PDFPageLabels()
    names = list(pg)
    if names and names[0].startswith("f"):
        labels.addPageLabel(0, PDFPageLabel(style="ROMAN_LOWER", start=1))
    first_body = next((i for i, n in enumerate(names) if n.startswith("p")), None)
    if first_body is not None:
        labels.addPageLabel(first_body, PDFPageLabel(style="ARABIC", start=int(names[first_body][1:])))
    marks = cfg.get("bookmarks", {})
    changed, notes = 0, []
    for name in names:
        with Image.open(work / "proc" / f"{name}.png") as im:
            W, H = im.size
        pw, ph = W * pt, H * pt
        c.setPageSize((pw, ph))
        c.drawImage(str(work / "pdf" / f"{name}.jpg"), 0, 0, pw, ph)
        h = Hocr((work / "ocr" / f"{name}.hocr").read_text(encoding="utf-8"))
        texts, n = corrected(h.words, (work / "ocr" / f"{name}.txt").read_text(encoding="utf-8"),
                             (work / "text" / f"{name}.txt").read_text(encoding="utf-8"))
        if texts is None:
            texts = [w[1] for w in h.words]
            notes.append(f"{name}: hOCR and OCR text differ; the text layer has the uncorrected OCR")
        changed += n
        if name in marks:
            c.bookmarkPage(name); c.addOutlineEntry(marks[name], name, level=0)
        t = c.beginText(); t.setTextRenderMode(3)          # invisible, but searchable and selectable
        for (x0, y0, x1, y1), word in zip([w[0] for w in h.words], texts):
            parts = word.split()
            if not parts:
                continue
            tot = sum(len(q) for q in parts) + len(parts) - 1; pos = 0
            for q in parts:          # several words in one box: each gets its share of the width
                a0 = x0 + (x1 - x0) * pos / tot; pos += len(q) + 1
                a1 = x0 + (x1 - x0) * (pos - 1) / tot
                if a1 <= a0:
                    continue
                size = max((y1 - y0) * pt, 1)
                width = pdfmetrics.stringWidth(q, font, size) or 1
                t.setFont(font, size)
                t.setHorizScale(100 * (a1 - a0) * pt / width)
                t.setTextOrigin(a0 * pt, ph - y1 * pt + size * 0.2)
                t.textOut(q + " ")   # a real space: extractors needn't guess word gaps
        c.drawText(t); c.showPage()
    c._doc.Catalog.PageLabels = labels
    if marks:
        c.showOutline()
    c.save()
    print(f"{len(names)} pages, {changed} corrected words, {len(marks)} bookmarks; written to {out}")
    for n in notes:
        print("  " + n)
    cfg["output"] = str(out.resolve()); save_config(work, cfg)
    return 0


# ---------------------------------------------------------------- verify

def cmd_verify(a):
    work = a.work
    cfg, pg = load_config(work), pages(work)
    out = Path(cfg.get("output", ""))
    if not out.is_file():
        die("no PDF built yet: run 'build'")
    names = list(pg)
    total = found = 0
    worst = []
    for i, name in enumerate(names, 1):
        want = collections.Counter((work / "text" / f"{name}.txt").read_text(encoding="utf-8").split())
        got = collections.Counter(run(["pdftotext", "-f", str(i), "-l", str(i), str(out), "-"]).stdout.split())
        n, k = sum(want.values()), sum((want & got).values())
        total += n; found += k
        if n >= 20:
            worst.append((k / n, name, i))
    print(f"Round trip: {found} of {total} words of text/ come back from the PDF on their page "
          f"({found / max(total, 1):.1%})")
    for r, name, i in sorted(worst)[:5]:
        print(f"  lowest: {name} (PDF page {i}) {r:.1%}")
    if a.sample:
        seen_file = work / "check" / "spotchecked.txt"
        seen = set(seen_file.read_text().split()) if seen_file.exists() else set()
        skip = set(cfg.get("skip_checks", []))
        pool = [n for n in names if n.startswith("p") and n not in seen and n not in skip]
        pick = sorted(random.sample(pool, min(a.sample, len(pool))))
        seen_file.parent.mkdir(exist_ok=True)
        with open(seen_file, "a") as fh:
            fh.write("".join(p + "\n" for p in pick))
        print("Fresh pages to compare with their image "
              "(pdftotext -layout -f N -l N on the PDF, and the image in proc/):")
        for p in pick:
            print(f"  {p}: PDF page {names.index(p) + 1}, image {work / 'proc' / (p + '.png')}")
    return 0


# ---------------------------------------------------------------- status

def cmd_status(a):
    work = a.work
    if not config_path(work).exists():
        print(f"Nothing yet in {work}: start with 'check PDF', then 'extract PDF'")
        return 0
    cfg = load_config(work)
    print(f"Scan: {cfg['pdf']}  language: {cfg['tesseract']}  dictionaries: {' '.join(cfg['dicts']) or '-'}")
    n_img = len(list((work / "img").glob("i*.png")))
    print(f"Images: {n_img}  first_page: {cfg.get('first_page')}  drop: {cfg.get('drop')}  "
          f"missing: {cfg.get('missing')}")
    if (work / "pages.tsv").exists():
        pg = pages(work)
        hocr = sum((work / "ocr" / f"{n}.hocr").exists() for n in pg)
        edited = sum((work / "text" / f"{n}.txt").exists() and (work / "text" / f"{n}.txt").read_bytes()
                     != (work / "ocr" / f"{n}.txt").read_bytes() for n in pg)
        print(f"Pages: {len(pg)} numbered, {hocr} OCRed, {edited} with corrections")
    else:
        print("Pages: not numbered yet")
    logs = sorted(p.name for p in (work / "check").glob("*.log")) if (work / "check").exists() else []
    print(f"Correction logs: {' '.join(logs) or 'none'}")
    if (work / "check" / "measure.txt").exists():
        print("Last measure: " + (work / "check" / "measure.txt").read_text().strip().splitlines()[-1])
    out = cfg.get("output")
    print(f"PDF: {out if out and Path(out).exists() else 'not built yet'}")
    return 0


# ---------------------------------------------------------------- measure

def unknown_words(words, dicts):
    """Words that none of the dictionaries know."""
    words = sorted(set(words))
    bad = set(words)
    for d in dicts:
        r = run(["hunspell", "-l", "-d", d], input="\n".join(words))
        if r.returncode:
            die(f"hunspell -d {d}: {r.stderr.strip()}")
        bad &= set(r.stdout.split())
    return bad


def swaps_for(alphabet):
    """Common OCR confusions, plus letter <-> same letter with or without diacritics."""
    sw = [("rn", "m"), ("m", "rn"), ("cl", "d"), ("d", "cl"), ("li", "h"), ("h", "li"), ("r", "t"),
          ("t", "r"), ("t", "f"), ("f", "t"), ("c", "e"), ("e", "c"), ("n", "u"), ("u", "n"),
          ("h", "b"), ("b", "h"), ("l", "I"), ("I", "l"), ("i", "l"), ("l", "i"), ("1", "l"),
          ("0", "o"), ("vv", "w"), ("ii", "ü"), ("fi", "ü"), ("B", "ß"), ("3", "ß")]
    base = collections.defaultdict(set)
    for ch in alphabet:
        b = unicodedata.normalize("NFD", ch)[0]
        if b != ch:
            base[b].add(ch)
    for b, accented in base.items():
        for ch in accented:
            sw += [(b, ch), (ch, b)] + [(ch, o) for o in accented if o != ch]
    return [(x, y) for x, y in sw if all(c in alphabet or not c.isalpha() for c in y)]


def read_text(work, name):
    return (work / "text" / f"{name}.txt").read_text(encoding="utf-8")


def cmd_measure(a):
    work = a.work
    cfg = load_config(work)
    dicts = cfg.get("dicts") or die('set "dicts" in ocr.json: hunspell dictionaries such as ["de_DE", "en_GB"]')
    skip = set(cfg.get("skip_checks", []))
    names = [n for n in body_pages(work) if n not in skip]
    tok = re.compile(rf"{LETTER}+(?:['’]{LETTER}+)?")
    freq, occ, letters = collections.Counter(), collections.defaultdict(set), collections.Counter()
    for n in names:
        t = read_text(work, n)
        # rejoin words hyphenated across lines (only before a lowercase letter)
        t = re.sub(rf"({LETTER})[-—]\n\s*({LETTER})",
                   lambda m: m[1] + m[2] if m[2].islower() else m[0], t)
        for w in tok.findall(t):
            letters.update(w)
            if len(w) >= 2:
                freq[w] += 1; occ[w].add(n)
    alphabet = {ch for ch, k in letters.items() if k >= max(5, sum(letters.values()) / 20000)}
    unk = unknown_words(freq, dicts)
    known = set(freq) - unk
    sw = swaps_for(alphabet)

    def fixes(w):
        c = set()
        for x, y in sw:
            i = w.find(x)
            while i != -1:
                v = w[:i] + y + w[i + len(x):]
                if v in known:
                    c.add(v)
                i = w.find(x, i + 1)
        return sorted(c)

    rows = []
    for w in sorted(unk, key=str.lower):
        f = fixes(w)
        kind = "char" if set(w) - alphabet else "case" if re.search(r"[a-zß][A-Z].*[a-z]|[A-Z][a-z]+[A-Z]{2}", w) \
            else "word"
        if freq[w] <= 2 or f or kind != "word":
            rows.append((w, freq[w], sorted(occ[w]), " ".join(f), kind))
    legit_digit = re.compile(r"^[(‘'\[]?(\d+[A-Za-z]?|[A-Za-z]\d+|\d+(st|nd|rd|th|s|er|e|o|a|º|ª)|"
                             r"\d+[-–/]\d+[A-Za-z]?)[)’'\],.;:!?]*$")
    extra = collections.defaultdict(set)
    for n in names:
        for w in read_text(work, n).split():
            if re.search(LETTER, w) and re.search(r"\d", w) and not legit_digit.match(w):
                extra[(w, "digit")].add(n)
            elif re.search(LETTER, w) and re.search(r"\.\.(?!\.)|,,|::|;;|,\.|\.,|;,|,;", w) \
                    and not re.search(r"\.\.\.|^\w{1,4}\.(\w\.)?,", w):
                extra[(w, "punct")].add(n)
    rows += [(w, len(p), sorted(p), "", kind) for (w, kind), p in sorted(extra.items())]
    (work / "check").mkdir(exist_ok=True)
    with open(work / "check" / "candidates.tsv", "w", encoding="utf-8") as fh:
        fh.write("word\tcount\tpages\tsuggestions\tkind\n")
        for w, k, p, f, kind in rows:
            fh.write(f"{w}\t{k}\t{','.join(p)}\t{f}\t{kind}\n")
    kinds = collections.Counter(r[4] for r in rows)
    on_pages = len({p for r in rows for p in r[2]})
    line = (f"{datetime.date.today()}: {sum(freq.values())} words on {len(names)} pages; "
            f"{len(unk)} distinct words unknown to {'+'.join(dicts)}; {len(rows)} candidates on "
            f"{on_pages} pages ({', '.join(f'{k} {v}' for k, v in kinds.most_common())}), "
            f"{sum(1 for r in rows if r[3])} with a likely fix")
    with open(work / "check" / "measure.txt", "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line)
    print(f"Candidates: {work / 'check' / 'candidates.tsv'} (word, count, pages, suggestions, kind)")
    return 0


# ---------------------------------------------------------------- changing text/

def write_changes(work, passname, new_texts, log_lines, apply):
    """Write changed pages (backups first) and log, or only report in a dry run."""
    if not apply:
        print(f"Dry run: {len(new_texts)} pages would change. Add --apply to write them.")
        return
    pre = work / "check" / f"pre-{passname}"
    pre.mkdir(parents=True, exist_ok=True)
    for name, text in new_texts.items():
        src = work / "text" / f"{name}.txt"
        if not (pre / src.name).exists():
            shutil.copy2(src, pre / src.name)
        src.write_text(text, encoding="utf-8")
    with open(work / "check" / f"{passname}.log", "a", encoding="utf-8") as fh:
        for line in log_lines:
            fh.write(line + "\n")
    print(f"Applied: {len(new_texts)} pages; originals in {pre}, changes in check/{passname}.log")


def line_changes(name, old, new):
    a, b = old.split("\n"), new.split("\n")
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            out.append(f"{name}\t{chr(10).join(a[i1:i2])!r}\t{chr(10).join(b[j1:j2])!r}")
    return out


def cmd_pass(a):
    work = a.work
    if not re.fullmatch(r"[a-z0-9-]+", a.name):
        die("pass names are lowercase letters, digits and dashes")
    spec = importlib.util.spec_from_file_location("ocrpass", a.script)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    if not hasattr(mod, "fix_page"):
        die(f"{a.script} must define fix_page(text, name) -> text")
    skip = set(getattr(mod, "SKIP", ()))
    new_texts, log, again = {}, [], []
    for name in pages(work):
        if name in skip:
            continue
        old = read_text(work, name)
        new = mod.fix_page(old, name)
        if new != old:
            new_texts[name] = new; log += line_changes(name, old, new)
            if mod.fix_page(new, name) != new:
                again.append(name)
    print(f"{len(log)} line changes on {len(new_texts)} pages")
    show = log if a.show is None else random.Random(1).sample(log, min(a.show, len(log)))
    for line in show:
        n, o, w = line.split("\t")
        print(f"{n}  {o}\n      → {w}")
    if again:
        print(f"WARNING: a second run would change {len(again)} pages again ({', '.join(again[:5])}…): "
              "a rule matches its own output. Fix the pass before applying it.")
        if a.apply:
            die("not applied")
    write_changes(work, a.name, new_texts, log, a.apply)
    return 0


def cmd_replace(a):
    work = a.work
    if a.name not in pages(work):
        die(f"no page {a.name}")
    text = read_text(work, a.name)
    pairs = []
    for block in sys.stdin.read().split("\n---\n"):
        if "\n=>\n" not in block:
            die("each block is: old text, a line '=>', new text; blocks separated by '---' lines")
        old, new = block.split("\n=>\n")
        pairs.append((old.strip("\n"), new.strip("\n")))
    for old, _ in pairs:
        if text.count(old) != 1:
            die(f"{a.name}: {text.count(old)} matches for {old!r}; nothing written")
    new_text = text
    for old, new in pairs:
        new_text = new_text.replace(old, new)
    write_changes(work, "replace", {a.name: new_text},
                  [f"{a.name}\t{o!r}\t{n!r}" for o, n in pairs], True)
    return 0


# ---------------------------------------------------------------- sheets and review

def core(s):
    return re.sub(r"[\W_]", "", s)


def locate(words, w):
    c = core(w)
    for b, t in words:
        if t == w or core(t) == c:
            return b
    for b, t in words:            # first half of a word hyphenated across lines
        ct = core(t)
        if len(ct) >= 2 and c.startswith(ct) and t.rstrip()[-1:] in "-—":
            return b
    best = max(words, key=lambda x: difflib.SequenceMatcher(None, core(x[1]), c).ratio(), default=None)
    if best and difflib.SequenceMatcher(None, core(best[1]), c).ratio() >= 0.6:
        return best[0]
    return None


def context(text, w):
    for line in text.split("\n"):
        if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", line):
            return line.strip()
    return "(not found as a whole word: probably hyphenated across lines)"


def cmd_sheets(a):
    from PIL import Image, ImageDraw
    work = a.work
    cfg = load_config(work)
    cand = work / "check" / "candidates.tsv"
    if not cand.exists():
        die("no check/candidates.tsv: run 'measure' first")
    out = work / "check" / "sheets"
    review = out / "review.tsv"
    if review.exists() and not a.force:
        die(f"{review} exists: apply it with 'review' first, or use --force to start over")
    shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
    skip = set(cfg.get("skip_checks", []))
    items = []
    for line in cand.read_text(encoding="utf-8").splitlines()[1:]:
        w, _, pgs, sugg, kind = line.split("\t")
        if a.kind and kind not in a.kind:
            continue
        p = [x for x in pgs.split(",") if x and x not in skip]
        if p:
            items.append((w, p[0], sugg, kind))
    font = label_font(17)
    pad, scale, per = 220, 0.5, 30
    rows, missing, hocr = [], [], {}
    for i, (w, p, sugg, kind) in enumerate(items, 1):
        if p not in hocr:
            hocr[p] = word_boxes(work / "ocr" / f"{p}.hocr")
        b = locate(hocr[p], w)
        if not b:
            missing.append((i, p, w)); continue
        with Image.open(work / "proc" / f"{p}.png") as im:
            x1, y1, x2, y2 = b
            if y2 - y1 > 90:
                cy = (y1 + y2) // 2; y1, y2 = cy - 45, cy + 45
            x2 = min(x2, x1 + 900)
            box = (max(0, x1 - pad), max(0, y1 - 14), min(im.width, x2 + pad), min(im.height, y2 + 14))
            cr = im.crop(box).convert("RGB")
        ImageDraw.Draw(cr).rectangle((x1 - box[0] - 4, y1 - box[1] - 4, x2 - box[0] + 4, y2 - box[1] + 4),
                                     outline=(220, 0, 0), width=3)
        cr = cr.resize((max(1, int(cr.width * scale)), max(1, int(cr.height * scale))), Image.LANCZOS)
        rows.append((i, p, w, sugg, kind, cr))
    labw = 360
    for s in range(0, len(rows), per):
        chunk = rows[s:s + per]
        W = labw + max(r[5].width for r in chunk)
        H = sum(max(r[5].height, 24) + 8 for r in chunk)
        sh = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(sh); y = 0
        for i, p, w, _, _, cr in chunk:
            h = max(cr.height, 24) + 8
            d.text((6, y + h // 2 - 10), f"{i:3} {p} {w[:22]}", fill="black", font=font)
            sh.paste(cr, (labw, y + 4)); d.line((0, y + h - 1, W, y + h - 1), fill=(200, 200, 200)); y += h
        sh.save(out / f"sheet{s // per + 1:02d}.png")
    with open(review, "w", encoding="utf-8") as fh:
        fh.write("# id\tpage\told\tnew\tkind\tsuggestions\tcontext\n"
                 "# new: '=' keep; text: replace old with it; DEL: delete the token holding old;\n"
                 "# DELLINE: blank the line holding old; DELEXACT: blank a line that is exactly old\n")
        for i, p, w, sugg, kind, _ in rows:
            ctx = context(read_text(work, p), w).replace("\t", " ")
            fh.write(f"{i}\t{p}\t{w}\t?\t{kind}\t{sugg}\t{ctx}\n")
    print(f"{len(rows)} crops on {(len(rows) + per - 1) // per} sheets in {out}; "
          f"decisions go in the 'new' column of {review}")
    for m in missing:
        print("  not located on its page:", *m)
    return 0


def cmd_review(a):
    work = a.work
    review = work / "check" / "sheets" / "review.tsv"
    if not review.exists():
        die("no check/sheets/review.tsv: run 'sheets' first")
    pages_of = {}
    for line in (work / "check" / "candidates.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        f = line.split("\t")
        pages_of[f[0]] = [p for p in f[2].split(",") if p]
    texts, log, problems, open_items = {}, [], [], 0

    def text(p):
        if p not in texts:
            texts[p] = read_text(work, p)
        return texts[p]

    def pat(old):
        a_ = r"(?<!\w)" if re.match(r"\w", old) else ""
        b_ = r"(?!\w)" if re.search(r"\w$", old) else ""
        return re.compile(a_ + re.escape(old) + b_)

    for line in review.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        i, p, old, new = line.split("\t")[:4]
        if new == "?":
            open_items += 1; continue
        if new == "=":
            continue
        pgs = [p] if new == "DELEXACT" else sorted({p} | set(pages_of.get(old, [])))
        hit, rx = False, pat(old)
        for pg in pgs:
            lines = text(pg).split("\n")
            for k, ln in enumerate(lines):
                if new == "DELEXACT":
                    if ln.strip() != old:
                        continue
                    nl = ""
                elif not rx.search(ln):
                    continue
                elif new == "DELLINE":
                    nl = ""
                elif new == "DEL":
                    nl = re.sub(r"\S*" + re.escape(old) + r"\S*", "", ln)
                    nl = re.sub(r"(?<=\S) {2,}(?=\S)", " ", nl).strip() if nl.strip() else ""
                else:
                    nl = rx.sub(lambda m: new, ln)
                if nl != ln:
                    log.append(f"{pg}\t#{i}\t{ln!r}\t{nl!r}"); lines[k] = nl; hit = True
            texts[pg] = "\n".join(lines)
        if not hit:
            problems.append(f"#{i} {p} {old!r} -> {new!r}")
    changed = {p: t for p, t in texts.items() if t != read_text(work, p)}
    print(f"{len(log)} line changes on {len(changed)} pages; {open_items} items still undecided ('?')")
    for line in log if a.show else [l for l in log if l.endswith("\t''")]:
        print("  " + line)
    for pr in problems:
        print("  NOT FOUND " + pr)
    write_changes(work, "review", changed, log, a.apply)
    return 0


# ---------------------------------------------------------------- main

def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="bookocr.py", description=__doc__.split("\n")[0])
    ap.add_argument("--work", type=Path, default=WORK, help="work folder (default learner/ocr)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check"); p.add_argument("pdf", nargs="?")
    p.add_argument("--lang", help="Tesseract language(s) to check for, e.g. deu or deu+eng")
    p.add_argument("--dicts", nargs="+", help="hunspell dictionaries to check for, e.g. de_DE en_GB")
    p = sub.add_parser("extract"); p.add_argument("pdf"); p.add_argument("--force", action="store_true")
    p.add_argument("--lang", required=True, help="Tesseract language of the book, e.g. deu")
    p.add_argument("--dicts", nargs="+", help="hunspell dictionaries for the corrections: the book's "
                   "language and the one its explanations are in, e.g. de_DE en_GB")
    sub.add_parser("thumbs")
    sub.add_parser("number")
    p = sub.add_parser("ocr"); p.add_argument("names", nargs="*"); p.add_argument("--redo", action="store_true")
    p = sub.add_parser("build"); p.add_argument("--out")
    p = sub.add_parser("verify"); p.add_argument("--sample", type=int, default=0)
    sub.add_parser("status")
    sub.add_parser("measure")
    p = sub.add_parser("sheets"); p.add_argument("--kind", nargs="*"); p.add_argument("--force", action="store_true")
    p = sub.add_parser("review"); p.add_argument("--apply", action="store_true"); p.add_argument("--show", action="store_true")
    p = sub.add_parser("pass"); p.add_argument("name"); p.add_argument("script")
    p.add_argument("--apply", action="store_true"); p.add_argument("--show", type=int)
    p = sub.add_parser("replace"); p.add_argument("name")
    a = ap.parse_args(argv)
    if a.cmd not in ("check", "extract", "status") and not a.work.exists():
        die(f"{a.work} not found: run 'extract PDF' first (or pass --work)")
    if a.cmd == "extract":
        a.work.mkdir(parents=True, exist_ok=True)
    return globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

---
name: ocr-book
description: Make a scanned textbook PDF searchable by OCRing it into a PDF with an invisible text layer, and optionally correct the OCR text. Use when the book's PDF has no text layer (pdftotext prints nothing) or its text has too many mistakes, and the user asks to OCR or fix it.
---

# OCR a scanned book

The tutor reads the book with `pdftotext`, so a scan without a text layer is useless to it. This
skill turns the user's scan into a PDF that looks the same but has a hidden, searchable text
layer. Talk to the user in plain words: they're here to learn, not to run OCR.

Run every command from the tutor's folder. These instructions and the script are in the repo's
`skills/ocr-book/`, one level up:

```
python3 ../skills/ocr-book/scripts/bookocr.py <command>
```

Below, `bookocr.py` means that. All the work goes into `learner/ocr/`, which is private.

## Rules

- Never change, move or delete the user's scan without asking. Build a new PDF next to it.
- Never edit files in `learner/ocr/text/` or `learner/ocr/ocr/` by hand. Changes go through
  `bookocr.py` (`pass`, `replace`, `review`), which keeps a backup and a log of each one.
- Keep the book's text inside `learner/`. Never copy pages into the tutor's other files.
- Long steps (`extract`, `ocr`) take minutes. Run them in the background and tell the user
  roughly how long. `bookocr.py status` shows where things stand when you resume.

## Make the PDF searchable

1. **Check.** Work out the book's language codes: the Tesseract code of the language the book
   teaches (`deu`, `spa`, `fra`, `ita`…), and hunspell dictionaries for that language and for the
   language its explanations are in (`de_DE en_GB`). Then run
   `bookocr.py check "<book>.pdf" --lang <code> --dicts <dict> <dict>`. If a tool is missing,
   give the user the install command for their system and wait for them to install it:

   | System | Command |
   |---|---|
   | Debian, Ubuntu | `sudo apt install poppler-utils imagemagick tesseract-ocr tesseract-ocr-<lang> hunspell hunspell-<xx> python3-pil python3-reportlab` |
   | Arch, Manjaro | `sudo pacman -S poppler imagemagick tesseract tesseract-data-<lang> hunspell hunspell-<xx> python-pillow python-reportlab` |
   | Fedora | `sudo dnf install poppler-utils ImageMagick tesseract tesseract-langpack-<lang> hunspell hunspell-<xx> python3-pillow python3-reportlab` |
   | macOS (Homebrew) | `brew install poppler imagemagick tesseract tesseract-lang hunspell`, then `pip3 install pillow reportlab` |

   `<lang>` is the Tesseract code, `<xx>` the dictionary's language (`de`). Dictionaries are only
   needed for the optional corrections. ImageMagick must be version 7 (the `magick` command).
   If `check` says the PDF already has a text layer, ask the user whether its text is bad
   enough to redo. Most mistakes don't stop the tutor. Continue only if they want a new OCR:
   the steps below ignore the old text layer.

2. **Extract the pages.** Run `bookocr.py extract "<book>.pdf" --lang <code> --dicts <dict> <dict>`.
   It saves the codes in `learner/ocr/ocr.json`. It writes one image per page to
   `learner/ocr/img/` (`i0001.png`…), splits two-page spreads at the fold, and reports pages that
   look blank or duplicated.

3. **Find the page numbering.** Run `bookocr.py thumbs` and look at the sheets in
   `learner/ocr/check/thumbs/`. Open single images in `learner/ocr/img/` when a thumbnail is too
   small to read a page number. Then set these in `learner/ocr/ocr.json`:
   - `first_page`: the image showing printed page `first_number` (usually 1). Images before it
     become front matter (`f001`…, labelled i, ii, iii in the PDF).
   - `drop`: images to leave out, such as pages scanned twice, blank scanner pages or the back
     cover. Check every reported duplicate on the images before dropping it.
   - `missing`: printed page numbers the scan skipped, so the pages after them keep their numbers.
   - `skip_checks`: pages that aren't running text (maps, photos, answer keys), as names like
     `p201`. Only the corrections use this.

4. **Number them.** Run `bookocr.py number`. Open the images of two or three pages far apart and
   check that the printed page number matches the name (`p120` shows 120). If it doesn't, fix
   `drop` or `missing` and run `number` again.

5. **OCR.** Run `bookocr.py ocr` in the background. It takes about 3 seconds per page with 3–4
   pages at a time. If it's interrupted, run it again and it continues where it stopped.

6. **Add bookmarks.** The tutor finds units through the PDF's bookmarks. Read the book's contents
   pages (`learner/ocr/text/f*.txt`, or their images) and set `bookmarks` in `ocr.json` to one
   entry per chapter and back-matter section, keyed by page name:
   `{"p019": "1 At the station", "p297": "Key to exercises"}`.

7. **Build and check.** Run `bookocr.py build`, then `bookocr.py verify --sample 2`. The round
   trip should be above 98%. For each sample page, compare
   `pdftotext -layout -f N -l N "<built pdf>" -` with its image in `learner/ocr/proc/`. Expect a
   few wrong letters; whole lines missing or in the wrong order are a problem, so report them.

8. **Put it in place.** The new PDF is in `learner/ocr/`. Ask the user before moving anything,
   then move their scan to `learner/ocr/` and put the new PDF where the tutor expects the book,
   under the file name the tutor's instructions give. Tell the user that the pages look the same,
   that the text is now searchable, and that the scan is kept in `learner/ocr/`.

The page numbers of the new PDF are counted from its first page, front matter included. The PDF
labels them with the printed numbers, so most viewers' "go to page" uses the printed number.

## Correcting the text (optional)

The raw OCR is usually good enough for the tutor, which looks at the page image when the text is
garbled. Offer the correction steps only if the user wants a cleaner text or the tutor keeps
running into garbled pages. They take hours of work spread over several sessions. Before you start
them, read `../skills/ocr-book/correcting.md`.

# Correcting the OCR text

Read this only when the user wants the text corrected. Commands are the same `bookocr.py` as
in SKILL.md, run from the tutor's folder. Work in this order and rebuild the PDF after each step.
Write down where you are in `learner/ocr/check/notes.md` (done, counts, next step), so the work
can stop and resume.

## The routine for every change

- `learner/ocr/ocr/` holds the first OCR and never changes. `learner/ocr/text/` is the working
  text, and the PDF is built from it. The tutor can't see any correction until you run `build`.
- Fix **one kind of error per pass**, with a rule, never by hand.
- Every command that changes text runs as a dry run first. Read all the changes, or a sample with
  `--show N` if there are hundreds. Then run it again with `--apply`.
- `--apply` backs up each touched page once to `check/pre-<pass>/` and logs every change to
  `check/<pass>.log`. To undo a pass, copy its backups back into `text/`.
- `pass` refuses to apply a rule that would change its own output again.
- After each pass, check two or three changed pages against their images in `learner/ocr/proc/`
  and run `measure` again.
- Keep the book's own typos. If the printed page has the error, the text must have it too.

## 1. Measure

Run `bookocr.py measure`. It lists words none of the dictionaries in `ocr.json` know, plus words
with digits inside (`t00`, `1he`) and doubled punctuation (`word.,`), in
`check/candidates.tsv`. Each run appends its counts to `check/measure.txt`, so the first run is
the baseline. Set `skip_checks` first, otherwise maps and tables fill the list with noise.

Expect about a third of the unknown words to be real errors. The rest are names, compounds,
pronunciation spellings and the book's own words. A misread that forms a real word (`hat` read as
`bat`) never shows up here: only reading pages finds those.

Read four random pages next to their images too (`verify --sample 4` picks pages you haven't
seen). This finds what no list does: quote marks, footnote numbers, small capitals.

## 2. Passes for errors that repeat

For each kind of error that occurs many times, write a pass in `learner/ocr/passes/<name>.py`:

```python
import re

SKIP = {"p201"}                       # optional: pages the pass leaves alone

def fix_page(text, name):
    """Return the page text with this pass's fix applied. Must be idempotent."""
    return re.sub(r"(?<!\w)tbe(?!\w)", "the", text)
```

Then run `bookocr.py pass <name> learner/ocr/passes/<name>.py`, read the dry run, and add
`--apply`. Kinds of error that are worth a pass, roughly in this order:

| Error | Looks like | Rule |
|---|---|---|
| Quote marks misread | `*word”`, `'word°` | Track per paragraph whether a quote is open: a mark before a word opens it, a mark after a word closes it; set the book's own quote characters |
| Footnote numbers | junk glued to a word: `word'®`, `word*` | A closing mark when no quote is open is a footnote number: delete it |
| Small capitals | `TeAcHeR:`, `StUDENt:` in speaker labels | Collect the labels at line starts; map each garbled form to the right word in a table |
| Icons and specks | `/ 0—` after headings, a lone `\|` or `_` at a line end | Delete tokens without letters in those places; keep real braces in tables |
| A word misread the same way everywhere | `tbe`, `vou` | A table of exact replacements, matched as whole words |

Accented and umlauted letters are where OCR fails most. A word differing from a dictionary word
only in an accent is a likely fix (`measure` suggests those), but check a few on the images: some
languages have real pairs of words that differ only in an accent or umlaut.

## 3. Contact sheets for the rest

1. Shorten `check/candidates.tsv` first if it's long: delete lines that need no image (long
   compound or number words, names, words you've already checked on another page). Keep the header.
2. Run `bookocr.py sheets` (or `--kind digit punct` for only some kinds). Each sheet in
   `check/sheets/` shows 30 numbered crops of the page with the word boxed in red.
3. Look at each sheet and fill the `new` column of `check/sheets/review.tsv`, replacing `?`:
   `=` to keep, the corrected text, `DEL` (delete the token), `DELLINE` (blank its line) or
   `DELEXACT` (blank a line that is exactly this text). The `context` column shows what the OCR
   made of the whole line. You may edit `review.tsv` directly: it's the decisions table, not book text.
4. Run `bookocr.py review`, read it, then `bookocr.py review --apply`. A decision applies to the
   word on every page where `measure` found it.

Things to watch for on the sheets:

- A word hyphenated across two lines shows up joined (`blackand` from `black-and-`). That's not an error.
- Pronunciation guides spell sounds on purpose (`shtat`, `noyn`). Keep them.
- Garbled all-capital "words" are usually a column of numbers or tick boxes read as one line.
  Delete the line.
- If the image shows the same "error", it's the book's typo. Keep it.

## 4. One-off fixes

To fix single spots you found on a page, send exact replacements on stdin. Each old text must
occur exactly once on the page:

```
python3 ../skills/ocr-book/scripts/bookocr.py replace p120 <<'X'
Esist
=>
Es ist
---
t00
=>
too
X
```

## 5. Finish

Run `measure`, `build` and `verify --sample 4` again. Each fresh page tends to show one new kind
of problem: fix it across the book with a pass, not just on that page. Stop when fresh pages come
back clean, or when the user has had enough. What remains (misreads that form real words, small
capitals mixed with lower case, lost margin numbers) doesn't stop the tutor from finding text.

# Aurora Polaris — development

These are instructions for **developing** Aurora Polaris. Start Claude Code at the root of the
repo and ask it to read this file. They don't apply to tutoring sessions.

Aurora Polaris is a suite of textbook tutors that run in Claude Code. Each tutor follows one
textbook and lives in its own folder (`Madrigal-Spanish-Tutor/`, `Hatherall-German-Tutor/`, `Lyons-DSP-Tutor/`). The language
tutors share their tools from `shared/`. See `README.md` for the layout and the rules for adding a
tutor, and `shared/README.md` for how a tutor uses the shared tools.

## Privacy: this repo is public

- Each tutor keeps its learner's data in `<tutor>/learner/`. That folder is ignored here and is
  usually the learner's own **private** git repo. Never stage, commit or copy anything from it
  into this repo.
- Don't read learner files unless the task needs them; ask first. Never edit them during
  development.
- Textbook PDFs are ignored too and must never be committed. Don't quote large parts of a book
  in tracked files.
- Keep every tracked file generic: no names, personal details, or examples taken from real
  sessions. When you need example vocabulary or errors, use ones from the textbook or make them up.
- Before every commit, read `git status` and check that only the intended files are staged.
- Commit only when asked, and push only when asked.

## Working on a tutor

- A tutor's `CLAUDE.md` and `bootstrap.md` are instructions for the tutor, not for you. Edit them
  as prompts: short, imperative, unambiguous. Keep paths relative to the tutor's folder.
- When you change a learner file format, a path or a command, update every place that mentions it:
  the tutor's `CLAUDE.md`, `bootstrap.md` (its templates too), its `README.md`, its tools, and
  its tests. For a shared tool, that's every tutor that uses it, plus `shared/vocab.md` or
  `shared/notebook.md`.
- Never add a `CLAUDE.md` (or `.claude/CLAUDE.md`, `.claude/rules/`) at the root of the repo.
  Claude Code loads those in every tutor's session too.
- To try out a change, start a **separate** Claude Code session inside the tutor's folder.
  Without a real learner, use a fresh clone of the repo, so no real `learner/` is touched.

## Shared tools (`shared/`)

- The code is `aurora/vocab.py` and `aurora/notebook.py`: Python 3.10+, standard library only.
  Tutors use them through their CLIs, so keep their output and exit codes stable and readable.
- Nothing in `shared/` may name one language or book. What differs per language goes in
  `languages/<code>.json`, read through `aurora/tutor.py`; what differs per book stays in the
  tutor's own `CLAUDE.md`, after its `@vocab.md` / `@notebook.md` imports.
- `vocab.md` and `notebook.md` are instructions for the tutors. Edit them as prompts, like a
  `CLAUDE.md`, and update them with any change to a command.
- Each tutor has copies of `launcher.py` (as `vocab.py` and `notebook.py`), `vocab.md` and
  `notebook.md`. Edit only the files in `shared/`, then run `shared/sync.py`; a test fails when a
  copy differs. `sync.py` won't overwrite a copy that was edited by hand: move the edit into
  `shared/` first (`--force` discards it). Don't replace the copies with `@../shared/…` imports or symlinks: Claude Code
  loads imports from outside the tutor's folder only after a one-time approval.
- The vocabulary database has a schema version (SQLite's `user_version`): the number of
  `MIGRATIONS` in `vocab.py` applied to it. To change the schema, change `SCHEMA` and append a
  migration from the previous version (docstring `N: …`), with a test that upgrades a database of
  the previous version. `vocab.py` applies the missing ones in one transaction and refuses a
  database newer than itself.
- The notebook page is in `aurora/page/` (`page.html`, `page.css`, `page.js`). `notebook.py`
  inlines the CSS and JavaScript into the HTML when it starts: keep them inline, never
  `<link rel=stylesheet>` or `<script src>`, because the saved file must open on its own from
  `file://` and both CSPs are `default-src 'none'`. `page.html` has exactly one bare `<script>`, and
  `page.js` must not contain `<script` or `</script`: the saved file's CSP hashes the script found
  between them. The placeholders `__STYLE__`, `__SCRIPT__`, `__LOGO_PATH__`, `__FAVICON__` and
  `__LANG__` are filled in by `notebook.py`. A change that should leave the page as it is (a
  refactor of how it's built) must leave it byte-identical: run the same dummy session through the
  test tutor on `master` and on your branch, with temporary `NOTEBOOK_*` settings, and compare the
  served page and the saved file.
- `notebook.py` serves the notebook page on 127.0.0.1 and checks the token and the `Host` header on
  every request. It keeps the session in memory and rewrites `learner/notebook/YYYY-MM-DD.html` on
  every change: the same page in read-only mode, with the day's sessions embedded as JSON (`<`,
  `>`, `&` escaped) and a CSP that allows only the page's own script, by hash. Earlier sessions of the day are read back from that JSON.
  The tutor keeps `watch` running under the Monitor tool: its stdout is the event stream, so it
  prints only the learner's submissions (and `NOTEBOOK DOWN`), and each one wakes the tutor with
  the answers in the notification. A submission counts as printed only when the client confirms it
  (`/api/printed`), so a killed watcher loses nothing; keep it that way. `ask --wait` /
  `feedback --wait` / `wait` are the fallback for agents without Monitor. The page's Markdown
  renderer builds DOM nodes and never uses `innerHTML`; keep it that way.
- The page looks like an exercise book: one column with a margin line, item numbers and ✓/✗ in the
  margin, answers on writing lines (inputs with only a bottom border). No cards or boxes; the only
  tinted background is the tutor's notes, on a slightly darker sheet (`--note-bg`), so they
  stand out from the exercises. Text is a system serif stack, small interface text `system-ui`; no webfont.
- Colour is scarce: warm monochrome neutrals, the logo, one accent (`--accent`: Send and focus only)
  and the teacher's two inks: `--right` (sage: ✓ and notes on right answers) and `--correction`
  (rose: ✗, corrections, the margin line). Prompts
  are muted and the learner's answers are full-strength text. Keep new colour out unless it means
  something. The logo follows `assets/logo/GUIDELINES.md`: the deep colours in light mode, the bright
  ones in dark mode.
  The header mark (`LOGO_PATH`) and the favicon (`FAVICON`, a
  `data:` URI, the only image the CSPs allow) are copied from `assets/logo/symbol-small.svg` and
  `tile-small.svg`; a test fails when they drift. When the logo changes, copy the new path in.
- Run the tests from `shared/`: `cd shared && python3 -m unittest discover -s tests`.
  They run the tools through the launchers of a test tutor (`tests/tutor/`). `vocab.py` runs as a
  subprocess against temporary databases (`VOCAB_DB`, `VOCAB_TODAY`), and the tests fail if any
  tutor's real `learner/vocab.db` changes. `test_notebook.py` starts its own server on a free
  port, with a temporary token and notebook folder (`NOTEBOOK_PORT`, `NOTEBOOK_TOKEN_FILE`,
  `NOTEBOOK_DIR`, `NOTEBOOK_TODAY`), and fails if any tutor's real `.notebook-token` or
  `learner/notebook/` changes. Keep it that way, and add tests with any change to the tools.
  The tests don't cover the page's JavaScript; check changes to it in a browser.

## Skills (`skills/`)

- `skills/` holds procedures a tutor needs rarely, such as OCRing a scanned book. They're
  written like Claude Code skills (`SKILL.md`), but kept out of `.claude/skills/` on purpose: a
  skill's description loads in every session, and these would only clutter tutoring sessions. A
  learner asks the tutor to read the `SKILL.md` when they need it (the root `README.md` says how).
- They run in a tutor's session, so their instructions give paths relative to the tutor's folder:
  `../skills/<name>/…`. Tutors are always one level below the root.
- `ocr-book` makes a scanned book searchable. `SKILL.md` and `correcting.md` are instructions for
  the tutor: edit them as prompts, and keep them generic (no language or book named; examples
  made up). `scripts/bookocr.py` does the work in the tutor's `learner/ocr/`. It's the one tool
  that isn't standard library only: it needs Pillow and reportlab and runs poppler, ImageMagick 7,
  Tesseract and hunspell. It doesn't depend on `shared/`: Claude gives it the Tesseract and
  hunspell codes for the book's language (`extract --lang deu --dicts de_DE en_GB`).
- Run its tests from the skill's folder:
  `cd skills/ocr-book && python3 -m unittest discover -s tests`. They don't touch any tutor or
  `learner/`. The pipeline test OCRs a synthetic scan in a temporary folder and is skipped when
  the tools are missing.

## Madrigal-Spanish-Tutor

- To read the textbook, extract a few pages at a time with
  `pdftotext -layout -f <first> -l <last> "<pdf>" -`, never the whole PDF.

## Hatherall-German-Tutor

- The PDF must be searchable; the tutor reads its OCR text layer with `pdftotext`, a few pages at a
  time, and views a page when the text is garbled (maps, two-column dialogues). Its bookmarks give
  every unit, the Key, the Translations and the glossary; printed page = PDF page − 15.
- The tutor marks the Übungen against the book's Key to exercises: `learner/key.md` (one line per
  exercise, supplied by the learner) when it exists, else the Key pages of the PDF. Neither may be
  committed.
- Words that differ only by an umlaut (*zahlen / zählen*) are different words; `vocab.py` adds both
  and notes the pair. Keep it that way.

## Lyons-DSP-Tutor

- Section reviews live in the **Box** / **Next review** columns of `learner/progress.md` (format
  in `CLAUDE.md` §4.2), not in a database. If that table turns out to drift, a small
  standard-library script (like `vocab.py`) is the fix.
- `jupyter/wait_answer.py` waits for the learner to submit an answer in the live notebook; the
  tutor runs it in the background. It reads the shared document through `jupyter-nbmodel-client`
  and notices a lost connection through a private field of that client, so check it when
  upgrading the pinned packages.
- Run the tests from the tutor's folder: `.venv/bin/python -m unittest discover -s tests`.
  `test_detection.py` tests the submission logic with plain data (system `python3` works too).
  `test_watcher.py` starts its own JupyterLab in a temporary folder, on a free port, with its own
  token, and is skipped without the venv packages. The tests never touch the learner's JupyterLab,
  `learner/` or `.jupyter-token`. Keep it that way, and add tests with any change to `wait_answer.py`.
- Labs and the tutor's numeric checks need numpy, scipy and matplotlib, usually in the tutor's
  `.venv/` (gitignored). `.claude/settings.json` allows `pdftotext` and running scripts in
  `learner/lab/`.
- The PDF's bookmarks give PDF page numbers for every section
  (`qpdf --json --json-key=outlines …`, field `destpageposfrom1`). `pdftotext` prints harmless
  syntax errors on this PDF; send stderr to `/dev/null`.

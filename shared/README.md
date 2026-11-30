# Shared tools

Part of [Aurora Polaris](../README.md). The language tutors share two tools, and the instructions
for using them:

| File | What it is |
|---|---|
| `aurora/vocab.py` | Vocabulary with Leitner spaced repetition (SQLite) |
| `aurora/notebook.py` | The notebook page: a local web page beside the terminal |
| `aurora/page/` | The notebook page's HTML, CSS and JavaScript, inlined by `notebook.py` |
| `aurora/tutor.py` | Reads a tutor's `tutor.json` and runs a tool for it |
| `languages/<code>.json` | What a tool needs to know about a language |
| `vocab.md`, `notebook.md` | How the tutor uses the tools, for each tutor's `CLAUDE.md` to import |
| `launcher.py` | The launcher each tutor gets as `vocab.py` and `notebook.py` |
| `sync.py` | Copies the launcher and the instructions into every tutor |
| `tests/` | Tests for all of the above, with a test tutor in `tests/tutor/` |

Python 3.10+, standard library only.

## How a tutor uses them

A tutor that uses the tools has, in its own folder:

- `tutor.json`: `{"language": "es"}`, naming `languages/es.json`.
- `vocab.py` and `notebook.py`: copies of `launcher.py`. The launcher finds `shared/` in a parent
  folder and runs the tool it's named after, for the tutor in its folder.
- `vocab.md` and `notebook.md`: copies of the instructions. The tutor's `CLAUDE.md` imports them
  (`@vocab.md`, `@notebook.md`) where it describes the tools, followed by anything specific to its
  language or book.

`sync.py` makes the copies, in every folder with a `tutor.json` (the instructions only where there's
a `CLAUDE.md` to import them); run it after changing the launcher or the instructions. A test fails
when a copy differs. If a copy matches no version of its source in git, someone edited it by hand:
`sync.py` leaves it alone and says so. Move the edit into `shared/` and run it again, or overwrite
the copy with `sync.py --force`. They're copies because Claude Code loads a
`CLAUDE.md` import from outside the tutor's folder only after a one-time approval, and headless
runs never get it, so `@../shared/notebook.md` would silently load nothing.

The tutor keeps running `./vocab.py` and `./notebook.py`. Its learner data stays in its own folder:
`learner/vocab.db`, `learner/notebook/` and `.notebook-token`.

## Tests

```sh
cd shared && python3 -m unittest discover -s tests -v
```

They run the tools through the test tutor's launchers, against temporary files, and fail if any
tutor's real `learner/vocab.db`, `learner/notebook/` or `.notebook-token` changes.

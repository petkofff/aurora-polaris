<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/horizontal-dark.svg">
    <img src="assets/logo/horizontal-light.svg" alt="Aurora Polaris" width="420">
  </picture>
</h1>

A suite of textbook tutors that run in [Claude Code](https://claude.com/claude-code). Each tutor
follows one textbook, lesson by lesson, and remembers the learner between sessions through notes
it keeps in a private folder: what they've covered, the mistakes they repeat, and what's due
for review.

## Tutors

| Tutor | Subject | Textbook |
|---|---|---|
| [`Madrigal-Spanish-Tutor`](Madrigal-Spanish-Tutor/) | Spanish | *Madrigal's Magic Key to Spanish* (Margarita Madrigal, 1951) |
| [`Hatherall-German-Tutor`](Hatherall-German-Tutor/) | German | *Colloquial German* (Dietlinde Hatherall and Glyn Hatherall, rev. ed. 1998) |
| [`Lyons-DSP-Tutor`](Lyons-DSP-Tutor/) | Digital signal processing | *Understanding Digital Signal Processing*, 3rd ed. (Richard G. Lyons, 2011) |

## Getting started

```sh
git clone https://github.com/petkofff/aurora-polaris.git
cd aurora-polaris/Madrigal-Spanish-Tutor
claude
```

Each tutor's README lists what it needs. The textbooks aren't included: you supply your own copy
and save it in the tutor's folder. On first launch, the tutor interviews you, places you in the
book, and creates your learner files.

Always start Claude Code **inside a tutor's folder**. That's where its instructions
(`CLAUDE.md`) and permissions (`.claude/settings.json`) are.

### A scanned textbook, or one with bad text

The tutors read the book's text with `pdftotext`. If your copy is a scan without a text layer, or
its text has too many mistakes, the tutor can OCR it for you into a searchable PDF that looks the
same. Start Claude Code in the tutor's folder and ask:

```
Read ../skills/ocr-book/SKILL.md and make my textbook searchable.
```

It takes about half an hour, most of it unattended, and needs a few extra tools (Tesseract with
your book's language, ImageMagick, Pillow, reportlab); the tutor tells you how to install them.
Your original PDF is kept. See [`skills/ocr-book/`](skills/ocr-book/).

## How a tutor is laid out

Every tutor is a self-contained folder:

| File | What it is |
|---|---|
| `CLAUDE.md` | The tutor's instructions: session workflow, teaching rules, file formats |
| `bootstrap.md` | First-launch interview, placement and setup |
| `README.md` | Requirements and usage for this tutor |
| `.claude/settings.json` | Commands the tutor may run without a permission prompt |
| `learner/` | The learner's notes. Created by the tutor, never committed here |

A tutor may add its own tools. The language tutors share theirs, `vocab.py` and `notebook.py`,
from [`shared/`](shared/): the tutor's folder holds a small launcher for each, and a `tutor.json`
that names its language.

## Your progress stays private

`learner/` and textbook PDFs are ignored by this repo, so your notes can't end up in a commit or
a pull request. To back them up, make a tutor's `learner/` folder its own private git repo. The
tutor's README shows how.

## Adding a tutor

- Name the folder `<Author>-<Subject>-Tutor`, after the textbook's author.
- Keep everything the tutor needs inside its folder, apart from the tools it uses from `shared/`
  and `skills/`, and every path in its instructions relative to that folder. Put the folder
  directly in the root: instructions reach `shared/` and `skills/` as `../`.
- Keep all learner data in `learner/`. Have the bootstrap create it, including anything built
  from the user's copy of the book, such as a lesson-to-page map.
- Don't add a `CLAUDE.md` at the root. Claude Code also loads `CLAUDE.md` files from parent
  folders, so it would apply to every tutor.
- Add the tutor to the table above.

## Development

To work on the tutors themselves, start Claude Code at the root of the repo and ask it to read
[`DEVELOPMENT.md`](DEVELOPMENT.md). It isn't a `CLAUDE.md`, so it never loads into a tutoring
session.

## License

Copyright (C) 2026 petkofff

This program is free software; you can redistribute it and/or modify it under the terms of the
GNU General Public License, version 2 only (`GPL-2.0-only`). See [`LICENSE`](LICENSE).

The textbooks are not covered by this license and are not included.

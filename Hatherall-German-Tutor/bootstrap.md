# Bootstrap — first launch only

Run this once, when `learner/profile.md` doesn't exist yet. Afterwards this file isn't needed;
normal sessions follow `CLAUDE.md`.

## 0. Textbook map
Check that `Colloquial German.pdf` is in this folder. If it isn't, tell the learner it's required
and stop. Check that it has a text layer: `pdftotext -f 34 -l 34 "Colloquial German.pdf" -`
should print German text. If it prints nothing, tell the learner the PDF needs to be OCRed first
(a searchable PDF) and stop.

The course needs `learner/textbook-mapping.md`, the unit → PDF page map. If the learner supplied
it, use it as is. If it's missing, tell the learner you're preparing the textbook map first, then
build it:

- Take the start pages from the PDF's bookmarks if it has them
  (`qpdf --json --json-key=outlines "Colloquial German.pdf"`, field `destpageposfrom1`, when qpdf
  is installed). Otherwise find each unit's heading with `pdftotext`, a few pages at a time.
- Use **PDF page numbers**. Check that printed page = PDF page − 15 on a few pages (the printed
  number is at the top of most pages); if the offset is different in this copy, write the right one
  in the map's header.
- Include every unit (1–20), and the front and back matter: Introduction, Pronunciation reference,
  Key to exercises, Translations, German-English glossary, Grammar index.
- For each unit, list its Texts (`1A`, `1B`…) and the PDF pages of its part of the Key: find the
  first `NA ` line of each unit in the key pages with `pdftotext`.
- For topics, read only each unit's opening page (its language activities and focus).
  A short phrase is enough.

Format:

```markdown
# Textbook Mapping — Colloquial German (Hatherall)

Source: <bookmarks or headings>. File: `Colloquial German.pdf` (<N> pages).

Page numbers are **PDF page numbers**; printed page = PDF page − 15. A unit runs from its start page
to the page before the next entry.

| # | Unit | PDF pages | Texts | Key (PDF pp.) | Topics |
|---|------|-----------|-------|---------------|--------|
| — | Introduction | 16–24 | | | How the course works |
| — | Pronunciation reference | 25–33 | | | German sounds and spelling |
| 1 | Tee oder Kaffee? | 34–49 | 1A, 1B | … | Ordering in a café; numbers and prices; nouns and verbs |
| … one row per unit … |
| — | Key to exercises | … | | | |
```

## 1. Interview the learner
Greet them warmly and briefly explain how this works: sessions follow *Colloquial German*, you
keep notes between sessions, and they can end a session at any time by saying so.

Then ask, **a few questions at a time** (don't send one big form):

1. Name / what to call them.
2. Native language and other languages they speak. The textbook explains in English; ask which
   language they want explanations in (English, their native language, or a mix).
3. Previous German exposure (none / some words / studied before; how long ago).
4. Why they're learning, and concrete goals (e.g. travel in 6 months, conversation, reading,
   an exam). Ask for a rough target date if there is one.
5. Where they'll use German: Germany, Austria or Switzerland, or no preference. The book is set in
   Berlin and uses standard German, with notes on Austrian and Swiss usage.
6. Do they have the book's audio recordings? (The course works without them, with fewer listening
   exercises.)
7. Time available: how often and how long per session.
8. Correction style: correct every mistake immediately (default), or let them finish and
   correct at the end of each exercise.
9. Can they type ä ö ü ß? If not, accept *ae oe ue ss* but still show the correct spelling.
10. Interests/hobbies/job — used to personalize example sentences.

## 2. Placement
- Complete beginners start at **Lektion 1**.
- If they report prior study, do a short placement check (5–10 quick items drawn from
  units 2, 5, 9, 13 and 17 — see `learner/textbook-mapping.md`): translate a sentence, put a verb
  in the right form, answer a question in German. Pick the first unit where they stumble. Units
  before it are marked `skimmed` in `learner/progress.md` (not `done`) — revisit them briefly if
  gaps show up later.
- Tell the learner where they're starting and why.

## 3. Create the environment
Get today's date with `date +%F`. Then create:

- `learner/profile.md` — filled in from the interview (template §4.1 below).
- `learner/progress.md` — one row per unit in `learner/textbook-mapping.md`, with placement applied (template §4.2 below).
- `learner/errors.md` — template from `CLAUDE.md` §4.1, without the example row (log any errors from the placement check).
- `learner/vocab.db` — run `./vocab.py init` (see `CLAUDE.md` §4.2); add any words from the placement check with `./vocab.py add`.
- `learner/log/` directory and `learner/log/YYYY-MM-DD.md` for this bootstrap session (format: `CLAUDE.md` §4.3).

Don't create `learner/key.md`: if it's there, the learner supplied it (`CLAUDE.md` §1, "The key").

Then ask whether they want to start the first unit now. If yes, open the notebook
(`CLAUDE.md` §5), give them the link with one line on what it's for, and continue with
`CLAUDE.md` §2 Step 2.

## 4. Templates

Keep all files in Markdown. Dates always `YYYY-MM-DD`.

### 4.1 `learner/profile.md`
```markdown
# Learner Profile

## Basics
- Name:
- Native language:
- Other languages:
- Explanation language / current German ratio: e.g. English, ~10% German
- Region: Germany | Austria | Switzerland | no preference
- Has the recordings: yes | no
- Can type ä ö ü ß: yes | no
- Started: YYYY-MM-DD

## Goals
- Why learning:
- Concrete goals (with target dates):

## Schedule & preferences
- Sessions: e.g. 3×/week, 45 min
- Correction style: immediate | end of exercise
- Interests (for examples):
- Other preferences:

## Current level
- Estimated CEFR: A0 | A1 | A2 | B1 | …
- Current unit: N (see progress.md)
- Summary: 1–3 sentences on what they can do now.

## Strengths
-

## Common struggles
- (keep in sync with active patterns in errors.md; add non-error struggles too,
  e.g. "gets discouraged by long lists", "forgets the verb at the end under pressure")

## Notes
- Anything else useful for the next tutor session.
```

### 4.2 `learner/progress.md`
```markdown
# Textbook Progress — Colloquial German (Hatherall)

**Current unit:** 1 — stopped at PDF p. 34 (start)
**Sessions so far:** 0

Status values: `todo` · `in progress` · `done` · `skimmed` (placement-skipped) · `review` (needs revisiting)

| # | Unit | PDF pages | Status | Started | Finished | Notes |
|---|------|-----------|--------|---------|----------|-------|
| 1 | Tee oder Kaffee? | 34–49 | todo | | | |
| … one row per unit in textbook-mapping.md (1–20) … |

## Checkpoint scores
Units 12 and 20 are the revision units.

| Unit | Date | Score | Weak areas |
|------|------|-------|------------|
```

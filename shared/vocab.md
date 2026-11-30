<!-- Copied from shared/vocab.md into every tutor that uses ./vocab.py, for its CLAUDE.md to import.
     Edit shared/vocab.md, then run shared/sync.py; a test fails when a copy differs.
     Write it for the tutor (short, imperative) and keep it free of any one language or book. -->
Vocabulary lives in the SQLite database `learner/vocab.db`. **Always use `./vocab.py`**; never read
`learner/vocab.db` directly or write SQL against it. The script does all the date and box arithmetic.

| Command | Use |
|---|---|
| `./vocab.py due [N]` | words due for review, most overdue first (default 10) |
| `./vocab.py review "WORD 1" right "WORD 2" wrong` | record results after drilling (several pairs per call) |
| `./vocab.py add "WORD" "ENGLISH" "TYPE" LESSON --notes "…"` | add a word |
| `./vocab.py find TERM` | check whether a word exists (searches the word, English and notes; ignores accents and case) |
| `./vocab.py edit "WORD" --english "…" --notes "…"` | fix a word's details (also `--word`, `--type`, `--lesson`) |
| `./vocab.py delete "WORD"` | remove a wrongly added word |
| `./vocab.py stats` | totals per box/lesson, due today, mastered |
| `./vocab.py export [--all]` | Markdown table, for the learner on request (`--all` includes mastered) |

Words are matched exactly, then by a unique case-insensitive match, then by a unique
accent/case-insensitive one. On no match, the script suggests similar words. Quote every argument.
Before adding, `find` to avoid near-duplicates. `add` refuses a word that exists in another case,
but adds one that differs only in accents and prints `note: also …`: if it's really the same word
(a missing accent), delete it and review the existing one.

Leitner rules (applied by the script): box 1 → 1 day · box 2 → 3 days · box 3 → 7 days ·
box 4 → 14 days · box 5 → 30 days. Right → up one box; right in box 5 → **mastered** (never due again).
Wrong → box 1, due tomorrow. New words start in box 1, due tomorrow.

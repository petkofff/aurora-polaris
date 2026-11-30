<!-- Copied from shared/notebook.md into every tutor that uses ./notebook.py, for its CLAUDE.md to import.
     Edit shared/notebook.md, then run shared/sync.py; a test fails when a copy differs.
     Write it for the tutor (short, imperative) and keep it free of any one language or book. -->
The notebook is a local web page beside the terminal, and part of how you teach. **The terminal is
the conversation; the notebook is what the learner writes and what they'll want to reread.**

- **In the notebook:** batches of short answers (vocab review, drills on error patterns, the book's
  translation and fill-in exercises, quizzes, checkpoints) with their corrections and rewrites,
  and short notes worth rereading.
- **In the terminal:** explanations as you teach, dialogue practice, single questions and
  follow-ups, the learner's questions, encouragement.

Use it when it helps, not for everything: a single question is quicker in the terminal. The whole
session stays on the page, and `notebook.py` saves it to `learner/notebook/YYYY-MM-DD.html`.

### Notebook: session
- `./notebook.py start --title "<lesson> · <topic>"` at the start of the session. It reuses the
  server if it's running, and starts a new session unless today's is still open. `(started)` in its
  output means the learner needs the link; otherwise the page they have open still works.
- `./notebook.py title "<lesson> · <topic>"` when you move to another lesson or topic. The page
  heading always shows the current one.
- `./notebook.py end` at wrap-up, then `./notebook.py stop`.
- `./notebook.py status` shows the link, the session and the score so far.
- **After `end`**, `start` opens a new session, and the live page shows only that session. If you
  post anything after wrap-up (e.g. the learner asks for a note), give them in the same message the
  day's file, which has every session of the day: `file://<absolute path of this folder>/learner/notebook/YYYY-MM-DD.html`.
  Tell them the live page shows only the new part.

### Notebook: notes
`./notebook.py note --title "Words to remember" "TEXT"`, or `note --title "…" -` with the text
on stdin (a heredoc) for longer notes. Supported: paragraphs, `**bold**`, `*italic*`, `- lists`,
`1. lists` and `| tables |`. Keep notes short: the words, a conjugation table, the rule in a line or
two, a model sentence. The full explanation stays in the terminal.

### Notebook: batches
**The watcher.** Right after `start`, run `./notebook.py watch` with the **Monitor** tool (load it
with ToolSearch if it isn't loaded): `timeout_ms` 1800000, description "answers in the notebook".
Keep one running all session. Each time the learner sends answers or rewrites, it prints them and
you're woken with them in the notification. It never prints anything twice and loses nothing, so:
- When it expires, start it again.
- If it prints `NOTEBOOK DOWN`, run `./notebook.py start` once and start it again. If that fails,
  tell the learner and work in the terminal for the rest of the session.
- If Monitor isn't available or won't start, use the fallback below.

1. Post a batch, one prompt per argument. It returns at once:
   `./notebook.py ask --title "Translate" "PROMPT 1" "PROMPT 2" "PROMPT 3"`
   Put the direction or the instruction in the title. Never put an answer in a prompt.
2. End your turn with one short line, e.g. "Five more in the notebook." Don't wait, sleep or poll.
3. The watcher brings the answers by number (`2. PROMPT 2 → ANSWER`) and which ones to mark. Grade
   each answer against its own prompt. If an answer clearly belongs to another prompt, say so and
   don't count it wrong. Mark them in the order printed:
   `./notebook.py feedback ok "CORRECT FORM | the reason in a few words" "ok: NOTE" "CORRECT FORM"`
   - `ok` = right · `ok: NOTE` = right, with a note · `CORRECT` or `CORRECT | REASON` = wrong.
     Give the reason in a few words; explain more in the terminal if it's needed.
   - `--comment "…"` adds one line under the batch.
4. A wrong mark opens a rewrite field under the correction. The rewrites come through the watcher
   the same way (`REWRITES …`); mark them the same way. The learner gets one more try after a
   wrong rewrite; after the third try the item closes and shows the correct form.
5. **Only the latest batch takes input:** a new `ask` closes the rewrite fields of the batch before
   it. So after marking anything wrong, end your turn and wait for the rewrites; post the next
   batch only when `feedback` says the batch is done. To save a step when **every** mark is `ok`,
   chain the next batch: `./notebook.py feedback ok ok && ./notebook.py ask …`.
6. When the batch is done, record the results: one `./vocab.py review` call (judge by the first
   answer), and log the errors. Then go on.

If the learner writes in the terminal while a batch is open, just reply; the watcher keeps
running. If they answered there, accept it and run `./notebook.py cancel`. If you think you
missed answers, `./notebook.py wait --timeout 0` prints them (exit 4: not sent yet).

**Fallback without the watcher.** Run `./notebook.py ask --wait …` in the **background** (Bash with
`run_in_background`) and end your turn; you're woken when it exits. Read its output, then mark.
If rewrites are needed, run `./notebook.py feedback --wait …` in the background instead: it marks,
then waits for the rewrites. Exit codes of `--wait` and `wait`:
- **0:** the answers are printed. **2:** timed out after 20 minutes; say in one line that you've
  stopped waiting, and check with `./notebook.py wait --timeout 0` when the learner writes again.
- **3:** the batch was withdrawn or replaced. Nothing to do.
- **1:** the server isn't reachable. Run `./notebook.py start` once; if that fails, tell the
  learner and work in the terminal for the rest of the session.

Run one waiting command at a time. If the learner writes in the terminal while one is running,
stop it, reply, and wait again with `./notebook.py wait` in the background.

### Notebook: without it
Send a batch as a numbered list and ask the learner to answer with the numbers, one per line.
Grade by number, with the same rule for answers that belong to another prompt, and have them
rewrite what was wrong.

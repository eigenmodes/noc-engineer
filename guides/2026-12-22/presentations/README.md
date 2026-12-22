# Updating the decks (exec and customer)

The decks are in `guides/2026-12-19/presentations-v2/`. The same process works for both.

| Deck | Its content | Built file |
|---|---|---|
| Exec | `EXEC_SLIDES` in `source/slides.py` | `exec/rafiki-exec.html` |
| Customer | `CUST_SLIDES` in `source/slides.py` | `customer/rafiki-customers.html` |

**Rule:** never edit the HTML itself, only `source/slides.py`, then rebuild. An edit in the HTML is overwritten by
the next build, and the PDF and PPTX would no longer match it.

## The easy way: ask Claude Code

The repo has a skill, `update-rafiki-decks`, that does the whole process. Tell it what to change, for example:

> In the exec deck, slide 3: 140 questions a day, 62% closed without the team

It finds the slide, changes `slides.py`, rebuilds and checks that no text overflows its box. At the end it tells
you what changed.

## By hand, in 4 steps

1. **Find the slide.** Open `source/slides.py` and search for the text to change. Each slide is one entry in the
   list: `("id", "speaker notes", """content""")`.
2. **Change the text,** without touching the markup:
   - **`class="t"`:** text that is also editable in PowerPoint. New text gets `t` too.
   - **`class="fill t"`:** a yellow field not filled yet. When you fill it, add `done`: `class="fill t done"`. The
     field keeps its size and place, only without the yellow. Do not remove `fill`, or a big number shrinks and a
     corner field moves.
   - **Speaker notes:** the second string in the entry.
3. **Build:**
   ```bash
   cd guides/2026-12-19/presentations-v2/source
   python3 build.py exec --html-only        # exec, HTML only
   python3 build.py customer --html-only    # customer, HTML only
   python3 build.py                         # both, HTML + PDF + PPTX
   ```
   - **`--html-only`:** needs only Python, no Chromium, so it works on the closed network too. PDF and PPTX stay
     as they were.
   - **Full build:** needs Playwright with Chromium, `python-pptx` and Pillow.
4. **Check:** open the HTML and go through the changed slides (arrow keys, F for full screen). Then remove every
   field you filled from the table under "מה להשלים" in the decks' `README.md`.

## Three important things

- **This repo is public.** Real numbers from Langfuse, screenshots, customer names and ticket keys do not go into
  it. Fill them in the copy in the work repo.
- **`--html-only` does not update the PDF and PPTX.** If you present from them, do a full build.
- **The huge condensed titles,** such as "רפיקי" and "02:00", are part of the background image in PowerPoint.
  Change them only in `slides.py`, with a full build.

## What is in this folder

- `README.md`: this guide.
- The skill is in `../skills/update-rafiki-decks/SKILL.md`. An identical copy is in `.claude/skills/`, so that
  Claude Code loads it by itself.

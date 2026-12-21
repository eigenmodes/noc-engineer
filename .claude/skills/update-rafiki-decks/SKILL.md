---
name: update-rafiki-decks
description: "Edit the Rafiki exec or customer deck and rebuild its HTML."
version: 0.1.0
metadata:
  hermes:
    tags: [presentations, html, decks, rafiki]
    related_skills: []
---

# Update the Rafiki decks

Changes text, numbers, images or slides in the two Rafiki decks (exec, customer) and rebuilds the offline
HTML, and when possible the PDF and PPTX, from one source. It does not change the design direction.

All paths are relative to `guides/2026-12-19/presentations-v2/`.

| Deck | Content in `source/slides.py` | Built file |
|---|---|---|
| exec (מנהלים) | `EXEC_SLIDES`, styles `EXEC_CSS` | `exec/rafiki-exec.html` (+ `.pdf`, `.pptx`) |
| customer (לקוחות) | `CUST_SLIDES`, styles `CUST_CSS` | `customer/rafiki-customers.html` (+ `.pdf`, `.pptx`) |

## When to Use

- The owner asks to change, fill in, add or remove anything in the exec deck, the customer deck, or both.
- An open field ("להשלים", yellow marker) gets a real value.
- Don't use for: a new deck or a new design direction (that is a design task, not an update).

## Prerequisites

- Python 3. That is enough for `--html-only`.
- Full build (HTML + PDF + PPTX): Playwright with Chromium, `python-pptx`, `Pillow`.

## How to Run

```bash
cd guides/2026-12-19/presentations-v2/source
python3 build.py exec --html-only        # exec HTML only (no Chromium needed)
python3 build.py customer --html-only    # customer HTML only
python3 build.py exec                    # exec: HTML + PDF + PPTX
python3 build.py                         # both decks, all formats
```

## Procedure

1. **Which deck.** If the request does not say exec, customer or both, ask once. Done when the deck list is known.
2. **Find the slide.** Each slide is one tuple `(id, notes, body)` in `EXEC_SLIDES` or `CUST_SLIDES`; search for the
   text the owner quoted. Done when every change points to one tuple.
3. **Edit `source/slides.py` only.** Never edit the built `.html`: the next build overwrites it, and PDF and PPTX
   would no longer match. Keep the markup conventions:
   - `class="t"`: text that is an editable text box in PowerPoint. New text gets `t` too.
   - `class="fill t"`: an open field. When it gets a real value, keep `fill` and `t` and add `done`
     (`class="fill t done"`): same size and place, no yellow. Removing `fill` breaks the layout (big numbers
     shrink, corner fields lose their place).
   - The second item of the tuple is the speaker notes. Update them when the slide's message changes.
   - Sample data for the charts: `HOURLY` (cover clock), `CHAT_H`, `JIRA_H` (roles slide).
   - New slide: copy a similar tuple, give it a new unique id, add its styles as `.s-<id>` in the deck's CSS.
   - New image: put the file in `source/`, load it with `b64("name.png")` (or `b64("x.jpg", "image/jpeg")`). Keep
     it small: everything is embedded in one HTML file.

   Done when the diff touches only `source/slides.py` (and new image files).
4. **Build.** `--html-only` if Chromium is not available, otherwise the full build. Done when the script prints
   `<deck>: <n> slides` with the expected count.
5. **Look at it.** Open the HTML, go through every changed slide (arrow keys, F for full screen). Done when no text
   overflows its box, Hebrew reads right to left, and the slide count is right.
6. **Keep the README true.** In `README.md` ("מה להשלים"), remove the row of every field that was filled, and update
   the slide counts if slides were added or removed. Done when the table matches the decks.
7. **Commit locally.** Push only when the owner says so.

## Pitfalls

- **This repo is public.** Real numbers from Langfuse, real screenshots, customer names and ticket keys do not go
  into it. Fill real data in the work repo's copy, or ask the owner first.
- `--html-only` leaves PDF and PPTX as they were. Say so in the report, so nobody presents an old PDF.
- Large condensed display type (for example "רפיקי", "02:00") is part of the PowerPoint background image. Changing
  it needs a full build; in PowerPoint it cannot be edited.
- The HTML remembers the last slide per browser (localStorage). After a rebuild it may open in the middle.
- The build is deterministic: rebuilding without changes gives an identical HTML. A diff in an unchanged deck
  means something else changed.

## Verification

- `python3 build.py <deck> --html-only` prints the expected slide count.
- Every changed slide checked in the browser; no "להשלים" left on a field the owner filled, and every filled field has `done`.
- With a full build: the PPTX opens and the changed text is editable.
- Report to the owner: which deck, which slides, what changed, which formats were rebuilt.

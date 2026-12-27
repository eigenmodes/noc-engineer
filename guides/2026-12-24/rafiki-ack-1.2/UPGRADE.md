# rafiki-ack 1.2.1: upgrade from 1.1 or 1.2.0

What 1.2 adds: Rafiki's status line in Mattermost shows the step it is running now, the same for everyone who asks it:
`⏳ מריץ noc.py metrics · פעולה 4 · 38 שנ׳`. The line is replaced in place at most every 2 seconds, and the
clock keeps moving every 10 seconds while one step runs long. At the end it becomes one line with the total run
time, `✅ הסתיים · 6 פעולות · 52 שנ׳`, when tools ran. A plain answer leaves nothing behind.
`tool_progress`: `../LIVE-PROGRESS-MATTERMOST.md`.

Hebrew lines stay in the right order in Mattermost, also next to English names such as `noc.py metrics`. Each line is
sent as a right-to-left block, and each English part inside it as a left-to-right block (invisible Unicode isolates).

Files here:
- `rafiki-ack/__init__.py`, `rafiki-ack/plugin.yaml`: the plugin, version 1.2.1. These are the same files as
  `guides/2026-12-22/plugins/rafiki/rafiki-ack/`, which is the copy the image is built from. A test keeps the two
  identical.
- `labels.example.json`: optional plain-word labels.

## Steps

For the owner or Claude Code in the work repo. 1.2 adds the current-step line. Everything 1.1 did stays the same.
There are no new required settings and no change to `k8s.yaml`.

1. **Find the installed copy and its version:**
   ```bash
   grep -rl --include=plugin.yaml "^name: rafiki-ack" .        # the plugin folder in the work repo
   grep version <folder>/plugin.yaml                            # "1.1.0" or "1.2.0"
   ```
2. **Check that nobody changed 1.1 locally.** If they did, the upgrade must not overwrite those changes:
   ```bash
   sha256sum <folder>/__init__.py
   # unchanged 1.1   = 5aa078adfad55ebb6f6a9dcf66c7331e48daeb49e072fd80ecd2432d3dddf6ea
   # unchanged 1.2.0 = 3c2056e98a018bd18bf346ce492f9ed3a136abf59bc0cd505f96ab92c028b763
   ```
   - **Same hash:** safe to replace.
   - **Different hash:** stop. Show the owner the diff between the local file and the new one, and carry over each
     local change only with his approval.
3. **Replace two files** in that folder with the ones in `rafiki-ack/` next to this file:
   `__init__.py` and `plugin.yaml` (version `1.2.1`). If the work repo keeps the plugin at this same path, copying the
   `guides/` folder already did it: just check the version. Nothing else changes. `RAFIKI_PLUGINS` already lists
   `rafiki-ack`, and the new hooks (`pre_tool_call`, `post_tool_call`, `agent_loop_stopped`) register by themselves.
4. **Optional: plain words.** Copy `labels.example.json` to `labels.json` next to `__init__.py` and edit it. It is found automatically, and the Dockerfile
   and `start.sh` copy it with the plugin. Without it, the line shows `noc.py metrics` and similar.
   ```json
   {"noc.py metrics": "בודק מטריקות", "noc.py rules": "בודק את החוק", "skill:measure-hermeticity": "בודק הרמטיות"}
   ```
   Keys: `<script> <subcommand>` for terminal commands, `skill:<name>`, `file:<file name>`, or a tool name.
5. **Tests, if the work repo has them:** `python3 -m pytest -q tests/test_plugins.py -k ack`.
6. **New image, then stage.** `start.sh` deletes and re-copies every plugin in `RAFIKI_PLUGINS` at each start, so a
   restart on the new image installs 1.2. There is nothing to remove by hand. In the pod:
   ```bash
   grep version $HERMES_HOME/plugins/rafiki-ack/plugin.yaml     # "1.2.1"
   hermes plugins list | grep rafiki-ack                         # enabled
   grep rafiki-ack $HERMES_HOME/logs/agent.log | tail           # no "not available in this Hermes version"
   ```
7. **Check in stage:**
   - A simple question still gets 👀, then "👀 קיבלתי, מתחיל לבדוק.", then ✅ with the line gone.
   - A question that needs several tools: the line changes to "⏳ מריץ ... · פעולה N · ...", at most every 2 seconds.
     It shows no server names, queries or paths. During one long command the clock still moves, every 10
     seconds. When the answer arrives, the line becomes "✅ הסתיים · N פעולות · <total time>".
   - A failed run ends with "❌ ... · צעד אחרון: ...".
   - Two threads in the same channel at once: each status line follows its own question.
   - `/stop` during a run: the line becomes "⏹️ הבדיקה נעצרה." and stops changing.
   - The answer comes as fast as before.
8. **Production.**

What 1.2.1 fixes in 1.2.0:
- Questions are tracked per Hermes session, not per channel, so two threads never finish each other's status.
- A turn that dies without its end (LLM retries exhausted, a refused message, `/stop` before the agent started) no
  longer keeps 👀 and a running clock: the next question's end, or the watchdog after `RAFIKI_ACK_STALE` seconds
  without activity (default 1200), marks it ❌. It never gets the next question's ✅.
- A plugin reload stops the old copy's threads and marks its open lines "⏹️" (5 seconds at most).
- Tool calls from Hermes's background review (after the answer) no longer count as steps.
- `/stop` marks the running question and the queued ones as stopped.
- Failed calls are any tool result that is not `ok` (Hermes sends `ok`, `error` or `blocked`).
- A turn that hit the iteration limit but still delivered a summary answer gets ✅, not ❌.
- The step line never shows a host or a user: a second word is shown only for scripts (`noc.py metrics`) and tools
  whose second word is a verb (`oc get`, `kubectl`, `git`, `systemctl` ...). `ssh prod-db-01` shows as `ssh`.
- The status line goes where Hermes puts the answer: in the thread when the message has one (a reply, or any channel
  post in thread mode), at the root in a DM. `RAFIKI_ACK_THREAD=1` forces a reply under the user's post.

Known limits:
- Hermes fires `on_session_end` just before it delivers the answer, so ✅ can appear a moment early.
- After a gateway restart, messages Hermes replays skip admission, so an old 👀 from before the restart stays.
- With Hermes' default `busy_input_mode: interrupt`, a new message in the same session stops the running one, which
  then shows "⏹️ הבדיקה נעצרה." even though nobody typed `/stop`. This repo's `config.yaml` sets `queue` (required in
  `deploy/settings-lock.yaml`); check the work repo has it too.

**Rollback:** `RAFIKI_ACK_STEPS=0` and a restart turn the step line off (the line keeps only the start and end texts).
The 1.2.1 fixes above stay; for exactly 1.1, deploy the previous image.

Settings, all optional: `RAFIKI_ACK_STALE` (seconds without activity before ❌, default 1200), `RAFIKI_ACK_TICK` (seconds between clock updates during a long step, default 10, 0 = off),
`RAFIKI_ACK_SUMMARY` (0 = delete the line at the end instead of the total-time line, default 1),
`RAFIKI_ACK_STEPS` (0 = no step line, default 1), `RAFIKI_ACK_STEP_EVERY` (seconds between
edits, default 2), `RAFIKI_ACK_LABELS` (path to the labels JSON; default `labels.json` next to the plugin). The 1.1
settings are unchanged: `guides/2026-12-22/plugins/rafiki/README.md`.

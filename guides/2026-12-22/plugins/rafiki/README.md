# Rafiki's plugins

Six plugins we wrote ourselves, in Hermes' structure 1:1. Each plugin is a `plugin.yaml` and an `__init__.py`,
loaded from `$HERMES_HOME/plugins/<name>/`.

**Principle:** guide and measure, do not cage. Five plugins block nothing. Only `rafiki-safety-net` blocks, and
only destructive commands, because there is a safety reason: production is read-only.

| Plugin | What it does | Changes behaviour? | Risk | Order |
|---|---|---|---|---|
| `rafiki-quality` | Counts per turn: tool calls, parse errors, runs of failures (guess loop), interpreter use, repeated calls, times. Writes to JSONL and Langfuse | No | None | 1 |
| `rafiki-long-run` | Alerts the team channel when a tool call or a turn runs too long | No | None | 2 |
| `rafiki-fields` | Adds one line at the top of a large JSON result: which fields it has | Yes: the model sees one more line | Medium | 3, after 1 measures |
| `rafiki-context` | A short context line on every turn: where the user is talking from and the time | Yes: about 30 more tokens per turn | Low | 4 |
| `rafiki-ack` | Shows that Rafiki took a message: 👀 on the user's post and one status line ("👀 קיבלתי, מתחיל לבדוק." or "⏳ ... מסיים שאלה קודמת"), edited in place. While Rafiki works, the same line shows the step it is running now ("⏳ מריץ noc.py metrics · פעולה 4 · 38 שנ׳"), for everyone who asks it. At the end ✅/❌; the line is deleted when the answer arrives, kept as "❌ ... · צעד אחרון: ..." or "⏹️ עצרתי" | No | None | Any time |
| `rafiki-safety-net` | Second layer behind RBAC: blocks delete, scale, drop and similar, and tells the model to recommend the command instead of running it | Yes, only on destructive commands | Low | By decision |

## Enabling

The plugins are in the image (`COPY guides/2026-12-22/plugins/rafiki` in `deploy/Dockerfile`), but **none is
active until it is added to `RAFIKI_PLUGINS`**:

```yaml
# deploy/k8s.yaml
- {name: RAFIKI_PLUGINS, value: "rafiki-quality rafiki-long-run"}
```

`start.sh` copies the listed plugins to `$HERMES_HOME/plugins/` and runs `hermes plugins enable` for each.
**Rollback:** remove the name from the list and restart. `start.sh` disables the plugin and deletes its copy, with
no code deploy.

**Order of work:** stage first, then production, one plugin at a time. After each one, check `agent.log` for
lines saying `not available in this Hermes version`.

## Upgrading rafiki-ack 1.1 → 1.2 (it is already running)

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
3. **Replace two files** in that folder with the ones from `guides/2026-12-22/plugins/rafiki/rafiki-ack/`:
   `__init__.py` and `plugin.yaml` (version `1.2.1`). If the work repo keeps the plugin at this same path, copying the
   `guides/` folder already did it: just check the version. Nothing else changes. `RAFIKI_PLUGINS` already lists
   `rafiki-ack`, and the new hooks (`pre_tool_call`, `post_tool_call`, `agent_loop_stopped`) register by themselves. What 1.2.1 fixes: `guides/2026-12-24/rafiki-ack-1.2/UPGRADE.md`.
4. **Optional: plain words.** Put `labels.json` next to `__init__.py`. It is found automatically, and the Dockerfile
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
   - The answer comes as fast as before.
8. **Production.**

**Rollback:** `RAFIKI_ACK_STEPS=0` and a restart give exactly 1.1's behaviour on the new image. Or deploy the
previous image.

## Enabling rafiki-ack, step by step

1. **New image.** The plugin is copied into the image by `deploy/Dockerfile`, so only an image built after it was
   added has it.
2. **Add the name** in `deploy/k8s.yaml`:
   ```yaml
   - {name: RAFIKI_PLUGINS, value: "rafiki-ack"}    # if names are already there, add it with a space
   ```
3. **The pod has the Mattermost variables.** The plugin reads `MATTERMOST_URL` and `MATTERMOST_TOKEN` from the
   environment (the Secret):
   ```bash
   oc -n <ns> exec deploy/<deployment> -- printenv MATTERMOST_URL
   ```
   If the Mattermost address is only in `config.yaml`, the plugin does not find it.
4. **Proxy.** If the pod has `HTTPS_PROXY`/`HTTP_PROXY`, the Mattermost host must be in `NO_PROXY`. Otherwise the
   plugin's calls go through the proxy and fail silently. Hermes' own Mattermost adapter is not affected; the
   plugin is.
5. **Stage, then check:**
   - `hermes plugins list` in the pod shows `rafiki-ack` enabled; no warning about it in `agent.log`.
   - Ask a question: within a second 👀 and "👀 קיבלתי, מתחיל לבדוק."; when the answer arrives the line is gone
     and the post has ✅.
   - Ask a second question while the first runs: "⏳ קיבלתי. מסיים שאלה קודמת בערוץ ומיד עובר אליך.", which
     becomes "👀 מתחיל לבדוק." when its turn starts.
   - `/stop` in the middle: "⏹️ עצרתי לפי בקשתך."
   - A question that needs several tools: the line changes to "⏳ מריץ noc.py ... · פעולה N · ..." as it works. It
     changes at most every 2 seconds, shows no server names, queries or paths, keeps its clock moving during a long
     command, and ends as "✅ הסתיים · N פעולות · <total time>".
6. **Optional: plain words for your commands.** Without this file the line shows the script and subcommand
   (`noc.py metrics`). With it, the line shows the words you choose. Put a JSON file in the image and point to it:
   ```json
   {"noc.py metrics": "בודק מטריקות", "noc.py rules": "בודק את החוק", "skill:measure-hermeticity": "בודק הרמטיות",
    "file:hermeticity.md": "קורא את מדריך ההרמטיות"}
   ```
   ```yaml
   - {name: RAFIKI_ACK_LABELS, value: "/opt/noc-engineer/ack-labels.json"}
   ```
7. **Only then production.**

**Rollback:** `RAFIKI_ACK_STEPS=0` turns off only the current-step line. To remove the whole plugin, take `rafiki-ack`
out of `RAFIKI_PLUGINS`. Restart after either change.

## Hermes version

Every hook these plugins use exists in v0.22.5, including `transform_tool_result` (checked in `VALID_HOOKS` in
`hermes_cli/plugins.py`). If a hook is missing in another version, the plugin logs a warning and does nothing.

How to add an external plugin or write a new one: `../README.md`.

## Settings (environment variables, all optional)

| Plugin | Variable | Default |
|---|---|---|
| quality | `RAFIKI_QUALITY_LANGFUSE` (0 turns off sending scores) | 1, if Langfuse keys exist |
| quality | `RAFIKI_QUALITY_MAX_MB` (size at which the JSONL file rotates) | 20 |
| long-run | `RAFIKI_LONGRUN_TOOL_MIN` / `RAFIKI_LONGRUN_TURN_MIN` | 10 / 15 minutes |
| long-run | `RAFIKI_LONGRUN_REPEAT_MIN` (0 = one alert) | 10 |
| long-run | `RAFIKI_LONGRUN_WEBHOOK`: Mattermost incoming webhook. Keep it in the Secret | empty = log and file only |
| fields | `RAFIKI_FIELDS_MIN_CHARS` / `RAFIKI_FIELDS_TOOLS` | 2000 / all tools |
| context | `RAFIKI_CONTEXT_PLATFORMS` / `RAFIKI_CONTEXT_TZ` / `RAFIKI_CONTEXT_EXTRA` | `api_server=Claude Code,mattermost=Mattermost` / Asia/Jerusalem / empty |
| ack | `RAFIKI_ACK_START` / `RAFIKI_ACK_DONE` / `RAFIKI_ACK_FAIL` (emoji names) | eyes / white_check_mark / x |
| ack | `RAFIKI_ACK_MESSAGES` (0 = reactions only) / `RAFIKI_ACK_KEEP_DONE` (1 = keep the line as "✅ סיימתי") | 1 / 0 |
| ack | `RAFIKI_ACK_THREAD` (status line as a thread reply) / `RAFIKI_ACK_TIMEOUT` (seconds per call) | same as `MATTERMOST_REPLY_MODE` / 3 |
| ack | `RAFIKI_ACK_TICK` (clock updates during a long step, 0 = off) / `RAFIKI_ACK_SUMMARY` (0 = delete the line at the end instead of the total-time line) | 10 / 1 |
| ack | `RAFIKI_ACK_STEPS` (0 = no current-step line) / `RAFIKI_ACK_STEP_EVERY` (seconds between edits) / `RAFIKI_ACK_LABELS` (JSON of plain words) | 1 / 2 / none |
| safety-net | `RAFIKI_SAFETY_MODE` (`log` = only record what would be blocked) | block |
| safety-net | `RAFIKI_SAFETY_ALLOW` (regex never blocked) / `RAFIKI_SAFETY_EXTRA` (more patterns, separated by `;;`) | empty |

## Where the data goes

| File in `$HERMES_HOME` | Written by |
|---|---|
| `rafiki-quality/turns.jsonl` | One line per turn with tool calls |
| `rafiki-long-run/alerts.jsonl` | Every alert. Token and password values are masked |
| `rafiki-safety-net/blocked.jsonl` | Every command blocked, or that would have been blocked in `log` mode |

**In Langfuse:** `rafiki-quality` sends session-level scores: `rq_tool_calls`, `rq_parse_errors`, `rq_guess_loop`,
`rq_turn_seconds`. **Check in stage** that Hermes' session id is the same session as the trace the Langfuse plugin
creates. If not, the JSONL is enough for now.

## Before enabling each plugin

1. **quality:** one turn in stage, then a line in `turns.jsonl`. A question that causes a `KeyError` today should
   show `guess_loop: true`.
2. **long-run:** temporarily lower `RAFIKI_LONGRUN_TOOL_MIN` to 0.5 and run a long check. The alert reaches the
   channel, and the check keeps running.
3. **fields:** the same question, before and after. `turns.jsonl` should show fewer `parse_errors` and fewer
   `tool_calls`, and the answer should not get worse.
4. **context:** the trace shows the `[context]` line in the user message.
5. **ack:** one question in stage: 👀 and "👀 קיבלתי, מתחיל לבדוק." within a second; when the answer arrives the
   line is gone and the post has ✅. Ask a second question while the first runs: it gets "⏳ ..." at once, which
   becomes "👀 מתחיל לבדוק." when its turn starts. Uses `MATTERMOST_URL` and
   `MATTERMOST_TOKEN` (already in the Secret); the bot needs no extra permission to react.
6. **safety-net:** one week in `RAFIKI_SAFETY_MODE=log`, then go through `blocked.jsonl` for wrong blocks. Only
   then switch to `block`. The first layer is still a read-only service account.

## Tests

`python3 -m pytest -q tests/test_plugins.py`: each plugin loads with a fake ctx, and the hooks are called exactly
the way Hermes calls them, with keyword args.

# Live progress in Mattermost: show what Rafiki is running right now

Goal: no silent minutes in Mattermost. While Rafiki works, the user sees what it is actually running, in one message
that updates in place. Every claim below was checked in the Hermes v0.22.5 source (file names in brackets).

## Bottom line

- **Config alone clutters the chat.** Hermes can show every tool call, but as a list that grows with every command
  (10–20 lines for a real investigation). The list stays in the thread above every answer, because the Mattermost
  adapter cannot delete it. In a channel used all day, that buries the answers. Keep `tool_progress: "off"`, as
  `deploy/settings-lock.yaml` already says.
- **Recommended, and built: rafiki-ack 1.2.** The status line rafiki-ack already posts now shows the current step,
  the same for everyone who asks Rafiki: `⏳ מריץ noc.py metrics · פעולה 4 · 38 שנ׳`. It is replaced in place at most
  every 2 seconds, its clock keeps moving during a long step, and at the end it becomes one line with the total run
  time (`✅ הסתיים · 6 פעולות · 52 שנ׳`). That is one short post per question, and none for a plain answer. The label is built from the
  call itself: script and subcommand, with no path and no arguments, so no servers, queries or URLs. An optional JSON
  file renames labels into plain words. Failed calls are counted on the line. Files and upgrade steps from 1.1:
  `rafiki-ack-1.2/` in this folder.
- The config below is kept for reference. Use it only for a short debugging session in a stage or test channel.

## The change (in `config.yaml`)

```yaml
display:
  platforms:
    mattermost:
      tool_progress: all                # was: new (or off)
      tool_progress_grouping: accumulate
      tool_preview_length: 120
```

- **`tool_progress: all`.** In `new` mode a line appears only when the tool *name* changes
  [`gateway/run_turn_progress.py`: `if progress_mode == "new" and tool_name == last_tool`]. Every `noc.py` call runs
  through the same tool, `terminal`, so three `noc.py` commands in a row show as one line. That is why you can't see
  what it is really running today. `all` shows every call.
- **`tool_progress_grouping: accumulate`.** All lines go into one message that is edited in place
  [`display_config.py`: `"accumulate" = edit one bubble`]. The Mattermost adapter supports editing
  [`plugins/platforms/mattermost/adapter.py`: `edit_message` → `PUT posts/<id>/patch`]. Edits are batched to at most
  one every 1.5 s [`run_turn_progress.py`: `EDIT_INTERVAL = 1.5`], so the Mattermost server is not flooded. In a
  thread, the message is posted in the thread [`run_turn.py`: `_progress_reply_to` for `Platform.MATTERMOST`].
- **`tool_preview_length: 120`.** Each line shows the first N characters of the command, cut at the end
  [`agent/display.py`: `_tail_trunc`]. Paths are not shortened. A command starts with
  `python3 <full skill path>/scripts/noc.py`, because `${HERMES_SKILL_DIR}` is expanded to the absolute path, and that
  takes about 50 characters. At the default of 40 you would see only the path. At 120 you see the subcommand and the
  start of its arguments.
- Under `display.platforms.mattermost`, because that is checked first
  [`display_config.py`: `display.platforms.<platform>.<key>` → `display.<key>` → tier default]. Mattermost is tier
  `medium`, whose default is `new`.

Secrets in arguments are masked before display [`agent/display.py`: `redact_tool_args_for_display`].

## What you will see

One message under the user's question, growing as Rafiki works. Roughly like this (the exact wording of the labels
comes from Hermes, in English, because it has no Hebrew locale):
```
📚 skill_view: measure-hermeticity
💻 python3 /…/noc-tools/scripts/noc.py rules show 4521
💻 python3 /…/noc-tools/scripts/noc.py metrics 'sum(rate(drops_total{rule="4521"}[5m]))' --start -1h
```
Then the answer arrives as its own message. Mattermost has no native streaming in Hermes, so the progress message and
the answer are separate.

When Rafiki loops, you see it: the same command three times in a row.

## What config cannot do

1. **The progress message stays.** `cleanup_progress` deletes it only where the adapter can delete. The Mattermost
   adapter has no `delete_message`, so Hermes silently switches cleanup off [`run_turn.py`: `_cleanup_progress = False`
   when `delete_message` is the base one]. Every answer keeps its list of commands above it.
2. **The same view in every channel.** Display settings are per platform, not per channel. `channel_overrides` covers
   only `model`, `provider` and `system_prompt` [`gateway/config.py`: `ChannelOverride`].
3. **No ✓/✗ and no duration per line.** You see what ran, not whether it worked or how long it took.
4. **English labels** (no `he` in `display.language`).

## Don't

- **`display.tool_progress_command: true`** turns on `/verbose` in Mattermost. Any user in any channel could then
  change the mode, and the change is written to `config.yaml` for the whole platform
  [`slash_commands.py`: `_handle_verbose_command` → `display.platforms.<platform>.tool_progress`]. In the pod, the
  next deploy also overwrites it.
- **`tool_progress: verbose`** prints full commands over several lines: too much noise for a chat.
- **`tool_progress_grouping: separate`** sends one message per tool. That is the flood you turned progress off to
  avoid.
- **`cleanup_progress: true`** has no effect on Mattermost (point 1 above).

## How it fits with what you already run

- **rafiki-ack** still has a job. It reacts 👀 and posts a status line the moment the message arrives, before the
  first tool runs. On success the line becomes the one-line summary (or is deleted with `RAFIKI_ACK_SUMMARY=0`). The progress message is the detail underneath. The two do not
  collide: ack is its own post, edited through the REST API.
- **`long_running_notifications` / `gateway_notify_interval`**: the "still working" heartbeat stays. With progress on,
  it mostly fires during one long command, which is when you want it.
- **`tool_loop_guardrails`**: when Hermes stops a loop, the repeated lines above show why.

## Conflict in this repo: `deploy/settings-lock.yaml`

The lock recommends `display.platforms.mattermost.tool_progress: "off"`, with the reason "no tool bubbles with script
paths". `start.sh` does not apply it. But `upgrade_settings.py check` will report the new value as a mismatch, and
`upgrade_settings.py apply --recommended` will set it back to `off`. Updating the lock entry to `all` is an owner
decision. Do it in the same change as the config, or the two will fight.

## Is this the best option? The decision

| Rafiki's channels | Best option | Why |
|---|---|---|
| Debugging in stage | **These three lines**, for the session only | Shows every call, no code |
| Daily use, everyone | **rafiki-ack 1.2.1 (plugin)**, progress left off | One line, current step only, live clock. At the end the line stays as "✅ הסתיים · N פעולות · <time>" by default (`RAFIKI_ACK_SUMMARY=1`; 0 deletes it), only when tools ran. No paths or arguments, failed calls counted, works for any tool with no mapping to maintain |

**What the plugin uses** (verified in the source): `pre_tool_call` gets `tool_name`, the full `args`, `session_id` and
`tool_call_id` [`hermes_cli/plugins.py`]. `post_tool_call` adds `status`, `duration_ms`, `error_type` and
`error_message` [`model_tools.py`]. `pre_tool_call` runs before the tool and Hermes waits for it, and it **fails
closed**: a hook that raises or takes over 30 seconds blocks the tool (`hermes_cli/plugins_dispatch.py`). So the
plugin only records and queues the edit, never calls Mattermost inside the hook, and catches every error.
rafiki-ack's background worker does the calls. It links a tool call to the right status line by the turn id it
records at `pre_llm_call`, so calls from Hermes' background review (after the answer) are not counted.
`RAFIKI_ACK_STEPS=0` turns the line off without a deploy of new code.

## Rollout and rollback

1. In stage, set the three lines (and the lock entry, if approved). Restart the gateway.
2. Ask 5 real questions, including one that needs several tools, in a thread and in a channel. Check:
   - there is one progress message per question, inside the thread;
   - each line shows the `noc.py` subcommand, not only the path;
   - the message updates without flicker;
   - the answer arrives as its own message;
   - nothing private shows that the channel's readers shouldn't see.
3. Production only after that.

To roll back, set `tool_progress: "off"` (or `new`) and restart.

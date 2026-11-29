# UX fixes: restarts, message quality, version expectations (for the implementing LLM)

Owner's complaints:
1. after adding a tool, the bot printed `/discard`; after `/discard` it said "שאלה יפה" and answered the previous conversation;
2. critical-anomaly messages, the anomaly summary and the daily report do not get to the point;
3. it is slow at LLM peak hours.

Facts below were verified in the Hermes source (v0.22.5; unchanged in v0.23.5). Re-check them on the deployed version.

---

## A. The `/discard` incident: cause and fix

**What happened**
- Adding a tool means restarting the gateway. The restart cut a turn that was still running.
- Hermes then marks that turn "lost" and PAUSES the conversation. New messages are saved in a queue
  (`gateway/session_ingress.py::pause_notice`, reason `unknown_execution`). The user sees:
  "This conversation is paused … Send /discard to drop the lost turn and continue, or /reset".
- `/discard` (`gateway/slash_commands_session.py::discard_lost_turns`) drops the lost turn WITHOUT re-running it.
  The saved messages then run IN ORDER. The first one in the queue was older, so the answer matched the
  previous conversation. Confirm this in Langfuse or `agent.log` for that session: list the inputs that ran after `/discard`.
- "שאלה יפה" is model filler, unrelated to the pause.

**Fix**

| # | Change | Where |
|---|---|---|
| A1 | Restart only gracefully: `/restart` in chat or `hermes gateway restart`. Both stop new work and wait for running turns (`agent.restart_after_turn_timeout`, default 1800 s). Never delete the pod or kill the process mid-turn | `guides/review/RUNBOOK.md` |
| A2 | k8s stop (SIGTERM): `agent.restart_drain_timeout` is `0` = interrupt at once. Set it to `60`, and set `terminationGracePeriodSeconds: 90` in the Deployment (it must be larger than the drain) | `config.yaml`, `deploy/k8s.yaml`, add to `deploy/settings-lock.yaml` as required |
| A3 | Deploy changes (new tool/skill/config) in a quiet window. Before restarting, check that no turn is running (Langfuse / logs) | RUNBOOK |
| A4 | If a chat is paused anyway: in a DM, `/discard` then repeat the question; if the context looks mixed, `/reset`. In a CHANNEL, `/reset` resets the shared session for everyone. Prefer `/discard` there and re-ask | `guides/review/USER-GUIDE.md` |
| A5 | No filler. Add to `SOUL.md`: "Answer directly. Never open with compliments or filler ('great question', 'שאלה יפה'). First line = the answer or the finding." | `SOUL.md` |
| A6 | Jira creation is a write action. Before calling the create tool, the bot shows a preview and waits for an explicit yes: team, type, title, description (and the custom field). In cron and unattended runs it never creates; it proposes only | the Jira skill + approvals |

---

## B. Messages that get to the point (general rules: inspect the real code first)

The author of this guide has NOT seen the production code. Below are principles, not field names.
Map every rule onto what the code actually does.

**What the owner described.** Code scans many Grafana metrics and emits anomalies, e.g.
"critical anomaly: server A, port 3, data loss". Today the resulting messages arrive confusing.

> ⚠ **DIRECTION ONLY — VERIFY BY SIMULATION.** Everything in section B is a direction from someone who has NOT seen
> the production code or data: the catalog draft, the label names, the Hebrew titles, the examples. Do not implement
> it as written. First run the simulation in B-SIM, and learn EXACTLY what the scanner produces today. Then adapt
> this guide to reality and report the differences to the owner.

### B-SIM. Simulation first (mandatory, before any change)
Goal: see the real alerts, with their real metric names and labels, and the real messages they produce today.
Nothing is posted to production channels.
1. **Dry run.** Run the scanner in a mode that prints instead of posting (add a flag if none exists, e.g.
   `--dry-run`), against the real Grafana/Prometheus data. Run it for each of the 7 metrics.
2. **Replay past incidents.** Pick 5–10 known incidents (ask the owner for times). Run the scanner logic on those
   time windows (Prometheus range queries at that time, compared with the same time a week before). Capture what it
   would have alerted.
3. **Record for every alert:**
   - the raw metric name and the full label set;
   - the values (now and baseline) and the severity logic that fired;
   - the message text that would be sent today.
   Save everything under `HERMES_HOME/data/noc/sim/<date>/`. No secrets, no customer payloads beyond the labels.
4. **Inventory.** From the recordings, list:
   - each metric with its real label keys and example values;
   - which location levels really exist (ספקית, שרת, ממשק, פורט, תור, topic, רכיב Keysight…);
   - which label values have no human mapping (server FQDN/IP, provider id, topic);
   - where severity is decided today;
   - how the same event repeats across scans.
5. **Render.** Re-render the same alerts with the new format (catalog + normalized location). Produce a side-by-side
   file, old vs new, for the owner.
6. **Report to the owner, then wait for approval:**
   - the inventory;
   - where the draft catalog was wrong;
   - the open questions (impact, first check, which direction is bad);
   - the side-by-side.
Only after the owner approves: change the scanner/skills, and add the tests in B5.

### B0. Inspect the code (together with B-SIM)
1. Find the code that scans the metrics, the code or prompt that turns findings into a message, and the
   cron jobs and skills involved.
2. Collect 10–20 real recent messages: critical anomaly, anomaly summary, daily report.
3. For each message, write what makes it confusing. Typical causes:
   - The headline does not say what broke and where.
   - Raw metric names or label sets instead of plain words.
   - Several unrelated findings mixed in one message.
   - The same event posted again on every scan.
   - Numbers without "normal vs now".
   - Severity guessed by the model.
   - No "what to do".
   - The summary repeats every alert instead of saying what is still open.
4. Find where severity comes from today (code or model). Find whether findings carry a stable identity
   (server + port + metric), and whether the code knows if an event is new, ongoing or resolved.
Report the findings and a proposal to the owner before rewriting.

### B1. Principles for every message
1. **Headline = what + where + how bad.** One line, plain Hebrew.
   Example: `🔴 קריטי: אובדן נתונים בשרת A, פורט 3, מ-10:35`
2. **Then, in this order:**
   - impact (customers or traffic affected, or "לא ידוע");
   - evidence (normal vs now, one number);
   - what to do now, and who does it;
   - a graph link.
   At most 6 lines for one event.
3. **The code decides facts, the model phrases them.** Severity, start time, the affected entity, and
   whether the event is new, ongoing or resolved come from the scanning code by explicit rules. If the code does not
   produce them today, add them there, not in the prompt. The model never upgrades or downgrades severity.
4. **One event = one message + a thread.** The scanner groups findings of the same entity and time
   (server A port 3 in and out, several metrics of the same port) into ONE event with a stable id. Repeats while it is
   ongoing are silent, or go as a short update in the event's thread. Recovery: one line in the thread,
   "✅ חזר לתקינות ב-11:20".
5. **Human words, not metric names.** Translate metric and label names into what they mean ("אובדן נתונים",
   "ירידה בתעבורה נכנסת"). Keep a small mapping table in the code or the skill. Put the raw metric name only
   in the graph link.
6. **Numbers only with a baseline.** Write "120 במקום ~400 בדרך כלל (−70%)", not "120".
7. **Do not guess.** If the location or the cause is not known, write "מיקום לא ידוע עדיין" and name the next check.
   Never present a hypothesis as a fact.
8. **No filler.** No greetings, no "שאלה יפה", no closing summaries, no restating the headline.

### B2. Example: the owner's case
Confusing (typical):
```
Anomaly detected: critical. host=A port=3 metric=rx_dropped_rate value=0.42 baseline=0.01 ...
Also: host=A port=3 metric=tx_errors ... ; host=B port=1 metric=cpu ...
```
Clear:
```
🔴 קריטי: אובדן נתונים בשרת A, פורט 3, מ-10:35
42% מהחבילות נזרקות (בדרך כלל פחות מ-1%)
השפעה: התעבורה שעוברת בפורט 3. לקוחות: לא ידוע
לבדוק עכשיו: כבל/טרנסיבר בפורט 3, ומונה השגיאות בצד השני
גרף: <קישור>  |  עדכונים בשרשור
```
Server B's CPU is a separate event: a separate message, or the summary only. Never mix it in here.

### B3. Anomaly summary and daily report
Purpose: what needs attention NOW. Not a log of everything that fired.
Order:
1. bottom line ("הכל תקין" / "2 אירועים פתוחים");
2. open events, each one line: headline + since when + owner;
3. resolved events, one line each;
4. repeating patterns (the same entity again and again);
5. scan health (whether the scan itself ran; say so if it was blind).
A quiet period is one line. At most 5 items per section, then "+N".

### B5. Normalize every alert: metric catalog (the owner's main requirement)

**The problem.** Messages such as "ירידה בהרמטיות" or "דבק קפקא" say nothing: not WHAT exactly is wrong,
and not WHERE. Every alert must name the exact problem and the exact place, in normalized words.

**Build a metric catalog**, one entry per metric the scanner runs on, stored in the repo next to the scanner
config (YAML). The message is rendered FROM the catalog plus the alert's labels. Never from the raw metric name.

Entry shape (field names are a suggestion; the values below are ILLUSTRATIVE, fill the real ones from the code):
```yaml
- id: rule_hermeticity                # stable id
  match: "<exact metric name or regex used by the scanner>"
  title_he: "ירידה בהרמטיות של חוק"    # what is wrong, short, precise
  meaning_he: "אחוז הרשומות שעברו את החוק בלי דליפה החוצה"   # what the metric measures, one line
  bad_when: down                      # down | up | both
  unit: percent                       # percent | rate/s | count | ms
  where:                              # label → display role, in display order
    provider: "ספקית"
    server: "שרת"
    rule: "חוק"
    port: "פורט"
  impact_he: "רשומות של הלקוח עלולות לא להגיע ליעד"
  first_check_he: "לבדוק את קונפיגורציית החוק ואת ה-lag בצרכן"
  graph: "<Grafana panel URL template with the labels>"
```

**Normalize the location** (the WHERE), in code:
- Every label value is shown in its human form: the server display name (not an FQDN or IP only),
  the provider name from the existing provider/ASN table (not an id), the rule name plus its id,
  the port number, and the Kafka topic mapped to the flow it carries.
- Fixed order: **ספקית → שרת → ממשק/פורט/תור → חוק → topic**. A catalog entry lists EVERY location label the metric
  may carry (a loss can sit on a port, an interface or a queue). Show each one the alert actually has. Never pick one
  and drop the rest.
- The most specific location must be in the headline: the exact port or interface for a drop, and the exact server
  for a coupling (דבק) loss (devek has no rule level).
- An unknown label value is shown as-is, marked "(לא ממופה)". Never drop it silently.

**Headline format (one line):**
```
<severity icon> <title_he> · <provider> · <server> · <port/rule/topic> · מ-<HH:MM>
```
Next lines: `מה זה אומר:` meaning_he · `נתון:` now vs normal with unit · `השפעה:` impact_he ·
`לבדוק:` first_check_he · `גרף:` link.

Example (illustrative values):
```
🔴 ירידה בהרמטיות של חוק · ספקית X · שרת A · חוק 47 · מ-10:35
מה זה אומר: אחוז הרשומות שעברו את החוק בלי דליפה החוצה
נתון: 81% במקום ~99.5% בדרך כלל
השפעה: רשומות של הלקוח עלולות לא להגיע ליעד
לבדוק: קונפיגורציית חוק 47 ו-lag בצרכן Y
גרף: <קישור>
```

**Enforce it (tests, CI):**
- Every metric in the scanner config has a catalog entry. A missing entry fails the build.
- Every `where` label used by an entry exists on the metric. Check this against a real Prometheus/Grafana sample.
- A rendered message contains no raw metric name and no raw label key (`host=`, `topic=`), outside the graph link.
- Golden tests: 5 real past alerts, each rendered and compared with the expected Hebrew text.
- An unmapped metric at runtime is still sent, as "⚠ מטריקה לא ממופה: <raw name>". It is also counted in a metric, so
  that the gap gets fixed.

**Draft:** `metric-catalog.draft.yaml` in this folder holds the 7 metrics the owner named (Rule rate, In rate, In drop, Keysight, Devek, Core utilisation, Kafka write rate); fill every TODO/CONFIRM.

**First step for the implementing LLM:** list every metric the scanner runs on, with its labels and one
real sample value each. Send the list to the owner to fill in or approve `title_he`, `meaning_he` and `impact_he`.
The owner knows the domain; do not invent meanings.

### B4. Done when
- 10 recent real situations re-rendered in the new format are shown to the owner side by side with the old ones.
- **5-second test:** a team member sees each message for 5 seconds and can say what broke, where, how bad,
  and what to do. Target: 9 of 10.
- The same event no longer produces repeated messages while it is ongoing.
- Every alert names the exact problem (catalog `title_he`) and the exact place (provider/server/port/rule/topic), never a vague term (B5).
- Eval cases are added for the three message types.

---

## C. Slowness, and what the Hermes upgrade changes

**Slowness at LLM peak is the model server, not Hermes.** What helps (all available in v0.22.5):
- `streaming.enabled: true`: text appears while it is written.
- Mattermost display: `tool_progress: off`, `interim_assistant_messages: false`, `long_running_notifications: true`
  (`guides/review/PERFORMANCE.md` §3.6).
- `display.busy_input_mode: queue`, `cron.max_parallel_jobs: 1`, `fallback_providers`.
- Fewer rounds per answer: skills that tell the model which 1–3 queries to run first.
- The LLM team: more capacity at peak, or a smaller fast model for the chat while the big one serves investigations.

### C1. Responsiveness: "it looks stuck" (verified in v0.22.5 source)
The typing indicator alone is not enough. While the model thinks, nothing else is shown, so users think the bot froze.

| Setting | Today | Change | Effect |
|---|---|---|---|
| `agent.gateway_notify_interval` (env `HERMES_AGENT_NOTIFY_INTERVAL`) | 180 s | **30** | A "still working" message, edited in place, with the current action. The first one comes after 30 s instead of 3 min (`gateway/run_turn.py`, long-running heartbeat) |
| `display.platforms.mattermost.long_running_notifications` | on | keep on | Required for the heartbeat above |
| `display.platforms.mattermost.interim_assistant_messages` | off on Mattermost unless overridden | **true** + a SOUL rule: "Before running checks, write ONE short line saying what you are checking (e.g. 'בודק קצב תעבורה בשרת A, פורט 3'). No filler." | The user sees real progress after the first model round |
| `streaming.enabled` | — | true | The final answer appears as it is written |
| `display.platforms.mattermost.live_status` | — | no effect | The Mattermost adapter has no status-text support (`supports_status_text` is false). Do not rely on it |
| `tool_progress` | off | keep off | Tool bubbles show script paths |

Also:
- Fewer rounds = faster. The skills name the 1–3 first queries per question type.
- Thinking effort: simple chat questions do not need `max`. Measure in Langfuse whether `high` and `medium` give
  the same answers on the evals; if they do, use the lower one for chat.
- Optional, later: an instant "👀 קיבלתי" before the model starts would need a small plugin hook.
  Not built in, so do not invent one. Evaluate after the settings above.

Test: 5 questions at peak. Record the time to the first visible sign (interim line or heartbeat) and to the final answer.
Target: first sign ≤ 30 s.

**Expected gain from upgrading to v0.23.5: small for chat UX.** Verified in the defaults diff:

| Change in v0.23.5 | UX effect |
|---|---|
| `compression.prepare_ahead` (opt-in) | Removes the pause while a long shared channel session is compacted. Noticeable only in long channel sessions |
| `skills.index_desc_limit` (raise to 200) | Better skill choice, so fewer wrong first steps |
| `agent.clarify_timeout` 3600 → 90 s | A clarify question no longer blocks the chat for an hour |
| `approvals.approvers`, bot loop guard | Safety, not speed |
| `display.program_*`, `inline_images` | Terminal UI only, no Mattermost effect |
| Pause / `/discard` behavior | Unchanged. A restart mid-turn still pauses the chat. Fix A1–A2 is required either way |

Bottom line for the owner: most of the improvement comes from sections A and B and from LLM capacity,
not from the version. Upgrade for safety and the options above, not to fix the UX.

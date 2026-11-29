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

## B. Messages that get to the point

**The problem.** Today's skills (`anomaly-scan`, `daily-summary`) ask for data: ratios, entity lists, counts.
A NOC reader needs a decision: is this real, is a customer hurt, where is it, who acts now.

**Rule 1: code decides, the model writes.**
The cron script computes severity, status and grouping deterministically and passes them as fields.
The model never decides severity. It phrases the message and adds location checks.

Fields the script must pass for each event group: `severity` (critical/major/minor by rules in `noc.yaml`),
`status` (new/ongoing/resolved), `first_seen`, `last_seen`, `scope` (servers/rules/hops affected),
`delta` (now vs last week), `customer_impact` (yes/no/unknown by rule, e.g. traffic of a customer rule dropped),
`event_id` (stable, for updates).

**Rule 2: every message answers four questions in its first lines.**
1. **What and how bad.** Severity plus one plain sentence.
2. **Impact.** Customers affected, or no / unknown.
3. **Where.** The hop, rule or server, or "not located yet".
4. **What now.** One concrete action, with who does it. Or "no action needed".
Numbers come after these, and only the ones that support the decision.

**Rule 3: length.** A critical anomaly fits in at most 6 lines. A summary or report fits in one screen.
No raw JSON, no lists longer than 5 (then "+N"), no recommendations without evidence.

**Rule 4: one thread per event.** The first message opens a thread. Updates go in that thread
("still active", "resolved at 11:20"). The channel shows one line per event, not a flood.

### B1. Critical anomaly (immediate)
```
🔴 קריטי: ירידה של 70% בתעבורה הנכנסת ב-3 שרתים, מ-10:35
השפעה: לקוחות א', ב' (חוקים 12, 47). אין תעבורה מאז 10:41
מיקום: הופ 3 (נתב X). הופים 1–2 תקינים
לבצע עכשיו: לבדוק את נתב X. תורן רשת @oncall
ראיה: <קישור לגרף>  |  עדכונים בשרשור
```
Bad (today): "Port-in rate dropped 70% on 3 servers since 10:35. srv-a, srv-b, srv-c. now 120 vs 400 last week.
Not located yet."

### B2. Anomaly summary (rolling, e.g. every few hours, or on demand)
```
מצב חריגות 12:00: 1 פעיל, 2 נסגרו
פעיל: 🔴 ירידה בתעבורה, הופ 3, מ-10:35. בטיפול @oncall (שרשור)
נסגרו: 🟠 עומס CPU בשרת Y (09:10–09:40); 🟡 עלייה בשגיאות DNS (08:05, חלף לבד)
לא נבדק: בדיקת latency לא רצה 2 שעות (שגיאת גישה ל-Prometheus)
```

### B3. Daily report (09:00)
```
דוח בוקר: לילה שקט / 2 אירועים, 1 עדיין פתוח
דורש פעולה היום:
• ירידה בתעבורה בהופ 3, פתוח מ-02:10, לקוח א' מושפע. הבעלים: צוות רשת
נסגר בלילה:
• עומס בשרת Y, 03:00–03:25, חלף לבד, ללא השפעה
מגמה: חוק 47 חרג 3 לילות ברצף. כדאי לבדוק את הקונפיגורציה
בריאות הסריקה: תקינה / 4 ריצות נכשלו (Prometheus)
```
Order: **needs action → resolved → trend → scan health**. A quiet night is one line.

### B4. Where to change
- `skills/anomaly-scan/SKILL.md`, `skills/daily-summary/SKILL.md`: replace the format sections with B1 and B3
  (Hebrew output, these exact sections). Add a `skills/anomaly-digest/` skill and a cron job for B2,
  if the owner wants it.
- Scripts: add `severity`, `status`, `customer_impact` and `event_id` to the findings (rules in `noc.yaml`
  `severity:` and `customer_rules:`). Keep the wakeAgent gate. A resolved event wakes the model only to post
  the "resolved" line in its thread.
- `evals/`: add 5 cases per message type and grade the 4 questions (what/impact/where/now).

**Acceptance test (5-second test).** Show 10 real messages to a team member for 5 seconds each. They must be
able to say severity, impact, where, and what to do. Target: 9 of 10.

---

## C. Slowness, and what the Hermes upgrade changes

**Slowness at LLM peak is the model server, not Hermes.** What helps (all available in v0.22.5):
- `streaming.enabled: true`: text appears while it is written.
- Mattermost display: `tool_progress: off`, `interim_assistant_messages: false`, `long_running_notifications: true`
  (`guides/review/PERFORMANCE.md` §3.6).
- `display.busy_input_mode: queue`, `cron.max_parallel_jobs: 1`, `fallback_providers`.
- Fewer rounds per answer: skills that tell the model which 1–3 queries to run first.
- The LLM team: more capacity at peak, or a smaller fast model for the chat while the big one serves investigations.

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

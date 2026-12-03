# Rafiki: work plan (for the implementing LLM)

**Scope:** the owner's items, in the order below. Nothing else.

**Rules for every item:**
1. Measure **before**, and record it.
2. Change only that item.
3. Measure **after**, the same way.
4. Send the owner a short Hebrew report: bottom line first, a before/after table, risks.
5. **Wait for the owner's approval** before the next item.

Before and after every item, run `upgrade_settings.py audit` (`guides/2026-12-02/llm-guides/CONFIG-ENV-AUDIT.md`).
Log every item in `PRODUCTION-STATUS.md`. Verify every Hermes key on the deployed version (`hermes --version`,
`hermes config check`); never invent keys or commands. Never change `group_sessions_per_user: false`.

| # | Item | Bottom line |
|---|---|---|
| 0 | Real eval set | Without it, no item can prove "after" is better. Built from real sessions, per skill |
| 1 | Responsiveness: too many model hops | ≤ 3 model calls per "where is the problem", first sign ≤ 30 s |
| 2 | Grafana vs Langfuse | Keep only the liveness alerts; make sure they really fire |
| 3 | Answers and reports tied to the path | Every answer starts with the path line; exact location; one message per event |
| 4 | Jira comments allowed, everything else blocked | Fix the "read-only" rule; comment-only in code and in Jira |
| 5 | Turn on the Jira poller | Live now, no shadow. Only after item 4, so the poller can never do more than comment |
| 6 | Session number in Jira | `INV-…` + session id + thread link; the poller or a new chat continues from there |

Order note: the owner listed "poller" before "comments only". They are swapped here on purpose. A live poller must
never run before comment-only is enforced.

---

## 0. Real eval set (prerequisite)
**Before:** `evals/` holds only `cases.example.yaml`. The score means nothing yet.
**Change:**
- Export the real sessions (`hermes sessions export`).
- Build 15–30 cases with verified outcomes.
- At least 2 per skill, plus refusal / "no data" cases.
- `skill:` and `expect_path:` on every case.
- Ask the owner to phrase questions for the skills that lack examples.
- Keep real cases out of git.
**After:** a baseline score, total and per skill.
Details: `llm-guides/EVALS-FROM-SESSIONS.md`.

## 1. Responsiveness: too many model hops
**Before:** from Langfuse, the 20 slowest real turns. For each:
- main vs auxiliary model calls;
- tools per round;
- repeats;
- outputs > ~4k tokens;
- error retries;
- the time to the first sign and to the answer.
Classify each extra hop.
**Change**, only for the classes that dominate, biggest lever first:
1. **Add `noc.py investigate`** (a NEW command). One call checks the 7 metrics and returns **one status per path hop**
   plus a short verdict and evidence links.
2. Skill rule: plan first, send independent queries in ONE reply. Keep `agent.parallel_tool_call_guidance` on.
3. Compact tool outputs with a size cap.
4. Clear tool errors with a hint.
5. `auxiliary.title_generation.enabled: false`. Measure `auxiliary.background_review`.
6. `agent.max_turns`, set from the measurement.
7. Visible progress:
   - `agent.gateway_notify_interval: 30` (default 180);
   - `display.platforms.mattermost.interim_assistant_messages: true` + a SOUL rule "one short line saying what you are checking";
   - `streaming.enabled: true`.
**After:** the same 20 questions + evals. Revert any change that lowers the score.
Details: `llm-guides/FEWER-LLM-ROUNDS.md`, `../2026-11-29/llm-guides/UX-FIXES.md` §C1.

## 2. Grafana vs Langfuse
**Answer:** Langfuse shows the turns that happen. It cannot see a dead bot (no turns = no traces). Keep the liveness alerts
only; the dashboard is optional.
**Before (the alerts already exist in `deploy/monitoring.yaml`; check they really work):**
- Is `monitoring.export.otlp.endpoint` real? In the repo it is still `REPLACE-otel-collector`. If it is a placeholder,
  no metrics arrive and no alert can fire.
- Do `hermes_gateway_up`, `hermes_platform_up` and `hermes_cron_scheduler_heartbeat_age_seconds` appear in Prometheus?
- Is the PrometheusRule loaded? Does Alertmanager route `team: noc` somewhere a person sees?
**Change:**
- the real collector endpoint;
- load the rules;
- route the alerts to the team channel or on-call.
Keep `HermesNocDown`, `HermesNocChatDisconnected` and `HermesNocCronStalled`. The other two (Overdue, NoSuccess) are optional.
**After:** in a test pod, stop the gateway, disconnect Mattermost and stop cron. Each alert fires within its `for:`
window and clears on recovery.

## 3. Answers and reports tied to the path
**Before:**
- the simulation: dry-run the scanner, replay 5–10 past incidents, record the metric names, labels and today's messages;
- show the owner the draft path with what the code really has;
- get approval of the path order, the hop fields and the catalog values.
**Change:**
- the path in code (`noc.yaml path:`):
  - hop 0: before Keysight (front servers) → recommend team **Opal (אופאל)**;
  - then Keysight → server ingress → processing → rule → devek → Kafka;
- every answer, anomaly alert and Jira comment starts with the path line (a status per hop);
- the metric catalog for the 7 metrics, with normalized locations (Devek: server, no rule; In drop: interface/port/queue);
- severity decided in code;
- one event = one message + a thread;
- daily summary order: needs action → resolved → repeating → scan health.
**After:**
- old vs new side by side;
- 5-second test 9/10;
- every answer has a correct path line (evals `expect_path`);
- no raw metric names;
- no repeats per event.
Then track weekly: the 5-second test, the unmapped values, the repeats.
Details: `llm-guides/PATH-IN-ANSWERS.md`, `../2026-11-29/llm-guides/UX-FIXES.md` §B,
`../2026-11-29/llm-guides/metric-catalog.draft.yaml`.

## 4. Jira: comments allowed, everything else blocked
**Before:**
- Audit the existing Jira skill and code (the 18-capability table).
- Check that the skill covers the owner's 4 scenarios (JIRA-INTEGRATION §0 step 2b):
  - A: create a ticket from an investigation's output;
  - B: create a plain ticket the customer asked for;
  - C: read the Meteor team's tickets, like the poller;
  - D: comment on them.
- Find every "read-only" rule (SOUL, skills such as `customer-question`, prompts).
- Note the deny-list globs that could block the write.
- Note that `NOC_JIRA_ALLOW_COMMENT` is `false` by default, which blocks every comment.
- Test "תגיב על NOC-123 …" and "תסגור את NOC-123", and record both results.
- Ask the owner: the Jira version (issue properties, restricted comments), the bot user's permissions, the project keys.
**Change:**
- One rule everywhere: "Read-only on production. The only writes allowed: a Jira comment via `noc.py jira-comment`, and
  creating a ticket after a preview and an explicit 'yes'. Never change status, assignee or fields."
- `NOC_JIRA_ALLOW_COMMENT=true`.
- Write allowlist in the HTTP client: the comment and create endpoints, plus the context property of item 6.
- `curl -X POST` stays denied.
- In Jira, the bot user gets "Add comments" (+ "Create issues"), and no Transition/Edit/Assign.
**After:**
- "comment" posts exactly one comment;
- "close" is refused with an explanation;
- a transition is blocked in code, and returns 403 with the bot's Jira user.
Details: `llm-guides/JIRA-INTEGRATION.md` §0–§1.

## 5. Turn on the Jira poller (live, no shadow)
**Before:** the item 4 audit answers are in; the test project is ready.
**Change:**
- the poller cron job, with JQL by project, `updated >= watermark`, not closed, not `noc-skip`;
- the watermark advanced only after success;
- the bot's own comments skipped;
- `per_run` 1–3;
- idempotent comments (`INV-…` + content hash);
- the wakeAgent gate and the error gate;
- comments with the path line.
**After:** on the TEST project:
- one comment per new ticket;
- a person's update → one follow-up comment;
- the bot's own update → nothing;
- two runs at once → still one comment;
- Jira 500 → no partial write.
- **Acceptance on the Meteor team (§4.4b):**
  - the poller pulls ALL open Meteor tickets, the same set as the Jira filter;
  - it investigates an open ticket and posts exactly one comment, with the path line;
  - the ticket is otherwise unchanged.
Details: `llm-guides/JIRA-INTEGRATION.md` §3–§4.

## 6. Session number in Jira: continue from the same place
**Fact (verified in the Hermes source):** compression changes the session id, and `hermes -z … -r <id>` follows the chain.
Resume refuses an unsafe session and fails on an unknown id. So the session id is a pointer, not enough alone.
**Before:** create a ticket from a chat investigation. Then a new chat "תמשיך את NOC-123", and the poller meeting the ticket.
Record what each one knows (today: nothing).
**Change:**
- the context record `HERMES_HOME/data/noc/investigations/INV-<id>.json`: question, path statuses, facts with evidence,
  hypotheses, open questions, **session id**, **thread link**, tenant, Jira key;
- the hidden issue property `noc.context` (fallback: an internal comment `[[noc-context:INV-…]]`), plus an `INV-…` label;
- the poller → a NEW run with the record injected; resume with `-r` only if the session is idle;
- a new chat → `noc.py jira-context NOC-123` (a NEW command);
- the tenant check.
**After:**
- the 3 scenarios start from the known facts;
- resume after compression works;
- an unknown id falls back to the record;
- a busy session is not resumed.
Details: `llm-guides/JIRA-INTEGRATION.md` §2, §4.5.

---

## Outside this plan (later, only if the owner asks)
- graceful restart: `../2026-11-29/llm-guides/UX-FIXES.md` §A;
- isolation and load tests: `../SESSION-ISOLATION-AND-LOAD.md`;
- the kimi-3k fallback: `../2026-11-29/llm-guides/KIMI-3K-FALLBACK.md`;
- the upgrade: `../UPGRADE-TO-LATEST.md`;
- hardening: `../PRODUCTION-READINESS.md`;
- protection from customers and from Hermes itself: `../2026-12-03/llm-guides/AGENT-PROTECTION.md`;
- performance tests: `../2026-12-03/llm-guides/PERFORMANCE-TEST.md`;
- full code review: `../2026-12-03/llm-guides/CODE-REVIEW.md`.

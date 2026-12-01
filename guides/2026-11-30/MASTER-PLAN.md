# Rafiki: work plan, the owner's 6 items (for the implementing LLM)

**Scope = exactly these 6 items, in this order.** Nothing else.

**Rules for every item:**
1. Measure **before**, and record it.
2. Change only that item.
3. Measure **after**, the same way.
4. Send the owner a short Hebrew report: bottom line first, a before/after table, risks.
5. **Wait for the owner's approval** before the next item.

Log every item in `PRODUCTION-STATUS.md`. Verify every Hermes key on the deployed version; never invent keys.
Never change `group_sessions_per_user: false`.

| # | Item | Bottom line |
|---|---|---|
| 1 | Responsiveness: too many model hops (Langfuse) | Cut the hops per question; show progress within 30 s |
| 2 | Is Grafana monitoring needed, given Langfuse? | Yes, but only 3 liveness alerts. Langfuse cannot see a bot that is down |
| 3 | Report structure: anomaly reports + daily summary | Exact problem + exact place, one message per event, tracked weekly |
| 4 | Turn on the Jira poller | Live now, no shadow stage |
| 5 | Jira: comments only, allowed by the instructions | Fix the "read-only" rule that blocks comments; enforce comment-only in code |
| 6 | Session number in Jira | Every ticket carries `INV-…` + session id + thread link; the poller or a new chat continues from there |

---

## 1. Responsiveness: too many model hops
**Why:** Langfuse shows turns with many hops. Each hop waits again in the DeepSeek queue, thinks again, and re-reads
the context. This is the main cause of slowness.

**Before.** From Langfuse, take the 20 slowest real turns. For each, record:
- main-agent model calls vs auxiliary calls (title, compression, background review);
- tools per round: one = sequential, several = parallel;
- repeated queries;
- tool outputs > ~4k tokens;
- tool errors followed by a retry;
- the time to the first visible sign and the time to the final answer.
Classify each extra hop: exploration / sequential-but-independent / large output / error retry / auxiliary.

**Change.** Only for the classes that dominate, biggest lever first:
1. **A composite tool, `noc.py investigate`.** One call checks the 7 metrics for the server/interface/port vs last week, and
   returns a short verdict: what is abnormal, where, since when, evidence links.
2. **A skill rule:** plan first, then send all independent queries in ONE reply (parallel tool calls).
   Keep `agent.parallel_tool_call_guidance` on.
3. **Compact tool outputs:** aggregates, top-N, a size cap. No raw series.
4. **Clear tool errors with a hint**, e.g. "no data for interface=eth9; known: eth0..eth3".
5. **Auxiliary calls on the same overloaded model:** `auxiliary.title_generation.enabled: false`.
   Measure `auxiliary.background_review`, and turn it off if it adds nothing.
6. **`agent.max_turns`:** a cap chosen from the measurement. At the cap, the bot answers with what it has and says what is unchecked.
7. **Visible progress:**
   - `agent.gateway_notify_interval: 30` (default 180);
   - `display.platforms.mattermost.interim_assistant_messages: true` + the SOUL rule "one short line saying what you are checking";
   - `streaming.enabled: true`.

**After.** The same 20 questions, plus the eval suite.
- Target: ≤ 3 main-agent calls for a "where is the problem" question; first sign ≤ 30 s.
- A change that lowers the eval score is reverted.

Details: `guides/2026-11-30/llm-guides/FEWER-LLM-ROUNDS.md`, `guides/2026-11-29/llm-guides/UX-FIXES.md` §C1.

---

## 2. Is Grafana monitoring needed, given Langfuse?
**Answer: keep a minimal Grafana part, drop the rest.**
- **Langfuse** records the turns that happen: latency, hops, tokens, errors inside a turn. It is the tool for quality and speed.
- **Langfuse cannot see a bot that is down.** If the gateway crashed, Mattermost disconnected or cron stopped, there are no turns,
  so there is nothing to see. Nobody is alerted. Only an external liveness check catches this.

**Before.** In a test pod, stop the gateway, then disconnect Mattermost, then stop cron. Record whether, and when, anyone
would notice. Today: nobody.

**Change.** Only three Prometheus alerts to the team channel or on-call:
- `hermes_gateway_up == 0`;
- `hermes_platform_up{hermes_platform="mattermost"} == 0`;
- the cron heartbeat is stale (`hermes_cron_scheduler_heartbeat_age_seconds`).
No dashboard needed. Speed and quality views stay in Langfuse.

**After.** Repeat the three failures. Each alert fires within its threshold and clears on recovery.

---

## 3. Report structure: anomaly reports + daily summary
**Goal:** each anomaly message says exactly what broke and where, in normalized words:
**provider · server · interface/port/queue · topic**, plus how bad, since when and what to do.
One event = one message + a thread. The daily summary is ordered: needs action → resolved → repeating → scan health.
**Every answer and alert starts with the path line** (provider → Keysight → server/interface/port → rule → devek → Kafka, status per hop): `guides/2026-12-01/llm-guides/PATH-IN-ANSWERS.md`.

**Before = simulation (mandatory, nothing is posted):**
- Dry-run the scanner on real data.
- Replay 5–10 past incidents (ask the owner for the times).
- Record the raw metric names, the labels, the severity logic, today's messages, and the repeats per event.
- Report, and get the owner's approval of the catalog values: title, meaning and impact per metric.

**Change:**
- the catalog for the 7 metrics (Rule rate, In rate, In drop, Keysight, Devek, Core utilisation, Kafka write rate);
- normalized locations (Devek: server, no rule; In drop: port/interface/queue);
- severity decided in code;
- the formats for the critical alert, the anomaly summary and the daily report.

**After:**
- the same alerts re-rendered, old next to new;
- 5-second test: 9 of 10 understood;
- no raw metric names;
- no repeated messages per event.

**Keep tracking, weekly:**
- 10 random alerts through the 5-second test;
- the count of "(לא ממופה)" values, which must go down;
- repeats per event, which must be 0;
- the owner's notes, folded into the catalog.

Details: `guides/2026-11-29/llm-guides/UX-FIXES.md` §B (B-SIM, B1–B5), `guides/2026-11-29/llm-guides/metric-catalog.draft.yaml`.

---

## 4. Turn on the Jira poller (live, no shadow)
**Before = audit of what exists.**
- Fill the 18-capability table for the existing Jira skill and scripts (JIRA-INTEGRATION.md §0).
- Ask the owner:
  - the Jira version: does it have issue properties, restricted comments?
  - the bot user's permissions;
  - the project keys;
  - the team field.
- Wait for approval.

**Change:**
- the poller cron job, with JQL by project, `updated >= watermark`, not closed, not `noc-skip`;
- the watermark advanced only after success;
- the bot's own comments skipped;
- `per_run` 1–3;
- idempotent comments: the same `INV-…` + content hash is never posted twice;
- the wakeAgent gate and the error gate.

**After.** On a Jira TEST project:
- a new ticket gets exactly one comment;
- a person updates the ticket → one follow-up comment;
- the bot's own update triggers nothing;
- two runs at once still produce one comment;
- Jira 500 → no partial write, retried next run.

Details: `guides/2026-11-30/llm-guides/JIRA-INTEGRATION.md` §3–§4, `guides/review/JIRA-POLLER.md`.

---

## 5. Jira: comments only, allowed by the instructions
**Problem:** the instructions say "read-only", so the model may refuse to comment on Jira.

**Before:**
- Find every read-only rule: `SOUL.md`, the skills (e.g. "you are read-only" in `customer-question`), system prompts.
- Find the approvals deny list entries that would block the Jira write (e.g. `*curl*-X*POST*`).
- Test: ask "תגיב על NOC-123 שבדקנו ונמצא X" and record the result. Ask "תסגור את NOC-123" and record the result.

**Change:**
- **One precise rule, everywhere:**
  > Read-only on production systems. The ONLY writes allowed: a Jira comment via `noc.py jira-comment`, and creating a
  > Jira ticket via `noc.py jira-create` after a preview and an explicit "yes". Never change status, assignee or fields.
- **Enforce it in code:**
  - the Jira tool exposes only comment/get/search (and create with confirm);
  - the HTTP client allowlists only the comment and create endpoints (plus the context property of item 6);
  - `curl -X POST` stays denied, and the script name matches no deny glob.
- **Ask the Jira admin:** the bot user gets "Add comments" (and "Create issues"), with no Transition/Edit/Assign.

**After:**
- the comment request posts exactly one comment;
- the close request is refused, with an explanation;
- a transition attempt in code is blocked before the request;
- the same attempt with the bot's Jira user returns 403.

Details: `guides/2026-11-30/llm-guides/JIRA-INTEGRATION.md` §1.

---

## 6. Session number in Jira: continue from the same place
**Goal:** when a ticket relates to an investigation, the poller or a person in a new chat knows what was already found.

**Fact (verified in the Hermes source):**
- Context compression changes the session id, but `hermes -z … -r <session_id>` follows the chain to the live session.
- It refuses an unsafe resume and fails on an unknown id.
- So the session id is a useful pointer, but not enough alone.

**Before:**
- Open a ticket from a chat investigation.
- Start a new chat "תמשיך את NOC-123", and let the poller meet the ticket.
- Record what each of them knows. Today: nothing.

**Change:**
- **Context record** `HERMES_HOME/data/noc/investigations/INV-<id>.json`, containing:
  - the question, summary, facts with evidence, hypotheses and open questions;
  - the **Hermes session id**;
  - the **Mattermost thread link**;
  - the tenant and the Jira key.
- **Link it to Jira, hidden from the customer:**
  - an issue property `noc.context` = `{inv_id, session_id, permalink}`;
  - fallback: an internal comment with `[[noc-context:INV-…]]`;
  - `INV-…` as a label.
- **On create** (after the "yes"): write the record, create the ticket, set the property.
  A customer-created ticket that contains `INV-…` or a thread link is linked by the poller.
- **The poller meets the ticket:** a NEW run with the record's summary, facts and open questions injected, plus the
  comments since `updated_at`. It resumes the original session (`-r`) only if that session is idle. Never two writers
  in one session.
- **A new chat**, "תמשיך את NOC-123": the bot runs `noc.py jira-context NOC-123`, says in one line what is known, and continues.
- **Tenant check:** a customer's record is never loaded into another customer's run.

**After:**
- the same three scenarios: each starts from the known facts and does not redo checks already done;
- after compression, resume lands on the live session;
- an unknown session id falls back to the record;
- a busy session is not resumed.

Details: `guides/2026-11-30/llm-guides/JIRA-INTEGRATION.md` §2, §4.5.

---

## Outside this plan (separate, later, only if the owner asks)
- graceful restart / `/discard` fix: UX-FIXES §A;
- session isolation and load tests: `SESSION-ISOLATION-AND-LOAD.md`;
- the kimi-3k fallback: KIMI-3K-FALLBACK.md;
- the Hermes upgrade: UPGRADE-TO-LATEST.md;
- general hardening: PRODUCTION-READINESS.md.

# Rafiki: master plan to production (for the implementing LLM)

**This is the single file to execute.** It merges every open work item into stages, ordered from most critical to least.
The older guides stay as the detailed specs; each stage names its spec in "Details".

## Rules for every stage (non-negotiable)
1. **Before → change → after → owner gate.** Each stage:
   1. Measure **before**, and record the numbers.
   2. Make only that stage's changes.
   3. Measure **after**, with the same measurement and the same tests.
   4. Send the owner a short Hebrew report, bottom line first: a before/after table, what changed, risks, open questions.
   5. **STOP and wait for the owner's explicit approval** before the next stage. If the owner does not approve, roll the
      stage back.
2. Log every stage in `PRODUCTION-STATUS.md`: date, before, change, after, the owner's decision.
3. Verify every Hermes key and flag on the DEPLOYED version before you use it (`hermes --version`,
   `hermes_cli/config_defaults.py`, `hermes config check`). Never invent keys.
4. Never change `group_sessions_per_user: false`. Never apply an item marked **OWNER DECISION** without an explicit yes.
5. Changes go through git and the normal deploy. `start.sh` overwrites `config.yaml` on restart.
6. Restart only gracefully (Stage 1). Never kill the pod mid-turn.

## Owner's list → where it is covered
| Owner's item (30/11) | Stage |
|---|---|
| Keep improving according to the document | The whole plan, stages 0–10 |
| Decide whether the Grafana monitoring of the bot is needed | 2: yes, minimal (3 alerts); the full dashboard is optional |
| Keep tracking the structure of the reports | 7, plus the weekly check in 7 |
| Turn on the Jira poller | 8: live from day one, no shadow stage |
| Jira updates as comments only | 8: enforced in code + Jira permissions; the read-only conflict is fixed in 8.0 |
| Put the session number in Jira, to continue from the same place | 8: context record `INV-…` + session id + thread link, in the issue property |

## Order at a glance
| # | Stage | Why at this place |
|---|---|---|
| 0 | Baseline and safety net | Nothing can be compared or rolled back without it |
| 1 | Graceful restart | Every later stage needs restarts; today a restart breaks chats (`/discard`) |
| 2 | Minimal bot monitoring | A silent, broken bot is invisible today |
| 3 | Session isolation and concurrency | Data must not mix; follow-ups must not cut answers |
| 4 | LLM fallback (kimi-3k) | Peak-hour 503s become answers instead of silence |
| 5 | Fewer model rounds | The main cause of slowness (owner's Langfuse finding) |
| 6 | Responsiveness in chat | Users think it is stuck |
| 7 | Clear alert messages | Alerts are confusing today |
| 8 | Jira: audit, comment-only, poller, context | New capability; needs stages 1–5 to be stable |
| 9 | Upgrade to the latest Hermes | One-way `state.db` step; done on a stable base |
| 10 | Remaining production hardening | Deployment, security and operations items not covered above |

---

## Stage 0: Baseline and safety net
**Goal:** a recorded starting point and a tested way back.
- **Before = the baseline itself**, recorded:
  - the Hermes version and image tag;
  - `python3 deploy/upgrade_settings.py snapshot` and `check`;
  - from Langfuse, 20 real turns: model generations per turn, time to first visible sign, time to final answer, 5xx count;
  - the eval score (`evals/run_evals.py`);
  - 10 recent alert messages (copied).
- **Change:** a daily backup of `state.db` and `HERMES_HOME/data/`. One restore test into a scratch pod.
- **After:** the restore worked, and the bot answers from the restored copy.
- **Gate:** report the baseline table and the restore result. Wait for approval.
- Details: `guides/PRODUCTION-READINESS.md` P1.6; `guides/UPGRADE-TO-LATEST.md` §1.

## Stage 1: Graceful restart
**Goal:** no lost turns and no `/discard` pauses after deploys.
- **Before:**
  - restart the gateway in a test pod during an answer, and record what the user sees (pause message, `/discard`);
  - record the current `agent.restart_drain_timeout` (default 0) and the pod's `terminationGracePeriodSeconds`.
- **Change:**
  - `agent.restart_drain_timeout: 60`;
  - `terminationGracePeriodSeconds: 90` (it must be larger than the drain);
  - restarts only via `/restart` or `hermes gateway restart`;
  - RUNBOOK updated;
  - the SOUL rule "no filler openers ('שאלה יפה')";
  - user-guide note: `/discard` vs `/reset` (in a channel, `/reset` resets for everyone).
- **After:** the same restart during an answer. The answer completes or the turn is drained, with no pause message.
- **Gate:** report and wait.
- Details: `guides/2026-11-29/llm-guides/UX-FIXES.md` §A.

## Stage 2: Minimal bot monitoring
**Goal:** know within minutes when Rafiki is down or deaf.
- **Before:** stop the gateway or Mattermost in a test pod. Record how long until anyone notices (today: nobody does).
- **Change:** three Prometheus alerts to the team (`deploy/monitoring.yaml`):
  - `hermes_gateway_up == 0`;
  - `hermes_platform_up{hermes_platform="mattermost"} == 0`;
  - cron heartbeat stale (`hermes_cron_scheduler_heartbeat_age_seconds`).
  The full dashboard is optional, later.
- **After:** repeat the same failures. Each alert fires within its threshold, and clears on recovery.
- **Gate:** report and wait.
- Details: `guides/PRODUCTION-READINESS.md` P6.1.

## Stage 3: Session isolation and concurrency
**Goal:** prove no data mixing, and keep follow-ups from cutting answers.
- **Before:** run tests I-1..I-5 and L-1 (8 DMs + 1 channel question during a scan). Record leaks, cut-offs and timings.
- **Change:**
  - `display.busy_input_mode: queue`;
  - `cron.max_parallel_jobs: 1`;
  - leave `max_concurrent_sessions` unset;
  - **OWNER DECISION:** `memory.memory_enabled: false` on any profile customers reach;
  - **OWNER DECISION (recommend only):** `MATTERMOST_REPLY_MODE=thread`;
  - ask the owner for the LLM server's parallel capacity.
- **After:** I-1..I-5, L-1 and L-2 (15 DMs). No leak, no cross-routed or lost reply, no crash. The I-4 memory test
  passes if the owner chose to disable memory.
- **Gate:** report and wait.
- Details: `guides/SESSION-ISOLATION-AND-LOAD.md`.

## Stage 4: LLM fallback (kimi-3k)
**Goal:** answers continue when DeepSeek is overloaded or down.
- **Before:** in a test pod, break the primary `base_url`. Record what the user sees (silence, countdown, error) and for how long.
- **Change:**
  - `fallback_providers` with `kimi-3k`;
  - `agent.api_max_retries: 1`;
  - `agent.reasoning_overrides["kimi-3k"]`;
  - `BACKUP_LLM_KEY` in the Secret.
  Checklist first:
  - tool calling works;
  - no DeepSeek-only fields reach kimi-3k;
  - context window;
  - separate GPUs (ask);
  - evals on kimi-3k.
- **After:** the same broken primary gives an answer from kimi-3k (the notice and the Langfuse trace show it). The next message goes
  back to DeepSeek. Record the kimi-3k eval score next to DeepSeek's.
- **Gate:** report and wait.
- Details: `guides/2026-11-29/llm-guides/KIMI-3K-FALLBACK.md`.

## Stage 5: Fewer model rounds
**Goal:** a typical "where is the problem" question in ≤ 3 main-agent generations.
- **Before:** Langfuse, 20 real turns. Count generations per turn (main vs auxiliary). Classify each extra hop:
  exploration, sequential-independent, large output, error retry, or auxiliary.
- **Change, in this order and only for the classes that dominate:**
  1. Composite tool `noc.py investigate` (the 7 catalog metrics, vs last week, compact verdict in one call).
  2. Skill rule: plan first, send independent queries in one reply. Keep `agent.parallel_tool_call_guidance` on.
  3. Compact tool outputs with size caps.
  4. Clear tool errors with hints.
  5. `auxiliary.title_generation.enabled: false`; review `auxiliary.background_review`.
  6. `agent.max_turns` set from the measurement.
- **After:** the same 20 questions. Record generations per turn, the time to answer and the eval score. Revert any change
  that lowers the score.
- **Gate:** report and wait.
- Details: `guides/2026-11-30/llm-guides/FEWER-LLM-ROUNDS.md`.

## Stage 6: Responsiveness in chat
**Goal:** a visible sign of progress within 30 s, even at peak.
- **Before:** 5 questions at peak. Record the time to the first visible sign and to the final answer.
- **Change:**
  - `agent.gateway_notify_interval: 30` (default 180);
  - `display.platforms.mattermost.interim_assistant_messages: true`, plus the SOUL rule "one short line saying what you
    are checking";
  - `streaming.enabled: true`;
  - `tool_progress: off`;
  - `long_running_notifications` on.
  (`live_status` has no effect on Mattermost.)
- **After:** the same 5 questions. First sign ≤ 30 s; no noisy messages.
- **Gate:** report and wait.
- Details: `guides/2026-11-29/llm-guides/UX-FIXES.md` §C1.

## Stage 7: Clear alert messages
**Goal:** every alert says exactly what broke and where (provider · server · interface/port/queue · topic), how bad, and
what to do.
- **Before = the simulation (mandatory):**
  - dry-run the scanner on real data;
  - replay 5–10 past incidents (ask the owner for the times);
  - record the raw metric names, the labels, the severity logic and today's messages;
  - list the real labels and location levels.
  Report, and wait for approval of the catalog values.
- **Change:**
  - the metric catalog (7 metrics), with titles, meanings and impacts approved by the owner;
  - normalized locations;
  - severity decided in code;
  - one event = one message + a thread;
  - B1/B3 formats for the critical alert, the summary and the daily report.
- **After:**
  - the same alerts re-rendered, old and new side by side;
  - the 5-second test (target 9/10);
  - no repeated messages per event;
  - no raw metric names;
  - CI test: every metric has a catalog entry.
- **Keep tracking, weekly (after approval):**
  - 10 random alerts from the week through the 5-second test;
  - the count of "(לא ממופה)" values, which must go down;
  - repeated messages per event, which must be 0;
  - the owner's comments on the format.
  Fixes go into the catalog and the formats. Log the results in `PRODUCTION-STATUS.md`.
- **Gate:** report and wait.
- Details: `guides/2026-11-29/llm-guides/UX-FIXES.md` §B (B-SIM, B0–B5); `guides/2026-11-29/llm-guides/metric-catalog.draft.yaml`.

## Stage 8: Jira (audit → comment-only → poller → context)
**Goal:** the poller live from day one (no shadow), writing comments only, with context continuity per investigation.
- **8.0 Fix the "read-only" conflict first.** Today the instructions say "read-only", so the model may refuse when asked
  to comment on a Jira ticket. Find every such rule: `SOUL.md`, skills (e.g. "you are read-only"), and system prompts.
  Change it to one precise rule, everywhere:
  > Read-only on production systems. The ONLY writes allowed: a Jira comment via `noc.py jira-comment`, and creating a
  > Jira ticket via `noc.py jira-create` after showing a preview and getting an explicit "yes". Never change status,
  > assignee or fields.
  Also check the approvals deny list. Jira writes must go through the dedicated script, never through `curl -X POST`
  (which stays denied), and the script name must not match any deny glob. Test both ways: "תגיב על NOC-123 שבדקנו
  ונמצא X" must post one comment; "תסגור את NOC-123" must be refused with an explanation.
- **Before = the audit:**
  - fill the 18-capability table for the existing Jira skill and tools;
  - list the conflicts (for example, a transition call);
  - ask the owner: the Jira version (issue properties? restricted comments?), the bot user's permissions, the project
    keys, the team field.
  **Wait for approval of the adjustments.**
- **Change:**
  - comment-only, enforced in 3 layers (tool surface, write allowlist, Jira permissions);
  - context record `INV-….json`, plus the issue property `noc.context`;
  - linking on create and on customer tickets;
  - new run with injected context;
  - resume the session only if it is idle;
  - the poller with watermark, own-user skip, `per_run`, idempotency.
- **After:**
  - all tests in Jira §4: unit, enforcement (a transition gives 403), contract, integration on a TEST project,
    continuity, failure injection;
  - offline replay of 10 past tickets.
- **Gate:** report and wait.
- Details: `guides/2026-11-30/llm-guides/JIRA-INTEGRATION.md`; `guides/review/JIRA-POLLER.md`.

## Stage 9: Upgrade to the latest Hermes
**Goal:** move to the newest stable tag, keeping every setting.
- **Before:**
  - `upgrade_settings.py snapshot` + `check` (0 required failures);
  - a fresh backup;
  - `diff-defaults` old vs new;
  - the release notes;
  - check that no newer tag exists.
- **Change:**
  - in a test namespace first, the pinned tag (`deploy/hermes-image.env`, currently v0.23.5);
  - `hermes config check` / `migrate`;
  - `upgrade_settings.py apply`;
  - propose the new options to the owner (`approvals.approvers`, `skills.index_desc_limit: 200`,
    `compression.prepare_ahead`, `MATTERMOST_BOT_USERS`, review of `clarify_timeout`).
- **After:** `check` clean; `e2e_check` green; the evals do not drop; I-1..I-5 and L-1 pass; the cron jobs are unchanged.
  Then production, then 24 h of watching.
- **Gate:** report the old→new version, the settings kept, the options adopted and the rollback point. Wait.
- Details: `guides/UPGRADE-TO-LATEST.md`; `deploy/settings-lock.yaml`.

## Stage 10: Remaining production hardening
**Goal:** close what the stages above did not cover.
- **Before:** go over `guides/PRODUCTION-READINESS.md` P1–P8 and mark what is already done by stages 0–9.
- **Change:**
  - P1: replicas 1 + Recreate, PVC, probes, secrets;
  - P5: read-only credentials, approvals test, allowlist test, Langfuse sanitized, MCP read-only;
  - P7: evals coverage of 15 or more real cases;
  - P8: runbook, `e2e_check` after every deploy, named owner.
- **After:** each item verified and logged.
- **Gate:** the final report, using the "Definition of done" in PRODUCTION-READINESS.md. The owner declares production.

---

## Not in this plan (future, only after Stage 10)
A durable investigation queue in PostgreSQL and cross-alert correlation (`guides/review/INVESTIGATION-ORCHESTRATION.md`).

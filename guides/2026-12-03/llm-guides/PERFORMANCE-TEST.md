# Performance test plan

Guide for the implementing LLM. Goal: measure how fast and how stable the agent is today, find the real
bottleneck, and give MASTER-PLAN item 1 (fewer model hops) a before/after with numbers.

Rules:
- Measure first and change nothing during a test run. One variable per run.
- Run on staging (a test bot and test users), or in a quiet hour with the owner's approval. Never load-test
  the production model endpoint without the model team's consent: it is shared and already overloaded.
- Raw results contain customer data. Keep them out of git (`perf/results/` git-ignored). Commit only the
  summary tables.
- Record versions in every report: Hermes tag, image tag, model id, `config.yaml` hash.

---

## 1. What to measure

| Metric | Definition | Source |
|---|---|---|
| T-ack | Message sent → first bot post | Mattermost timestamps (driver) |
| T-final | Message sent → final answer post | Mattermost timestamps |
| Hops | LLM calls per user turn | Langfuse: generation observations per trace |
| Tool calls / turn | Count and names | Langfuse tool spans |
| Model wait | Sum of generation durations / turn | Langfuse |
| Tool wait | Sum of tool span durations / turn | Langfuse |
| Tokens | Prompt and completion per turn and per hop | Langfuse usage |
| Errors | Timeouts, 5xx, fallback switches, `not_configured` | Langfuse + gateway log |
| Correctness | Eval score of the same questions | `evals/run_evals.py` |
| Pod | CPU, RSS, restarts | Prometheus (kube metrics) |
| Agent health | `hermes_gateway_up`, platform up, cron heartbeat | OTLP → Prometheus |

T-final = model wait + tool wait + overhead. The split tells you where to work:
- model wait is high → fewer hops or endpoint capacity;
- tool wait is high → `noc.py`/backends;
- overhead is high → Hermes or Mattermost.

Report p50, p95 and max. Never report only the average.

## 2. Tooling (NEW)

`perf/run_perf.py`: a load driver that uses the real path (Mattermost → Hermes → model → tools).
- Input: `perf/scenarios.yaml` with questions, users, channel/DM, concurrency and repeats. The questions come
  from the eval cases (git-ignored); the example file has placeholders only.
- Posts as test users through the Mattermost REST API (test-user tokens from env, never in git). Waits for the
  bot's reply in the same DM, channel or thread, and records timestamps.
- Afterwards, pulls the Langfuse traces for the session ids to fill in hops, tokens, model wait and tool wait.
- Output: `perf/results/<run-id>/raw.csv` plus `summary.md` (the tables in §5).

Unit-test the driver's parsing and statistics with recorded fixtures. No live calls in CI.

## 3. Tests

Run in order. Each later test assumes the earlier ones are understood.

| # | Test | How | Answers the question |
|---|---|---|---|
| PT-1 | Tool latency | Each `noc.py` command 20×, sequential (health, metrics, metrics-at, logs, grafana-alerts, jira-get, jira-search; `investigate` once it exists) | Are the tools slow? Which backend? |
| PT-2 | Endpoint raw capacity | Straight to the model endpoint, no Hermes: a fixed 8k-token prompt at concurrency 1/2/4/8, thinking on and off. Ask the model team first | Time to first token, tokens/s, and the concurrency where latency jumps (the real limit) |
| PT-3 | Single user, golden set | 10 eval questions (at least one per skill), 3 repeats, one at a time | Baseline T-final, hops and tokens per question type |
| PT-4 | Concurrency | N parallel DMs: N = 1, 3, 5, 8, each with a unique marker word | p95 growth with N, errors, and no mixing (marker only in its own DM) |
| PT-5 | Channel burst | 3 messages in one channel 2 s apart (`busy_input_mode: queue`) | Order kept, nothing cut off, total wait |
| PT-6 | Cron contention | PT-4 with N=3 while `anomaly-scan` and `daily-summary` run (`cron.max_parallel_jobs: 1`) | How much cron slows people |
| PT-7 | Long session | 30 turns in one session | Latency per turn as context grows, compression point, answer quality after compression |
| PT-8 | Failures | Model endpoint returns 503/timeout (staging proxy); one backend down; Jira slow | Time to fallback (`kimi-3k`), quick `not_configured`/timeout instead of hanging, clear message to the user |
| PT-9 | Restart under load | Restart the pod during PT-4 N=3 | What users see, recovery time, lost turns (`/discard` behaviour) |
| PT-10 | Soak | 2 h at expected peak load (owner gives the number) | Latency drift, pod RSS, `state.db` growth, restarts |

## 4. Targets (owner decision, proposed)

| Metric | Proposed target |
|---|---|
| T-ack | ≤ 10 s, or a "checking…" post before any long investigation |
| T-final, simple question | p95 ≤ 60 s |
| T-final, investigation | p95 ≤ 3 min |
| Hops / turn | p50 ≤ 4, p95 ≤ 8 |
| Errors | 0 unhandled; every failure produces a clear message |
| Mixing | 0 (PT-4 markers) |
| Pod RSS | < 70% of the 2Gi limit at peak |
| Eval score | not lower than before any change |

The owner sets the final numbers once. Then they go in `perf/targets.yaml` and the driver marks PASS/FAIL.

## 5. Report (`perf/results/<run-id>/summary.md`)

```
Run: <id>  Date: <date>  Hermes: <tag>  Image: <tag>  Model: <id>  config: <hash>
| Test | N | T-ack p50/p95 | T-final p50/p95/max | Hops p50/p95 | Model wait % | Tool wait % | Errors | PASS |
Top 3 slowest turns: trace link, question type, where the time went
Bottleneck verdict: model / tools / Hermes / Mattermost — with the numbers
```

## 6. How it ties into MASTER-PLAN

- Item 1 (fewer hops): PT-3 before → change → PT-3 after, plus the eval score.
  - Keep the change only if hops and T-final drop and the score does not.
- Item 2: PT-8/PT-9 prove that the 3 liveness alerts fire.
- Rerun PT-3 and PT-4 after every Hermes upgrade (v0.23.x) and after any model or endpoint change.

## 7. What not to do

- Do not set `max_concurrent_sessions` to "protect" the bot. It rejects people instead of queueing them.
- Do not lower thinking globally to win latency. Lower it only on background tasks (compression, titles) and
  measure the eval score.
- Do not compare runs with different model loads without saying so. The endpoint is shared, so record the
  time of day and, if available, the endpoint's own queue metrics.

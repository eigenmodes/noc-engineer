# Performance check

Guide for the implementing LLM. Goal: know how fast the agent is, where the time goes, and whether MASTER-PLAN
item 1 (fewer model hops) actually helped.

Start from data you already have. Langfuse records every real turn. Build load tooling only if those numbers
leave a question open.

## Step 1: baseline from Langfuse (no new code, no load)
Take the last 2 weeks of traces. For each turn type (chat question, investigation, Jira poll, cron), report:

| Metric | From |
|---|---|
| Duration p50 / p95 / max | trace duration |
| Model hops p50 / p95 / max | generation observations per trace |
| Model time vs tool time (%) | sum of generation durations vs sum of tool spans |
| Tokens per turn | usage |
| Errors / fallbacks | trace status, gateway log |

Add the 5 slowest traces, with links, and say where their time went.

Read the result like this:
- Model time dominates → fewer hops (item 1), or the endpoint is short on capacity.
- Tool time dominates → find which `noc.py` command and which backend.
- Neither → Hermes or Mattermost overhead. Look at the gap between spans.

These numbers are also the calibration for `max_turns` / `run_budget_seconds` (`AGENT-PROTECTION.md` C5).

## Step 2: tool latency
Run each `noc.py` command 20× in the pod: health, metrics, metrics-at, logs, grafana-alerts, jira-get, jira-search.
Report p50/p95 per command. A command whose p95 is over ~5 s is a finding.

## Step 3: concurrency (staging, or a quiet hour with the owner's OK)
Have 3 and then 5 test users ask a question at the same moment, in separate DMs, each with a unique marker word.
A small script against the Mattermost API is enough; doing it by hand with colleagues also works.
Check:
- the duration growth compared with step 1;
- errors;
- no marker appears in a DM other than its own.

Run it once while the `anomaly-scan` cron is running.

Do not load-test the shared production model endpoint without the model team's consent.

## Targets (owner decision, proposed)
| | Proposed |
|---|---|
| Simple question p95 | ≤ 60 s |
| Investigation p95 | ≤ 3 min |
| Hops p50 | ≤ 4 |
| Mixing in step 3 | 0 |

## Before/after for item 1
Repeat step 1 (2 weeks after the change, or step 3's questions run in a burst).
Keep the change only if hops and duration drop and the eval score does not.

## Optional: only if a question remains
- Long session (30 turns): latency as context grows, and the compression point.
- Restart during a turn: what the user sees, and how long recovery takes.
- Model endpoint down: time until the fallback (once kimi-3k is set up).

Raw data contains customer content. Keep it out of git and commit only the summary tables.

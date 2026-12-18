# Langfuse Health: from errors found to errors fixed

**Input:** the report of the `Langfuse Health` cron that already runs in production. This guide does not replace it;
it adds what happens after it: classify, prioritize, fix in the right file, prove it stays fixed.

**Bottom line:** a finding is closed only when (1) the fix is deployed, (2) a regression case exists in the
`rafiki-regressions` dataset (eval.md), and (3) next week's Health report shows the count dropped.

---

## 1. Classify every finding (one fingerprint per class)

Fingerprint = `class + tool/command + skill + error code`. Count per fingerprint for the week, not per trace.

| Class | Signal in the trace | Most likely cause | Fix where | See |
|---|---|---|---|---|
| H1 Parse loop | `KeyError`, `TypeError: ... indices`, `python -c` / `jq` on tool output, same tool 3+ times | tool output not documented / not stable / cut mid-JSON | the tool script + `## Output` in SKILL.md | `../../../2026-12-16/presentations/tool-output-contract.md`, `../5-scripts.md` |
| H2 Tool error | `error.code` `bad_query`, `timeout`, `not_found` | wrong metric/label names in instructions; slow query; missing knowledge | `noc-environment` (metric per hop), query guidance | `../4-path-map.md` |
| H3 Not configured | `not_configured` | config or secret missing | `assets/noc.yaml` / Secret | — |
| H4 Blocked command | approval / deny / hardline message, "BLOCKED" | the model built a command the policy blocks | SOUL rule (no pipes into interpreters) or a script flag | `../3-instructions.md`, upgrade guide T9 |
| H5 Model error | 5xx, overload, retries, fallback model used | DeepSeek capacity | capacity / fallback / schedule cron off-peak | — |
| H6 Wrong silence or noise | `[SILENT]` when input had findings; messages when it should be silent | the skill's empty/poll_error rules | the cron skill | `../2-skills.md` |
| H7 Latency outlier | p90+ duration | too many tool calls (H1), long session context | H1 fix; session hygiene; compression | eval.md score `tool_calls` |
| H8 Cost / token spike | tokens per turn far above median | huge tool output in context, long shared session | tool output cap (C7), compression | — |
| H9 Cron failure | missed run, double run, script exit ≠ 0 | script bug, gateway restart mid-run | the script; restart timing | upgrade guide T14 |
| H10 Wrong skill / no skill | investigation without `noc-environment` loaded | trigger text | SOUL "What you handle", descriptions | `../3-instructions.md` (I1) |
| H11 Customer-safety | internal hosts or other customers in a customer answer | customer-question rules | `customer-question` | eval.md (`customer_safe`) |
| H12 Unclassified | anything else | | read 3 traces, then add a class here | |

If the Health report does not give enough to classify, open 3 traces of the fingerprint and read the tool inputs and
outputs. Never classify from the error text alone.

## 2. Prioritize (30 minutes, weekly, same slot every week)

Score = **users affected × frequency × severity** (severity: 3 customer-facing wrong/unsafe answer, 2 wrong team-facing
answer or missed alert, 1 slow / costly / noisy). Take the top 3. Everything else waits.

## 3. Fix

For each of the top 3, open a team-internal Jira task (not a customer ticket) with:
- fingerprint, count this week, 2 trace ids
- class and the file to change (table above)
- the fix, as a PR to the main repo (Bitbucket), lint (`../tools/lint_instructions.py`) passing
- the regression case: the question from one of the traces, with the expected behaviour, added to
  `rafiki-regressions` (`lf_eval.py sync regressions.yaml --dataset rafiki-regressions`)

Deploy through Jenkins to stage → `lf_eval.py run --dataset rafiki-regressions` passes → production.

## 4. Verify and close

Next week's Health report: the fingerprint count must drop by ≥ 80% (or to 0 for H1, H4, H11). If not, reopen with
the new traces. Closed tasks stay as eval cases forever.

## 5. Targets (start with these, tighten after a month)

| Metric (production, weekly) | Target |
|---|---|
| H1 parse loops | 0 |
| H2 tool error rate (tool calls with `ok: false`, excluding `not_configured`) | < 2% |
| H4 blocked commands | 0 in investigations |
| H5 fallback-model share | tracked; alert if > 20% of turns |
| H7 p90 answer latency (customer DM) | set from the first week's baseline, then −20% |
| H11 customer-safety | 0 |

## Weekly record (Hebrew, bottom line first)

| Fingerprint | Class | Count (last week → this week) | Task | Regression case | Status |
|---|---|---|---|---|---|

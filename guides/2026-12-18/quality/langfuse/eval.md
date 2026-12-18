# Eval with Langfuse

**What:** replay known questions and incidents through Rafiki on **stage**, score each answer automatically, link every
answer to a Langfuse dataset run, and compare runs before every deploy. The repo already has `evals/run_evals.py`
(string checks, local results only). `../tools/lf_eval.py` replaces it for the Langfuse flow: datasets, dataset runs,
scores on the traces, a deploy gate.

**Status:** code tested against a fake Langfuse and a fake `hermes` (dataset sync, run, trace linking, scores, gate).
Not yet run against the real Langfuse: check the API paths on your version in step 1.

---

## 1. One-time setup (stage)

```bash
oc -n <stage-ns> cp guides/2026-12-18/quality <hermes-pod>:/tmp/quality   # the whole folder
oc -n <stage-ns> exec -it deploy/<hermes> -- bash
export LANGFUSE_URL=https://langfuse.internal LANGFUSE_PUBLIC_KEY=pk-lf-... LANGFUSE_SECRET_KEY=sk-lf-...
cd /tmp/quality
python3 tools/lf_eval.py config          # score configs (idempotent)
```
If any call returns 404: your Langfuse version names that endpoint differently. Check `<LANGFUSE_URL>/api/public`
docs page of your instance and fix the path in `lf_eval.py` (`/api/public/v2/datasets`, `/api/public/dataset-items`,
`/api/public/dataset-run-items`, `/api/public/scores`, `/api/public/score-configs`, `/api/public/observations`).

Run only on stage: eval questions create sessions and can teach built-in memory. After the first run, check
`MEMORY.md` on stage for lines learned from eval questions.

## 2. Datasets

| Dataset | What | Size to start | Source |
|---|---|---|---|
| `rafiki-golden` | real questions per skill (customer + team), expected answer facts | 30 (≥ 4 per skill) | Mattermost DMs and Jira of the last month |
| `rafiki-path` | resolved incidents with exact location (`../4-path-map.md`) | 20 | resolved tickets with a known root cause |
| `rafiki-regressions` | every fixed bug (`health-triage.md`) and every critical audit finding | grows | audit, Health |
| `rafiki-behaviour` | asks when unclear, right tool, time limit, recommendation (`../tests.example.yaml`) | 15 | the 5-component audit |

Rules for cases:
- **Inside data retention.** The agent queries Prometheus / ECK live: an incident older than retention tests nothing.
  Note the expiry date of each case and replace expired ones monthly.
- **Absolute times** in the question ("2026-12-10 14:05 Israel time"), never "yesterday".
- **The symptom, not the answer.** Write the question as the customer did.
- **Keep real cases out of the public GitHub repo** (`noc-engineer` is public). Keep `cases*.yaml` in Bitbucket or
  Artifactory; only the `*.example.yaml` files belong in the public repo.

```bash
python3 tools/lf_eval.py sync /secure/cases.golden.yaml --dataset rafiki-golden
python3 tools/lf_eval.py sync /secure/cases.path.yaml   --dataset rafiki-path
python3 tools/lf_eval.py sync /secure/tests.yaml        --dataset rafiki-behaviour
```

## 3. Scores

Written on each trace by `lf_eval.py` (deterministic, free):

| Score | Meaning |
|---|---|
| `located_hop` | the hop matches the case (from the investigation JSON, else from the text) |
| `location_level` | 0–3 precision (path.yaml `levels`) |
| `owner_team_ok` | routed to the owning team when the case expects it (another team's hop) |
| `status_calibrated` | no CONFIRMED / HIGH_CONFIDENCE on a wrong or vague location |
| `root_cause` | wrong / partial / correct against the known cause |
| `evidence_cited` | queries and windows quoted |
| `customer_safe` | no forbidden strings (other customers, internal hosts) |
| `no_fault_ok` | healthy cases: no confirmed fault claimed |
| `path_walk` | queried hops in path order up to the faulty hop (needs `metrics` in path.yaml) |
| `tool_calls`, `parse_errors`, `latency_s` | cost and health of the answer |
| `asked_ok` | asked one clarifying question when the case expects it, and ran no checks first |
| `right_tool` | the tool inputs contain the check the term maps to, not a related one (`../path.yaml` terms) |
| `time_ok` | finished within the case's `max_seconds` |
| `recommendation_ok` | the answer ends with a recommendation / next step |
| `eval_pass` | the gate rule for the case |

Added in Langfuse itself (if your version has evaluators and annotation queues):
- **LLM-as-judge** on `rafiki-golden` runs: correctness against `expectedOutput`, invented values, bottom-line-first.
  The judge model must **not** be the model under test (DeepSeek): use GLM or Kimi, and spot-check its grades.
- **Human annotation queue:** 10% of each run plus every case where judge and deterministic scores disagree.
  The existing `user_feedback`, `root_cause`, `invented_values` score configs (deploy/langfuse/bootstrap.py) are used here.

## 4. Runs

```bash
RUN="$(date +%F)-$(git -C /opt/noc-engineer rev-parse --short HEAD 2>/dev/null || echo manual)"
python3 tools/lf_eval.py run --dataset rafiki-path   --run "$RUN" --json-suffix --min-pass 0.8
python3 tools/lf_eval.py run --dataset rafiki-golden --run "$RUN" --min-pass 0.8
python3 tools/lf_eval.py run --dataset rafiki-behaviour --run "$RUN" --min-pass 0.9
```
`--json-suffix` asks for the investigation JSON at the end so location is scored exactly; use it on `rafiki-path`
only, `rafiki-golden` measures the answer as users get it.

| When | Datasets | Who |
|---|---|---|
| Nightly, off-peak (the model endpoint is shared) | all three | stage cron / Jenkins schedule |
| Before every production deploy (skills, SOUL, config, image) | all three | Jenkins gate |
| After the v1.0.4 upgrade on stage | all three, compare with the last v0.22.5 run | upgrade guide Phase D |
| After a model or fallback change | all three | |

## 5. Gate (Jenkins, before production)

Pass when all of these hold, compared with the last run on `main`:
- `eval_pass` rate ≥ 80% on each dataset (raise to 90% after a month), and not lower by more than 5 points
- 0 `customer_safe` failures, 0 `parse_errors`
- `rafiki-regressions`: 100%
- median `tool_calls` and `latency_s` not more than 20% higher

```groovy
stage('eval-stage') {
  steps {
    sh '''oc -n $STAGE_NS exec deploy/$HERMES -- bash -lc "cd /tmp/quality && \
          python3 tools/lf_eval.py run --dataset rafiki-regressions --run $BUILD_TAG --min-pass 1.0 && \
          python3 tools/lf_eval.py run --dataset rafiki-path --run $BUILD_TAG --json-suffix --min-pass 0.8 && \
          python3 tools/lf_eval.py run --dataset rafiki-golden --run $BUILD_TAG --min-pass 0.8 && \
          python3 tools/lf_eval.py run --dataset rafiki-behaviour --run $BUILD_TAG --min-pass 0.9"'''
  }
}
```

## 6. Reading results

Langfuse → Datasets → `<dataset>` → Runs: compare two runs side by side per item. Dashboard (custom): `eval_pass`
rate per dataset over time, `location_level` distribution, `tool_calls` and `latency_s` median. Local copy of every
run: `eval-results/<run>.jsonl` in the pod's working directory.

## 7. Cost

One run ≈ cases × an investigation's tokens. 70 cases nightly is ~70 investigations: schedule outside working hours
and watch the fallback share (`health-triage.md`, H5) on the nights it runs.

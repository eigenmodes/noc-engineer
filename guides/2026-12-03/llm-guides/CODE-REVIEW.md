# Code review: every part of the system

Guide for the reviewing LLM, to run in the work repo. Review only: change no code during the review. The
output is a findings file. Fixes come later, one finding at a time, each with owner approval.

## Rules

- Every finding is verified by reading the code (file:line) or by running something. No "might be".
- One issue per finding. Group the findings by component, then by severity.
- Severity:
  - **Blocker**: data leak, write to production, secret exposure, the bot silently down;
  - **High**: wrong answer to a customer, missed alert, crash under load;
  - **Medium**: slow, fragile, untested;
  - **Low**: clarity and style.
- Check behaviour against the guides. If code and guide disagree, the finding says which one is right and why.
- Commands or features that the guides mark NEW are not findings unless code claims they exist.
- Keep it proportional:
  - write out Blocker and High findings in full;
  - give Medium findings one line each;
  - report Low findings as a count only.
  
  A short file with 10 real findings beats a long one. Do not suggest new tooling or frameworks; the fix is the smallest change that closes the issue.
- Hermes behaviour: check it in the deployed Hermes source (`guides/HERMES-STRUCTURE.md`), not from memory.

## Output: `review/REVIEW-<date>.md`

```
| id | component | file:line | severity | finding | evidence (quote / command output) | fix | test that proves the fix |
```
End with these counts: per severity, per component, and the top 5 fixes in order.

---

## 1. Runtime config: `config.yaml`, `distribution.yaml`, `deploy/settings-lock.yaml`

- No placeholders (`REPLACE`, `TBD`, `example.com`), and no literal secrets. Run `upgrade_settings.py audit`
  and paste the output.
- `group_sessions_per_user: false` is present.
- Approvals block as in `AGENT-PROTECTION.md` ("Already in place"):
  - check the deny globs for gaps, for example `cd x && rm -rf y` and `bash -c "kubectl delete ..."`;
  - `command_allowlist` is empty.
- `agent.disabled_toolsets`, slash gating, skills/memory settings as in `AGENT-PROTECTION.md` C1–C3.
- `skills.write_approval`, `curator.enabled`, `memory.*` per the owner's decisions.
- `fallback_providers` is valid (each entry has both provider and model), and `api_max_retries` is low.
- Every `env_requires` entry is used by code, and every env var the code reads is in `env_requires`.
- Every `settings-lock.yaml` key exists in the deployed Hermes version (`diff-defaults`).

## 2. Deployment: `deploy/start.sh`, `Dockerfile`, `k8s.yaml`, `hermes-image.env`

- `start.sh`:
  - `set -eu`;
  - copies only distribution-owned files;
  - never overwrites `state.db`/`sessions`;
  - cron registration is idempotent (run it twice, no duplicate jobs);
  - the Langfuse install failure is non-fatal and logged.
- `Dockerfile`:
  - the base image is pinned to the version in `hermes-image.env`;
  - pip installs from a mirror and works without internet;
  - no secrets in layers (`docker history`).
- `k8s.yaml`:
  - one replica with `Recreate`, so cron never runs twice;
  - `runAsNonRoot`, `allowPrivilegeEscalation: false`, dropped capabilities;
  - `automountServiceAccountToken` set as required;
  - a liveness/readiness probe exists (and what it checks);
  - memory limit vs the observed pod RSS;
  - the PVC holds `state.db`, so check the backup.
- A NetworkPolicy exists with an egress allowlist.
- The image tag is pinned, not `latest`.

## 3. Prompt: `SOUL.md`

- Short. Includes the boundaries block (`AGENT-PROTECTION.md` C6).
- Consistent with the code: no rule the tools cannot honour, and no rule that blocks a tool the skills need.
- The read-only and Jira rules match `JIRA-INTEGRATION.md` §1: comment-only, create only after a preview and
  an explicit yes.
- The skill routing table lists exactly the skills that exist.
- The language rule is present.

## 4. Skills: `skills/*/SKILL.md` (7)

For each skill:
- the frontmatter `name` matches the folder;
- the description says when to use it;
- every command it tells the model to run exists in `noc.py` (or is marked NEW);
- the steps put independent queries into one reply (`FEWER-LLM-ROUNDS.md`);
- the answer format includes the path line with a status per hop, and hop 0 (before Keysight) points to team
  Opal (`PATH-IN-ANSWERS.md`);
- evidence is cited (tool, query, window); fact, hypothesis and recommendation are kept apart;
- `not_configured` and errors are reported, never guessed;
- no instructions that conflict with another skill or with `SOUL.md`;
- `noc-environment`: hops, metric names and the 7-metric catalog match the real environment
  (`metric-catalog.draft.yaml`). In particular: Devek has no rule, In drop is per port/interface, Keysight
  means lines/active ports, Kafka means write rate.

## 5. Tools: `skills/noc-tools/scripts/{noc.py, noclib.py, investigation.py}`, `assets/noc.yaml`

- **Read-only:** list every HTTP call. Only GET/search requests, plus `POST .../comment` behind
  `NOC_JIRA_ALLOW_COMMENT`. Any other method is a Blocker.
- **Jira comment path:**
  - gate default false;
  - `investigation.validate` runs before posting;
  - marker de-duplication works;
  - every write is appended to `data/noc/audit.jsonl`;
  - a failure never posts half a comment.
- **Inputs from the model or a customer:**
  - PromQL, ES query and JQL are passed as data, not interpolated into shell;
  - JQL is limited to the customer scope where required;
  - an unsupported argument gives a clear error.
- **Limits:**
  - `timeout_seconds` on every call;
  - `max_series` / `max_hits` / `max_results` caps;
  - output size bounded, so the model context stays small.
- **Errors:** one shape `{ok, source, data|error}`; the hint names valid values; no stack traces to the model.
- **Secrets:**
  - never printed;
  - TLS verify on;
  - the tokens come only from env through `noc.yaml`.
- Tests in `tests/test_tools.py` cover each command's success, error and `not_configured` paths.

## 6. Cron: `scripts/*.py` and `cron/*.json`

For each of `anomaly_scan`, `anomaly_digest`, `grafana_poll`, `jira_poll`:
- the deterministic code decides and the model only phrases ("code decides, model phrases");
- idempotent: a rerun does not duplicate posts or comments;
- the state file is written atomically;
- empty output → `[SILENT]`;
- a failure → a visible alert, never silence;
- the run time stays well under the schedule interval (5 min for the scan; measure it);
- times are in the `Asia/Jerusalem` timezone;
- no customer data in logs beyond what is needed.

Cron specs:
- the schedule is right;
- the listed skills exist;
- `deliver` targets the home channel;
- `attach_to_session` is intended;
- the Jira poller is comment-only and live per MASTER-PLAN item 5.

## 7. Observability: `deploy/monitoring.yaml`, `deploy/grafana/`, `deploy/langfuse/`

- The 3 liveness alerts exist, with thresholds and routing (MASTER-PLAN item 2).
- The OTLP endpoint is real, not a placeholder.
- Langfuse:
  - `HERMES_LANGFUSE_CAPTURE=sanitized`;
  - retention is set;
  - sign-up is disabled;
  - the secret is outside git;
  - traces carry the session id, so a Jira comment can link to it (item 6).

## 8. Evals and tests: `evals/`, `tests/`

- `evals/cases.yaml` is git-ignored; the example file has no real data.
- Each skill has cases (`EVALS-FROM-SESSIONS.md` §2b), and the security cases sec-01..05 and loop-01 exist.
- `expect_path` is checked where an answer must carry the path line.
- `pytest` passes; paste the summary. Find code paths with no test (list them).
- CI, if any, runs the tests and the audit.

## 9. Cross-cutting checks

- **Security:** walk `AGENT-PROTECTION.md` C1–C6. For each one, name the control that exists in
  code/config, or record it as a finding.
- **Isolation:** run `SESSION-ISOLATION-AND-LOAD.md` I-1..I-5, or confirm the latest recorded results.
- **Performance:** the latest `PERFORMANCE-TEST.md` step 1/3 results are within targets.
- **Upgrade:** the deployed Hermes version vs the latest stable; the migration notes are read; one-way
  changes (for example the `state.db` schema) are known.
- **Docs vs code:** every command, file and setting named in `guides/2026-12-01..03` either exists or is
  marked NEW. Stale guides are listed.

## 10. Done means

- The findings file exists and covers sections 1–9.
- Each Blocker has an owner decision recorded.
- No code was changed during the review.

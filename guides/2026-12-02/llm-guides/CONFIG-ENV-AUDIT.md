# Config and environment audit (for the implementing LLM)

**Goal:** one command shows whether the running bot is configured correctly and safely, without printing a single secret.
Run it before and after every change in MASTER-PLAN, and after every deploy.

## Run (inside the Hermes pod)
```bash
hermes --version
hermes config check                               # Hermes' own check: missing / stale keys
python3 /opt/noc-engineer/upgrade_settings.py audit   # ours: exit 1 on any FAIL
```
`audit` = `check` (our `deploy/settings-lock.yaml` vs `config.yaml` and the installed Hermes defaults), plus:

| Check | FAIL / WARN when |
|---|---|
| Placeholders | any config value contains `REPLACE`, `TBD`, `change-me`, `example.com` (e.g. `model.base_url`, `monitoring.export.otlp.endpoint`) |
| Secrets in config | a `token`/`secret`/`password`/`api_key` key holds a literal value in `config.yaml` (it must come from env / k8s Secret) |
| Required env | an `env_requires` entry with `required: true` in `distribution.yaml` is unset. The check reports presence only and never prints a value |
| Approvals bypass | `HERMES_YOLO_MODE` is set |
| Who can talk | `MATTERMOST_ALLOWED_USERS` is empty or `*` |
| Traces | `HERMES_LANGFUSE_CAPTURE` is not `sanitized` (WARN) |
| Jira | `NOC_JIRA_ALLOW_COMMENT` is not `true` (WARN: comments are blocked); `NOC_JIRA_ALLOW_CLOSE`/`ROUTE` is `true` (FAIL) |
| API surface | `API_SERVER_ENABLED=true` (WARN: an HTTP API exposes all sessions) |

## Add by hand, because the script cannot see these (record the results in `PRODUCTION-STATUS.md`)
1. **Drift.** Compare `config.yaml` in the pod with git (`diff`). `start.sh` overwrites it on restart, so a hand edit in the pod
   is lost silently.
2. **Endpoints answer.** The model `GET /v1/models` lists the configured model id; Prometheus, ECK, Grafana and Jira each return
   200 with the bot's credentials (`deploy/e2e_check.py` covers most of this).
3. **The credentials are read-only.** Try one harmless write with each data-source credential (e.g. a Grafana annotation, an ES
   index create). It must be refused. Jira: comment allowed, transition refused (403).
4. **Image.** The running image tag = `deploy/hermes-image.env` = `hermes --version`.
5. **The k8s Secret has no extra keys** that nobody uses (old tokens), and every key name matches `distribution.yaml`.

## Report (Hebrew, bottom line first)
Report: the FAIL/WARN counts; each FAIL with the fix proposed; the drift found; which credentials turned out not to be
read-only. Change nothing without the owner's OK.

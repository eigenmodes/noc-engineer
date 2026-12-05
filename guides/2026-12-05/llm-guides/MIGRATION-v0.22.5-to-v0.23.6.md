# Full migration: Hermes v0.22.5 → v0.23.6 (Rafiki, OpenShift, Mattermost)

**For:** the LLM working in the owner's work repo (the real Rafiki code and deploy), and the operator.
**Status:** planned. Production runs **v0.22.5**. Target **v0.23.6** (released 2026-12-01; still the newest stable tag on 2026-12-05).
**This file replaces** `guides/UPGRADE-TO-LATEST.md` and `guides/MIGRATION-v0.22.5-to-v0.23.3.md`. Everything you need is here.
**Do not start the production part until the owner says go.**

Facts marked "verified" were checked in the source of both tags (`guides/hermes-agent` = v0.22.5 checkout; v0.23.x tags of NousResearch/hermes-agent) and in the official docs (`/docs/user-guide/security`, `/docs/getting-started/updating`). If the system does not match what is written here, stop and report.

---

## 0. Decide first (bottom line for the owner)

**What we gain**
1. **Approvals that a customer cannot answer.** `approvals.approvers` + `approvals.approvers_only` exist only from v0.23.x (verified: zero occurrences in v0.22.5). Today, in a DM, the person who triggered a dangerous command can approve it by typing "yes". After the upgrade, only listed IDs can approve.
2. Reliable cron mirror into the Mattermost channel conversation (§2).
3. Two useful health metrics: `hermes.gateway.memory_pressure`, `hermes.gateway.previous_exit`.

**What it costs**
- A **one-way** change to `state.db` (schema 32 → 34). Rollback = restore the backup. Never "start the old image" on a migrated store.
- One behaviour change: an unanswered clarify question expires after **90 s** instead of 3600 s.
- A maintenance window of ~30 min, plus a staging run first.

**What does not change**
Every config key we use still exists. Alert metric names stay the same. Our protection keys (approvals, deny, allowlist, guardrails, slash gating, disabled toolsets, skills keys) keep working.

---

## 1. Rules

- **Never invent keys.** A key is real only if it is in the target's `hermes_cli/config_defaults.py` (or gateway config / docs). Set keys with `hermes config set` (validates). Never hand-edit YAML in the pod.
- **`start.sh` replaces `config.yaml` from the image on every start.** So the real place for every setting is `config.yaml` in **git**. Anything changed only in the pod disappears on restart.
- **Backup before anything that opens `state.db` with the new version.**
- **Never run two gateways on the same PVC or the same Mattermost bot token.** Two gateways on one token both answer.
- **Never change `group_sessions_per_user: false`.**
- **`owner_decision` items are proposals.** Report them; apply only after an explicit OK.
- The model endpoint is shared. Run tests on staging, or with the model team's consent.
- Verify every name used below (Deployment, PVC, namespace, registry, image name) against the work repo. The names in this file are from the reference repo and may differ.

---

## 2. What the jump changes (only what touches Rafiki)

| Area | v0.22.5 | v0.23.6 | Impact / action |
|---|---|---|---|
| `state.db` schema | 32 | **34** (33 at v0.23.3). Migrated automatically on first open. v33/v34 are data-only (re-tag and adopt subagent rows). Storage code moved to `persistence/sqlite/` | **One-way.** Backup first. Test on a copy of production `state.db` |
| Rollback support | — | Docs: rolling back is unsupported once the new gateway wrote `state.db`. An old gateway on an upgraded store stops itself within ~30 s and refuses to prune those sessions | Rollback only by restoring the backup (§11) |
| Session runtime | gateway + separate runners | one gateway owns every session. Input that was mid-turn at the cutover restart becomes `unknown` and is **not replayed**; a cron delivery claimed but unfinished becomes `delivery_failed` | Upgrade when no job runs. After start: `hermes cron list`, last runs; clear stuck inputs with `hermes sessions discard <session> --yes` |
| Config schema | `_config_version` 51 | **56**. Migrations include: drop `browser.backend`/`browser.extension_control`; `agent.clarify_timeout` 3600 → **90**; `prompt_caching.cache_ttl` → `auto` | Nothing to fix in our config. Because `start.sh` rewrites `config.yaml` each boot, migration notes may repeat in the log (harmless) |
| Removed keys | — | 39 keys removed (browser, voice, wecom, skills_hub) | None of them is in our `config.yaml` or `settings-lock.yaml` (checked by script). If the work repo uses one, stop and report |
| Top-level `honcho:` | present | removed (moved to the plugin catalog) | Only matters if `config.yaml` has `honcho:` |
| **Approvals** | anyone admitted in the chat can answer; no approver list | **`approvals.approvers`** (default `["*"]`), **`approvals.approvers_only`** (default `false`) | Same behaviour until configured. Configure in §9 |
| `unauthorized_dm_behavior` | exists, default `pair` | same | Can be set **before** the upgrade (§3.1). Recommended `ignore` |
| Cron mirror (`gateway/mirror.py`) | scans live sessions; several users in a chat → writes nothing | probes the channel's own session first | Cron messages reach the channel conversation when it has a live session. The `cron/output` path in skills stays |
| Cron job fields | — | new optional `timezone`, `grace_minutes`, `catch_up`, per-job `wrap_response` | Optional. `TZ=Asia/Jerusalem` in the pod keeps working |
| Cron CLI | no `attach_to_session` flag | same | `cron_settings.py` keeps working |
| Mattermost | `MATTERMOST_URL/TOKEN/ALLOWED_USERS/HOME_CHANNEL/REPLY_MODE` | same names; SSRF check on file downloads; bot-user detection; new `MATTERMOST_BOT_USERS` | None required |
| Metrics | `hermes.gateway.up`, `hermes.platform.up`, `hermes.cron.*` | same + `hermes.gateway.memory_pressure`, `hermes.gateway.previous_exit` | Existing alerts keep working. Add 2 warnings (§9) |
| Docker | s6 `gateway run` | same | None |

---

## 3. Before the upgrade, on the running v0.22.5

### 3.1 Optional, low priority (the owner leans to skipping it)
`unauthorized_dm_behavior: ignore`: today an unlisted user who DMs the bot gets a pairing code (default `pair`). With `ignore` they get no answer at all. Verified in v0.22.5 (`gateway/config.py`); it can be set globally or per platform under `platforms.mattermost.extra`.
- Breaks: nothing for listed users. Rollback: remove the line + deploy. Cost: one line in git `config.yaml`.
- Why it is optional: the pairing path only grants access if someone runs `hermes pairing approve <code>` on the server. If nobody does, the only effect of `pair` is a code message to unlisted employees.

### 3.2 Pre-flight
1. Re-check that v0.23.6 is still the newest stable tag:
   `git ls-remote --tags https://github.com/NousResearch/hermes-agent.git 'v0.2*' | grep -v canary`
   Plain `vX.Y.Z` tags only. If there is a newer one, redo §2 for it (release notes + defaults diff) and update this file.
2. Read the GitHub release notes of every tag from v0.22.6 to the target. Note anything about Mattermost, cron, approvals, sessions/`state.db`, compression.
3. Defaults diff:
   ```bash
   python3 -c "import json,hermes_cli.config_defaults as c; print(json.dumps(c.DEFAULT_CONFIG, default=str))" > /tmp/def_old.json   # in v0.22.5
   python3 -c "import json,hermes_cli.config_defaults as c; print(json.dumps(c.DEFAULT_CONFIG, default=str))" > /tmp/def_new.json   # in v0.23.6
   python3 deploy/upgrade_settings.py diff-defaults /tmp/def_old.json /tmp/def_new.json
   ```
   - REMOVED/renamed key that we use → stop until resolved (expected: none).
   - DEFAULT changed on a key we do not pin → decide; pin it in `settings-lock.yaml` if the new default is not OK.
4. On the pod: `hermes --version`; `python3 deploy/upgrade_settings.py snapshot`; `check`; `audit` → 0 required failures. Save the outputs.
5. Baseline: evals score; duration and hops from Langfuse (last 7 days, p50/p95); `hermes cron list`; pod RSS.
6. Collect the Mattermost **user IDs** of the people who may approve (owner + team leads). Ask the owner for the usernames; get IDs with a read call (`GET /api/v4/users/username/<name>`). Not names: IDs.

---

## 4. Backup (mandatory, gateway stopped)

```bash
oc scale deploy/<hermes-deployment> --replicas=0          # no writes during the copy
# A) volume snapshot of the PVC (preferred, if the storage class supports it), or
# B) copy the whole HERMES_HOME from a helper pod that mounts the PVC:
tar czf hermes-home-v0.22.5-$(date +%F).tgz -C /data hermes
```
The backup must contain: `state.db` (+ `-wal`/`-shm`), `sessions/`, `memories/`, `data/`, `cron/`, `skills/`, `plugins/`, `config.yaml`, `.env`.
Record location and size. Keep it at least one week after the upgrade.
`hermes backup` also exists in v0.22.5. Quick `/snapshot` skips a `state.db` over 1 GiB, so do not rely on it alone.

---

## 5. Build the image

```bash
docker build -f deploy/Dockerfile --build-arg HERMES_IMAGE=docker.io/nousresearch/hermes-agent:v0.23.6 \
  -t <registry>/rafiki:<app-version>-h0.23.6 .
docker run --rm <registry>/rafiki:<app-version>-h0.23.6 hermes --version     # must print 0.23.6
docker push <registry>/rafiki:<app-version>-h0.23.6
```
Never `latest`. Pin the tag in `deploy/hermes-image.env` in the same commit.

---

## 6. Staging, on a copy of production data

1. Restore the backup into a **new** PVC in a test namespace.
2. Deploy a second Deployment (different name) with the new image on that PVC, with a **different Mattermost bot token** (or no Mattermost env) and test users.
3. First start: config migration notes, `state.db` migration, no traceback.
   `sqlite3 state.db "select version from schema_version"` → 34.
4. `python3 deploy/upgrade_settings.py apply` (required settings), then `check` and `audit` → 0 required failures, no `UNKNOWN_KEY`. Diff against §3.2.4.
5. Apply the approved new settings from §9 **to git `config.yaml`** and rebuild/redeploy staging.
6. Tests, all must pass:
   - `deploy/e2e_check.py` all green; `guides/HEALTH-CHECKLIST.md` sections 1–6 and 9;
   - evals not lower than baseline; security cases (sec-01..05) and loop-01 pass;
   - `SESSION-ISOLATION-AND-LOAD.md` I-1..I-5 and L-1;
   - old sessions readable (`hermes sessions list`), resume one old DM session;
   - `hermes cron list`: same jobs and schedules; `cron_settings.py --check` all OK; one manual `anomaly-scan` run delivers;
   - **approvals:**
     - a dangerous command waits for approval;
     - with `approvers_only: true`, a non-listed user who triggered it answers "yes" → **refused**;
     - a listed approver → approved;
     - anyone admitted can still **deny**;
     - a command matching `approvals.deny` → blocked immediately, also under `/yolo`;
   - only if §3.1 was adopted: a user not in `MATTERMOST_ALLOWED_USERS` DMs the bot → no answer, a warning in the log;
   - a clarify question expires after 90 s (or the configured value);
   - duration and hops in Langfuse not worse than baseline;
   - metrics reach Prometheus; the 3 liveness alerts evaluate (no "no data").
7. Report staging results to the owner. **Production waits for the owner's go.**

---

## 7. Production cutover

1. Window: not around 09:00 (morning report). Let running jobs finish (`hermes cron list`). Announce in the team channel.
2. Scale to 0. Take a **fresh** backup (§4).
3. Deploy through Jenkins with the pinned tag. The Deployment uses `Recreate` and one replica: the old pod stops before the new one opens `state.db`.
4. Checks: pod ready; gateway log shows Mattermost connected; `hermes --version` = 0.23.6; `hermes cron list`; Prometheus `hermes_gateway_up == 1`; `upgrade_settings.py check` → 0 required failures.
5. Smoke: a DM question, a channel question, one cron delivery, the Jira read path.
6. Mirror check: write once in the channel, wait for the next delivery; the gateway debug log shows `Mirror: wrote to session`.

---

## 8. Watch for 24 h

`hermes_gateway_up`; `hermes_platform_up{hermes_platform="mattermost"}`; cron heartbeat; LLM errors and fallback switches; Langfuse latency and hops; pod RSS; the new `memory_pressure` and `previous_exit`.

---

## 9. New settings (propose to the owner; apply only approved ones, in git, in the upgrade commit)

| Key | Default | Proposal | What it does | Can break |
|---|---|---|---|---|
| `approvals.approvers` | `["*"]` | Mattermost user IDs of owner + team leads (§3.2.6) | Only these IDs answer approval (and clarify) prompts | A wrong ID → nobody can approve. Test in staging |
| `approvals.approvers_only` | `false` | `true` | The requester is no longer an approver by default. **A customer cannot approve their own request.** Anyone admitted can still deny | Same as above |
| `unauthorized_dm_behavior` | `pair` | optional: `ignore` (see §3.1) | Unlisted users get no reply | Nothing for listed users |
| `agent.clarify_timeout` | `90` | keep 90, or 300 for customer DMs | How long a clarify question waits | Too short: customer misses it |
| `skills.index_desc_limit` | `60` | `200` | Longer skill descriptions in the index, better skill choice | A few more tokens per turn |
| `compression.prepare_ahead` | `false` | `true` only if Langfuse shows compaction pauses | Prepares the next summary in the background | One background LLM call |
| `MATTERMOST_BOT_USERS` (env) | empty | IDs of other bots in our channels | `gateway.bot_loop_guard` stops bot-to-bot loops | Nothing |
| Alerts `hermes_gateway_memory_pressure`, `hermes_gateway_previous_exit` | — | add to `deploy/monitoring.yaml` as warnings | Early sign of OOM and crash restarts | Noise if thresholds are too low |
| `delegation.auto_resume` | `false` | keep `false` | — | — |

Example after approval:
```yaml
approvals:
  mode: manual
  cron_mode: deny
  approvers: ["<owner-mattermost-id>", "<team-lead-id>"]
  approvers_only: true
  deny:
    # existing 40 patterns + API rules from guides/2026-12-05/examples/approvals-bishop.yaml
# unauthorized_dm_behavior: ignore   # optional, see §3.1
```

### 9.1 More settings from a review of the v0.23.6 code (efficiency, memory, security, Mattermost, models)

Found by diffing the flattened defaults of both tags (951 keys in v0.22.5, 973 in v0.23.6) and reading the code behind each key.
Column "22.5" says whether the key already exists today: those can be applied before the upgrade too.
All are proposals (`owner_decision`). One change per deploy, each with its own rollback (remove the line + deploy).

| Area | Key | Default | Proposal | Why | Can break | 22.5 |
|---|---|---|---|---|---|---|
| Efficiency | `agent.max_turns`, `agent.run_budget_seconds` | none | 3× the max seen in Langfuse | Caps a runaway turn (already "recommended" in `settings-lock.yaml`) | Too low cuts a long investigation | ✅ |
| Efficiency | `agent.gateway_timeout` | `1800` | `600`, if the Langfuse max turn is well below it | Today one turn may run 30 min | Too low cuts a long investigation | ✅ |
| Efficiency | `cron.max_parallel_jobs` | none | `1` | Cron jobs do not hit the overloaded DeepSeek together | A job waits for the previous one; check they still fit their schedule | ✅ |
| Efficiency | `auxiliary.background_review.enabled` | `true` | owner decision (AGENT-PROTECTION C3) | An extra LLM call after turns to review memory/skills. On an overloaded model, `false` saves load | Off: no automatic memory/skill review | ✅ |
| Efficiency | `auxiliary.compression.provider` / `.model` | `auto` (main model) | a smaller internal model, if one exists | Summaries do not load DeepSeek | A weak model writes worse summaries | ✅ |
| Efficiency | `skills.index_desc_limit` | `60` | `200` | Better skill choice | A few tokens per turn | ❌ new |
| Efficiency | `compression.prepare_ahead` | `false` | `true` only if Langfuse shows compaction pauses | No pause in the user's turn | One background LLM call | ❌ new |
| Memory | `memory.user_profile_enabled` | `true` | `false` | `USER.md` is one file per profile. In a bot with many users it mixes them into one "user" | Nothing we rely on | ✅ |
| Memory | `memory.write_approval` | `false` | `true` | Memory writes are staged in `$HERMES_HOME/pending/memory/` instead of going live. Nothing a customer said enters the shared `MEMORY.md` without review | Memory stops growing until reviewed | ✅ |
| Memory | `sessions.auto_prune` + `retention_days` | `false`, `90` | `auto_prune: true`, `retention_days: 90` (prune runs at most once a day, `min_interval_hours: 24`; VACUUM at most monthly). Shorten to 30–60 only if `state.db` nears 1 GB or a data-retention policy for customer DMs requires it. Procedure: `2026-12-04/llm-guides/SESSIONS-AUTO-PRUNE.md` | `state.db` does not grow forever. 90 days keeps a quarter of history for session search (recurring incidents); Langfuse, Jira and git keep their own history | Old sessions deleted, no undo: `sqlite3 .backup` before the first run. Watch `state.db` size for a month | ✅ |
| Memory | `gateway.max_inbound_media_bytes` | `134217728` (128 MB) | `20971520` (20 MB) | A large attachment cannot blow up the pod's memory | Larger files are refused | ✅ |
| Memory | `runtime.malloc_arena_max` | `4` | keep | Lower gateway RAM | — | ❌ new |
| Security | `security.allow_lazy_installs` | `true` | `false` (pin) | No package installs at runtime. The official image already sets `HERMES_DISABLE_LAZY_INSTALLS`; pinning covers a custom image | A feature that needs a missing package fails instead of installing | ✅ |
| Security | `cron.allow_agent_scheduling` | `false` | pin `false` | The agent cannot create cron jobs by itself | — | ✅ |
| Security | `gateway.allow_all_users` | `false` | pin `false` | Only listed users | — | ✅ |
| Security | `skills.inline_shell` | `false` | pin `false` | Skills cannot run shell inline | — | ✅ |
| Security | `security.redact_phone_numbers` | `true` | keep | Phone numbers redacted | — | ❌ new |
| Mattermost | `unauthorized_dm_behavior` | `pair` | optional `ignore` (low priority, §3.1) | Unlisted users get no reply | — | ✅ |
| Mattermost | `MATTERMOST_BOT_USERS` (env) | empty | other bots' IDs | Bot-to-bot loop guard (`gateway.bot_loop_guard`, `max_hops: 4`) | — | ❌ new |
| Mattermost | `approvals.approvers`, `approvals.approvers_only` | `["*"]`, `false` | owner IDs, `true` | A customer cannot approve | Wrong ID → nobody approves | ❌ new |
| Models | `fallback_providers` | `[]` | kimi-3k, when it is ready | An answer when DeepSeek is overloaded | Different model, different quality; test evals on it | ✅ |
| Models | `model_catalog.enabled` | `true` | `false` | Stops fetches of the model catalog from nousresearch.com, which our closed network cannot reach (the code fails safely, this removes the attempts) | Nothing: we use a fixed custom endpoint | ✅ |
| Models | `agent.api_max_retries` | `3` | keep | Retries on model errors | — | ✅ |

Already pinned in our `config.yaml` (keep): `approvals.*` (mode, cron/single_query/unattended deny, 40 deny rules), `command_allowlist: []`, `security.redact_secrets`, `security.protected_instruction_files`, `skills.ledger`, `tool_loop_guardrails.non_interactive_hard_stop_enabled`, `group_sessions_per_user: false`, `cron.mirror_delivery`.

Note on `approvals.deny`: rules are matched against the whole command **and** against each command segment with the executable's basename (verified), so `'kubectl apply*'` also catches `cd x && /usr/bin/kubectl apply ...`.

Not relevant to us: `webapp.*`, `hosted_rooms.*`, `auxiliary.group_router.*`, `voice.*`, `telegram.*`, `whatsapp.*`, `browser.*`, `vault.*`, `worktrees.*`, `moa.*`, `prompt_caching.*`.

In the same commit: `settings-lock.yaml` (new keys with status), `deploy/hermes-image.env`, the status line of this file. Optionally re-pin the reference checkout (`guides/hermes-agent`) to v0.23.6 and regenerate `guides/HERMES-REFERENCE-*.md`.
`distribution.yaml`: set `hermes_requires: ">=0.23.6"` only when a 0.23-only key is in use (`approvers`, `approvers_only`). Once they are in `config.yaml`, it **is** required.

---

## 10. What stays the same after the upgrade (do not redo)

- AGENT-PROTECTION C1–C6 (slash gating, disabled toolsets, skills keys, permission checks, turn/time budgets, SOUL boundaries).
- `approvals.deny`, `command_allowlist: []`, `tool_loop_guardrails`, `protected_instruction_files`, `security.redact_secrets`, `HERMES_LANGFUSE_CAPTURE: sanitized`.
- Cron jobs, `cron_settings.py`, `group_sessions_per_user: false`.

---

## 11. Rollback

Trigger: gateway or Mattermost down, migration errors, evals drop, or cron fails, and no fix within 30 min.
1. `oc scale deploy/<hermes-deployment> --replicas=0`
2. Restore **all** of `HERMES_HOME` from the §7.2 backup (snapshot or tarball), including `state.db` and `config.yaml`. Never reuse the migrated `state.db`.
3. Revert the upgrade commit (image tag back to v0.22.5, new keys out of `config.yaml`: v0.22.5 does not know `approvers`). Deploy through Jenkins.
4. `upgrade_settings.py check`, then the smoke test.
Sessions and cron state written after the upgrade are lost. Say so in the report.

---

## 12. Report to the owner (Hebrew, bottom line first)

```
שורה תחתונה: <שודרג / לא שודרג, ולמה>

- גרסאות: 0.22.5 → 0.23.6
- גיבוי: <מיקום, גודל>
- הגדרות שנשמרו: check/audit לפני ואחרי, 0 כשלים
- הגדרות חדשות: <לכל אחת: הוצע / אושר / נדחה>
- בדיקות staging: <רשימה ✅/❌ מול baseline>
- 24 שעות: <תקין / מה נראה>
- נקודת rollback: <commit + גיבוי>
```

## Done means
- `hermes --version` = 0.23.6 in the pod; backup kept for a week.
- `check`/`audit` 0 required failures; health checklist without P0/P1.
- Every cron job enabled and delivering; Mattermost answers; mirror verified once.
- Approvals test passed in production too: a non-approver's "yes" is refused, an approver's is accepted.

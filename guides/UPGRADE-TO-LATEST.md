> **Superseded (2026-12-05):** use `guides/2026-12-05/llm-guides/MIGRATION-v0.22.5-to-v0.23.6.md`, the full migration file.

# Upgrade Hermes v0.22.5 → v0.23.6, keeping every setting: guide for the implementing LLM

**Status:** planned, not executed. Production runs **v0.22.5**. The target is **v0.23.6**
(tag commit a6d60eda, released 2026-12-01). Do not start until the owner says go.

**Goal:** move to the target version, keep all our settings, adopt only the new options the owner approves,
and keep a tested rollback.

Every fact below was verified in the source of both tags (`guides/hermes-agent`, checkout of each tag).
Before starting, re-check that there is no newer stable tag:
`git ls-remote --tags https://github.com/NousResearch/hermes-agent.git 'v0.2*' | grep -v canary`.
Use only plain `vX.Y.Z` tags, never `+canary`. If there is a newer tag, repeat §2 for it before going on.

Files used here:
- `deploy/hermes-image.env`: the target image tag.
- `deploy/settings-lock.yaml`: every setting we own, with status (required / recommended / owner_decision).
- `deploy/upgrade_settings.py`: `snapshot`, `check`, `apply [--recommended]`, `audit`, `diff-defaults`.
- `guides/MIGRATION-v0.22.5-to-v0.23.3.md`: the first part of the same jump (backup commands, cutover,
  breaking changes up to v0.23.3). It still applies. This guide adds v0.23.3 → v0.23.6.

---

## 0. Rules
- Never invent keys. A key is real only if it is in the target's `hermes_cli/config_defaults.py`
  (or gateway config / docs). Set new keys with `hermes config set`, which validates them. Never hand-edit YAML.
- Never apply `owner_decision` items. Report them.
- Backup first. The `state.db` migration is one-way (§1).
- Never change `group_sessions_per_user: false`.
- The production model endpoint is shared. Run tests on staging, or with the model team's consent.

## 1. What the jump changes (verified)

| Area | v0.22.5 | v0.23.6 | Impact |
|---|---|---|---|
| `state.db` schema | 32 | **34** | **One-way.** v33 and v34 are data-only migrations: they re-tag and adopt subagent (delegate) rows. The storage code was rewritten (`hermes_state_*.py` moved to `persistence/sqlite/`). This is the main risk. Test on a **copy** of the production `state.db` |
| Config schema | 51 | **56** | `hermes config migrate` adds the new keys |
| Config keys we use | — | — | **None removed.** Every key in our `config.yaml` and `settings-lock.yaml` exists in v0.23.6 (checked by script). The 39 removed keys are browser/voice/wecom/skills_hub, which we do not use |
| Alert metrics | `hermes.gateway.up`, `hermes.platform.up`, `hermes.cron.*` | same names | The alerts in `deploy/monitoring.yaml` keep working. Added: `hermes.gateway.memory_pressure` and `hermes.gateway.previous_exit` (useful, see §2.1) |
| Approvals | anyone allowed in the chat can answer, unless slash gating is on | `approvals.approvers` (default `["*"]`), `approvals.approvers_only` (default `false`) | Behaviour stays the same until configured. The slash gating from `2026-12-03/llm-guides/AGENT-PROTECTION.md` P1 still applies: under `["*"]`, a user without the `approve` command is refused (`gateway/approval_actor.py`) |
| Self-protection keys (`skills.write_approval`, `curator.enabled`, `auxiliary.background_review.enabled`, `security.*`, `command_allowlist`, `agent.disabled_toolsets`, slash gating, `agent.max_turns`, `tool_loop_guardrails`) | present | present | AGENT-PROTECTION C1–C6 stay valid after the upgrade |
| `agent.clarify_timeout` | 3600 | **90** s | **A behaviour change:** an unanswered clarify question now expires after 90 s |

Rollback note: v0.22.5 records schema 32, and its code was not proven to refuse or safely open a schema-34
database. Never point the old image at a migrated `state.db`. Always roll back with the backup (§5).

## 2. Read what changed (do this again just before the upgrade)
1. Dump the defaults of both versions:
   `python3 -c "import json,hermes_cli.config_defaults as c; print(json.dumps(c.DEFAULT_CONFIG, default=str))"`
   → `/tmp/def_old.json` (v0.22.5 checkout) and `/tmp/def_new.json` (target checkout).
2. Run `python3 deploy/upgrade_settings.py diff-defaults /tmp/def_old.json /tmp/def_new.json`:
   - **REMOVED / renamed:** if any key from `settings-lock.yaml` or our `config.yaml` is listed, find its
     replacement in the target source and update the lock. Stop until it is resolved. (Expected: none.)
   - **ADDED:** list the additions that matter to us (sessions, cron, gateway, Mattermost, approvals, memory,
     monitoring, fallback, display), one line each. Propose them to the owner. Never enable silently.
   - **DEFAULT changed:** for each key we do not pin, decide whether the new default is OK. If not, add it to the lock.
3. Read the GitHub release notes of every tag from v0.22.6 to the target. Note breaking changes and changes to
   Mattermost, cron, approvals, sessions/state.db and compression.

### 2.1 New options to propose to the owner (apply only after an OK, only after the upgrade)
None of these keys exist in v0.22.5. Add them to `settings-lock.yaml` in the same commit as the upgrade.

| Key | Default | Proposal | Why |
|---|---|---|---|
| `approvals.approvers` | `["*"]` | team-lead Mattermost user IDs | Only they answer approvals and clarify prompts. Complements slash gating (C1) |
| `approvals.approvers_only` | `false` | `true` | The requester is never implicitly an approver. A customer cannot approve their own request; any admitted user can still **deny** |
| `agent.clarify_timeout` | `90` | keep 90, or 300 for customer DMs | See §1 |
| `skills.index_desc_limit` | `60` (60..1024) | `200` | Skill descriptions are cut to 60 chars in the index, so the model picks skills worse. Costs a few tokens per turn |
| `compression.prepare_ahead` | `false` | `true` (only if Langfuse shows compaction pauses) | The next summary is written in the background, so there is no compaction pause in a user's turn. Adds one background LLM call |
| `MATTERMOST_BOT_USERS` (env) | empty | IDs of other bots in our channels | Marks them as bots, so `gateway.bot_loop_guard` (on, `max_hops: 4`) stops bot-to-bot loops |
| `delegation.auto_resume` | `false` | keep `false` | It resumes child tasks unattended and spends tokens |
| `runtime.malloc_arena_max` | `4` | keep | Lower gateway RAM |
| `security.redact_phone_numbers` | `true` | keep | Phone numbers are redacted |
| Alerts on `hermes_gateway_memory_pressure` / `hermes_gateway_previous_exit` | — | add to `deploy/monitoring.yaml` (warning) | Early sign of OOM and of crash restarts |

Not relevant to us: `webapp.*`, `hosted_rooms.*`, `auxiliary.group_router.*`, `voice.*`, `telegram.*`,
`whatsapp.*`, `browser.*`, `vault.*`, `worktrees.*`, `moa.*`, `prompt_caching.*` (the vLLM prefix cache works
server-side).

## 3. Before (on the running v0.22.5)
1. `hermes --version` → record it.
2. `python3 deploy/upgrade_settings.py snapshot` → copies config.yaml and the version into `$HERMES_HOME/backups/`.
3. `python3 deploy/upgrade_settings.py check` and `audit` → 0 required failures. Fix those first. Save both outputs.
4. Record the baseline: evals score, `PERFORMANCE-TEST.md` step 1 (duration, hops), `hermes cron list`.
5. **Backup** with the gateway scaled to 0, so nothing writes during the copy (`MIGRATION-v0.22.5-to-v0.23.3.md` §3):
   - a PVC snapshot, or a copy of the whole `HERMES_HOME`, covering `state.db` (plus `-wal`/`-shm`), `sessions/`,
     `data/`, `cron/`, `skills/`, `config.yaml` and `.env`;
   - record the backup's location and size.

## 4. Staging (on a copy of production data)
1. Set `HERMES_IMAGE=docker.io/nousresearch/hermes-agent:v0.23.6` (already in `deploy/hermes-image.env`).
   Confirm the tag exists: `docker pull …:v0.23.6` / registry mirror.
2. Restore the backup into a test namespace with a test bot account and test users. Start the new image.
3. Logs: the `state.db` migration to 34 completes with no errors. `sqlite3 state.db "select version from schema_version"` → 34.
4. `hermes config check`. Then `hermes config migrate` → accept only the keys approved in §2.1.
5. `python3 deploy/upgrade_settings.py apply` → re-applies the required settings (`--recommended` only for approved items).
6. `upgrade_settings.py check` and `audit` → 0 required failures, no `UNKNOWN_KEY`, nothing unexplained.
   Diff against the §3.3 outputs.
7. Tests (all must pass):
   - `deploy/e2e_check.py` is all green;
   - the evals are not lower than the baseline, and the security cases sec-01..05 and loop-01 pass;
   - `SESSION-ISOLATION-AND-LOAD.md` I-1..I-5 and L-1;
   - the old sessions are readable: `hermes sessions list`, and resume one old DM session;
   - `hermes cron list`: the same jobs and schedules, `attach_to_session` still holds (`deploy/cron_settings.py`),
     and one manual run of `anomaly-scan` delivers;
   - approvals: a dangerous command waits; a non-admin cannot approve; an admin can; `/deny` works;
   - a clarify question expires after 90 s (or the configured value);
   - duration and hops (Langfuse) are not worse than the baseline;
   - the metrics reach Prometheus and the 3 liveness alerts evaluate (no "no data").
8. Report the staging results to the owner. **Production waits for the owner's go.**

## 5. Production
1. Announce a short maintenance window in the team channel.
2. Scale to 0 (`strategy: Recreate`, one replica). Take a **fresh** backup (§3.5).
3. Deploy the pinned tag. Run §4.3–§4.6.
4. Smoke test: a DM question, a channel question, one cron delivery, and the Jira read path (`jira-get`).
5. Watch for 24 h:
   - `hermes_gateway_up`;
   - `hermes_platform_up{hermes_platform="mattermost"}`;
   - the cron heartbeat;
   - LLM errors and fallback switches;
   - the Langfuse latency and hops;
   - the pod RSS.

## 6. Rollback
Trigger: the gateway or Mattermost is down, migration errors, the evals drop, or cron fails, and no fix
lands within 30 min.
1. Scale to 0.
2. Restore the §5.2 backup: **all** of `HERMES_HOME`, including `state.db` and `config.yaml`. Never reuse the migrated `state.db`.
3. Set `HERMES_IMAGE` back to v0.22.5 and deploy.
4. Run `upgrade_settings.py check`, then the smoke test.

Data written after the upgrade (new sessions, cron state) is lost. Say so in the report.

## 7. Report to the owner (Hebrew, bottom line first)
- the versions, from → to;
- settings kept: `check`/`audit` before and after, 0 failures;
- new options proposed and the owner's decision on each;
- keys renamed or removed and how they were handled;
- test results (§4.7) against the baseline;
- the backup location and the rollback point.

In the same commit, update `settings-lock.yaml`, `deploy/hermes-image.env` and this guide's status line.

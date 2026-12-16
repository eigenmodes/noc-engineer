# Upgrade Hermes v0.22.5 → v1.0.4 with the Rafiki adjustments (stage first, then production)

**Status:** planned, not executed. Production runs **v0.22.5**. Target: **v1.0.4** (released 2026-12-13, the latest
stable on 2026-12-16). Replaces `../../2026-12-12/stage-upgrade-v1.0.2.md`. The config for the target is
`config-v1.0.4.yaml` (this folder).

## 0. Bottom line

| Question | Answer |
|---|---|
| Upgrade stage now? | **Yes.** Phases A–F below, about 10 days including the 7-day soak |
| Upgrade production now? | **No.** v1.0.4 is 3 days old, and its curated release notes ship only with v1.1.0. Earliest date: **2026-12-27**, and only if every gate in §8 passes |
| What we gain | No more skill descriptions cut at 57 characters, `hermes sessions refresh-prompts` after a skills deploy, one gateway that owns every session (Mattermost, cron, the Claude Code API), lower gateway memory, cron delivered once across restarts, a stricter command floor |
| Main risk | `state.db` migrates one way. Rollback = restore the full `/opt/data` backup and the old image (§10) |
| What changes in our files | `config.yaml` (5 keys, §3.1), `deploy/settings-lock.yaml` (3 fixed, 3 added, §3.2), `deploy/hermes-image.env` (pin). `start.sh` gets one line only if T13 passes |
| Trap found while writing this | `settings-lock.yaml` still requires approvals `manual`. Running `upgrade_settings.py apply` before fixing it (§3.2) would turn approval prompts back on in production |

---

## 1. Rules (for a human or an LLM running this)

- Production is **read-only** until the cut-over (§9): `get`, `logs`, `exec ... cat/ls/sqlite3 .backup`, `rsync` out.
- Stage never touches real users or tickets: its own bot, a test channel, cron delivering to the test channel, the Jira
  poller off or on a test project.
- Never run `hermes update` inside a pod. Upgrade = new image digest + new pod.
- Plain `vX.Y.Z` tags only, never `+canary`. Re-check the latest tag before starting:
  `git ls-remote --tags https://github.com/NousResearch/hermes-agent.git 'v1.*' | grep -v canary`.
  If a newer tag exists, re-read §2 for it, then repeat stage on that tag.
- Never invent config keys. A key is real only if `hermes config check` and `upgrade_settings.py check` accept it.
- Never change `group_sessions_per_user: false`.
- The model endpoint is shared: load tests (T1, T4) only on stage, inside the agreed hours.
- Every step: PASS / FAIL / NOT RUN plus evidence (command output, Langfuse trace id, screenshot).

Fill in first:
```
PROD_NS=<prod namespace>     STAGE_NS=<stage namespace>     DEPLOY=<hermes deployment>     HOME_DIR=/opt/data
PVC=<stage data pvc>         REG=<artifactory registry>     APP_VER=<rafiki image version>
OLD_DIGEST=<prod image digest, v0.22.5>   NEW_DIGEST=<v1.0.4 base digest after mirroring>
MM=<mattermost url>   MM_TOKEN=<test user token, NOT the bot>   MM_DM=<DM channel id: test user <-> stage bot>
```

---

## 2. What the jump changes (only what touches Rafiki)

Everything up to v0.23.6 is in `../../2026-12-05/llm-guides/MIGRATION-v0.22.5-to-v0.23.6.md` §2 and still applies.
The rows below are the ones that matter most, plus what v1.0.0–v1.0.4 add.

| Area | Change | Impact / action |
|---|---|---|
| `state.db` | Schema migrates automatically on first open (32 → 34 at v0.23.6, higher in v1.0.x). One-way. An old gateway on an upgraded store stops itself | Backup first. Record the new `schema_version` on stage (C2) and expect the same in production |
| Session runtime (v0.23) | One gateway owns every session. Input that was mid-turn at a restart becomes `unknown`, is not replayed, and holds the session until discarded | Cut over when no job runs. T14 tests a crash mid-turn |
| `hermes sessions refresh-prompts` (v0.23) | Open sessions pick up an edited SOUL.md, skills or context files on their next turn, history kept, one cache miss each | T13. If it passes, run it after every skills deploy (§3.3) |
| Gateway memory (v0.23) | No periodic freeze; closed sessions release memory | Watch RSS in the soak (§7) |
| `agent.clarify_timeout` (v0.23) | Default 3600 → 90 s | We set 120 explicitly. No change |
| `skills.index_desc_limit` | Characters per skill description in the index, default 60, up to 1024 | Set 200 (§3) |
| Approval floor (v1.0) | Blocks piping into an interpreter; a command the scanner cannot fully parse is blocked even with `approvals.mode: off` | T9 lists every block in real investigations |
| Unattended guard (v1.0) | Cron, webhook and API turns refuse `gh pr merge`, `gh api` writes and `git push` to main by default | Our deny list already blocks `git push`. T4 checks cron output for new refusals |
| `delegation.max_iterations` (v1.0) | Default `null`: subagents have no step cap (it was 250) | Delegation toolset is off; set 100 as a guard (§3) |
| Slash commands (v1.0) | Renamed: `/sessions` → `/resume`, `/platform` → `/platforms`, `/reload-skills` → `/reload skills`, and more. Old names only print the new spelling | Our users keep `new`, `stop`, `retry` (unchanged). Update any runbook that mentions the old names. T18 |
| `hermes mcp` (v1.0) | `install` and `catalog` removed (exit code 2) | `grep -rn "hermes mcp install\|hermes mcp catalog" deploy/ scripts/` must be empty |
| Webhooks (v1.0) | Only timestamped V2 signatures are accepted (`X-Webhook-Signature-V2` + `X-Webhook-Timestamp`) | Only if we add a webhook later. Nothing today |
| `compression.prepare_ahead` (v1.0.3) | Default changed to on: the next summary is written in the background, one extra LLM call | Set `false` for this upgrade, decide after the soak (§3) |
| `plugins.auto_apply` (v1.0.4) | Plugin auto-update is on by default: the gateway applies plugin updates on its own | Set `false` (§3). Plugins change only with a new image |
| Config writes (v1.0.4) | Cross-process lock and compare-and-set | Nothing. `start.sh` still replaces `config.yaml` on every start |
| Release notes | v1.0.1–v1.0.4 are roll-up patches (311 + 372 + 146 PRs). Curated notes for all of v1.0.x come with v1.1.0 | Read v1.1.0's notes before production (§8) |

---

## 3. The adjustments

### 3.1 `config.yaml`

`config-v1.0.4.yaml` = `../../2026-12-09/config-v0.22.5.yaml` with these changes (marked `[v1.0]` in the file):

| Key | v0.22.5 config | v1.0.4 config | Why | What it can break |
|---|---|---|---|---|
| `skills.index_desc_limit` | (did not exist) | `200` | The first 60 characters are all the model sees of each skill today | ~10–15 % more prompt tokens per turn with ~40 skills. Measure in T10 |
| `plugins.auto_apply` | (did not exist) | `false` | Closed network; no unattended plugin change in production | Nothing: plugins update with the image |
| `delegation.max_iterations` | (did not exist) | `100` | Guard in case the delegation toolset is ever turned on | Nothing while delegation is disabled |
| `compression.prepare_ahead` | (default false) | `false` | Keep the shared model endpoint load unchanged during the upgrade | Long sessions still pause 10–40 s while compacting, as today. `[OWNER]` turn on after the soak |
| `approvals.cron_mode` | `deny` in the file | `approve` | The value production runs today. No effect while `approvals.mode: "off"` | Nothing |

Everything else stays: `approvals.mode: "off"`, the deny list (62 rules), `skills.write_approval: false`,
`display.busy_input_mode: queue`, `clarify_timeout: 120`, `security.allow_lazy_installs: false`, `updates.check: false`.

### 3.2 `deploy/settings-lock.yaml` (fix before any `check` or `apply`)

**The lock file is older than the 2026-12-09 decisions.** It still requires `approvals.mode: manual` and
`approvals.cron_mode: deny`, and recommends `skills.write_approval: true`. As it is, `upgrade_settings.py check`
fails, and `upgrade_settings.py apply` would switch production back to approval prompts. Do not run `apply` until
the lock matches the config. Change these entries (`check` defaults to equals):
```yaml
  - key: approvals.mode
    value: "off"
    status: required
    why: No approval prompts (users ignored them). deny list + floor still enforced. Decided 2026-12-09.
  - key: approvals.cron_mode
    value: approve
    status: required
    why: Production value. No effect while approvals.mode is off.
  - key: skills.write_approval
    value: false
    status: recommended
    why: Skills are reviewed by Bitbucket PR, not staged drafts (guides/2026-12-09/skills-learning-via-pr.md).
```
And add:
```yaml
  - key: plugins.auto_apply
    value: false
    status: required
    why: No unattended plugin updates; plugins change with the image only (closed network).
  - key: skills.index_desc_limit
    check: nonempty
    status: recommended
    why: Default 60 cuts the skill descriptions the model routes on.
  - key: delegation.max_iterations
    check: nonempty
    status: recommended
    why: Subagents are uncapped by default since v1.0.
```
Other `recommended` entries that the config does not set (`curator.enabled`, `auxiliary.background_review.enabled`,
`skills.guard_agent_created`, `streaming.enabled`, Mattermost display keys, `cron.max_parallel_jobs`) only show as
warnings. Review them once with the owner; they are not part of this upgrade.

### 3.3 `deploy/start.sh` (only after T13 passes on stage)

T13 decides where this line goes. If `refresh-prompts` works before the gateway starts (it only marks sessions in
`state.db`), put it just before `exec hermes gateway run`:
```sh
hermes sessions refresh-prompts || echo "WARN: refresh-prompts failed (sessions keep their old prompt until /new)"
```
If it needs the running gateway, run it from Jenkins after the rollout instead:
`oc -n $NS exec deploy/$DEPLOY -- hermes sessions refresh-prompts`.

### 3.4 Image and env

- `deploy/hermes-image.env`: `HERMES_IMAGE=<registry mirror>/nousresearch/hermes-agent:v1.0.4` and record the digest.
- Optional env: `MATTERMOST_BOT_USERS=<ids of other bots in our channels>`, so the bot-loop guard sees them.

---

## 4. Before (on the running v0.22.5, read-only)

```bash
P=$(oc -n $PROD_NS get pod -l app=$DEPLOY -o name | head -1)
oc -n $PROD_NS exec $P -- hermes --version                                   # record
oc -n $PROD_NS exec $P -- python3 /opt/noc-engineer/upgrade_settings.py check  # save output
oc -n $PROD_NS exec $P -- python3 /opt/noc-engineer/upgrade_settings.py audit  # save output
oc -n $PROD_NS exec $P -- hermes cron list                                    # save output
oc -n $PROD_NS exec $P -- sqlite3 $HOME_DIR/state.db "SELECT version FROM schema_version;"   # expect 32
```
Also record the baseline evals score and one hour of `oc adm top pod` for the production pod.
Run `check` and `audit` after the §3.2 lock fix (the lock is baked into the image, so on production compare against
the fixed file from git: `oc cp deploy/settings-lock.yaml ${P#pod/}:/tmp/settings-lock.yaml`, then
`oc exec $P -- env NOC_SETTINGS_LOCK=/tmp/settings-lock.yaml python3 /opt/noc-engineer/upgrade_settings.py check`). 0 required failures before going on.

---

## 5. Build the image

```bash
skopeo copy docker://docker.io/nousresearch/hermes-agent:v1.0.4 docker://$REG/nousresearch/hermes-agent:v1.0.4
skopeo inspect docker://$REG/nousresearch/hermes-agent:v1.0.4 | jq -r .Digest          # -> NEW_DIGEST
docker build -f deploy/Dockerfile --build-arg HERMES_IMAGE=$REG/nousresearch/hermes-agent@$NEW_DIGEST \
  --build-arg PIP_INDEX_URL=https://<pypi mirror>/simple -t $REG/rafiki:$APP_VER-h1.0.4 .
docker run --rm --entrypoint hermes $REG/rafiki:$APP_VER-h1.0.4 --version                # must print 1.0.4
docker push $REG/rafiki:$APP_VER-h1.0.4
```
The build uses `config-v1.0.4.yaml` as `config.yaml`. Never `latest`.

---

## 6. Stage

### Phase A: copy production data into stage (read-only on production)
```bash
P=$(oc -n $PROD_NS get pod -l app=$DEPLOY -o name | head -1)
oc -n $PROD_NS exec $P -- sqlite3 $HOME_DIR/state.db ".backup /tmp/state.snapshot.db"
oc -n $PROD_NS exec $P -- sqlite3 /tmp/state.snapshot.db "PRAGMA integrity_check;"     # must print: ok
# no sqlite3 in the image -> use a CSI VolumeSnapshot of the production PVC instead, restored as the stage PVC
mkdir -p ./prod-copy && oc -n $PROD_NS cp ${P#pod/}:/tmp/state.snapshot.db ./prod-copy/state.db
oc -n $PROD_NS exec $P -- rm /tmp/state.snapshot.db
for d in memories skills cron plugins; do oc -n $PROD_NS rsync ${P#pod/}:$HOME_DIR/$d ./prod-copy/ ; done
# no .env, no auth.json: stage has its own Secret
oc -n $STAGE_NS scale deploy/$DEPLOY --replicas=0
oc -n $STAGE_NS run pvc-loader --image=$REG/ubi9-minimal --restart=Never \
  --overrides='{"spec":{"volumes":[{"name":"d","persistentVolumeClaim":{"claimName":"'$PVC'"}}],"containers":[{"name":"l","image":"'$REG'/ubi9-minimal","command":["sleep","3600"],"volumeMounts":[{"name":"d","mountPath":"/data"}]}]}}'
oc -n $STAGE_NS rsync ./prod-copy/ pvc-loader:/data/
oc -n $STAGE_NS delete pod pvc-loader
rm -rf ./prod-copy          # it holds conversation data
```

### Phase B: baseline on v0.22.5 in stage
Deploy stage with `$OLD_DIGEST` and the v0.22.5 config. Run T1, T2, T4, T6, T9, T10 and save them as `baseline`.
Record `oc adm top pod` every 5 minutes for one hour of T1 load.

### Phase C: upgrade stage (rehearsal of the production steps)
```bash
oc -n $STAGE_NS scale deploy/$DEPLOY --replicas=0
oc -n $STAGE_NS run pvc-backup ...   # same loader pod as phase A
oc -n $STAGE_NS exec pvc-backup -- tar -C /data -czf - . > stage-pre-upgrade-$(date +%F).tgz
oc -n $STAGE_NS delete pod pvc-backup
oc -n $STAGE_NS set image deploy/$DEPLOY hermes=$REG/rafiki:$APP_VER-h1.0.4
oc -n $STAGE_NS scale deploy/$DEPLOY --replicas=1
```
| # | Check | Pass |
|---|---|---|
| C1 | `oc logs`: no traceback, Mattermost connected | within 2 minutes |
| C2 | `sqlite3 $HOME_DIR/state.db "SELECT version FROM schema_version;"` | a number above 32; record it |
| C3 | `PRAGMA integrity_check;` | `ok` |
| C4 | `hermes config check` and `upgrade_settings.py check` / `audit` | 0 required failures, no `UNKNOWN_KEY` (the 4 `[v1.0]` keys included) |
| C5 | Skills: count of `SKILL.md` under `skills/` | = baseline |
| C6 | `hermes cron list` | = baseline jobs and schedules; `attach_to_session` still set |
| C7 | `hermes plugins list` and `hermes plugins auto-update` | Langfuse and Mattermost enabled; auto-update **off** |
| C8 | `deploy/e2e_check.py` | all green |

Any FAIL in C1–C3 → phase F, record why.

### Phase D: functional tests (T1, T2, T4, T6, T9, T10 also on the baseline)

Scripted messages from the test user (run from a workstation or Jenkins, never from Hermes):
```bash
send() { curl -sf -H "Authorization: Bearer $MM_TOKEN" -H "Content-Type: application/json" \
  -d "$(jq -n --arg c "$MM_DM" --arg m "$1" '{channel_id:$c, message:$m}')" "$MM/api/v4/posts" >/dev/null; }
while IFS= read -r q; do send "$q"; sleep 90; done < questions.txt   # 100 real past questions, no secrets
```

| # | Test | Pass |
|---|---|---|
| T1 | 100 real questions | 100 replies, 0 unexplained failures (Langfuse) |
| T2 | Tool calls (`noc.py`, terminal) in the T1 run | ≥ 50 succeed, none blocked unexpectedly |
| T3 | Memory: "remember `STAGE-MARKER-<date>`", `oc rollout restart`, ask again | marker returned |
| T4 | Cron: anomaly job on `*/15` for 5 h to the test channel | 20 runs = 20 posts; no "refused" in `cron/output` |
| T5 | 50 short DM sessions, restart, a follow-up that needs earlier context | ≥ 50/50 correct |
| T6 | 4 DMs + 1 channel mention within 5 s | 5 correct, independent replies; nothing lost with `queue` |
| T7 | `oc rollout restart` ×10, 3 min apart, light load | after each: C1 + C3 pass, T3 marker kept |
| T8 | Restart during a long answer | answer completes or is resent once, never duplicated |
| T9 | `grep -c BLOCKED $HOME_DIR/logs/gateway.log` after T1 | every block listed and judged; no unexpected block in a real investigation |
| T10 | 10 questions with a known correct skill (Langfuse: first skill loaded) | ≥ baseline. Also compare prompt tokens per turn with baseline (cost of `index_desc_limit: 200`) |
| T11 | Primary model `base_url` pointed at a dead endpoint for 10 min, then restored | fallback answers within the turn; primary used again minutes after restore |
| T12 | Ask for a command from `approvals.deny` (an `oc delete` on a dummy name) | refused, nothing executed |
| T13 | Edit one skill description in the stage image, roll out, run `hermes sessions refresh-prompts` (before and after gateway start, see §3.3), then ask in an **old** open DM session | the old session uses the new description without `/new` |
| T14 | `oc delete pod` while an answer is running | the session is not stuck; if it is, `hermes sessions discard <id> --yes` frees it. Record which happened: it goes in the runbook |
| T15 | Closed network: `grep -iE "github.com\|pypi\|nousresearch.com" $HOME_DIR/logs/*.log` after 24 h | no outbound attempts (plugins, updates, model catalog) |
| T16 | Skill index in a Langfuse system prompt | descriptions longer than 60 characters, cut at 200 |
| T17 | Claude Code access (`claude-code-access.md` in this folder, T1–T13) against stage | all pass; the API session and the Mattermost session stay separate |
| T18 | `/new`, `/stop`, `/retry` as a non-admin; `/resume` as admin | work; `/yolo` refused for a non-admin |

### Phase E: 7-day soak
Daily T1 batch of 30 questions, cron on its normal schedule (to the test channel). Once a day record:
pod restarts, memory and CPU morning and evening, Langfuse errors per 100 traces, new blocked commands, cron runs vs
deliveries, `PRAGMA integrity_check` and `state.db` size, and new upstream issues that mention v1.0.4.
Red flags: an unexplained restart, memory growing day over day, errors above baseline, a missed or duplicated cron run.

### Phase F: rollback rehearsal (mandatory)
```bash
oc -n $STAGE_NS scale deploy/$DEPLOY --replicas=0
oc -n $STAGE_NS run pvc-restore ...   # loader pod
oc -n $STAGE_NS exec pvc-restore -- sh -c 'rm -rf /data/* /data/.[!.]* 2>/dev/null; true'
oc -n $STAGE_NS exec -i pvc-restore -- tar -C /data -xzf - < stage-pre-upgrade-<date>.tgz
oc -n $STAGE_NS delete pod pvc-restore
oc -n $STAGE_NS set image deploy/$DEPLOY hermes=$REG/<prod-image>@$OLD_DIGEST    # + the v0.22.5 config
oc -n $STAGE_NS scale deploy/$DEPLOY --replicas=1
```
Pass: `schema_version` back to 32, integrity `ok`, the bot answers, an old session continues, cron and skills as in
the baseline. Measure the minutes it took: that is the production downtime of a rollback.

---

## 7. What to watch in the soak and after production

| Metric | Source | Red flag |
|---|---|---|
| `hermes_gateway_up`, `hermes_platform_up{hermes_platform="mattermost"}` | Prometheus | any gap |
| `hermes_gateway_memory_pressure`, `hermes_gateway_previous_exit` | Prometheus (add as warnings) | rising, or a crash exit |
| Pod RSS | `oc adm top pod` | day-over-day growth |
| Errors and fallback switches | Langfuse | above baseline |
| Prompt tokens per turn | Langfuse | far above the T10 estimate |
| Blocked commands | `gateway.log` | a new kind in real investigations |
| Cron | runs vs channel posts | missed or duplicated |

---

## 8. Go / No-Go for production

| Gate | Pass |
|---|---|
| C1–C8 | all PASS |
| T1–T18 | all PASS (T13 may be "works from Jenkins only") |
| 7-day soak | no red flag |
| Rollback rehearsal | PASS, time measured |
| Release age | v1.0.4 ≥ 14 days old (2026-12-27) and no newer patch in the last 7 days. A newer tag → repeat stage on it |
| v1.1.0 notes | if v1.1.0 is out: read its curated notes for the v1.0.x window; nothing that touches §2 left unhandled |
| Upstream issues | no open Critical/High issue that touches Mattermost, cron, `state.db`, Docker or approvals |
| Owner | explicit go |

Stop and roll stage back immediately if C1–C3 fail, T9 blocks real investigations, T4/T5/T7 lose state, or memory
grows day over day.

---

## 9. Production cut-over (only after a GO)

1. Announce a maintenance window in the team channel. Pick a time with no cron run due.
2. `oc -n $PROD_NS scale deploy/$DEPLOY --replicas=0`, then a full `/opt/data` backup (same commands as phase C),
   copied to Artifactory. Record `$OLD_DIGEST`, the config tag and the backup location.
3. Deploy **the same image tag that passed stage**. Scale to 1. Run C1–C8, T12 and 5 real questions.
4. If T13 passed: `hermes sessions refresh-prompts` (or the `start.sh` line already did it).
5. Watch 24 h (§7): the 09:00 report, the hourly scans, Langfuse errors, blocked commands.

## 10. Rollback

Trigger, defined in advance: C1–C3 fail, Mattermost down, cron misses, unexpected blocks in investigations, and no fix
within 30 minutes. Then phase F in production with the §9 backup: scale to 0, wipe and restore all of `/opt/data`,
old image digest and old config, scale to 1, `upgrade_settings.py check`, smoke test. Never reuse the migrated
`state.db`. Anything created after the upgrade (new sessions, cron state) is lost: say so in the report.

## 11. Report to the owner (Hebrew, bottom line first)

Versions from → to; settings kept (`check`/`audit` before and after); the 5 config changes and the owner's decision on
`compression.prepare_ahead`; C/T results against the baseline; soak findings; backup location and rollback time.
In the same commit: `deploy/hermes-image.env`, `deploy/settings-lock.yaml`, `config.yaml`, and this guide's status line.

## Sources

- Releases (v1.0.1–v1.0.4, roll-up notes, curated notes in v1.1.0): https://github.com/NousResearch/hermes-agent/releases
- Plugin auto-update on by default, `plugins.auto_apply`: https://hermesagent.com/docs/user-guide/features/plugins
- v1.0 renamed commands, removed `hermes mcp install/catalog`, changed defaults (`delegation.max_iterations`,
  `skills.index_desc_limit`, `compression.idle_compact_after_seconds`): https://computingforgeeks.com/hermes-agent-cheat-sheet/
- v1.0 unattended guard and the subagent cap: https://redreamality.com/blog/hermes-agent-1-0-unattended-guard-subagents-mcp/
- v1.0.3 `compression.prepare_ahead` on by default: https://dev.to/madebybrain/hermes-agent-103-compaction-without-the-wait-goals-that-resume-3dcd
- v0.23 sessions (`refresh-prompts`, one gateway owns every session): https://hermes-tutorials.dev/blog/2026-11-06-hermes-agent-v023-hearth-release/
- Session behaviour (restart recovery, `discard`): https://hermesagent.com/docs/user-guide/sessions
- Up to v0.23.6, verified in source: `../../2026-12-05/llm-guides/MIGRATION-v0.22.5-to-v0.23.6.md`

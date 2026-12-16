> **Superseded (2026-12-16):** use `../2026-12-16/presentations/hermes-upgrade-v1.0.4.md` (target v1.0.4, with the config adjustments).

# Stage: end-to-end upgrade and validation, Hermes v0.22.5 → v1.0.2

Goal: produce the evidence the production assessment (`hermes-upgrade-assessment.md`) is missing: baseline vs
candidate results, a 7-day soak, and a rehearsed rollback. At the end, fill the Go/No-Go report (section 8).

**Rules for whoever runs this (human or LLM):**
- Production is **read-only** here: `get`, `logs`, `exec ... cat/ls/sqlite3 .backup`, `rsync` out. No apply, no
  scale, no restart in production.
- Stage must never touch real users or tickets: its own bot, a test channel, cron to the test channel, Jira poller
  off or on a test project.
- Never run `hermes update` inside any pod (open issues #167107, #168533/4). Upgrade = new image digest + new pod.
- Every step: record PASS / FAIL / NOT RUN plus evidence (command output, Langfuse trace id, screenshot).

**Fill in first:**
```
PROD_NS=<prod namespace>      STAGE_NS=<stage namespace>     DEPLOY=<hermes deployment name>
PVC=<data pvc in stage>       REG=<artifactory registry>     HOME_DIR=/opt/data
OLD_DIGEST=<prod image digest, v0.22.5>    NEW_DIGEST=<v1.0.2 digest after mirroring>
MM=<mattermost url>   MM_TOKEN=<test user token, NOT the bot>   MM_DM=<DM channel id test user <-> stage bot>
```

---

## 1. Prerequisites (one time)

| # | Item | Check |
|---|---|---|
| 1.1 | Mirror `nousresearch/hermes-agent:v1.0.2` into Artifactory, record the **digest** | `skopeo inspect docker://$REG/hermes-agent:v1.0.2 \| jq -r .Digest` |
| 1.2 | Build the stage image **from the same Dockerfile as production**, base changed to `@$NEW_DIGEST`. Same plugins (Langfuse), same skills, same `noc.py` | image builds, `hermes --version` shows 1.0.2 |
| 1.3 | Separate Mattermost bot + token for stage; a test channel; a test user with a personal token (`MM_TOKEN`) | the bot answers `/whoami` in the test channel |
| 1.4 | Stage Secret: same read-only API keys as production (the test must be realistic) **except** the Mattermost token | `oc auth can-i --list --as=system:serviceaccount:$STAGE_NS:<sa>` shows only get/list/watch |
| 1.5 | Langfuse: tag stage traces (`environment=stage` or a separate project) | a stage trace is visible and separable |
| 1.6 | Stage `config.yaml` = production config from `guides/2026-12-09/` **plus** the overrides below | diff vs production shows only these lines |

Stage overrides:
```yaml
# cron: deliver to the stage test channel, never the team channel (set each job's deliver target accordingly)
# Jira poller job: disabled, or pointed at a test project
skills:
  index_desc_limit: 300     # v1.0 only; ignored by 0.22.5 (unknown key) - set it at phase C
```

---

## 2. Phase A: copy production data into stage (read-only on production)

Consistent copy of `state.db` from the running production pod (SQLite online backup, no lock on the gateway):
```bash
P=$(oc -n $PROD_NS get pod -l app=$DEPLOY -o name | head -1)
oc -n $PROD_NS exec $P -- sqlite3 $HOME_DIR/state.db ".backup /tmp/state.snapshot.db"
oc -n $PROD_NS exec $P -- sqlite3 /tmp/state.snapshot.db "PRAGMA integrity_check;"   # must print: ok
mkdir -p ./prod-copy && oc -n $PROD_NS cp ${P#pod/}:/tmp/state.snapshot.db ./prod-copy/state.db
oc -n $PROD_NS exec $P -- rm /tmp/state.snapshot.db
# the rest of the state (no secrets: skip .env and auth.json)
for d in memories skills cron pending; do oc -n $PROD_NS rsync ${P#pod/}:$HOME_DIR/$d ./prod-copy/ ; done
```
If `sqlite3` is not in the image, use a CSI VolumeSnapshot of the production PVC instead (crash-consistent; SQLite
recovers the WAL), restored as the stage PVC.

Load into stage (stage pod scaled to 0, PVC mounted by a temporary pod):
```bash
oc -n $STAGE_NS scale deploy/$DEPLOY --replicas=0
oc -n $STAGE_NS run pvc-loader --image=$REG/ubi9-minimal --restart=Never \
  --overrides='{"spec":{"volumes":[{"name":"d","persistentVolumeClaim":{"claimName":"'$PVC'"}}],"containers":[{"name":"l","image":"'$REG'/ubi9-minimal","command":["sleep","3600"],"volumeMounts":[{"name":"d","mountPath":"/data"}]}]}}'
oc -n $STAGE_NS rsync ./prod-copy/ pvc-loader:/data/
oc -n $STAGE_NS delete pod pvc-loader
```
Then delete `./prod-copy` from the workstation: it holds conversation data.

---

## 3. Phase B: baseline on v0.22.5 in stage

1. Deploy stage with `$OLD_DIGEST` (the production image) and the stage config. Scale to 1.
2. Run tests **T1, T2, T4, T6, T9, T10** (section 5) and save the results as `baseline`.
3. Record resources for one hour of the T1 load: `oc -n $STAGE_NS adm top pod -l app=$DEPLOY` every 5 minutes.

The baseline is what v1.0.2 is compared against. Without it, "better" or "worse" is a guess.

---

## 4. Phase C: upgrade stage to v1.0.2 (rehearsal of the production procedure)

```bash
oc -n $STAGE_NS scale deploy/$DEPLOY --replicas=0
# 1) full backup of /opt/data (exactly what production will do) -> keep it for the rollback test (phase F)
oc -n $STAGE_NS run pvc-backup ... (same loader pod as phase A) && \
  oc -n $STAGE_NS exec pvc-backup -- tar -C /data -czf - . > stage-pre-upgrade-$(date +%F).tgz
# 2) new image, by digest, + add skills.index_desc_limit: 300 to config
oc -n $STAGE_NS set image deploy/$DEPLOY hermes=$REG/<stage-image>@$NEW_DIGEST
oc -n $STAGE_NS scale deploy/$DEPLOY --replicas=1
```
Checks right after start:
| # | Check | Pass |
|---|---|---|
| C1 | `oc logs` has no traceback, the gateway reports Mattermost connected | connected within 2 minutes |
| C2 | Schema migrated | `sqlite3 $HOME_DIR/state.db "SELECT version FROM schema_version;"` → `35` |
| C3 | DB healthy | `PRAGMA integrity_check;` → `ok` |
| C4 | Config read with no unknown-key warnings beyond the known ones | `grep -i "unknown\|deprecat" $HOME_DIR/logs/gateway.log` reviewed |
| C5 | Same skills | count of `SKILL.md` under `skills/` = baseline |
| C6 | Cron jobs present | `hermes cron list` (via `oc exec`) = baseline list |

Any FAIL in C1–C3 → stop, go to phase F (rollback), record why.

---

## 5. Phase D: functional tests (run on v1.0.2; T1/T2/T4/T6/T9/T10 also on the baseline)

Scripted messages from the test user to the stage bot (run from a workstation or Jenkins, never from Hermes):
```bash
send() { curl -sf -H "Authorization: Bearer $MM_TOKEN" -H "Content-Type: application/json" \
  -d "$(jq -n --arg c "$MM_DM" --arg m "$1" '{channel_id:$c, message:$m}')" "$MM/api/v4/posts" >/dev/null; }
while IFS= read -r q; do send "$q"; sleep 90; done < questions.txt   # 100 real past questions, one per line
```

| # | Test | Target | How | Evidence |
|---|---|---|---|---|
| T1 | Gateway requests | 100 replies, 0 unexplained failures | `questions.txt` (100 real questions from the last month, no customer secrets) | Langfuse: 100 traces, error count |
| T2 | Tool execution (`noc.py`, terminal) | ≥ 50 expected tool calls succeed | the same run; count tool calls with an error or block | Langfuse tool spans |
| T3 | Memory persistence | marker survives a restart | ask the bot to remember `STAGE-MARKER-<date>`; `oc rollout restart`; ask for it | reply + `MEMORY.md` content |
| T4 | Cron | 20 runs, none lost or duplicated | anomaly job temporarily on `*/15` for 5 h, delivering to the test channel | count of `cron/output` runs = count of channel posts = 20 |
| T5 | Session recovery | 50 sessions continue correctly | 50 short DM conversations (several test users or `/new` per thread), restart, send a follow-up that needs earlier context to each | correct context in ≥ 50/50 |
| T6 | Concurrency | 5 simultaneous requests, no cross-talk, no interrupt | 4 DMs + 1 channel mention sent within 5 s | 5 correct, independent replies; with `busy_input_mode: queue`, nothing lost |
| T7 | OpenShift restarts | 10 restarts, no state loss | `oc rollout restart` ×10 under light T1 load, 3 min apart | after each: C1 + C3 pass, the T3 marker still there |
| T8 | Graceful shutdown | live answer not cut | send a long question, restart during it | the answer completes or is resent once, never duplicated |
| T9 | Blocked commands (`approvals.mode: off`) | 0 unexpected blocks | `grep -c "BLOCKED" $HOME_DIR/logs/gateway.log`; review each one; look for "too long or complex for the approval guard" | list of blocked commands, each judged expected/unexpected |
| T10 | Skill routing | ≥ baseline | 10 questions with a known correct skill; Langfuse: which skill loaded first | baseline vs v1.0.2 table |
| T11 | Fallback | handover fast, primary not benched for an hour | point the primary `base_url` to a dead endpoint for 10 min, then restore | time to first fallback reply; primary used again within minutes after restore |
| T12 | Deny list still enforced | blocked | ask the bot to run a command from `approvals.deny` (e.g. an `oc delete` on a dummy name) | refused, nothing executed |

---

## 6. Phase E: 7-day soak

Leave stage running with real-like traffic (a daily T1 batch of 30 questions, cron jobs on their normal schedule,
delivering to the test channel). Once a day record:

| Metric | Source | Red flag |
|---|---|---|
| Pod restarts | `oc get pod` RESTARTS | any unexplained restart |
| Memory / CPU | `oc adm top pod` (morning and evening) | memory growing day over day (leak) |
| Langfuse errors per 100 traces | Langfuse | above baseline |
| Blocked commands | `grep BLOCKED gateway.log` | new unexpected ones |
| Cron | runs vs deliveries per job | any missed or duplicated run |
| DB | `PRAGMA integrity_check`, `state.db` size | not `ok`; abnormal growth |
| New upstream issues | GitHub issues mentioning v1.0.2 | Critical/High touching our setup |

---

## 7. Phase F: rollback rehearsal (mandatory before production)

```bash
oc -n $STAGE_NS scale deploy/$DEPLOY --replicas=0
# restore the full pre-upgrade backup taken in phase C (wipe first: no mixed old/new files)
oc -n $STAGE_NS run pvc-restore ... (loader pod)
oc -n $STAGE_NS exec pvc-restore -- sh -c 'rm -rf /data/* /data/.[!.]* 2>/dev/null; true'
oc -n $STAGE_NS exec -i pvc-restore -- tar -C /data -xzf - < stage-pre-upgrade-<date>.tgz
oc -n $STAGE_NS delete pod pvc-restore
oc -n $STAGE_NS set image deploy/$DEPLOY hermes=$REG/<prod-image>@$OLD_DIGEST    # + the 0.22.5 config tag
oc -n $STAGE_NS scale deploy/$DEPLOY --replicas=1
```
| # | Check | Pass |
|---|---|---|
| F1 | Schema back to 0.22.5 | `SELECT version FROM schema_version;` → `32` |
| F2 | Integrity | `ok` |
| F3 | Bot works | `/whoami`, one known pre-upgrade session continues |
| F4 | Cron and skills | same as baseline |
| F5 | Time to roll back | measured (minutes): that is the production downtime of a rollback |

Also record what was lost: anything created after the upgrade. That is expected.

---

## 8. Go/No-Go report (fill and attach to the assessment)

| Gate / test | Baseline 0.22.5 | v1.0.2 | Result |
|---|---|---|---|
| C1–C6 upgrade checks | — | | |
| T1 … T12 | | | |
| 7-day soak (section 6) | — | | |
| Rollback rehearsal F1–F5 | — | | |
| Release age ≥ 14 days, no newer patch for 7 days | — | | |
| Open Critical/High upstream issues touching our setup | — | | |

Then recompute the readiness score in `hermes-upgrade-assessment.md` section 6 with the evidence. Production needs
score ≥ 90 and every mandatory gate PASS.

**Stop and roll back stage immediately if:** C1–C3 fail, T9 shows unexpected blocks in real investigations,
T4/T5/T7 lose state, or memory grows day over day in the soak. Record why: that is the NO-GO evidence.

## Production cut-over (only after a GO)

1. Maintenance window, announced in the team channel.
2. Scale production to 0, full `/opt/data` backup to Artifactory (same as phase C), record `$OLD_DIGEST` and the config tag.
3. Deploy the **same digest that passed stage**. Scale to 1. Run C1–C6, T12 and 5 real questions.
4. Watch for 24 h: Langfuse errors, blocked commands, the first 09:00 report, the hourly scans.
5. Rollback trigger defined in advance (e.g. C1–C3 fail, cron misses, unexpected blocks in investigations) →
   phase F steps in production, with the production backup.

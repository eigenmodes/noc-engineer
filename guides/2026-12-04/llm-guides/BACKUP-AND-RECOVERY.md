# Backup and recovery: if the system crashes tomorrow

Guide for the implementing LLM, to run in the work repo and cluster.
Goal: after a total loss (pod, PVC, namespace or cluster), Rafiki comes back with the same behaviour, the same
settings and no duplicate posts. Then we know what we lost and how long it took.

**Production rules:**
- Steps 1–3 are read-only.
- Steps 4–5 add a backup job; it is low risk and removed in one command.
- Step 6 runs on staging only.
- One change at a time, and the owner approves each step.

---

## 0. The principle: two kinds of data, two homes

| Kind | Examples | Home | Why |
|---|---|---|---|
| **A. Rebuild material** | code, config, prompts, skills, cron specs, deploy, alerts | **git** (+ the pinned image) | Reviewed, versioned, small |
| **B. Runtime state** | conversations, cron run state, dedupe state, memory | **backup storage**, or a separate private git repo (§4 option 3), never the code repo | Holds customer content, changes every minute, binary (SQLite); git history would keep it forever |
| **C. Secrets** | tokens, passwords | **secret manager / vault**, outside the cluster | Must survive the cluster; never in git |
| **D. Disposable** | cache, logs, locks | nowhere | Rebuilt on start |

A "sync everything to git" is wrong for B and C. The check below verifies that the existing sync covers A
completely, and that it does **not** carry B or C into git.

## 1. Inventory: what lives where (verified)

`HERMES_HOME=/data/hermes` sits on the PVC `hermes-noc-home`. `start.sh` deletes and re-copies five paths from the image
on every start: `SOUL.md`, `config.yaml`, `distribution.yaml`, `skills/`, `scripts/`. Everything else on the PVC
survives restarts.

| Path (under HERMES_HOME) | Kind | If lost |
|---|---|---|
| `SOUL.md`, `config.yaml`, `distribution.yaml`, `skills/`, `scripts/` | A, from the image | Nothing: restored on start |
| `skills/.curator_ledger.jsonl` | B, small | Skill-change history and rollback. It is already wiped on every restart, because it lives inside `skills/` |
| `state.db` (+ `-wal`, `-shm`), `sessions/` | B | All conversation history. The bot still works |
| `cron/` (Hermes `jobs.json` + run output) | B | `start.sh` re-creates the jobs from `/opt/noc-engineer/cron/*.json`. Run output is lost, so "explain this morning's summary" cannot find it |
| `data/noc/jira_seen.json` | **B, critical** | **The Jira poller re-investigates every open Meteor ticket and comments again.** The comment dedupe marker includes `investigation_id`, which is new on each run, so it will not catch the duplicate. See §7 |
| `data/noc/grafana_seen.json` | B | Currently firing alerts are posted again once |
| `data/noc/anomaly_state.json` | B | Cooldown resets, so active anomalies are re-posted once |
| `data/noc/error_gate.json` | B | Error throttling resets. Minor |
| `data/noc/anomalies.jsonl`, `anomaly_runs.jsonl`, `audit.jsonl` | B | The daily-summary history and the Jira write audit trail |
| `memories/`, `pending/` | B | Memory and staged writes (empty if memory is off) |
| `plugins/` (Langfuse) | A, reinstalled | `start.sh` reinstalls it when the keys are set. It needs `LANGFUSE_PLUGIN_SOURCE` reachable |
| `.env`, `auth.json` | C | Must not exist on the PVC. Secrets come from the k8s Secret as env (check this) |
| `logs/`, `cache/`, `gateway_state.json`, `checkpoints/` | D | Nothing |

Outside the PVC:

| Item | Kind | Home |
|---|---|---|
| The repo: `SOUL.md`, `config.yaml`, `distribution.yaml`, `skills/`, `scripts/`, `cron/*.json`, `deploy/*` (Dockerfile, k8s.yaml, start.sh, cron_settings.py, settings-lock.yaml, hermes-image.env, monitoring.yaml, grafana/, langfuse/), `evals/` (without real cases), `tests/` | A | git |
| The Hermes image `nousresearch/hermes-agent:<pinned>` and our built image | A | the registry. Check that an internal mirror holds both tags |
| The k8s Secret values (Mattermost, model, Jira, Grafana, ECK, Kafka, Keysight, NetClass, King, Langfuse tokens) | C | the vault / secret manager. **Check that every key in `distribution.yaml` `env_requires` has a source outside the cluster** |
| `evals/cases.yaml` (real cases) | B-sensitive | backup storage, not git |
| Langfuse's own DB | separate system | the Langfuse/DB owner's backup (note it, out of scope) |

## 2. Check the existing sync (read-only)

1. **Find it.** It might be a CI job, a git hook, a CronJob or a script. Record what triggers it, the source and the
   destination repo/branch, and how often it runs.
2. **Coverage of A.** For every kind-A path in §1, write "in git: yes/no". Then compare the content of the running pod
   with git:
   ```sh
   kubectl exec deploy/hermes-noc -- sh -c 'cd /data/hermes && sha256sum SOUL.md config.yaml distribution.yaml && find skills scripts -type f ! -name ".*" -exec sha256sum {} +' > /tmp/pod.sha
   (cd <repo> && sha256sum SOUL.md config.yaml distribution.yaml && find skills scripts -type f ! -name ".*" -exec sha256sum {} +) > /tmp/git.sha
   diff <(sort -k2 /tmp/pod.sha) <(sort -k2 /tmp/git.sha)
   ```
   Any difference means the pod runs something that is not in git, so a rebuild would lose it. List each one for the owner.
   Do not "fix" by copying from the pod: the owner decides which side is right.
3. **Cron drift.** `hermes cron list` in the pod vs `cron/*.json` in git. A job that exists only in the pod is lost on rebuild.
4. **Leak check (Blocker if found).** Search the sync destination repo, **including its history**, for state and secrets:
   ```sh
   git log --all --name-only --format= | sort -u | grep -E 'state\.db|sessions/|memories/|data/noc|\.env$|auth\.json|cases\.yaml'
   git log --all -p | grep -nE '(token|password|secret|api[_-]?key)\s*[:=]\s*[^$<{ ]{8,}' | head
   ```
   If the sync pushes runtime data or secrets into git, stop and report it. Removing them from history is an owner
   decision (rotate the secrets first).
5. **Secrets source.** For each `env_requires` key, record where the value lives outside the cluster. A key that exists
   only in the k8s Secret is lost with the cluster.

**Output:** `backup/SYNC-AUDIT.md` with one table: path, kind, in git?, pod = git?, notes.

## 3. Close the gaps in git (kind A only)

For each "in git: no" or "pod ≠ git" from step 2, the owner picks the correct version. Then commit it through the normal
review. Nothing of kind B, C or D goes to git. Add to `.gitignore`: `state.db*`, `sessions/`, `memories/`, `data/`,
`.env`, `auth.json`, `evals/cases.yaml`.

## 4. Back up runtime state (kind B), outside git

Pick the first option that the cluster supports:

**Option 1: VolumeSnapshot (preferred, zero impact on the pod).** If the PVC's StorageClass has a CSI snapshot class,
take a nightly `VolumeSnapshot` of `hermes-noc-home` (via the platform's scheduler, or a CronJob with
`kubectl create -f snapshot.yaml`). Keep 7 daily and 4 weekly snapshots.

**Option 2: nightly backup through `kubectl exec`.** Do not use a CronJob that mounts the PVC: a RWO PVC usually cannot
be attached to a second pod. Run it from a CI job or a CronJob with a service account limited to `pods/exec` on this
deployment:
```sh
kubectl exec deploy/hermes-noc -- python3 - <<'EOF'
import sqlite3, tarfile, datetime, pathlib
home = pathlib.Path("/data/hermes"); out = pathlib.Path("/data/backups"); out.mkdir(exist_ok=True)
ts = datetime.datetime.now().strftime("%Y%m%d-%H%M")
src = sqlite3.connect(home / "state.db"); dst = sqlite3.connect(out / f"state-{ts}.db")
src.backup(dst); dst.close(); src.close()          # consistent online copy; safe while the gateway runs (WAL)
with tarfile.open(out / f"runtime-{ts}.tar.gz", "w:gz") as t:
    t.add(out / f"state-{ts}.db", arcname="state.db")
    for p in ["sessions", "cron", "data/noc", "memories", "pending", "skills/.curator_ledger.jsonl"]:
        if (home / p).exists(): t.add(home / p, arcname=p)
(out / f"state-{ts}.db").unlink()
print(out / f"runtime-{ts}.tar.gz")
EOF
kubectl cp hermes-noc-<pod>:/data/backups/runtime-<ts>.tar.gz ./runtime-<ts>.tar.gz   # then upload to backup storage
kubectl exec deploy/hermes-noc -- sh -c 'ls -1t /data/backups/runtime-*.tar.gz | tail -n +3 | xargs -r rm'   # keep 2 locally
```

**Option 3: a private git repo (owner's choice; use this design only).** The owner wants runtime state in git too.
Do it with these constraints, each for a stated reason:

| Constraint | Why |
|---|---|
| A **separate private repo** (e.g. `noc-engineer-state`). Access: the owner and team leads only. **Never the code repo** | The archive holds every customer conversation; whoever can read the repo reads them all |
| **No history growth:** one branch per weekday (`mon`..`sun`), each a single orphan commit, **force-pushed**. That gives 7 days of retention, and the size stays bounded | A SQLite file changes on every message. Normal commits would keep a full copy each day forever (GBs), and a leaked conversation could never be removed without rewriting history |
| **A consistent copy:** `sqlite3 backup()` as in option 2. Never `cp state.db` | Copying a live WAL database can produce a corrupt file |
| **Run once a day at a quiet hour, from CI or a CronJob outside the pod.** Never from the Hermes pod, and not on every code push | The bot must not hold push credentials to any repo. Code pushes are kind A; tying state to them adds load at random times |
| **Size check first:** `du -sh state.db sessions`. Any file over 50 MB → split the archive (`split -b 45m`) or use Git LFS | GitHub rejects files over 100 MB; large pushes are slow |
| Contents: the option-2 archive (`state.db` + `sessions`, `cron`, `data/noc`, `memories`, `pending`, ledger) | Same set as option 2 |

Flow (CI job, nightly):
1. Run the option-2 `kubectl exec` script.
2. `kubectl cp` the archive out.
3. `git checkout --orphan $(date +%a | tr A-Z a-z)`.
4. Add the archive and commit.
5. `git push -f origin <day>`.
6. Delete the local copy.

The CI credentials are a deploy key with write access to that repo only.

**Restore:** fetch the needed weekday branch, then extract it as in §5.

**For any option:**
- Run it at a quiet hour (not 09:00, when the daily summary runs).
- The destination is access-controlled storage (S3/NFS/the backup system), because it holds customer conversations.
- Retention: 7 daily, 4 weekly.
- Alert if the newest backup is older than 36 h.
- **Hat check:**
  - It can break: disk space on the PVC (option 2 keeps only 2 archives; check `df` first).
  - We notice: the job's exit code plus the age alert.
  - Rollback: delete the CronJob.
  - Cost: minutes of IO per night.

## 5. Restore runbook (`backup/RESTORE.md`)

| Scenario | Action | Expected loss |
|---|---|---|
| Pod crash | Nothing; k8s restarts it | the turn in flight |
| Bad change | Revert the commit, rebuild, deploy (pinned image) | none |
| PVC lost | New PVC → restore the latest backup into `/data/hermes` **before** the gateway starts (scale to 0, run a restore pod, scale to 1) → deploy | since the last backup |
| Cluster/namespace lost | New namespace → Secret from the vault → PVC + restore → `k8s.yaml` from git → image from the registry mirror | since the last backup |
| No backup at all | Deploy from git, then follow §7 **before** the pollers run | all history; risk of duplicate posts |

After every restore:
- run `deploy/e2e_check.py`;
- `hermes sessions list` shows the old sessions;
- `hermes cron list` matches git;
- `upgrade_settings.py audit` shows 0 FAIL;
- one DM question and one channel question are answered.

## 6. Restore drill (staging, once, then every quarter)

1. Take a backup from production, as in step 4.
2. In a staging namespace, with a test bot, restore and deploy.
3. Measure the time to the first correct answer. That is the real RTO. Record it in `backup/RESTORE.md`.
4. Note every manual step that was missing from the runbook, and add it.

A backup that was never restored is not a backup.

## 7. Prevent duplicate posts after state loss (small code fix, separate item)

Today, losing `jira_seen.json` makes the poller comment again on every open Meteor ticket. The comment marker is
`[noc-engineer:<fingerprint>:<investigation_id>]`, and `investigation_id` is new on each run.

**Fix:**
- In `noc.py jira-comment`, treat an existing comment carrying the same `fingerprint` as a duplicate, whatever its
  `investigation_id` (match the prefix `[noc-engineer:<fingerprint>:`).
- Tests:
  - same fingerprint with a different investigation id → not posted;
  - a different fingerprint → posted.

Until it ships, the runbook's "no backup" path must do this **before** the Jira poller starts: seed `jira_seen.json`
with the currently open Meteor tickets (`noc.py jira-search` with the poller's JQL), so they count as seen.

Same idea for Grafana: seed `grafana_seen.json` with the currently firing alerts. Without it, they are posted once
more. Annoying, not harmful.

## Done means
- `backup/SYNC-AUDIT.md` is complete:
  - every kind-A path is in git, and pod = git;
  - no state or secrets are in git or its history (or the owner has decided what to do about them);
  - every secret has a source outside the cluster.
- A nightly backup runs, has an age alert, and has been restored once on staging, with the measured RTO recorded.
- The §7 fix is merged, or the seeding step is in the runbook.

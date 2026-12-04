# Enable `sessions.auto_prune`: stop `state.db` from growing forever

Guide for the implementing LLM. This is one production item: run the before-check, make the change, run the
after-check, then wait for the owner's approval. Run `deploy/upgrade_settings.py audit` before and after.

Facts verified in the Hermes **v0.22.5** source (`hermes_cli/config_defaults.py` → `sessions`,
`hermes_state_maintenance.py`, `hermes_cli/sessions_cmd.py`). Re-check them on the deployed version.

## What it does

| Key | Default | Meaning |
|---|---|---|
| `sessions.auto_prune` | `false` | When on, ENDED sessions inactive for `retention_days` are deleted |
| `sessions.retention_days` | `90` | How many days of inactive history to keep |
| `sessions.min_interval_hours` | `24` | Maintenance runs at most once per this interval, at gateway/cron startup |
| `sessions.vacuum_after_prune` | `true` | Reclaims disk space after a prune (SQLite does not on DELETE) |
| `sessions.min_vacuum_interval_days` | `30` | At most one VACUUM per 30 days |

Never deleted: open sessions, sessions in the middle of a turn, and **pinned** sessions (`hermes sessions pin <id>`).
Deleting is **not reversible**. Only a backup brings history back.

## Five hats

| Hat | |
|---|---|
| Protects | `state.db` and its search index grow without bound, which slows `/resume`, search and inserts, and eventually fills the 10Gi PVC |
| Can break | 1. History older than the retention is gone, including sessions that a Jira comment links to and sessions that the evals were built from. 2. **VACUUM blocks writes** while it runs, for seconds per 100 MB, and only at startup. 3. **VACUUM needs free disk space about the size of `state.db`.** Without it, VACUUM fails |
| Notice | Gateway log at startup (the prune and VACUUM lines). `du -sh state.db` before and after. `hermes sessions list` still shows recent sessions |
| Rollback | `sessions.auto_prune: false` and a restart stop future deletions. Deleted rows come back only from the backup taken in step 4 |
| Cost | One config key. The first run may delete a lot at once |

## Steps

### 1. Before: measure (read-only)
```sh
kubectl exec deploy/hermes-noc -- sh -c 'cd /data/hermes && du -sh state.db* && df -h /data && hermes sessions list --limit 5'
```
Record:
- the size of `state.db` (with `-wal`);
- free space on `/data`;
- the count and age of the oldest sessions.

**Stop if** free space is less than 1.5× the size of `state.db`, and report it to the owner. VACUUM would fail.

### 2. See what the first run would delete (read-only)
`hermes sessions prune --older-than <retention_days>` prints a preview and asks for confirmation. Answer **no**.
Record how many sessions it would delete, and from which dates. Check the flags first with
`hermes sessions prune --help`. Never pass `--force`.

### 3. Keep what matters (owner decision)
- **Retention:** keep the default of 90 days unless the owner picks another. Jira comments link to session ids,
  so the retention should cover the time Meteor tickets stay open.
- **Evals:** if the eval set (`EVALS-FROM-SESSIONS.md`) still needs older sessions, export them first with
  `hermes sessions export`, then store the export outside git, like `evals/cases.yaml`.
- **Pin** any session that must stay longer: `hermes sessions pin <id>`.

### 4. Backup
Right before the first run, take a consistent copy of the DB and keep it outside the pod:
`sqlite3 "$HERMES_HOME/state.db" ".backup /tmp/state-before-prune.db"`, then copy it out (`oc cp`).
Do not rely on a plain `cp` of `state.db` while Hermes runs. This copy is the only undo.

### 5. Change
```yaml
sessions:
  auto_prune: true
  retention_days: 90        # owner decision
```
Add the same two keys to `deploy/settings-lock.yaml` (done in this repo; check that they match).
Deploy in a **quiet window** (not around 09:00), as one item with its own restart. The first prune runs at
startup. If it frees more than 25% of the file, the VACUUM runs on a later startup (at most once per 30 days)
and briefly blocks writes. Plan that restart in a quiet window too.

### 6. After
- `du -sh state.db*`: smaller after the VACUUM, or the same size with free pages inside.
- `hermes sessions list`: recent sessions are all there. One DM question and one channel question are answered.
- The gateway log shows the prune line and no errors.
- `audit` shows 0 FAIL.

Record the before/after numbers in `PRODUCTION-STATUS.md`.

## Done means
- Auto-prune is on, with the retention the owner chose.
- The backup was taken before the first run.
- The before/after numbers are recorded.
- No complaint or error in the 24 h after.

# Skills management: Hermes must not change our skills unseen

Guide for the implementing LLM. Work one item at a time: before-check, then change, then after-check, then wait
for the owner's approval. Facts verified in the Hermes **v0.22.5** source. Re-check them on the deployed version.

## Bottom line

By default, Hermes can edit our skills **while it runs**, and the edit takes effect at once for every user:
- `skill_manage` edits skills, and `skills.write_approval` is `false` by default.
- `write_file` and `terminal` can also write the files directly.

A restart undoes the edit only if the image runs our `start.sh`, which deletes `$HERMES_HOME/skills` and copies
it from the image. Hermes also adds about 58 bundled skills of its own at every gateway start
(`gateway/run_bootstrap.py` → `sync_skills()`).

**Recommended, in order:**
1. **S1** – measure.
2. **S2** – `skills.write_approval: true`.
3. **S3** – make sure the startup sync is in the image.
4. **S4** (optional) – drop the bundled skills.

Keeping skills that Hermes learned (S5) only if S1 shows any worth keeping.

## Facts

| What | Where | Default |
|---|---|---|
| Hermes edits or creates skills | `skill_manage` tool (`skills` toolset; cannot be removed alone, it shares the toolset with `skill_view`) | allowed |
| Approval before an edit applies | `skills.write_approval` → staged: `/skills pending`, `/skills diff <id>`, `/skills approve <id>`, `/skills reject <id>` | `false` |
| History of every skill change | `skills.ledger` → `hermes curator ledger`, `hermes curator rollback <id>` (the file lives in `skills/`, so a restart sync wipes it) | `true` |
| Bundled Hermes skills | copied into `$HERMES_HOME/skills` at gateway start; the marker file `$HERMES_HOME/.no-bundled-skills` limits this to `hermes-agent` | on |
| Where newly learned skills go | `skills.create_dir` (empty = inside `skills/`) | empty |
| Other skill sources | `skills.external_dirs`, `skills.trusted_project_dirs` | empty |
| Restore on restart | our `deploy/start.sh`: `rm -rf $HERMES_HOME/skills` + copy from `/opt/noc-engineer/skills` | only if the image uses it |

`write_approval` covers `skill_manage` only. A direct `write_file` or `terminal` write is not staged. S3 is the backstop
for that, and `AGENT-PROTECTION.md` C2 explains why the `file` toolset stays for now.

## S1. Measure (read-only)
```sh
kubectl cp deploy/check_skills.py <pod>:/tmp/
kubectl exec <pod> -- python3 /tmp/check_skills.py --git <path to our skills in the pod or a copy>
```
Record the counts per origin: `git`, `MODIFIED`, `bundled`, `agent`, `hub`, `unknown`. Also record whether
`start.sh` was found.
- `MODIFIED`: show the owner a diff of each one (pod vs git). **The owner decides**: promote it to git through
  review, or drop it. Do this before any restart, because a restart with the sync wipes it.
- `agent` / `unknown`: list them for the owner (input to S5).

## S2. Edits wait for approval

| Hat | |
|---|---|
| Protects | No `skill_manage` change reaches users before a person approves it |
| Can break | Nothing in the answers. Edits Hermes proposes just wait |
| Notice | `/skills pending` shows the staged edits |
| Rollback | `skills.write_approval: false`, then restart |
| Cost | Someone looks at `/skills pending` once a week |

```yaml
skills:
  write_approval: true
```
Only team leads may approve. This needs slash gating (`AGENT-PROTECTION.md` C1); without it, any user can run
`/skills approve`.

- **Test:** in chat, ask "add a step to the anomaly-scan skill". The edit is staged, the file on disk is unchanged,
  and `/skills reject` removes it.

## S3. The startup sync is in the image

| Hat | |
|---|---|
| Protects | Any direct write to a skill is undone on restart, and git stays the source |
| Can break | `MODIFIED` skills that were not promoted in S1 are lost on the next restart |
| Notice | After a restart, `check_skills.py` shows 0 `MODIFIED` |
| Rollback | Revert the image |
| Cost | None, if `start.sh` is already in use |

If S1 reported `start.sh` NOT found, the image does not re-copy skills. In that case, add the sync loop from
`deploy/start.sh` (`for p in SOUL.md config.yaml distribution.yaml skills scripts; do rm -rf …; cp -r …; done`) to
the image's entrypoint, as its own item with a restart in a quiet window.

## S4 (optional). Drop the bundled skills

| Hat | |
|---|---|
| Protects | About 58 unrelated skills leave the index the model reads every turn. That means fewer tokens and fewer wrong picks |
| Can break | Any flow that uses a bundled skill |
| Notice | Before the change, search 30 days of Langfuse traces for `skill_view` of skills that are not ours; any hit → stop |
| Rollback | Delete the marker, then restart |
| Cost | One line in `start.sh`: `touch "$HERMES_HOME/.no-bundled-skills"` (before the gateway starts) |

## S5 (only if S1 found useful learned skills). Keep what Hermes learns, under control
```yaml
skills:
  create_dir: /data/hermes/learned-skills   # on the PVC, outside skills/: survives restarts
```
- New learned skills land there and are loaded with ours.
- Edits to our skills stay gated by S2.
- Once a week, the owner reviews `learned-skills/`. What is good gets promoted to git through review; the rest is deleted.
- Add the folder to the backup (`BACKUP-AND-RECOVERY.md`).

The risk to tell the owner: a learned skill is live for all users before anyone has reviewed it.

## Done means
- S1 numbers are recorded, and the owner has decided on every `MODIFIED` skill.
- S2 is on, and its test passes.
- After a restart, `check_skills.py` shows 0 `MODIFIED` and 0 missing.
- S4 and S5 were applied or skipped by the owner's decision.

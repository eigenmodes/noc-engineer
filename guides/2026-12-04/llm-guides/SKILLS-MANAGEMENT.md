# Skills management: Hermes changes a skill only with the owner's approval

Guide for the implementing LLM. Work one item at a time: before-check, then change, then after-check, then wait
for the owner's approval. Facts verified in the Hermes **v0.22.5** source. Re-check them on the deployed version.

## How to run this guide (interactive, with the owner)

Work through it **with the owner, one step at a time**:
1. Before each step, say in one or two Hebrew lines what the step does and what it can break.
2. **Ask for the inputs the step needs** (table below) and wait for the answers. Never guess an ID, a URL or a
   decision. If an answer is missing, stop at that step.
3. Run the step. Show the result: the before/after output or the table.
4. Ask "ממשיכים לשלב הבא?" and wait. Never run two steps in one go.

| Step | Ask the owner for |
|---|---|
| S0 | URL and branch of the snapshot repo; a commit or date he trusts as "good" (optional); access to Langfuse |
| S0/S1 | for each changed or `MODIFIED` skill: keep (promote to git through a PR) or drop |
| S1 | the path of our skills inside the pod, or permission to copy them in |
| S2 | **his Mattermost user ID** (26 chars; Profile → Copy ID); whether anyone else may approve; which slash commands users use today (to keep them for non-admins) |
| S3 | **the approvals channel ID** (channel name → View Info → copy ID), after he creates the channel and adds the bot; confirm the bot may answer there without an @mention |
| S4 | nothing (shows the line after the first run) |
| S5 | whether the image runs our `start.sh` (if S1 did not find it); a quiet window for the restart |
| S6 | drop the bundled skills: yes/no (after the Langfuse check) |
| S7 | keep skills Hermes learns: yes/no |

Every config change needs a restart. Agree the time with the owner before it.

## Bottom line

**Today**, by default:
- Hermes can edit our skills **while it runs**, with `skill_manage`, and the edit is live for every user at once.
- `write_file` and `terminal` can also write the files directly.
- Nobody is notified.
- A restart undoes the edit only if the image runs our `start.sh`.
- The pod → git sync records it in the separate snapshot repo, where it can be compared with the source.

**Target, decided by the owner:**
1. Every skill change waits for approval.
2. Only the owner can approve.
3. Each request appears in a dedicated approvals channel within a minute, and is approved or rejected from there.
4. The daily summary shows how many requests are waiting.
5. Git is the only source of our skills.

**Does the waiting cause harm?** No. A staged change is a file in `$HERMES_HOME/pending/skills/`.
- The tool returns at once, and the turn goes on. The gate "only ever delays a write, never silently refuses it"
  (`tools/write_approval.py`).
- For skills there is no blocking prompt. The skill simply stays as it is until approved.
- Answers are not affected.

Order:
1. S0 and S1 – look, read-only.
2. S2 – approval on, owner-only.
3. S3 – approvals channel.
4. S4 – daily-summary line.
5. S5 – git is the source.

S6 and S7 are optional.

## Facts

| What | Where | Default |
|---|---|---|
| Hermes edits or creates skills | `skill_manage` (in the `skills` toolset with `skill_view`; cannot be removed alone) | allowed |
| Approval gate | `skills.write_approval` → staged in `$HERMES_HOME/pending/skills/<id>.json` (`id`, `action`, `summary`, `origin`, `created_at`, `payload.name`) | `false` |
| Review and decide | chat commands: `/skills pending`, `/skills diff <id>` (truncated at 3,000 chars in chat), `/skills approve <id>` or `all`, `/skills reject <id>` or `all` | — |
| Notification of a staged change | **none**: the "Staged for approval" note goes only to the model in that turn | — |
| Who may run the commands | everyone allowed in chat, unless slash gating is set (`AGENT-PROTECTION.md` C1). Without gating, anyone can also run `/skills approval off` or `/yolo` | everyone |
| History of skill changes | `skills.ledger` → `hermes curator ledger` (the file lives in `skills/`, so a restart sync wipes it) | on |
| Bundled Hermes skills | about 58, copied into `skills/` at every gateway start; the marker `$HERMES_HOME/.no-bundled-skills` limits this to `hermes-agent` | on |

## S0. Did our skills already change? (read-only)

1. **The existing pod → git sync (owner's setup: a SEPARATE snapshot repo).** It copies the pod's state into its
   own repo, not into the source repo the image is built from. That is the right design: each sync commit records
   exactly what ran in the pod, and the source repo stays reviewed. Check:
   - the target really is the separate repo, and **no** job writes pod content into the source repo;
   - access to the snapshot repo is limited (it may hold the DB, that is customer content);
   - it includes `skills/`, `SOUL.md` and `config.yaml`, so changes can be compared.

   Compare the pod with the source:
   ```sh
   # in the source repo
   git remote add pod-snapshot <snapshot-repo-url>    # once
   git fetch pod-snapshot
   git diff main pod-snapshot/<branch> -- skills/ SOUL.md config.yaml      # what runs in the pod but is not in main
   # (if the paths differ in the snapshot repo, check both out and use: diff -ru <source>/skills <snapshot>/skills)
   ```
   History of pod changes: `git log -p -- skills/` **in the snapshot repo**. Each commit is one sync, so a change
   between two commits happened in the pod in that window.
2. **Git history:**
   ```sh
   git log --format='%h %ad %an  %s' --date=short -- skills/      # every change to skills
   git log --format='%an' -- skills/ | sort | uniq -c              # how many per author
   git show <hash> -- skills/                                      # what one commit changed
   ```
   A commit by the sync's user, not a person, came from the pod.
3. **Against a known-good point.** If the owner names a commit or a date he trusts:
   `git diff --stat <good> HEAD -- skills/`, then `git diff <good> HEAD -- skills/`.
4. **What Hermes changed.** Search 30 days of Langfuse traces for `skill_manage` tool calls. Record the date, the
   session, the skill and the action. This survives restarts. Inside the pod, `hermes curator ledger` shows the rest
   (it is partial, because it is wiped on restart).

**Output:** a table for the owner with skill, change, date, by whom (person, sync, or Hermes), and keep or revert.
The owner decides on each row.

## S1. Current state of the pod (read-only)
```sh
kubectl cp deploy/check_skills.py <pod>:/tmp/
kubectl exec <pod> -- python3 /tmp/check_skills.py --git <path to our skills>
```
Record the counts per origin (`git`, `MODIFIED`, `bundled`, `agent`, `hub`, `unknown`), and whether `start.sh`
was found. For each `MODIFIED` skill the owner decides: promote it to git through review, or drop it. Do this
**before** any restart.

## S2. Every change waits, and only the owner approves

| Hat | |
|---|---|
| Protects | No `skill_manage` change is live before the owner approves it |
| Can break | Nothing in the answers. With gating, non-admins lose slash commands that are not in `user_allowed_commands`, so list what people use |
| Notice | `/skills pending`, plus the S3 channel |
| Rollback | `skills.write_approval: false` and remove the gating, then restart |
| Cost | The owner answers requests |

```yaml
skills:
  write_approval: true
platforms:
  mattermost:
    extra:
      allow_admin_from: ["<owner-user-id>"]           # DMs: only the owner runs admin commands
      group_allow_admin_from: ["<owner-user-id>"]     # channels (independent of DMs)
      user_allowed_commands: [new, stop, status]       # what everyone else keeps (check what is in use)
      group_user_allowed_commands: [new, stop, status]
```
The owner's 26-character Mattermost user ID is an **owner input**. Add team leads only if the owner says so.

**Tests:**
- In chat, ask "add a step to the anomaly-scan skill". The change is staged, the file on disk is unchanged, and the
  answer goes on normally.
- A non-owner's `/skills approve <id>`, `/skills approval off` and `/yolo` are refused.
- The owner's `/skills reject <id>` removes the change.

## S3. Approvals channel: see each request within a minute, decide from there

| Hat | |
|---|---|
| Protects | The owner learns about every request at once, not by chance |
| Can break | Nothing. The watcher reads files and posts; it never calls the model |
| Notice | A test request appears in the channel |
| Rollback | `hermes cron remove skill-approvals` (or remove the JSON) and restart |
| Cost | One script run per minute: a directory listing, no tokens |

1. The owner creates a private Mattermost channel (for example "rafiki-approvals"), adds the bot, and gives its
   channel ID. Set `MATTERMOST_APPROVALS_CHANNEL=<id>` in the Secret.
2. Let the bot read commands there without an @mention. Add the channel ID to
   `MATTERMOST_FREE_RESPONSE_CHANNELS` (or `platforms.mattermost.extra.free_response_channels`).
3. The watcher is in this repo:
   - `scripts/skill_approvals_watch.py`;
   - `cron/skill-approvals.json`: every minute, `no_agent: true`, delivering to
     `mattermost:${MATTERMOST_APPROVALS_CHANNEL}`.
   - `start.sh` registers it, expands the variable, passes `--no-agent`, and skips the job while the variable is unset.

   For each **new** file in `pending/skills/`, the watcher posts one message: the skill, the action, the origin, the
   time, the summary, and the ready commands `/skills diff <id>`, `/skills approve <id>` and `/skills reject <id>`.
   It remembers posted ids in `data/noc/skill_pending_seen.json`, so each request is posted once.
4. The owner decides in that channel by typing the command. If Mattermost answers "command not found", start the
   message with a space: ` /skills approve <id>`. Hermes strips the leading space
   (`plugins/platforms/mattermost/adapter.py`).

**Tests:**
- Stage a change, as in S2. Within about a minute the message appears in the channel.
- `/skills diff <id>` there shows the change, and `/skills approve <id>` applies it.
- A second minute posts nothing more.
- Unit tests: `tests/test_skill_approvals.py`.

## S4. Daily summary shows what is waiting

The repo already has this:
- `scripts/anomaly_digest.py` adds `pending_approvals: {skills: N, memory: M}` to the digest;
- the `daily-summary` skill always writes one line: "בקשות ממתינות מ-Hermes: skills N · memory M", plus
  "לאישור: /skills pending" when N > 0.

**Test:** with one staged change, run the daily-summary job once (`hermes cron run daily-summary`, or wait until
09:00). The line shows "skills 1".

## S5. Git is the only source of our skills

| Hat | |
|---|---|
| Protects | A direct `write_file` or `terminal` write (not covered by S2) is undone on restart, and nothing flows pod → git |
| Can break | `MODIFIED` skills that were not promoted in S1 are lost at the next restart |
| Notice | After a restart, `check_skills.py` shows 0 `MODIFIED` |
| Rollback | Revert the image or the sync change |
| Cost | Small |

- If S1 reported `start.sh` NOT found, add the sync loop from `deploy/start.sh`
  (`for p in SOUL.md config.yaml distribution.yaml skills scripts; do rm -rf …; cp -r …; done`) to the image's
  entrypoint, with a restart in a quiet window.
- From S0.1: make sure no job writes pod content into the source repo (the snapshot repo is fine).

## S6 (optional). Drop the bundled skills

About 58 unrelated skills leave the index the model reads every turn. Before you do it, search Langfuse for
`skill_view` of skills that are not ours; any hit → stop. Then add `touch "$HERMES_HOME/.no-bundled-skills"` to
`start.sh` before the gateway starts. Rollback: delete the line and restart.

## S7 (optional, only if S0/S1 found learned skills worth keeping)

Set `skills.create_dir: /data/hermes/learned-skills`. That folder is on the PVC, so it survives restarts. With S2 on,
new skills are staged too and go through the same channel. The owner reviews the folder weekly, promotes the good
ones to git, and deletes the rest. Add the folder to the backup.

## Done means
- The S0 table is reviewed, and the owner decided every row.
- The snapshot repo is confirmed separate from the source repo, with limited access, and the pod-vs-main diff is reviewed.
- S2 is on, and only the owner can approve.
- A test request appears in the approvals channel within about a minute and is approved from there.
- The daily summary shows the pending line.
- After a restart, `check_skills.py` shows 0 `MODIFIED` and 0 missing.

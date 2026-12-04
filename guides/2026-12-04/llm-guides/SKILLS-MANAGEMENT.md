# Self-protecting setup: an interactive guide, step by step with the owner

Guide for the implementing LLM, run in the work repo and cluster. **We start from zero.** There is no audit of past
skill changes; git is the truth from now on.

**End state:**
1. **The project and the DB are saved.** The code is in the source repo. A separate snapshot repo holds the pod's
   state, including the DB.
2. **Every restart starts clean from git.**
3. **Hermes changes a skill only with the owner's approval.** Nobody else can approve.
4. **Each request reaches a dedicated approvals channel within about a minute, with a clear bottom line.** The owner
   approves or rejects it from there.
5. **An approved change reaches git through a PR.** Until then, the daily summary says it will be lost at restart.
6. **The daily summary shows** what is waiting for approval and what is not yet in git.

Hermes facts were verified in the **v0.22.5** source. Re-check them on the deployed version.

## How to run this guide

- **One step at a time.** Before each step, tell the owner in one or two Hebrew lines what the step does and what it can break.
- **Ask for every input the step needs** and wait for the answer. Never guess an ID, a URL, a time or a decision.
  If an answer is missing, stop.
- Run the step, then show the result: the command output or the table.
- Ask "ממשיכים לשלב הבא?" and wait. Never run two steps in one go.
- Every config change needs a restart. Agree the time with the owner first (a quiet hour, not around 09:00).

**Why the waiting is safe:** a staged change is only a file in `$HERMES_HOME/pending/skills/`.
- The tool returns at once, and the conversation goes on. The gate "only ever delays a write, never silently refuses it"
  (`tools/write_approval.py`).
- For skills there is no blocking prompt. The skill stays as it is until the owner approves.

---

## Step 1. The project and the DB are saved

**Ask the owner:**
- the source repo URL and branch;
- the snapshot repo URL;
- how the sync runs (CI, CronJob or script) and how often.

**Check, read-only:**
| Check | How | Pass |
|---|---|---|
| The project is in the source repo | `SOUL.md`, `config.yaml`, `distribution.yaml`, `skills/`, `scripts/`, `cron/`, `deploy/` exist on the branch | all there |
| The snapshot is fresh | latest commit date in the snapshot repo | under 24 h old |
| The DB is in the snapshot | `state.db` (or an archive holding it), plus `data/noc/`, `cron/`, `memories/`, `pending/` | all there |
| The DB copy is consistent | see how the sync copies `state.db` | the SQLite backup API (`sqlite3 … .backup`, or Python `connect().backup()`), **not** `cp` of a live file |
| The source repo stays clean | no job writes pod content into the source repo | none |
| Access | the snapshot repo is private and limited (it holds customer conversations) | yes |

Show the table. Fix a failing row only after the owner approves the fix. For details, see
`BACKUP-AND-RECOVERY.md` §4, option 3.

## Step 2. Every restart starts clean from git

**Ask the owner:** a quiet time for one restart.

**Check:** the image runs our `start.sh`. Its loop `for p in SOUL.md config.yaml distribution.yaml skills scripts; do rm -rf …; cp -r …`
copies these paths from the image (built from git) on every start. Run:
```sh
kubectl cp deploy/check_skills.py <pod>:/tmp/ && kubectl exec <pod> -- python3 /tmp/check_skills.py
```
Expect "startup sync … found". If it is not found, add the loop to the image's entrypoint (one item, reviewed) before you go on.

**Then:** restart at the agreed time. Run `check_skills.py` again and expect 0 `MODIFIED` and 0 missing. Hermes's own
bundled skills (about 58) are reported as `bundled`. That is expected.

## Step 3. Only the owner approves

**Ask the owner:**
- **his Mattermost user ID** (Profile → ⋮ → Copy ID; 26 characters);
- whether anyone else may approve (default: no);
- which slash commands other users run today, so they keep them (default: `new`, `stop`, `status`).

**Change** (in `config.yaml`, through review):
```yaml
skills:
  write_approval: true
platforms:
  mattermost:
    extra:
      allow_admin_from: ["<owner-id>"]
      group_allow_admin_from: ["<owner-id>"]
      user_allowed_commands: [new, stop, status]
      group_user_allowed_commands: [new, stop, status]
```
Without the gating, any allowed user can run `/skills approve`, `/skills approval off` or `/yolo`.

**Restart, then test with the owner:**
- he asks the bot in a DM to "add a step to the anomaly-scan skill";
- the bot keeps answering normally, and `/skills pending` shows one request;
- another user's `/skills approve <id>` is refused;
- the owner runs `/skills reject <id>`.

**Rollback:** set `write_approval: false`, remove the `extra` block, restart.

## Step 4. Approvals channel with a clear bottom line

**Ask the owner** to create a private channel (for example "rafiki-approvals"), add the bot, and give you **the
channel ID** (channel name → View Info → copy ID). Confirm that only he is a member, or that the others are trusted.

**Change:**
- Secret: `MATTERMOST_APPROVALS_CHANNEL=<channel-id>`.
- Let the bot answer there without an @mention: add the ID to `MATTERMOST_FREE_RESPONSE_CHANNELS` (comma-separated).
- The job is already in the repo:
  - `cron/skill-approvals.json` runs every minute;
  - `scripts/skill_approvals_watch.py` finds new staged requests, builds the facts (skill, action, the lines
    removed and added compared with the current file, and the ready commands), and **calls the model only when
    there is a new request**;
  - the job's prompt makes the model write the message.

  `start.sh` registers the job, and skips it while the variable is unset.

**Message format** (Hebrew, one per request):
```
🔔 Hermes מבקש לשנות את ה-skill anomaly-scan
שורה תחתונה: <one sentence: what the agent will do differently after the change>
מה משתנה: • … • …
סיכון: <only if it touches read-only rules, Jira writes, credentials or routing; else "אין חריג">
/skills diff <id>
/skills approve <id>
/skills reject <id>
```

**Restart, then test with the owner:**
- he asks the bot again to change a skill;
- within about 1–2 minutes the message appears in the channel. **Ask him whether the bottom line is clear.** If not,
  adjust the prompt in `cron/skill-approvals.json` and repeat;
- he approves from the channel. If Mattermost says "command not found", he starts the message with a space:
  ` /skills approve <id>` (Hermes strips the leading space);
- the next minute posts nothing new.

**Rollback:** `hermes cron remove skill-approvals` and unset the variable.

## Step 5. An approved change reaches git

Tell the owner: an approved change is live at once, but **the next restart removes it**, because step 2 restores
git. To keep it:
1. Take the change from the snapshot repo's next sync, or from `check_skills.py` (`MODIFIED`).
2. Open a PR to the source repo with exactly that change.
3. After review and merge, the next image carries it.

**Ask the owner** who opens these PRs (him, or the LLM preparing the PR for his review).

## Step 6. The daily summary shows what is open

Already in the repo:
- `scripts/anomaly_digest.py` adds `pending_approvals` (skills and memory) and `skills_changed_not_in_git`.
- The `daily-summary` skill always writes "בקשות ממתינות מ-Hermes: skills N · memory M". When there is something,
  it adds "שונו ב-pod ועדיין לא ב-git (יימחקו ב-restart): <names>".

**Test:** with one pending request and one approved change not yet in git, run the daily summary
(`hermes cron run daily-summary`). Both lines appear.

## Step 7. Final acceptance, with the owner

Run the full scenario once:
1. Ask the bot to change a skill.
2. The message arrives in the approvals channel with a clear bottom line.
3. A non-owner cannot approve.
4. The owner approves, and the change is live.
5. The daily summary shows "not yet in git".
6. A PR is merged.
7. After a restart, `check_skills.py` shows 0 `MODIFIED`.
8. The snapshot repo has today's commit, with the DB.

Record the results in `PRODUCTION-STATUS.md`.

## Optional (ask the owner)

- **Drop Hermes's bundled skills** (about 58 unrelated skills in the model's index every turn). First search 30 days
  of Langfuse traces for `skill_view` of skills that are not ours; any hit → stop. Then add
  `touch "$HERMES_HOME/.no-bundled-skills"` to `start.sh` before the gateway starts.
- **Direct file writes** (`write_file`, `terminal`) are not covered by the approval gate; step 2 undoes them on
  restart. Removing the `file` toolset is a separate item (`../../2026-12-03/llm-guides/AGENT-PROTECTION.md` C2),
  because the Jira flow uses it today.

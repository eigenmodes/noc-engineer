# Self-protecting setup: an interactive guide, step by step with the owner

Guide for the implementing LLM, run in the work repo and cluster. **We start from zero.** There is no audit of past
skill changes; git is the truth from now on.

**End state:**
1. **The project and the DB are saved.** The code is in the source repo. A separate snapshot repo holds the pod's
   state, including the DB.
2. **Every deploy (Jenkins, from the main repo) and every restart starts clean from git.**
3. **Hermes changes a skill only with the owner's approval.** Nobody else can approve.
4. **Each request reaches a dedicated approvals channel within about a minute, with a clear bottom line.** The owner
   approves or rejects it from there.
5. **An approved change is committed to the main repo automatically, by Jenkins.** The main repo is the truth; Jenkins
   redeploys from it. Without the commit, an approved change would vanish at the next deploy.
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

## Step 2. Every deploy and restart starts clean from git

**Ask the owner:** a quiet time for one deploy/restart (Jenkins, as he does today).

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

## Step 5. Approved change → commit to the main repo (Jenkins)

Owner's setup: **the main repo is the truth.** Jenkins deploys from it when the owner changes it. The pod → git sync
only backs up to the separate snapshot repo. So a change Hermes made, even an approved one, lives only in the pod,
and it is wiped at the next deploy unless it is committed to main.

**How it is closed (credentials stay in Jenkins; the bot never gets push rights):**
1. **The owner approves in the channel.**
2. `scripts/skill_approvals_watch.py` (already running every minute) notices that the request left `pending/`.
   - If the skill's content changed, it was **approved**: the script appends `{id, skill, at, hash}` to
     `data/noc/approved_skill_changes.jsonl`.
   - If the content did not change, it was rejected, and nothing is written.
3. **The existing snapshot sync** carries `skills/` and `data/noc/` to the snapshot repo.
4. **A Jenkins job** runs `deploy/promote_approved_skills.py --snapshot <snapshot checkout> --main <main checkout>`.
   - It makes **one commit per approved change** ("Approved skill change <id>: <skill>"), and only under `skills/`.
   - It skips bad names, and it skips a change that was edited again after approval.
   - It records promoted ids in `deploy/promoted_skill_changes.txt`, so each change is committed once.
   - Then Jenkins pushes.

**Ask the owner:**
- **Where the job pushes:** directly to `main` (one approval is enough, his channel approval) or a branch + PR (a
  second look before merge). Default: directly to `main`, with Jenkins's bot user allowed past branch protection
  for `skills/` only.
- **When it runs:** right after each snapshot sync (recommended), or on a schedule.
- **Should this commit trigger a deploy?** The content is already live in the pod, so no deploy is needed. A deploy
  only restarts the pod and cuts conversations in flight. Recommended: mark these commits so Jenkins skips the deploy
  (for example `[skip deploy]` in the message, or a path rule for `deploy/promoted_skill_changes.txt` + `skills/`),
  and let them ship with the next planned deploy.

**Test:**
- First a dry run: `--dry-run` lists what it would commit.
- Then approve one change in the channel. Within one sync cycle, main has one commit for it, and a second run commits nothing.
- Unit tests: `tests/test_skill_approvals.py`.

**Rollback:** disable the Jenkins job. Commits already made are reverted with `git revert`, like any commit.

## Step 6. The daily summary shows what is open

Already in the repo:
- `scripts/anomaly_digest.py` adds `pending_approvals` (skills and memory) and `skills_changed_not_in_git`.
- The `daily-summary` skill always writes "בקשות ממתינות מ-Hermes: skills N · memory M". When there is something,
  it adds "skills ששונו ב-pod ועוד לא נפרסו מ-main: <names>". After the Jenkins commit and the next deploy, the line clears.

**Test:** with one pending request and one approved change not yet deployed, run the daily summary
(`hermes cron run daily-summary`). Both lines appear.

## Step 7. Final acceptance, with the owner

Run the full scenario once:
1. Ask the bot to change a skill.
2. The message arrives in the approvals channel with a clear bottom line.
3. A non-owner cannot approve.
4. The owner approves, and the change is live.
5. The Jenkins job commits it to main once, and the commit names the request id.
6. After the next deploy, `check_skills.py` shows 0 `MODIFIED`, and the change is still there because it came from main.
7. The daily summary no longer lists it.
8. The snapshot repo has today's commit, with the DB.
9. A rejected request leaves no commit.

Record the results in `PRODUCTION-STATUS.md`.

## Optional (ask the owner)

- **Drop Hermes's bundled skills** (about 58 unrelated skills in the model's index every turn). First search 30 days
  of Langfuse traces for `skill_view` of skills that are not ours; any hit → stop. Then add
  `touch "$HERMES_HOME/.no-bundled-skills"` to `start.sh` before the gateway starts.
- **Direct file writes** (`write_file`, `terminal`) are not covered by the approval gate; step 2 undoes them on
  restart. Removing the `file` toolset is a separate item (`../../2026-12-03/llm-guides/AGENT-PROTECTION.md` C2),
  because the Jira flow uses it today.

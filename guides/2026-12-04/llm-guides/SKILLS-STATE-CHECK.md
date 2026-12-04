# Skills state check — bottom line

**For:** the LLM working in the owner's work repo, with read access to the Rafiki pod (OpenShift), the main repo and the sync snapshot repo.
**Goal:** answer 4 questions with ✅/❌ and one action each. Nothing more.
**Time:** ~20 minutes.

## Rules

- **Read-only.** No writes in the pod, no commits, no pushes, no restarts, no Jenkins runs.
- Never print secret values. If you see a token/password anywhere, write only the file path and stop that check.
- If you cannot find something, write "not found" and ask the owner. Do not guess.
- Ask the owner one question at a time when you need information (repo URL, namespace, Jenkins job name).

## Check 1 — Does a deploy overwrite the skills?

1. In the work repo, find the pod entrypoint (`start.sh` or the Dockerfile `CMD`/`ENTRYPOINT`). Find the lines that copy `skills/` into `$HERMES_HOME`. Note: is there an `rm -rf` of the skills dir before the copy?
2. In the pod:
   ```bash
   stat -c '%y' /proc/1                                   # pod start time
   find "$HERMES_HOME/skills" -name SKILL.md -newer /proc/1 # skills changed AFTER the pod started
   find "$HERMES_HOME/skills" -maxdepth 2 -name SKILL.md | sed 's|/SKILL.md||' | sort > /tmp/pod_skills.txt
   ```
   Compare `/tmp/pod_skills.txt` with the `skills/` dirs in the main repo. Ignore Hermes bundled skills (listed in `$HERMES_HOME/skills/.bundled_manifest`).

**Verdict:**
- ✅ Overwritten: `rm -rf` + copy, and no extra skill dirs except bundled ones.
- ⚠️ Partly: copy without `rm -rf` → edits to our skills are overwritten, but skills Hermes **created** stay on the PVC forever. List them.
- ❌ Not overwritten: no copy at start, or the copy skips existing files.

## Check 2 — What does the sync cron back up?

1. Find where the cron is defined: OpenShift `CronJob` (`oc get cronjob -n <ns>`), Hermes cron (`hermes cron list`), crontab, or Jenkins. Write which one.
2. Read the script it runs. Fill this table:

| Item | Answer |
|---|---|
| Schedule | |
| Runs as a script, or as a Hermes agent prompt? | |
| Includes `skills/` | yes/no |
| Includes `memories/` | yes/no |
| Includes `state.db` (how: `sqlite3 .backup` or plain copy?) | |
| Excludes `.env` / secrets | yes/no |
| Destination repo + branch | |
| Last successful run (last commit time in the snapshot repo) | |

**Verdict:**
- ✅ Includes skills + memories + DB, excludes secrets, last run within the schedule.
- ❌ Any of: skills missing, secrets included, last run older than expected.

Notes for the report: plain `cp` of `state.db` while Hermes is running can produce a broken copy — flag it, do not fix it. A sync run as a Hermes agent prompt (not a script) means the LLM holds git push credentials — flag it.

## Check 3 — Is there a gap between the last sync and a deploy?

Skill changes made after the last sync and before a deploy are lost.

1. Get the last 5 deploy times from Jenkins (job history).
2. For each deploy, find the last snapshot-repo commit before it. Gap = deploy time − that commit time.

**Verdict:**
- ✅ Max gap is small (sync runs right before deploy, or very frequently).
- ❌ Gap of hours → changes from those hours are lost on every deploy. Write the max gap.

## Check 4 — What did Hermes change that main does not have?

Clone both repos read-only to a temp dir, then:
```bash
diff -rq <snapshot-repo>/<path-to>/skills <main-repo>/skills | grep -v bundled
```
For each differing skill: name, "edited one of ours" or "created by Hermes", and a one-line summary of the change (read the diff, do not paste it).

**Verdict:** the list. Empty list = ✅.

## Report to the owner (Hebrew, this format only)

```
שורה תחתונה: <משפט אחד — מה המצב ומה הצעד הראשון>

| בדיקה | תוצאה | פעולה |
|---|---|---|
| 1. deploy דורס skills | ✅/⚠️/❌ | ... |
| 2. ה-sync מגבה skills, זיכרון, DB, בלי סודות | ✅/❌ | ... |
| 3. פער בין sync ל-deploy | ✅/❌ (פער מקסימלי: X) | ... |
| 4. שינויים של Hermes שאין ב-main | N skills | ... |

שינויים של Hermes (בדיקה 4):
- <skill>: <ערך שלנו / יצר בעצמו> — <שורה אחת>
```

## What the actions usually are (suggest, do not do)

| Finding | Action |
|---|---|
| Check 1 ✅ | Nothing. Main stays the truth. |
| Check 1 ⚠️ | Owner reviews the Hermes-created skills (keep → main, or delete). Then add `rm -rf` before the copy. |
| Check 1 ❌ | Stop. Owner reviews the full diff (check 4) before any change — production runs on skills git does not have. |
| Check 2 ❌ | Fix the sync script first (add the missing paths / remove secrets / use `sqlite3 .backup`). |
| Check 3 ❌ | Make Jenkins run the sync job before deploy, or run the cron more often. |
| Check 4 not empty | Owner picks what is good → commit to main. The rest is dropped on the next deploy. |

After all checks are ✅, the routine is: once a week, run check 4 and promote what is good.

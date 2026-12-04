# Diagnosis: what really happens to skills in our system, and what the existing sync does

Guide for the implementing LLM. **Read-only: change nothing.** Run it with the owner, one step at a time:
1. Before each step, say in one Hebrew line what you will check.
2. Ask for what you need (names, URLs, access) and wait. Never guess.
3. Show the evidence: command output, file and line.
4. Ask "ממשיכים?" before the next step.

**The answers we need:**
1. Do skill changes made by Hermes **survive a restart or a deploy**: yes, no, or partly?
2. What **exactly** does the existing sync do?
3. Is there anything else that persists without git (memory)?
4. Which skills settings are in effect?
5. Based on 1–4: what is recommended (Step 6)?

Every answer comes with evidence (file:line or command output). If something cannot be proven, say "לא ידוע", not a guess.

Background verified in the Hermes v0.22.5 source:
- Hermes keeps skills in `$HERMES_HOME/skills/`. It edits them with `skill_manage`, and `write_file`/`terminal`
  can write there too.
- At every gateway start Hermes also copies its own ~58 bundled skills into that folder (`gateway/run_bootstrap.py` → `sync_skills()`).
- Skills that Hermes creates are recorded in `skills/.usage.json` (`created_by: agent`). Every skill change is
  recorded in `skills/.curator_ledger.jsonl` (`hermes curator ledger`).

---

## Step 1. How the pod starts

**Ask the owner:** the namespace and the deployment name, and the Jenkins job that deploys it.

```sh
kubectl -n <ns> get deploy <name> -o yaml | grep -nA6 -E 'command:|args:|image:|volumeMounts:|HERMES_HOME'
kubectl -n <ns> exec <pod> -- sh -c 'cat /proc/1/cmdline | tr "\0" " "; echo; echo HERMES_HOME=$HERMES_HOME; df -h $HERMES_HOME'
```
Then read the start script that the pod actually runs: the entrypoint or command from the output above, in the work
repo or with `kubectl exec <pod> -- cat <path>`.

**Record:**
| Question | Answer + evidence |
|---|---|
| What runs at start (script and path)? | |
| Does it copy skills into `$HERMES_HOME/skills`? From where? | |
| Does it **delete first** (`rm -rf skills`), or only copy over? | |
| Is `$HERMES_HOME` on a PVC (persistent) or in the container (lost on restart)? | |
| What does the Jenkins deploy do: build an image, `kubectl rollout restart`, something else? | |

## Step 2. Evidence from the running pod (no test changes needed)

1. **When were the skill files last written, compared with the pod start?**
   ```sh
   kubectl -n <ns> exec <pod> -- sh -c '
     echo "pod started: $(stat -c %y /proc/1)";
     find $HERMES_HOME/skills -name SKILL.md -not -path "*/.*" -printf "%TY-%Tm-%Td %TH:%TM  %p\n" | sort | tail -n 80'
   ```
   - All our skills written at about the pod's start time → they are **copied at start**.
   - Written earlier than the start → they **persisted** from before the restart.
   - Written after the start → **changed while running**.
2. **Which skills exist, and where did each come from:**
   ```sh
   kubectl cp deploy/check_skills.py <ns>/<pod>:/tmp/
   kubectl -n <ns> exec <pod> -- python3 /tmp/check_skills.py --git <path to our skills in the image, or a copy>
   ```
   - `MODIFIED`: an edit that is in the pod but not in git.
   - `agent`: created by Hermes.
   - `unknown`: origin not known.
3. **History of Hermes's changes:**
   ```sh
   kubectl -n <ns> exec <pod> -- sh -c 'hermes curator ledger | tail -n 50; cat $HERMES_HOME/skills/.usage.json 2>/dev/null | head -c 3000'
   ```
   A ledger entry or an `agent` skill dated **before** the pod's start time, still present now, proves that changes
   survive a restart.
4. **Langfuse** (if the owner gives access): `skill_manage` calls in the last 30 days, with date, session and skill.

**Verdict for question 1**, with the evidence:
- **Do not survive:** start deletes and re-copies, and nothing older than the start exists.
- **Partly:** start copies over without deleting. Edits to our skills are overwritten, but skills Hermes created survive.
- **Survive:** no copy at start, and `$HERMES_HOME` is on a PVC.

## Step 3. What the existing sync does

**Ask the owner:** where the sync is defined (Jenkins job, CronJob, script or sidecar), and the snapshot repo URL.
If he is not sure, search:
```sh
kubectl -n <ns> get cronjobs,jobs
kubectl -n <ns> get deploy <name> -o yaml | grep -nE 'name: .*sync|containers:' -A3
# in the work repo and the Jenkins repo:
grep -rnE 'git (push|commit)|rsync|kubectl (cp|exec)|tar ' --include='*.sh' --include='Jenkinsfile*' --include='*.groovy' --include='*.py' --include='*.yaml' .
```
Read the sync code end to end and fill in:

| Question | Answer + evidence (file:line) |
|---|---|
| Trigger and frequency | |
| Source: which paths under `$HERMES_HOME` (all? skills? `state.db`? `memories/`? `data/`?) | |
| Excludes: are secrets kept out (`.env`, `auth.json`, `mcp-tokens/`, `vault/`)? | |
| How `state.db` is copied: a SQLite backup (consistent) or a plain copy of a live file (may be corrupt) | |
| Destination repo and branch | |
| Commit style: a new commit each time (history kept) or a force-push (latest only) | |
| Direction: does it ever write back into the pod or into the main repo? | |
| Where its credentials live (Jenkins, a Secret in the pod, other) | |

Then **look at the snapshot repo** (read-only):
```sh
git clone --depth 50 <snapshot-url> /tmp/snap && cd /tmp/snap
git log --format='%h %ad %s' --date=iso | head          # how often and when
git ls-files | sed 's#/.*##' | sort | uniq -c           # what is inside
git ls-files | grep -E '\.env$|auth\.json|mcp-tokens|vault/' || echo "no secret files"
du -sh .git                                              # growth
git log --format='%h %ad' --date=short -- skills/ | head  # when skills changed
```
Any secret file in the snapshot repo is a **Blocker**. Stop and tell the owner (the secret must be rotated).

## Step 4. What else persists without git

```sh
kubectl cp deploy/check_memory.py <ns>/<pod>:/tmp/
kubectl -n <ns> exec <pod> -- python3 /tmp/check_memory.py
```
`memories/` is on the PVC (if Step 1 showed a PVC). A restart does not touch it, and its content is injected into
every session.

## Step 4b. The skills settings that are in effect

```sh
kubectl -n <ns> exec <pod> -- sh -c 'hermes config get skills; hermes config get curator; hermes config get auxiliary.background_review' \
  || kubectl -n <ns> exec <pod> -- sh -c 'sed -n "/^skills:/,/^[a-z]/p;/^curator:/,/^[a-z]/p" $HERMES_HOME/config.yaml'
```
Record each value and what it means today (Hermes v0.22.5 defaults in brackets):

| Key | Meaning |
|---|---|
| `skills.write_approval` [false] | `false`: Hermes's skill edits apply **at once**. `true`: they wait in `/skills pending` until approved |
| `skills.guard_agent_created` [false] | `true`: a security scan runs on skills Hermes writes; a "dangerous" verdict is returned to the agent as an error it can retry. It is weak protection, because the same code can run through `terminal` unscanned. It mostly catches risky keywords in prose. It does not stop normal edits |
| `skills.ledger` [true] | every skill change is recorded (`hermes curator ledger`), with rollback (`hermes curator rollback`) |
| `curator.enabled` [true] | background upkeep of skills Hermes created (archives ones unused for 30 days) |
| `auxiliary.background_review.enabled` [true] | after turns, a background fork may create or edit skills and memory |
| `skills.create_dir`, `skills.external_dirs` [empty] | other places skills are created in or loaded from |

The owner's current setting `write_approval: false` + `guard_agent_created: true` means: Hermes can change skills
freely and immediately; only content flagged as dangerous is pushed back.

## Step 5. Report to the owner (Hebrew, short)

```
1. שינויי skills של Hermes שורדים restart/deploy?  כן / לא / חלקית — הראיה: …
2. מה ה-sync עושה: מקור …, יעד …, תדירות …, DB: עקבי/לא, סודות: בחוץ/בפנים, כיוון: …
3. מה שורד בלי git: זיכרון (… רשומות), …
4. ממצאים חריגים (אם יש): …
```
Change nothing in this guide. Give the recommendation for the verdict (Step 6), and let the owner decide.

## Step 6. What to do, by verdict (recommendation for the owner)

The owner's direction: **the main git repo is the truth; Hermes may improve, but a change goes live only after it passes
tests, with rollback.** Each verdict needs a different first move. Every action below is a separate item, with its
own before/after check, its rollback and the owner's approval.

### Verdict A: changes do NOT survive (start deletes and re-copies from the image)
**What it means today:** each Hermes change is live only until the next deploy, then silently lost. Between deploys,
users get behaviour nobody reviewed. Good improvements disappear too.

**Recommended:**
1. **Keep the delete-and-copy at start.** It is the safety net that keeps git the truth.
2. **Stop losing good improvements:** the snapshot sync already captures the pod. Review the skills diff between the
   snapshot and main, weekly or before each deploy. Promote what is good to main through the normal Jenkins flow.
3. Next, the target model (test before live, see below).

**Risk of acting:** none for 1–2 (read-only review).

### Verdict B: changes survive PARTLY (start copies over without deleting)
**What it means today:** edits to our skills are overwritten at deploy. But skills that **Hermes created** stay on the
PVC forever: they never reach git, accumulate, and load for every user. The pod slowly drifts from git.

**Recommended:**
1. **First list and review** the Hermes-created skills (`check_skills.py` → `agent` / `unknown`). For each one the owner
   decides: promote it to main, or drop it.
2. **Then make the start deterministic:** delete, then copy (as in our `deploy/start.sh`: `rm -rf "$HERMES_HOME/skills"`
   before the copy), so the pod equals git after every deploy. Do it in a quiet window.
3. Continue as in Verdict A.

**Risk of acting:** step 2 removes every skill that was not promoted in step 1. That is why step 1 comes first.
**Rollback:** the previous image.

### Verdict C: changes SURVIVE (no copy at start; `$HERMES_HOME` on a PVC)
**What it means today:** the pod's skills are **not** git. Every Hermes change since the first deploy is still live, and git is
not the truth. This is the highest risk.

**Recommended:**
1. **Capture the current state:** the snapshot repo already holds it. Make sure today's sync ran.
2. **Diff the pod's skills against main**, and the owner decides on each difference: promote or drop.
3. **Add delete-and-copy at start** (as in our `deploy/start.sh`), and deploy in a quiet window. From now on the pod
   equals git after every deploy.
4. Continue as in Verdict A.

**Risk of acting:** step 3 drops every difference that was not promoted in step 2.
**Rollback:** the previous image, plus the snapshot repo copy of `skills/`.

### For all verdicts: memory
If Step 4 found entries in `memories/`, they persist through every deploy and reach every session. The owner reviews
them. Recommended: move general, correct NOC facts into the `noc-environment` skill (git), delete the rest, and
consider `memory.memory_enabled: false`.

### The target model (after the verdict's first moves): Hermes improves, tests decide, rollback is ready
1. `skills.write_approval: true`. Hermes's change waits, and the conversation goes on.
2. An automatic check runs the **evals of that skill** against the changed version, in a separate profile, not in production.
3. **Pass** → apply, and commit to main through Jenkins. **Fail** → reject, with a short report.
4. Changes touching sensitive areas (read-only rules, Jira writes, credentials, routing) also need the owner, even
   when the tests pass.
5. Rollback: `git revert` in main, then deploy. Or, between deploys, `hermes curator rollback <id>`.

**Precondition:** enough eval cases per skill. With only a few cases, a bad change passes. Build the evals first
(`../../2026-12-01/llm-guides/EVALS-FROM-SESSIONS.md`). Each eval run uses model capacity, so batch changes and test
them in a quiet hour.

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

## Step 5. Report to the owner (Hebrew, short)

```
1. שינויי skills של Hermes שורדים restart/deploy?  כן / לא / חלקית — הראיה: …
2. מה ה-sync עושה: מקור …, יעד …, תדירות …, DB: עקבי/לא, סודות: בחוץ/בפנים, כיוון: …
3. מה שורד בלי git: זיכרון (… רשומות), …
4. ממצאים חריגים (אם יש): …
```
Change nothing. The next decision (how to let Hermes improve with rollback) is the owner's, based on this report.

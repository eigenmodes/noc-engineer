# Skills delivery and sync check (Hermes on OpenShift)

**Goal:** find out exactly how skills reach the Hermes pod today, whether "git skills are reset on every
deploy, agent skills survive on the PVC" is really true, and what blocks moving skills from a ConfigMap
into the image. The trigger: a Jenkins deploy failed on ConfigMap size after adding `skills/<x>/references/`
(about 200 .md files).

**Rules for whoever runs this (human or LLM):**
- Read-only. No `oc apply`, no `oc edit`, no restart, no `git push` to any repo.
- Production: only `get`, `describe`, `logs`, `exec ... cat/ls/find/du`.
- Section B tests that need a deploy run only in the Sandbox. In production, use past snapshots from the side git repo.
- Never paste secrets, `.env` content, session text or customer data into the report.
- For every check, write OK / WARN / FAIL plus one line of evidence (file:line or command output).

**Fill in first:**
```
NS=<namespace>            DEPLOY=<hermes deployment>      CM=<skills configmap name>
MAIN=<path to main git repo>/skills     SIDE=<path to side repo with the pod tree>
JENKINSFILE=<path>         HERMES_HOME=<path inside the pod, e.g. /data>
```

---

## A. The current mechanism

### A1. How Jenkins builds the ConfigMap
- Find the stage: `grep -n -i "configmap\|from-file\|configMapGenerator\|Files.Glob" $JENKINSFILE` and any
  Helm/kustomize files it calls.
- Record: the exact command, which folders go in, and **how nested folders are flattened** (a ConfigMap key
  cannot contain `/`). If there is a flatten/rename script, record it. Section A3 depends on it.
- Copy the exact error line from the failed Jenkins build.
- Current size:
  ```
  oc -n $NS get cm $CM -o json | wc -c
  oc -n $NS get cm $CM -o jsonpath='{.metadata.annotations.kubectl\.kubernetes\.io/last-applied-configuration}' | wc -c
  ```
- **Expected:** the error is one of:
  - `metadata.annotations: Too long: must have at most 262144 bytes` (client-side apply, about 256KB);
  - `data: Too long: must have at most 1048576 bytes` (hard 1MiB).
- **FAIL** if neither: record the real error.

### A2. How the ConfigMap reaches the pod
```
oc -n $NS get deploy $DEPLOY -o yaml | grep -n -A6 -i "configMap\|initContainers\|volumeMounts\|command\|args"
```
- Record: the mount path of the ConfigMap, whether there is an init container, and the entrypoint script.
- **WARN** if the ConfigMap is mounted directly on `$HERMES_HOME/skills`. A mount hides the PVC folder at that
  path, so agent-created skills could not survive there. That would contradict the claim being tested.

### A3. The copy logic (the core of this check)
Read the init container or startup script that copies from the ConfigMap mount into `$HERMES_HOME/skills`.
For each line, record which of these it does:
| Behaviour | Effect |
|---|---|
| `rm -rf $HERMES_HOME/skills` then copy | resets everything, agent skills are deleted too |
| per git skill: `rm -rf <skill dir>` then copy | git skills reset, agent skills kept (the claimed behaviour) |
| copy/overwrite files only, no `rm` | a file deleted from a git skill stays in the pod |
| un-flatten step (key -> nested path) | must restore `references/` paths exactly |

- **OK:** per-skill `rm -rf` + copy, and the un-flatten restores the tree.
- **WARN:** overwrite without `rm`.
- **FAIL:** a whole-folder wipe, or no un-flatten (references land in the wrong place).

---

## B. Verify the claimed behaviour

Use two snapshots in the side repo, one just before and one just after a deploy (`git -C $SIDE log --oneline`,
then pick the commits). Sandbox: create the situation, deploy, then compare. Production: use history only.

```
git -C $SIDE diff --stat <before> <after> -- <path-to>/skills
```

| # | Situation | Expected after deploy | If not |
|---|---|---|---|
| B4 | A git skill that Hermes modified in the pod | Identical to `$MAIN` again | FAIL: drift survives deploys |
| B5 | A skill Hermes created (not in git) | Still there, unchanged | FAIL: learning is lost every deploy |
| B6 | A file deleted inside a git skill (in git) | Gone from the pod | WARN: stale file, matches A3 overwrite-only |
| B7 | A whole skill deleted from git | Report what happens | WARN if it stays (orphan) and the sync does not flag it |
| B8 | Hermes skill and a new git skill with the same name | Report which wins | WARN: the git copy silently overwrites the agent one |

For B4, a byte compare against main:
```
diff -rq $MAIN <side-tree>/skills | grep -v -E '\.usage\.json|\.archive|\.hub|\.bundled_manifest'
```

---

## C. Classify the diff between the side repo and main

### C9. Origin of every skill in the pod tree
For every folder with a `SKILL.md` under the pod's `skills/` (skip dot folders), assign one origin:
| Origin | Rule |
|---|---|
| git | the same relative path exists in `$MAIN` with identical content |
| MODIFIED | same path as a git skill, different content (drift) |
| agent | `skills/.usage.json` -> `<name>.created_by` is `agent` or `learn` |
| bundled | listed in `skills/.bundled_manifest` (shipped with Hermes) |
| hub | listed in `skills/.hub/lock.json` |
| orphan | was in git once (`git -C $MAIN log --all -- <path>`), not in `$MAIN` now |
| unknown | none of the above (copied by hand or another tool) |

This is the same logic as `deploy/check_skills.py` in this repo. If the pod image has it, run
`python3 check_skills.py --git <git skills path> --json` instead of doing it by hand.

Report the count per origin, the full list of MODIFIED, orphan and unknown, and for each MODIFIED skill one
line saying what changed (`git diff --stat`).

### C10. Noise
These should not appear in the reviewed diff. If they do, add them to the side repo's ignore rules:
`skills/.usage.json`, `skills/.archive/`, `skills/.hub/`, `state.db*`, `sessions/`, `logs/`, `cron/output/`.
- **WARN** if the reviewer has to read through them to find real skill changes.

---

## D. Security of the side repo (do this even if nothing else is done)

### D11. What the pod-tree sync puts into git
A full `$HERMES_HOME` contains files that must never be in git:
| Path | Why |
|---|---|
| `.env`, `auth.json` | API keys, tokens |
| `state.db*`, `sessions/` | full conversation text, customer data |
| `memories/MEMORY.md`, `memories/USER.md` | anything users told the agent |
| `logs/` | prompts, tool output |

Check the current tree **and the whole history**, not only the last commit:
```
git -C $SIDE ls-files | grep -E '(^|/)(\.env|auth\.json|state\.db|sessions/|memories/|logs/)'
git -C $SIDE log --all --name-only --format= | sort -u | grep -E '(^|/)(\.env|auth\.json|state\.db|sessions/|memories/|logs/)'
cat $SIDE/.gitignore
```
- **OK:** nothing found and the sync uses an allow-list (only `skills/`, `SOUL.md`, `config.yaml`, `cron/jobs.json`).
- **FAIL:** anything found in the tree or history. Stop and report it to the owner. Do not try to rewrite the
  history yourself: the keys must be rotated regardless, and that is the owner's decision.

---

## E. Before moving skills into the image

### E12. Reference paths resolve from a new location
```
grep -rn -E '\]\(|references/' $MAIN --include=SKILL.md | grep -v -E 'https?://' | head -50
```
- **OK:** every reference is relative to the skill folder (`references/x.md`).
- **WARN:** an absolute path or a path with `..`: it breaks when the skills root moves.
- Sandbox only: ask Hermes to `skill_view` one skill and open one reference file. Confirm it loads.

### E13. Size
```
du -sh $MAIN; du -sh $MAIN/*/references 2>/dev/null | sort -h | tail
find $MAIN -name '*.md' | wc -l
```
Record the total and the largest references folders. **WARN** if one SKILL.md points the model at many large
files with no index: the model will read many of them and burn context.

---

## Report format
One table, then details only for WARN/FAIL:

| Check | Result | Evidence |
|---|---|---|
| A1 Jenkins builds ConfigMap | | |
| A2 Mount path / init container | | |
| A3 Copy logic | | |
| B4 Modified git skill reset | | |
| B5 Agent skill survives | | |
| B6 Deleted file removed | | |
| B7 Deleted skill (orphan) | | |
| B8 Name collision | | |
| C9 Origin counts | | |
| C10 Noise in diff | | |
| D11 Secrets in side repo | | |
| E12 Reference paths | | |
| E13 Size | | |

End with: the actual behaviour of the current mechanism in 3 lines, and what must be kept identical
when skills move into the image (per-skill reset, agent skills kept, un-flattened tree).

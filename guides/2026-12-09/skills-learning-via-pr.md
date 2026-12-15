# Hermes learns skills, a human merges them: skills via Pull Request (v0.22.5, Bitbucket)

Assumes Bitbucket Data Center / Server (on-prem). For Bitbucket Cloud the PR endpoint is
`POST /2.0/repositories/{workspace}/{repo}/pullrequests` and the rest of this guide is the same.

**Model:** Hermes writes and patches skills freely in the pod. The pod's skills are captured and opened as
a Pull Request to the main repo. A human reviews and merges. Every deploy wipes the pod's skills and copies
them from the main repo. Only what was merged survives a deploy.

```
Hermes (pod) writes skills  ->  capture (sync)  ->  PR to main  ->  review + merge  ->  Jenkins deploy
        ^                                                                                  |
        +----------------------- wipe skills/ and copy from main on startup ---------------+
```

**Rules for whoever implements this (human or LLM):**
- Production is read-only for this work: `get`, `describe`, `exec ... tar/cat/ls`. No `oc apply` outside Jenkins.
- Nothing goes live without passing the Sandbox first (step 7).
- Never commit `.env`, `auth.json`, `state.db`, `sessions/`, `memories/`, `logs/` anywhere.

---

## 1. Pre-checks (read-only, before changing anything)

| # | Check | Command | Must be |
|---|---|---|---|
| 1.1 | Hermes service account is read-only | `oc auth can-i --list --as=system:serviceaccount:$NS:$SA` | only `get`, `list`, `watch`. No `create/delete/patch/update/exec` |
| 1.2 | API keys the pod holds are read-only | check each key's scope (Jira, Bishop, NetClass, Gambit, Grafana) | read-only, except Jira comment |
| 1.3 | No team skill relies on inline code | `grep -rnE "python3? -c\|<<\|perl -e\|node -e\|bash -c\|sh -c" $MAIN/skills` | no hits (move any hit into `noc.py`) |
| 1.4 | `noc.py` has no `-c` flag | `grep -n "add_argument(['\"]-c" noc.py` | no hits |
| 1.5 | Side repo has no secrets in tree or history | `skills-sync-check.md` check D11 | clean |

If 1.1 or 1.2 fails, stop: `approvals.mode: off` and free skill writing are unsafe until the permissions are reduced.

---

## 2. config.yaml changes

```yaml
skills:
  ledger: true                 # every skill change logged (skills/.curator_ledger.jsonl), used in the PR description
  # write_approval: false      default: Hermes writes freely, the review is the PR
  # creation_nudge_interval: 10  default: background review keeps learning

approvals:
  mode: off                    # no prompts; deny list and hardline floor still enforced (verified in v0.22.5 code)
  deny:
    # ... existing 54 rules unchanged ...
    # inline code: a learned skill must not run free code (python can POST where curl is denied)
    - '*python* -c *'
    - '*python*<<*'
    - '*perl* -e*'
    - '*ruby* -e*'
    - '*node* -e*'
    - '*bash -c*'
    - '*sh -c*'
```

Environment (Deployment / Secret), not config.yaml:
```
HERMES_WRITE_SAFE_ROOT=/tmp/rafiki-work     # write_file/patch can only write here (not SOUL.md, not skills)
```
`HERMES_WRITE_SAFE_ROOT` does not affect skill writes (`skill_manage`) or memory: those keep working.

Fix the wrong comment in both config files: `security.protected_instruction_files` protects SOUL.md/AGENTS.md
only in project folders. `$HERMES_HOME/SOUL.md` is NOT covered. It is protected by the startup reset (step 5).

---

## 3. Capture: pod skills -> PR branch

Runs as the first Jenkins stage (step 4) and can also run on a schedule (e.g. daily) to keep the PR fresh.

**Source:** the pod itself (freshest). The side repo snapshot is fine only if its sync ran right before.

**What goes into the PR:** only skill folders. Exclude:
| Path in `skills/` | Why |
|---|---|
| `.usage.json`, `.curator_ledger.jsonl`, `.bundled_manifest`, `.archive/`, `.hub/`, `.curator_*` | Hermes state, noise |
| skills listed in `.bundled_manifest` | shipped with Hermes, re-seeded on every start (step 5) |

**Behaviour:**
- One long-lived branch `hermes/skills-learned`, rebuilt from `main` on every run. One open PR, updated, never duplicated.
- If nothing changed vs `main`, close nothing, open nothing, exit 0.
- PR description = ledger entries since the last merged capture (skill, action, reason), plus `git diff --stat`.

**Skeleton** (fill in `NS`, `DEPLOY`, `HERMES_HOME`, `MAIN_REPO_URL`):
```bash
set -euo pipefail
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
git clone --depth 50 "$MAIN_REPO_URL" "$WORK/main"
cd "$WORK/main"
git checkout -B hermes/skills-learned origin/main

# 1) copy the pod's skills out (read-only exec)
mkdir -p "$WORK/pod"
oc -n "$NS" exec "deploy/$DEPLOY" -- tar -C "$HERMES_HOME/skills" -cf - . | tar -C "$WORK/pod" -xf -

# 2) drop Hermes state files and bundled skills
python3 - "$WORK/pod" <<'PY'
import pathlib, shutil, sys
root = pathlib.Path(sys.argv[1])
bundled = set()
m = root / ".bundled_manifest"
if m.exists():
    bundled = {l.split(":")[0].strip() for l in m.read_text().splitlines() if l.strip()}
for p in list(root.iterdir()):
    if p.name.startswith("."):
        shutil.rmtree(p) if p.is_dir() else p.unlink()
for skill_md in list(root.rglob("SKILL.md")):
    if skill_md.parent.name in bundled:
        shutil.rmtree(skill_md.parent)
PY

# 3) mirror into the repo's skills/ (deletions included), commit if changed
rsync -a --delete "$WORK/pod/" skills/
git add -A skills
git diff --cached --quiet && { echo "no learned changes"; exit 0; }
git commit -m "Hermes learned skills $(date +%F)"
git push -f origin hermes/skills-learned

# 4) open the PR in Bitbucket Data Center / Server if none is open (REST API 1.0)
#    BB_URL=https://bitbucket.example   BB_PROJECT=NOC   BB_REPO=rafiki   BB_TOKEN from Jenkins credentials
API="$BB_URL/rest/api/1.0/projects/$BB_PROJECT/repos/$BB_REPO/pull-requests"
AUTH=(-H "Authorization: Bearer $BB_TOKEN" -H "Content-Type: application/json")
OPEN=$(curl -sf "${AUTH[@]}" "$API?state=OPEN&direction=OUTGOING&at=refs/heads/hermes/skills-learned" \
       | python3 -c 'import json,sys; print(json.load(sys.stdin)["size"])')
if [ "$OPEN" = "0" ]; then
  python3 - pr-body.md <<'PY' > pr.json
import json, sys
body = open(sys.argv[1]).read() if len(sys.argv) > 1 else ""
print(json.dumps({
  "title": "Hermes learned skills",
  "description": body[:30000],
  "fromRef": {"id": "refs/heads/hermes/skills-learned"},
  "toRef": {"id": "refs/heads/main"},
}))
PY
  curl -sf "${AUTH[@]}" -X POST --data @pr.json "$API" >/dev/null
fi
# An open PR updates by itself: the force-push above changes its source branch.
```

Note: the `python3 - <<'PY'` heredocs run in Jenkins, not in the pod, so the new deny rules do not affect them.
`pr-body.md` = ledger entries since the last capture + `git diff --stat origin/main`.

**Bitbucket setup (once, by a repo admin):**
| Setting | Where | Value |
|---|---|---|
| Token | Repository settings → HTTP access tokens | repo token, permission **Repository write** (push branch + open PR). Store in Jenkins credentials |
| Protect `main` | Repository settings → Branch permissions → `main` | **Prevent changes without a pull request**, **Prevent rewriting history**, **Prevent deletion** |
| Required review | Repository settings → Merge checks | **Minimum approvals: 1**. The token is the PR author and cannot approve its own PR, so a human must |
| Reviewer | Repository settings → Default reviewers | source `hermes/skills-learned` → target `main` → you (and a second reviewer) |
| Branch hygiene | Branch permissions → `hermes/*` | allow the token to push and force-push here only |

The token can push the PR branch and open the PR, but cannot merge it without a human approval and cannot push
to `main`.

---

## 4. Jenkins: capture before deploy

Order of stages in the deploy pipeline:
1. **Capture** (step 3). If it fails, **stop the deploy** (otherwise everything learned since the last capture is
   wiped). Add a boolean parameter `SKIP_CAPTURE` for emergencies, default `false`.
2. Build (image / ConfigMap) from `main`.
3. Rollout.

A deploy that runs while a capture PR is still open is fine: the PR branch is rebuilt from `main` on the next
capture, so nothing merged is lost. What is lost is only what nobody merged.

---

## 5. Startup: full reset of skills and SOUL.md

In the startup script (or init container), before Hermes starts:
```bash
rm -rf "$HERMES_HOME/skills"
mkdir -p "$HERMES_HOME/skills"
cp -a /opt/noc/skills/. "$HERMES_HOME/skills/"      # from the image or the ConfigMap mount
cp /opt/noc/SOUL.md "$HERMES_HOME/SOUL.md"           # SOUL.md is not file-protected inside HERMES_HOME
cp /opt/noc/config.yaml "$HERMES_HOME/config.yaml"
```
- This replaces today's "overwrite only git skills". Agent-created skills no longer survive a deploy unless merged.
- Hermes re-seeds its bundled skills on gateway start (`.bundled_manifest`). Expected.
- The ledger (`skills/.curator_ledger.jsonl`) and usage stats reset with every deploy. The capture already
  copied what the PR needs.

---

## 6. PR review checklist

For every PR from `hermes/skills-learned`:
- [ ] **Changes to team skills** (files that already exist in `main`): read every line. Hermes is instructed to
      improve any loaded skill, including hand-written ones.
- [ ] No write calls to any API, including inside `scripts/` (POST/PUT/PATCH/DELETE, `requests.post`, `urllib` with data).
- [ ] No secrets, tokens, customer names or IDs, phone numbers.
- [ ] No inline code instructions (`python -c`, heredoc). Logic belongs in `noc.py`.
- [ ] Skill name is a class of problem, not one incident (`rule-hermeticity`, not `fix-customer-x-tuesday`).
- [ ] Steps match the traffic path and team ownership (ND Bezeq/Keysight problems -> team Opal).
- [ ] Partial merge is fine: keep the good files, drop the rest (edit the PR or cherry-pick).

---

## 7. Rollout order

1. Sandbox: steps 2, 3, 5 with the Sandbox's own branch. Let Hermes run for a few days of real questions.
2. Check one capture PR end to end: diff is clean (no state files, no bundled skills), description lists the ledger.
3. Check one deploy: skills in the pod equal `main` exactly (`diff -r`), merged learning is present.
4. Production.

## What can break
| Risk | Effect | Mitigation |
|---|---|---|
| Capture fails silently | learning lost on deploy | capture failure stops the deploy (step 4) |
| PRs not reviewed | learning never reaches production, PR grows | owner + weekly review slot |
| Unreviewed skill runs between deploys | wrong answers until next deploy | read-only permissions, inline-code deny, PR review |
| Deny rule blocks a legit command | tool call fails, visible in Langfuse | move logic into `noc.py`, or narrow the pattern |
| Startup wipe misconfigured | pod starts with no team skills | Sandbox first; check skill count after start |

## Rollback
- Stop learning: `skills.creation_nudge_interval: 0` (or `skills.write_approval: true` to stage instead of write).
- Prompts back: `approvals.mode: manual`.
- Startup: return to overwriting only git skills.
- Capture: remove the Jenkins stage; close the PR.

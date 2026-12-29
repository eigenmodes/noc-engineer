# Rafiki: deliver skills, knowledge base and scripts in the image, not in a ConfigMap

For the LLM working in the owner's work repo (Claude Code). Today Jenkins builds a ConfigMap from the skills
folder, and a deploy already failed on its size (about 200 `.md` files in a `references/` folder). This guide
moves everything Rafiki reads into the container image, puts each thing where Hermes v0.22.5 expects it, and
changes nothing in how Rafiki behaves.

Every Hermes fact below was checked in the v0.22.5 source; the file is named so you can check it again. The work
is gated by a snapshot before the change and the same snapshot after it (sections 2e and 5b): nothing goes to
production unless the two match, apart from the differences listed as expected.

## Rules

- Production is read-only for you: `oc get`, `describe`, `logs`, `exec ... ls/cat/find/du` only. No `apply`,
  `edit`, `delete`, `rollout` in production. Every change is tested in stage first.
- No secrets in git or in your report. They stay in the Secret (`envFrom`).
- One change per commit. Commit locally; push only when the owner says so.
- If something here does not match what you find in the repo or the pod, stop and tell the owner in Hebrew. Do
  not guess.
- **Stop condition:** if the pipeline cannot build an image and push it to a registry the cluster can pull from,
  stop after step 1 and report. Then the fallback at the end of this guide applies.

## 1. Where Hermes expects each thing

`HERMES_HOME` comes from the env var of that name (`hermes_constants.py: get_hermes_home`). In the Deployment it
must point into the PVC (for example `/data/hermes`), so that what Hermes writes survives a restart.

| What | Path Hermes uses | Source of truth | On every deploy |
|---|---|---|---|
| Identity | `$HERMES_HOME/SOUL.md` (`agent/prompt_builder.py`) | git | replaced |
| Config | `$HERMES_HOME/config.yaml` | git | replaced |
| Distribution manifest | `$HERMES_HOME/distribution.yaml` (`hermes_cli/profile_distribution.py`) | git | replaced |
| Skills | `$HERMES_HOME/skills/<category>/<name>/SKILL.md` (`get_skills_dir`) | git | replaced |
| Cron job scripts | `$HERMES_HOME/scripts/<file>` only. A job's `script` must resolve inside this folder; absolute paths and symlinks that leave it are refused (`cron/scheduler_script.py: _resolve_script_path`) | git | replaced |
| Plugins | `$HERMES_HOME/plugins/<name>/` | git (image) + installed | the image's copies replaced |
| Memory | `$HERMES_HOME/memories/` (`tools/memory_tool.py`) | Rafiki | **kept** |
| Sessions, state | `$HERMES_HOME/sessions/`, `$HERMES_HOME/state.db` (`hermes_state.py`) | Hermes | **kept** |
| Cron store | `$HERMES_HOME/cron/` (`cron/jobs.py`); job specs from git are created only if missing | Hermes | **kept** |
| Pending skill edits | `$HERMES_HOME/pending/skills/` (`tools/write_approval.py`) | Rafiki | **kept** |
| Logs | `$HERMES_HOME/logs/` | Hermes | **kept** |
| Knowledge base | **no fixed path.** Hermes only reaches it where a skill or SOUL names it, with `read_file` or the terminal | git | replaced (it lives in the image) |

Skill internals (`tools/skills_tool.py`):
- `skill_view(name)` lists `references/*.md` (top level only, not sub-folders), `scripts/*` (top level), and
  everything in `templates/` and `assets/`. A file in `references/sub/` is not listed: `SKILL.md` must name it.
- `${HERMES_SKILL_DIR}` is replaced with the skill's folder inside `SKILL.md` only, not inside reference files.
  Script calls go in `SKILL.md`: `python3 ${HERMES_SKILL_DIR}/scripts/noc.py ...`.

Context files: Hermes adds one project context file (`AGENTS.md`, `CLAUDE.md`, `.hermes.md`, `.cursorrules`) found
from the bot's working directory into every turn. The image must not put any of these where Rafiki works.

## 2. Understand the tree (read-only, generic: works for any layout)

Do not assume folder names. The work repo is not identical to the public one: it has its own knowledge base,
scripts and other folders. Find out what Rafiki actually uses.

**2a. The whole tree.**
```bash
git ls-files | awk -F/ '{print (NF>1 ? $1"/" : "(root) "$1)}' | sort | uniq -c    # every top-level folder and root file
du -sh $(git ls-files | awk -F/ 'NF>1{print $1}' | sort -u) 2>/dev/null           # sizes
```

**2b. What Rafiki uses.** Copy `find_refs.py` (next to this guide) to the work repo's scratch area and run it:
```bash
python3 find_refs.py --repo .                # files used by SOUL, config, skills, cron and their scripts; unused folders; unresolved paths
python3 find_refs.py --repo . --pod-check > pod-check.sh    # a script that tests every absolute path in the pod
```
It starts from what Hermes loads (SOUL, config, distribution, every file under `skills/` and `plugins/`, cron job
specs and their scripts), collects every path and file name they mention, and follows scripts into the data
files and local modules they use. It sees what is written down; a path built from variables at run time is not
seen, so read the scripts it lists.

**2c. How it reaches the pod today.**
```bash
grep -n -i "configmap\|from-file\|configMapGenerator\|docker build\|buildah\|oc start-build\|Dockerfile" Jenkinsfile*
oc -n <ns> get deploy <deploy> -o yaml | grep -n -A8 -i "configMap\|volumeMounts\|volumes:\|HERMES_HOME\|command\|args\|image:"
oc -n <ns> exec deploy/<deploy> -- sh -c 'echo $HERMES_HOME; ls $HERMES_HOME; ls -la /opt; pwd'
oc -n <ns> exec deploy/<deploy> -- sh /dev/stdin < pod-check.sh       # today: which paths exist in the pod
oc -n <ns> get cm | grep -v kube-root
```

**2d. The table.** One row per top-level folder and root file:

| Folder | Used by Rafiki? (2b) | Reaches the pod today via | Path in the pod today | Target path (section 3) |
|---|---|---|---|---|

Plus one row per unresolved path from 2b: is it a file the scripts create at run time (fine, if its folder
exists in the pod), a file outside the repo (where does it come from?), or broken today?

Done when every row is filled and every `MISSING` from `pod-check.sh` is explained. Show the table to the owner
before changing anything.

## 2e. Snapshot BEFORE any change (stage)

Take it in stage while the old ConfigMap setup still runs, with no one using the stage bot. The same function runs
again after the change (section 5b); the two snapshots are compared file by file, and `pod-check.sh` runs in both. Set `NS`, `DEPLOY` and `KB` (the
knowledge base folder inside the pod today) first.

```bash
snap() {   # usage: snap before | snap after ; KB = knowledge base path in the pod at that moment
  d="snap-$1"; mkdir -p "$d"; x="oc -n $NS exec deploy/$DEPLOY --"
  $x sh -c 'cd "$HERMES_HOME" && find SOUL.md config.yaml distribution.yaml skills scripts -type f -exec sha256sum {} + | sort -k2' > "$d/files.txt"
  $x sh -c "cd '$KB' && find . -type f -exec sha256sum {} + | sort -k2"                       > "$d/kb.txt"
  $x sh -c 'cd "$HERMES_HOME" && find memories -type f -exec sha256sum {} + | sort -k2; ls sessions | wc -l' > "$d/kept.txt"
  $x hermes skills list   > "$d/skills.txt"
  $x hermes cron list     > "$d/cron.txt"
  $x hermes plugins list  > "$d/plugins.txt"
  $x hermes prompt-size --platform mattermost --json > "$d/prompt.json"
  $x sh -c 'grep -hi "context file .* blocked" "$HERMES_HOME"/logs/*.log | tail -3' > "$d/blocked.txt"
  $x sh /dev/stdin < pod-check.sh > "$d/paths.txt"      # every absolute path Rafiki uses: ok / MISSING
}
snap before
```
Then the behaviour baseline, in the stage Mattermost channel:
- If the golden set exists (`guides/2026-12-24/golden-set/BUILD.md`): run it now with `--repeat 3` and keep the
  results file.
- Otherwise: 10 real questions from the team, at least one of each type (fault on a server, coupling, drop in a
  product, "check in Grafana", a general question answered from the knowledge base, "what happened this week"),
  plus "מי אתה?". For each, write down from Langfuse: the skills loaded, the files read, the tools run, and the
  answer's bottom line.
- One run of each cron job: did it run, and did it find its script.

Done when the `snap-before/` folder and the baseline answers are saved (outside git: they hold real data).

## 3. Target layout

**Default: the whole repo in the image**, at one read-only folder (`/opt/noc-engineer` here; keep the work repo's
name if paths already use one). Nothing Rafiki uses can be forgotten, every relative path inside the repo keeps
working, and the image always equals one git commit. Only Hermes-owned parts are then copied into `$HERMES_HOME`:
```
/opt/noc-engineer/              <- the whole repo (minus what .dockerignore drops, 4a)
  SOUL.md config.yaml distribution.yaml   -> copied to $HERMES_HOME at start
  skills/                                  -> copied to $HERMES_HOME/skills at start
  scripts/  (the cron job scripts)         -> copied to $HERMES_HOME/scripts at start (cron requires it there)
  cron/                                    -> job specs, read by the start script
  knowledge-base/, any other folder        -> stay here; skills and scripts point to /opt/noc-engineer/<path>
  plugins/                                 -> only the names in RAFIKI_PLUGINS are copied to $HERMES_HOME/plugins
```
Shipping a folder Rafiki does not use costs only image size. Two things must never ship: secrets (`.env`, keys,
kubeconfigs) and context files where the bot works (`CLAUDE.md`, `AGENTS.md`, `.cursorrules`, `.claude/`); the
`.dockerignore` in 4a drops them.

Why the knowledge base stays in `/opt`: Hermes has no knowledge path of its own, the image copy is read-only and
always equals git, and copying it into the PVC adds a step without a gain. If the work repo's skills already point
into `$HERMES_HOME/knowledge-base`, copy it there in `start.sh` instead; one choice, used by every skill.

Scripts of three kinds, each in its own place:
- **Inside a skill** (`skills/<x>/scripts/noc.py`): travel with the skill; called with `${HERMES_SKILL_DIR}`.
- **Run by a cron job** (`script` in `cron/*.json`): must be in `$HERMES_HOME/scripts/`; `start.sh` copies them.
- **Shared helpers** called from several skills: call them where the repo puts them, by absolute path
  (`python3 /opt/noc-engineer/<path>/x.py`), or move them into the one skill that uses them.

## 4. Changes, one commit each

**4a. Dockerfile and .dockerignore.** The whole repo, with a `.dockerignore` next to the Dockerfile's build
context:
```dockerfile
COPY . /opt/noc-engineer/
ENTRYPOINT ["/bin/sh", "/opt/noc-engineer/start.sh"]     # or wherever start.sh is in the repo
```
```
# .dockerignore
.git
.env
**/.env
**/*.pem
**/*.key
**/kubeconfig*
**/__pycache__
.claude
**/CLAUDE.md
**/AGENTS.md
**/AGENTS.override.md
**/.cursorrules
**/.cursor
**/evals/results
**/evals/candidates
```
Add anything else the work repo keeps that is secret or holds real customer data. Check after the build:
`docker run --rm --entrypoint sh <image> -c 'cd /opt/noc-engineer && ls -a && find . -name ".env*" -o -name "CLAUDE.md"'`
must list no secret and no context file. (If the owner prefers an explicit list instead, copy each folder from
the 2d table by name; never a folder that holds secrets.)
Scripts run with `python3 <file>`, so no executable bit is needed; if any is run directly, add
`RUN chmod +x ...` for it.

**4b. start.sh.** Replace the distribution-owned files on every start, then run the gateway. Reference: this repo's
`deploy/start.sh` (it also creates missing cron jobs and copies plugins). The core:
```sh
SRC=/opt/noc-engineer
for p in SOUL.md config.yaml distribution.yaml skills scripts; do
  rm -rf "${HERMES_HOME:?}/$p"
  cp -r "$SRC/$p" "$HERMES_HOME/$p"
done
exec hermes gateway run
```
Never `rm` anything else in `$HERMES_HOME`: memories, sessions, state, cron store and pending edits live there.

**4c. Paths in skills, SOUL and scripts.** Every path that pointed at the ConfigMap mount now points at the
target layout (`/opt/noc-engineer/<same relative path>`, skill scripts through `${HERMES_SKILL_DIR}`). A script
copied into `$HERMES_HOME/scripts` no longer sits next to the repo's other folders: if it finds files relative to
itself (`Path(__file__).parent / "../data"`), change it to the absolute `/opt/noc-engineer/...` path. Done when
`find_refs.py` shows no old mount path and `pod-check.sh` (regenerated) has no `MISSING` that was `ok` before.

**4d. Deployment.** Remove the ConfigMap volumes and their `volumeMounts`; keep the PVC mount, `HERMES_HOME`, the
Secret, `replicas: 1` and `strategy: Recreate` (cron must not run twice). The image is the one Jenkins now builds.

**4e. Jenkins.** Replace the ConfigMap stage with: build the image from the Dockerfile, push it with a unique tag
(the git commit), set that tag in the Deployment. Do not delete the old ConfigMaps yet.

## 5. The four known risks: each one has a check that must pass

Run these in stage, after the deploy and before the comparison in section 5b. Each has a clear pass condition; a
FAIL stops the work and goes to the owner.

**Risk 1. Jenkins did not build the image you think.**
```bash
oc -n <ns> get deploy <deploy> -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
oc -n <ns> get pod -l <app label> -o jsonpath='{.items[0].status.containerStatuses[0].imageID}{"\n"}'
oc -n <ns> exec deploy/<deploy> -- sh -c 'ls /opt/noc-engineer; find /opt/noc-engineer -name SKILL.md | wc -l'
oc -n <ns> get deploy <deploy> -o yaml | grep -c -i configMap
```
Pass: the image tag is the git commit you built; the running pod uses that image; `/opt/noc-engineer` holds the
repo with the same `SKILL.md` count as `git ls-files | grep -c SKILL.md`; the Deployment mentions no skills
ConfigMap (the count is 0, or only the small per-environment one from the owner's decision).

**Risk 2. A skill, SOUL or a script points at an old path.**
```bash
python3 find_refs.py --repo . --pod-check > pod-check.sh     # regenerate after 4c
oc -n <ns> exec deploy/<deploy> -- sh /dev/stdin < pod-check.sh | grep MISSING
grep -rn "<old ConfigMap mount path>" $(git ls-files 'skills/*' SOUL.md config.yaml 'scripts/*' 'cron/*')
```
Pass: no `MISSING` line except paths that scripts create at run time and that were `MISSING` before the change
too; the grep for the old mount path finds nothing.

**Risk 3. Cron scripts are not where Hermes runs them.**
```bash
python3 - <<'PY' > cron-scripts.txt
import json, glob
for f in glob.glob("cron/*.json"):
    d = json.load(open(f)); jobs = d if isinstance(d, list) else d.get("jobs", [d])
    print("\n".join(j["script"] for j in jobs if isinstance(j, dict) and j.get("script")))
PY
oc -n <ns> exec deploy/<deploy> -- sh -c 'cd "$HERMES_HOME/scripts" && ls' > pod-scripts.txt
comm -23 <(sort -u cron-scripts.txt) <(sort -u pod-scripts.txt)      # must print nothing
oc -n <ns> exec deploy/<deploy> -- hermes cron list                  # every job from git is there
oc -n <ns> exec deploy/<deploy> -- hermes cron run <job id>          # one job, then read its output and log
```
Pass: every script a job names is in `$HERMES_HOME/scripts`; `hermes cron list` shows every job in `cron/*.json`;
the triggered job runs to the end (its output in `$HERMES_HOME/cron/output`, no "script not found" in the log).
Trigger only jobs that read and post to the stage channel.

**Risk 4. A secret or a context file got into the image.**
```bash
IMG=<image:tag>
docker run --rm --entrypoint sh "$IMG" -c '
  cd /opt/noc-engineer &&
  find . \( -name ".env*" -o -name "*.pem" -o -name "*.key" -o -name "kubeconfig*" -o -name "CLAUDE.md" \
          -o -name "AGENTS.md" -o -name "AGENTS.override.md" -o -name ".cursorrules" -o -path "./.claude*" -o -path "./.git" \) -print;
  grep -rIlE "BEGIN [A-Z ]*PRIVATE KEY|(password|passwd|secret|token|api[_-]?key)[\"'"'"' ]*[:=][\"'"'"' ]*[A-Za-z0-9/+_-]{12,}" . | head'
```
(Without docker on the build machine: run the same in the stage pod with `oc exec`.)
Pass: the `find` prints nothing; every file the `grep` lists is checked by hand and holds only placeholders or
`${VAR}` references, never a real value. A real secret found: remove it from the image (`.dockerignore`), rotate
it, and tell the owner.

## 5b. AFTER: compare with the snapshot (stage)

After the deploy to stage and the four risk checks of section 5, with no one using the stage bot:
```bash
KB=/opt/noc-engineer/knowledge-base   # the new place
snap after
diff snap-before/files.txt   snap-after/files.txt     # see "expected" below
diff snap-before/kb.txt      snap-after/kb.txt        # must be empty: same files, same content
diff snap-before/kept.txt    snap-after/kept.txt      # must be empty: memory untouched (sessions count may grow)
diff snap-before/skills.txt  snap-after/skills.txt    # must be empty: same skills, same names
diff snap-before/cron.txt    snap-after/cron.txt      # only next-run times may differ
diff snap-before/plugins.txt snap-after/plugins.txt   # must be empty
diff <(python3 -m json.tool snap-before/prompt.json) <(python3 -m json.tool snap-after/prompt.json)   # skills index: same
cat snap-after/blocked.txt                            # must be empty: SOUL and context files loaded
grep MISSING snap-after/paths.txt                     # only paths that were MISSING before too (or none)
```
**Expected differences, and nothing else:**
- `files.txt`: only the files you changed in 4c (paths), each listed in your commit. Any
  other file that differs, appears or disappears is a FAIL: find out why before going on.
- `prompt.json`: the size may move by the few characters of a changed path; the list of skills and their
  descriptions must be identical.

Then the behaviour check, the same questions as the baseline:
- Golden set: run it with `--repeat 3 --compare <baseline results file>`. No case may flip from pass to fail.
- Or the 10 questions: for each, the same skills loaded, the same files read (now from the new knowledge base
  path), the same kind of tools, and the same bottom line. "מי אתה?" still answers as Rafiki.
- Each cron job: one run, its script found, its message posted.

Done when every diff is empty or listed as expected, and the behaviour matches. Only then production, and only
after the owner says so.

**After the production deploy** (read-only): run `snap after` against production and compare it with the stage
`snap-after/` (`files.txt`, `kb.txt`, `skills.txt`, `plugins.txt` must be equal), and check that
`kept.txt` in production still lists the same memory files as before the deploy (take a production `kept.txt`
right before it). Then watch the first cron runs and the first real questions in Langfuse.

## 6. Rollback

Set the Deployment back to the previous image and the old ConfigMap mounts (`oc rollout undo` or the previous
Jenkins build). Memory and sessions are on the PVC and are not touched either way. Delete the old ConfigMaps only
after a week in production without a rollback.

## 7. Pitfalls

- **A cron script outside `$HERMES_HOME/scripts`** is refused, symlinks included. Copy, do not link.
- **A file in `references/sub/`** is not listed by Hermes: name it in `SKILL.md`.
- **Edits Rafiki makes to skills in the pod are wiped on every deploy** (`start.sh` replaces `skills/`). To keep
  them: `skills.write_approval: true` makes every edit wait in `$HERMES_HOME/pending/skills/` (kept across
  deploys); approved edits must be copied into git before the next deploy.
- **`HERMES_HOME` not on the PVC** loses memory and sessions on every restart. Check the Deployment.
- **Two replicas** run every cron job twice. Keep one.

## Fallback: no image build possible

Stay with ConfigMaps, under three rules: build them only from git in Jenkins (never `oc edit`); split them (one per
skill or folder) so each stays far below 1 MiB and nested files are mapped with `items[].path`; deploy means
restart, so `start.sh` copies everything at once. The paths in section 1 are the same either way.

## Report to the owner (Hebrew)

1. The table from step 2d, and what `find_refs.py` found unresolved.
2. The changes, one line each, with the commit.
3. The four risk checks of section 5, each OK / FAIL with its evidence line.
4. The before/after comparison of section 5b: each diff OK / FAIL, the expected differences listed, and the
   behaviour check per question.
5. What is still open, and the rollback step.

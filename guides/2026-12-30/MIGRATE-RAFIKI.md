# Rafiki: what to change in its repo and code when knowledge and team skills move to the department repo

For the LLM working in the owner's work repo (Claude Code). It pairs with `NEW-DEPT-REPO.md` (the new repo) and
`JENKINS-DEPLOY.md` (the build). Rafiki's behaviour must not change: the same questions get answers that cite
the same facts, before and after. Every Hermes fact was checked in the v0.22.5 source; the file is named.

## Rules

- Prerequisite: `guides/2026-12-29/MOVE-TO-IMAGE.md` is done (skills in the image, no ConfigMap). If not, stop
  and tell the owner.
- Same Hermes version as production (`hermes --version` in the pod). No upgrade in this change.
- Production is read-only for you. Everything is tested in stage first. Commands in production are run by the
  owner.
- One change per commit. Commit locally; push only when the owner says so.
- Nothing moves before the owner approves the table from step 1.
- If what you find does not match this guide, stop and tell the owner in Hebrew. Do not guess.

## 1. Decide what moves (read-only, needs the owner's approval)

Run `guides/2026-12-29/find_refs.py` on the work repo to see who refers to what. Then one table, one row per
skill and per knowledge folder:

| Item | Referred to by | Decision | Why |
|---|---|---|---|

The rule:
- **Stays in Rafiki:** `SOUL.md`, `config.yaml`, cron jobs and their scripts, plugins, deploy files; any skill
  named in `SOUL.md` or in a cron job's `skills`; any skill whose files are imported or called by code
  (`sys.path` to `skills/<x>/scripts`, `python3 .../skills/<x>/...`). In this public repo that is all seven
  skills, `noc-tools` included (the cron scripts import from it).
- **Moves to `skills/noc/` in the department repo:** the team's knowledge (the knowledge base folder, or a
  skill's `references/` that is pure knowledge) and team procedures that no code and no cron job refers to.
- In doubt, it stays. Moving something later is cheap; a cron job that loses its skill fails at night.

Done when the owner approved the table.

## 2. Build the department content

In the department repo (created from `template/`, `NEW-DEPT-REPO.md`):
- Knowledge goes to `skills/noc/noc-knowledge/references/`, keeping file names. `noc-knowledge/SKILL.md` gets one
  table row per file: file and "read it when" (from what the old skill or SOUL said about it).
- A procedure that moves gets the team prefix: `rules-check` becomes `noc-rules-check`, folder and `name:` both.
- Paths inside moved files: `${HERMES_SKILL_DIR}/...` keeps working; any `$HERMES_HOME/skills/<x>/...` or
  `/opt/noc-engineer/skills/<x>/...` becomes `${HERMES_SKILL_DIR}/...`; a script that wrote next to itself
  writes to `$HERMES_HOME/data/noc/` (the image is read-only).
- The commit message names the Rafiki commit the files came from.

Done when `python3 tools/validate.py .` prints `PASS`, and with `--reserved <work repo>/skills` too: the only
failures allowed there are the names that step 5 removes from Rafiki.

## 3. Point Rafiki's references at skills, not paths

Every place in Rafiki that pointed at moved content by path now names the skill and the file:
- before: `read /opt/noc-engineer/knowledge-base/kafka.md` or `${HERMES_SKILL_DIR}/references/kafka.md`
- after: ``load `noc-knowledge`, file `references/kafka.md` ``

Never write `/opt/noc-engineer/dept/...` paths into Rafiki's skills or SOUL: the layout inside the department
repo belongs to the teams, and the skill name is stable. Places to search: `SOUL.md`, every `SKILL.md`, cron
`prompt` texts, `scripts/`. A script in Rafiki must not read files from the department repo; data a script needs
stays in Rafiki.

Done when `grep -rn` for every moved file name and every old skill name in the work repo finds only the new
form, and `find_refs.py` lists no unresolved path that was resolved before.

## 4. config.yaml and the settings lock

```yaml
skills:
  ledger: true                                  # keep what is there
  external_dirs:
    - /opt/noc-engineer/dept/skills
```
Why: this is how Hermes reads skills from a second folder (`agent/skill_utils.py`, `get_external_skills_dirs`).
A path that does not exist is skipped with only a debug log line, so a typo means Rafiki silently has no team
skills; step 8 checks it.

In `deploy/settings-lock.yaml` (so an upgrade cannot drop it):
```yaml
  - key: skills.external_dirs
    value: ["/opt/noc-engineer/dept/skills"]
    status: required
    why: Department knowledge and team skills (guides/2026-12-30). Without it Rafiki silently loses every team skill.
```
The key exists in v0.22.5 (`hermes_cli/config_defaults.py`). Before any upgrade, check it in the new version.

## 5. SOUL: one routing line, and remove the old copies

Add under *What you handle*:
```
- Questions about a system another team owns -> `shared-teams` to find the team, then that team's
  `<team>-knowledge`. Say whose knowledge you used.
```
In the same commit as the pin bump (`JENKINS-DEPLOY.md`), delete from Rafiki's `skills/` every skill and
knowledge folder that moved. This is required, not cleanup: a skill in Rafiki's own `skills/` with the same name
as a department skill wins and the department copy is hidden (precedence project > local > `create_dir` >
`external_dirs`, `agent/skill_utils.py`; Hermes only logs `... is shadowed by a higher-precedence copy`). The
build's gate (`--reserved skills`) fails while a clash remains.

Cron jobs: by step 1 no cron job uses a moved skill. If the owner still decided to move one, the job in the
pod's cron store keeps the old name (`start.sh` only creates missing jobs), so the owner runs in stage, then
production: `hermes cron edit <job_id> --remove-skill <old> --add-skill <new>` (`hermes_cli/subcommands/cron.py`),
and the job spec in `cron/*.json` is updated in the same commit.

Memories: `grep -rn "<old name>\|<old path>" "$HERMES_HOME"/memories/` in stage and production (read-only).
Report hits to the owner; he decides what to change. Never edit memories yourself.

## 6. Code and checks in Rafiki's repo

| File | Change | Why |
|---|---|---|
| `deploy/validate_dept.py` (new) | Copy of `template/tools/validate.py` | The build's gate lives in Rafiki's repo, not in the repo it checks |
| `tests/test_dept_validate.py` | Already in this public repo; copy it, pointing at `deploy/validate_dept.py` | The gate is tested |
| `deploy/dept-skills.pin`, `.gitignore` (`/dept/`), Jenkins stage, Dockerfile | As in `JENKINS-DEPLOY.md` | The build |
| `deploy/check_skills.py` | `skills.external_dirs` equal to `/opt/noc-engineer/dept/skills` is INFO (expected), anything else stays WARN; report the department skills as origin `dept` with the sha from `/opt/noc-engineer/dept/REF` | Today it warns on any `external_dirs` |
| `deploy/e2e_check.py` | Add a check: every `SKILL.md` under `/opt/noc-engineer/dept/skills` is listed by `hermes skills list` | Catches a wrong path in `external_dirs` (silent otherwise) |
| Structure tests that expect moved files in `skills/` | Expect them under the department copy, or drop that expectation | They would fail on the move, not on a bug |
| Eval cases about moved knowledge | Keep them unchanged | They are the proof that behaviour did not change |

Mark each row done only with the test that covers it passing.

## 7. Snapshot BEFORE (stage)

The snapshot from `MOVE-TO-IMAGE.md` section 2e, plus:
- `hermes skills list` (names), `hermes prompt-size --platform mattermost` (the number);
- the evals, and three questions answered only from the knowledge that moves (`hermes chat -q "..."` in stage),
  answers saved.

## 8. AFTER (stage), each with a pass condition

| Check | Pass |
|---|---|
| `cat /opt/noc-engineer/dept/REF` in the pod | Equals the pin |
| `hermes skills list` | Every moved skill appears under its new name, no old name is left, Rafiki's own skills unchanged |
| `grep -rn "shadowed by a higher-precedence\|Ambiguous skill name" "$HERMES_HOME"/logs/` | No line |
| `hermes prompt-size --platform mattermost` | Grew by about the new index lines only; report the number |
| The three knowledge questions and the evals | Same facts cited as before; any difference is reported, not explained away |
| `id -u` in the pod, then `touch /opt/noc-engineer/dept/skills/x` | Not 0, and `touch` fails. If the pod runs as root, report it: Rafiki could then edit team skills inside the container (lost on the next deploy) |
| `python3 /opt/noc-engineer/check_skills.py` | No new WARN or FAIL |

Production only after every row passes, and the owner says so.

## 9. Rollback

Deploy the previous image tag. Rafiki and the knowledge it was tested with move together, so one rollback
undoes both. Nothing else to undo: the move does not touch `$HERMES_HOME` (memories, sessions, cron store).

## 10. Pitfalls

- A wrong `external_dirs` path fails silently. Only the e2e check and `hermes skills list` show it.
- A name that exists in Rafiki and in the department repo: Rafiki's copy wins, team updates never show.
- Two teams with one skill name: Hermes refuses both instead of picking one.
- A description over 60 characters is cut in the index; Rafiki may never open the skill.
- An improvement Rafiki suggests to a team skill belongs in a PR to the department repo. Ask Rafiki for the text
  in the chat; do not approve an edit to it inside the pod.
- Every team skill adds a line to every prompt. Prefer one `<team>-knowledge` skill with many reference files over
  many small skills.

## Report to the owner (Hebrew)

What moved and what stayed (the approved table), the commits, every row of step 8 with its result, the prompt-size
number before and after, and anything that did not match this guide.

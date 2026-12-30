# A department repo for knowledge and skills, one folder per team

For whoever sets it up (the owner, or the LLM working with him). The result is one git repo that every team in
the department updates, and that Rafiki's build pulls at a pinned commit (`JENKINS-DEPLOY.md`). The changes on
Rafiki's side are in `MIGRATE-RAFIKI.md`.

A ready skeleton is in `template/`; copy it, do not retype it. Every Hermes fact below was checked in the
v0.22.5 source; the file is named so you can check it again.

## What goes in, what stays in Rafiki

| In the department repo | Stays in Rafiki's repo |
|---|---|
| Each team's knowledge (reference files) | `SOUL.md`, `config.yaml`, `distribution.yaml` |
| Each team's procedures (skills), with read-only scripts | Cron jobs and the scripts they run |
| Department-wide: who owns what, glossary, escalation | Plugins, deploy files, Rafiki's own routing skills |
| | Secrets (Rafiki's Secret), customer data |

Teams own content. Rafiki's owner owns behaviour (SOUL, config, cron, plugins) and what reaches production
(the pin).

## Why this layout (Hermes v0.22.5)

```
skills/
  <team>/
    DESCRIPTION.md
    <team>-knowledge/SKILL.md + references/*.md
    <team>-<task>/SKILL.md + scripts/ references/ assets/
  shared/
tools/validate.py
```
- **Rafiki reads it with one config line**, `skills.external_dirs` (`agent/skill_utils.py`,
  `get_external_skills_dirs`). Hermes walks the folder recursively and finds every `SKILL.md`.
- **The team folder becomes the category** in the skills index Rafiki sees on every turn, so skills are grouped
  by team (`agent/prompt_builder.py`, `_build_snapshot_entry`: for `<team>/<skill>/SKILL.md` the category is
  `<team>`). `DESCRIPTION.md` in the team folder gives that group its one line (`_read_category_descriptions`).
- **Knowledge is a skill, not a folder with a path.** Hermes has no knowledge path of its own. A
  `<team>-knowledge` skill appears in the index under its team; its `SKILL.md` is a short table of which file to
  read for which question, and Rafiki opens only that file (`skill_view(noc-knowledge,
  file_path=references/x.md)`). Folders named `references`, `scripts`, `assets`, `templates` inside a skill are
  never scanned as skills (`agent/skill_utils.py`, `SKILL_SUPPORT_DIRS`), so hundreds of reference files cost
  nothing in the prompt.
- **Names start with the team name.** Two different skills with one name in the same tier are refused, not
  guessed; a skill in Rafiki's own `skills/` with the same name silently hides the team's skill (precedence:
  project > local > `create_dir` > `external_dirs`, `agent/skill_utils.py`). The prefix prevents both.
- **`description:` at most 60 characters.** Longer ones are cut to 57 + "..." in the index
  (`SKILL_PROMPT_DESC_LIMIT = 60`). It is all Rafiki sees before it decides to open the skill.
- **Scripts use `${HERMES_SKILL_DIR}`.** It is replaced with the skill's real folder wherever the skill lives
  (`agent/skill_preprocessing.py`), so `python3 ${HERMES_SKILL_DIR}/scripts/x.py` works from the department
  repo too.
- **The repo is read-only in the pod.** Hermes edits a skill where it finds it, external folders included, if
  the files are writable (`website/docs/user-guide/features/skills.md`, *External Skill Directories*). In the
  image the files belong to root; on OpenShift the pod runs as a non-root user, so Rafiki cannot change them
  (`MIGRATE-RAFIKI.md` checks it). Even where it could, the edit lives only in that container and is gone on the
  next deploy. A change to a team skill is always a PR in this repo.

## Steps

1. **Create the repo** on the internal git server, any name (`<dept-repo>` below). Copy everything in
   `template/` to its root, and this folder's `logo/` as `logo/` (the README shows
   `logo/prism/netclass-logo-animated-dark.svg`; `logo/sort/` is the second version; `build.py` is not needed in
   the new repo).
   Done when `python3 tools/validate.py .` prints `PASS`.
2. **CODEOWNERS.** One line per team folder with the team's group; `skills/shared/`, `tools/`, `Jenkinsfile` and
   `CODEOWNERS` owned by Rafiki's owner. Done when every folder under `skills/` has a line.
3. **Protect `main`.** Merge only through a PR, with approval from the folder's code owner and the `Jenkinsfile`
   gate green. No direct pushes, no force pushes. Done when a direct push to `main` is refused.
4. **A read-only credential for Rafiki's Jenkins** (deploy key or read token), stored in Jenkins credentials.
   Never in a file or a URL. Done when Jenkins can clone the repo with it and cannot push.
5. **First content.** Move the NOC team's knowledge here as `skills/noc/noc-knowledge` (how: `MIGRATE-RAFIKI.md`,
   step 2). Done when the gate passes and `MIGRATE-RAFIKI.md` is complete.

## Writing for a team

**Knowledge (`<team>-knowledge`).** `SKILL.md` is an index, not the knowledge: a table of file and "read it
when". One topic per file in `references/`, written as facts Rafiki can cite: names of systems, metrics, hops,
known failure patterns and how each one shows. No customer names, real IPs or ticket contents.

**A procedure (`<team>-<task>`).** When Rafiki should follow fixed steps for a kind of question. `SKILL.md`: when
to use it, the steps, what counts as evidence, when to stop and say what could not be checked. Scripts:
- read, never change a system;
- tokens from environment variables only; Rafiki's owner adds them to Rafiki's Secret;
- write files only under `$HERMES_HOME/data/<team>/`, never next to the script (the image is read-only);
- standard library, or packages that are already in Rafiki's image (ask Rafiki's owner first).

**Not here:** cron jobs, plugins, changes to Rafiki's behaviour or rules. Ask Rafiki's owner.

## Add a team

1. `skills/<team>/DESCRIPTION.md` (one line: what the team owns) and `skills/<team>/<team>-knowledge/` (copy
   `skills/noc/`).
2. A `CODEOWNERS` line for the team's group.
3. A row in `skills/shared/shared-teams/SKILL.md`: team, what it owns, where to ask.
4. PR, gate green, code owner approves, merge.
5. Rafiki's owner moves the pin (`JENKINS-DEPLOY.md`, *Updating*). Until then Rafiki does not see the team.

## The gate (`tools/validate.py`)

Runs on every PR here, and Rafiki's build runs its own copy before baking the repo into the image. It fails on:
a skill outside `skills/<team>/<skill>/`, a team folder without `DESCRIPTION.md`, a name that differs from its
folder or lacks the team prefix, a missing or too long description, a duplicate name (or, in Rafiki's build, a
name Rafiki already uses), a file named in `SKILL.md` that does not exist, a `$HERMES_HOME/skills` or `/home/`
path, anything that looks like a secret or a context file (`CLAUDE.md`, `AGENTS.md`, `.cursorrules`), and files
over 1 MiB under `skills/`. Test: `tests/test_dept_validate.py` in Rafiki's repo.

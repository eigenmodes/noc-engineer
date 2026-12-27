# How to give Hermes its information: the practice in detail (v0.22.5)

Every rule below was read in the Hermes v0.22.5 code; the file is named where it matters. Read this before adding
or moving anything in `SOUL.md`, the knowledge base or the skills. `structure-suite/` checks a project against it:
`suite.py` runs the checks in seconds, `ANALYZE.md` tells the LLM how to analyse them and what to ask the owner.

## 1. The one principle

Hermes pays for context in three tiers. Put each piece of information in the cheapest tier that still works.

| Tier | What Hermes sees | When | Cost |
|---|---|---|---|
| **Always** | `SOUL.md`, one project context file, `MEMORY.md`, the skills index | Every turn, in the system prompt | Paid on every call |
| **On demand** | A skill's `SKILL.md` | When the model calls `skill_view(name)` | Paid only when loaded |
| **Deep on demand** | A file in a skill's `references/`, `templates/`, `assets/` | When the model calls `skill_view(name, "references/x.md")` | Paid only for that file |
| **Live** | Tool output (`noc.py`, MCP, Confluence) | When a tool runs | Fresh every time, never stale |

Anything in the always tier competes with everything else for the model's attention. Most "it ignored my
instruction" problems come from too much text in the always tier, or from two places that say different things.

## 2. What Hermes loads, exactly

### 2.1 The system prompt (`agent/prompt_builder.py`, `agent/system_prompt.py`)
- **`SOUL.md`** from `$HERMES_HOME`: always, the identity slot. Capped at about 20,000 characters (more on large
  context windows). Scanned for prompt injection. A SOUL you wrote yourself only warns on a hit, but a SOUL that
  `distribution.yaml` owns (this repo's case) is **blocked whole**: the identity slot then holds only the line
  `[BLOCKED: SOUL.md contained potential prompt injection ...]`, not your SOUL and not Hermes' default identity,
  and the log says `Context file SOUL.md blocked`. Check 0 in `structure-suite/ANALYZE.md` looks for it.
- **One project context file**, first type found wins, and only that type loads:
  1. `.hermes.md` / `HERMES.md`: the nearest one, from the working directory up to the git root;
  2. else the `AGENTS.md` chain: every folder from the git root down to the working directory adds its own file,
     and in each folder `AGENTS.override.md` wins over `AGENTS.md`;
  3. else `CLAUDE.md`: the working directory only;
  4. else `.cursorrules` (and `.cursor/rules/*.mdc`): the working directory only.

  A repo that carries a `CLAUDE.md` for Claude Code puts it into the bot if it is the bot's working directory.
  Also (`agent/subdirectory_hints.py`): the first time a tool touches a sub-folder, an `AGENTS.md`, `CLAUDE.md` or
  `.cursorrules` in that folder is appended to the tool result.
- **Memory**: `MEMORY.md` (agent notes, 2,200 characters) and `USER.md` (user profile, 1,375 characters), from
  `$HERMES_HOME/memories/`. They enter as a **frozen snapshot at session start**: a write during a session changes
  the file, not the current prompt. One pair of files per profile, shared by every user of a shared bot.
- **The skills index** (section 2.2).

### 2.2 The skills index: what decides which skill runs
Hermes writes this block into the system prompt of a normal session (a one-shot `hermes chat --oneshot` gets other
wording that loads skills only for missing domain knowledge and forbids editing them):

```
## Skills
Before replying, scan the skills below. If a skill matches or is even partially relevant to your task,
you MUST load it with skill_view(name) and follow its instructions. Err on the side of loading ...
<available_skills>
  <category>: <category description>
    - <skill name>: <description>
</available_skills>
Only proceed without loading a skill if genuinely none are relevant to the task.
```

Three facts follow from the code, and they explain most wrong-skill loads:
1. **The model sees only the name and at most 60 characters of the description.** `SKILL_PROMPT_DESC_LIMIT = 60`
   (`agent/skill_utils.py`): up to 60 characters are shown whole; a longer description is cut to 57 characters
   plus `...`. Words after that are invisible when the model chooses. Hermes strips spaces and quotes but does not
   join lines, so a multi-line (`|`) description breaks the index line. (The 1,024 limit in
   `skill_manager_tool.py` is only what a write accepts.)
2. **"Even partially relevant: MUST load."** Two skills whose visible descriptions overlap will both look
   relevant, and the model loads one of them, or both. Overlap in the index is the main cause of the wrong skill.
3. **Category = the folder.** `skills/<category>/<name>/SKILL.md` puts the skill under `<category>`. A skill
   directly under `skills/` (`skills/<name>/SKILL.md`) gets its own folder name as its category
   (`_build_snapshot_entry` in `agent/prompt_builder.py`). A `DESCRIPTION.md` in the category folder (frontmatter
   `description:`) adds one line for the whole category.

Also in the same block, always: "If a skill has issues, fix it with skill_manage(action='patch')" and "update it
before finishing". With the `skills` toolset on, Hermes is told to edit skills. That is why skills from git need a
protection (`start.sh` overwrite, `write_approval`, or a read-only location).

### 2.3 Which skills appear at all
- **Disabled**: `skills.disabled: [name, ...]` and `skills.platform_disabled: {mattermost: [name, ...]}`.
- **Conditions** in `metadata.hermes` (`agent/skill_utils.py`):
  - `requires_toolsets` / `requires_tools`: hidden when those are not available.
  - `fallback_for_toolsets` / `fallback_for_tools`: hidden while those are available.
  - `session_platforms`: shown only on those chat platforms (for example `[mattermost]`).
- **Host OS**: the top-level frontmatter key `platforms` (`linux`, `macos`, `windows`; not under `metadata.hermes`);
  omitted = all.
- **Bundled skills**: Hermes copies dozens of its own skills into `skills/` at gateway start. They enter the same
  index. `hermes skills opt-out` writes `$HERMES_HOME/.no-bundled-skills`; then only `hermes-agent` is seeded.
- **Same name twice**: the higher root wins (project → `$HERMES_HOME/skills` → `skills.create_dir` →
  `skills.external_dirs`). Project skills load only from `<git root>/.hermes/skills` or `.agents/skills`, and only
  when that root is listed in `skills.trusted_project_dirs`. Same name in one root at different paths: each is
  listed under its relative path, and `skill_view(<name>)` cannot pick one. Same name and same path: neither loads,
  the index shows a rename note.

### 2.4 Loading a skill
- `skill_view(name)` returns `SKILL.md` plus `linked_files` (`tools/skills_tool.py`) and the hint "call
  skill_view(name, file_path)". The list holds `references/*.md` and `scripts/*.py|sh|...` at the top level of
  those folders only (a sub-folder of `references/` is not listed), `templates/` with its sub-folders but only
  `.md .py .yaml .yml .json .tex .sh` files, and every file in `assets/` and its sub-folders. The model knows which listed files exist, but not when each one is needed: `SKILL.md` must say that.
- `skill_view(name, "references/terms.md")` returns one file.
- `${HERMES_SKILL_DIR}` is replaced with the skill's folder inside `SKILL.md` only, not inside reference files: put
  script paths in `SKILL.md`.

## 3. Where each kind of information goes

| Information | Put it in | Never in |
|---|---|---|
| Who Rafiki is, tone, language, what to do when unsure, the few hard rules | `SOUL.md` | Skills (repeating SOUL), memory |
| A rule that must hold every single time | Code: a plugin hook or the tool itself | Only as text (text can be ignored) |
| A procedure: how to investigate X, how to open a ticket | One skill per intent: `SKILL.md` | `SOUL.md` |
| Knowledge: terms, investigation path, system map, environment | One topic per file: in the skill's `references/` if only that skill uses it, or in a knowledge folder that every skill needing it points to (6.1) | `SOUL.md`, memory, one huge file |
| Data that changes: metrics, tickets, current config, the Meteor report | A tool that fetches it live | A copied file |
| What the agent learned and the owner approved | `MEMORY.md` (small) or a skill in git | Unreviewed, forever |
| Instructions for Claude Code | `.claude/` and `CLAUDE.md` in the dev repo | The bot's working directory |

## 4. `SOUL.md` in detail

- **One screen.** Identity, audience, language, tone, what "done" looks like, what to do when a fact is missing.
- **A short routing table is allowed, and helps** (a few lines: kind of request, then skill), because the index
  shows at most 60 characters per skill. Keep it to the skills that are chosen directly, and update it with every skill
  added, renamed or removed: a table that names a missing skill, or leaves out a new one, misroutes.
  `structure-suite/suite.py` checks both.
- **No paths, commands, field names or procedures.** They belong to skills and change more often.
- **Hard rules: few, short, not contradicting each other.** Five clear rules are followed; thirty are not.
- **Guide, do not cage.** State the goal and the boundary, not a script for every case.

## 5. Skills in detail

### 5.1 Folder
```
skills/<category>/<skill-name>/
├── SKILL.md          required. name in frontmatter = folder name
├── references/       knowledge files, read with skill_view(name, "references/<file>")
├── templates/        output templates
├── assets/           data files
└── scripts/          code the skill runs: ${HERMES_SKILL_DIR}/scripts/<file>
```

### 5.2 Frontmatter
```yaml
---
name: noc-investigation                 # lowercase, hyphens, = folder name, unique across every root
description: "Investigate a server alert or coupling fault."   # <= 60 characters; see 5.3
version: 1.0.0
metadata:
  hermes:
    tags: [noc, investigation]
    related_skills: [noc-tools, noc-environment]   # only skills that exist
    requires_toolsets: [terminal]       # hide it when it could not work
    session_platforms: [mattermost, api_server]    # only where it belongs
required_environment_variables:         # secrets it needs, by name
  - name: NOC_API_TOKEN
---
```

### 5.3 The description: the most important line
- **Fits in 60 characters.** A longer one is cut to 57 and "..." in the index.
- **Starts with the trigger**, the words a user's request contains: "Investigate a server alert..." rather than
  "This skill helps the team with...".
- **One intent.** If you need "and" to describe it, it is probably two skills, or one skill with a reference file.
- **Different from every other description in its first words.** Read all descriptions as a list (that is what
  the model sees): no two may fit the same request.
- **The boundary goes in `SKILL.md`**, not in the description: `## When to Use` with "Don't use for: X (use
  skill Y)". The model reads it after loading, and goes back if it loaded the wrong one.

### 5.4 `SKILL.md` body
Order: two or three lines of intro, `## When to Use` (with "Don't use for"), `## Prerequisites`, `## How to Run`,
`## Procedure` (numbered steps, each ending with something checkable), `## Pitfalls`, `## Verification`.
Aim at about 100 lines for a simple skill and 200 for a complex one; above that, move material to `references/`.

### 5.5 Fewer, sharper skills
- No router skill that only points to other skills: the index already routes, and a router adds a wrong first hop.
- No skill that restates `SOUL.md`.
- Two skills that share most steps become one skill with two short paths, or a shared reference file.

## 6. The knowledge base in detail

- **Pick one layout for the whole repo, and do not mix them.** The owner's work repo uses a `knowledge-base/`
  folder (6.1), because of his rule "knowledge = information, skill = actions". This public repo shows the other
  layout (`skills/noc-environment/` with `references/`). What the folder layout costs, from the code:
  - **The image must contain it.** `start.sh` copies only `SOUL.md`, `config.yaml`, `distribution.yaml`, `skills/` and `scripts/` (plus the plugins), so the Dockerfile needs a
    `COPY knowledge-base <the path the skills name>` line. Without it every pointer fails in the pod
    (`suite.py --kb` checks the Dockerfile).
  - **`linked_files` does not list it** and `skill_view` cannot open it: Rafiki reads it with `read_file` (toolset
    `file`) or the terminal, and finds files only through the index and the skills that name them.

  The other layout, a knowledge skill (`skills/<category>/noc-environment/` with `SKILL.md` as the index and the
  files in `references/`), needs no Dockerfile line and is listed in `linked_files`, but mixes knowledge into the
  skills index. Either works; two layouts at once means two places to look and facts that drift apart.
- **`SKILL.md` = an index of when to open what**, one line per file:
  ```
  - references/terms.md: the user uses an internal term, or a term is unclear
  - references/path.md: which components to check, in order, for a symptom
  - references/system-map.md: what feeds what between components
  ```
- **One topic per file**, a few hundred lines at most, a clear title, and the source of every fact (document,
  owner, date).
- **One source per fact.** A term is defined in `terms.md` only; other files link to it. Two definitions will
  disagree within months.
- **Approved only.** The model treats everything here as fact. A guess, an inferred relation or an open question
  goes to an "Open" section, not into the body.

### 6.1 Knowledge = information, skill = actions on it
The cleanest split, and the one this project follows: a knowledge file holds what a topic is and how to read it
(`knowledge-base/hermeticity.md`); a skill holds what to do (`measure-hermeticity`: steps, the tool, and "for
background or to interpret an unusual result, read `knowledge-base/hermeticity.md`"). Every topic skill
points to its own knowledge file at the step that needs it (`measure-hermeticity` → `hermeticity.md`,
the coupling skill → `coupling.md`). A general explain skill such as `user-question` is optional; if there is one,
a table-of-contents file in the knowledge folder (`knowledge-base/README.md`, one line per file: what it holds,
when to read it) lets it reach every topic without listing each file. No skill explains a topic
itself; a decision rule a step needs ("above X, check Y") stays in the step, or better, in the tool's output.
Knowledge outside `skills/` is read with `read_file` (toolset `file`) or the terminal: `skill_view` lists only files
inside the skill's own folder. `structure-suite/suite.py --kb <folder>` checks reach; with `--langfuse` it reads every trace
and shows what was really read.

## 7. Memory in detail

- Small by design (2,200 + 1,375 characters), shared by everyone on a shared bot, frozen per session.
- For a team bot: `memory.user_profile_enabled: false`, `memory.write_approval: true`, and
  `auxiliary.background_review.enabled: false` unless reviewed learning is in place.
- **`auxiliary.background_review.enabled` is on by default.** A background review runs after a turn when a nudge
  fires: for memory every 10 user turns, for skills after a turn with 10 or more tool calls (not in cron). It may
  then edit skills in the pod; with `memory.write_approval: true` its memory writes wait for approval instead. The live skills then drift from git until the next deploy overwrites them, and the
  structure suite (which reads git) analyses something other than what runs. Check 0 compares the two.
- Team knowledge never lives in memory: it goes to git, where it is reviewed and versioned.

## 7a. Loops

- Hermes' loop guard (`agent/tool_guardrails.py`, on by default) catches exact repeats for any tool, `terminal`
  included: the same call with the same arguments and the same result 3 times in a row (or the same cycle of 2+
  calls 3 laps) adds a warning; 5 stops the turn on Mattermost and cron (`non_interactive_hard_stop_enabled`,
  pinned in `deploy/settings-lock.yaml`). Only the "no progress" block for read-only tools skips `terminal`.
- What it does not catch: a loop whose arguments or output change each time, for example the same `noc.py`
  subcommand with a slightly different query, or a result with a new timestamp.
- For those, `agent.max_turns` (unlimited when unset: `max_iterations = sys.maxsize` in `run_agent.py`) and
  `agent.run_budget_seconds` are the backstop; the lock recommends both. Choose them from real traces (the longest
  good investigations in check 9), never below them.
- Check 9 of the suite lists loops it sees in traces (the same 2–3 steps 3 or more times in a row, arguments
  ignored), which is exactly the kind the guard misses.

## 8. Common mistakes and what they cause

| Mistake | What you see |
|---|---|
| Two descriptions that start alike | The wrong skill loads, or two load and conflict |
| Trigger words after character 60 (57 when cut) | The right skill is never chosen for that request |
| Knowledge in `SOUL.md` | Long prompt, instructions ignored, more compressions |
| A term defined in two files | Answers that change from day to day |
| Bundled skills left on | Unrelated skills compete with yours in the index |
| `CLAUDE.md` / `AGENTS.md` in the bot's working directory | Coding instructions inside the bot |
| A rule only as text | It is followed most of the time, not always |
| Reference files with no "when" in `SKILL.md` | The model guesses which file to open, or opens none |

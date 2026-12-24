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
  context windows). Scanned for prompt injection; a hit on your own SOUL only warns.
- **One project context file**, first found wins, searched from the working directory up to the git root:
  `.hermes.md` / `HERMES.md` → `AGENTS.md` → `CLAUDE.md` → `.cursorrules`. Only one of them loads. A repo that
  carries a `CLAUDE.md` for Claude Code puts it into the bot if it is the bot's working directory.
- **Memory**: `MEMORY.md` (agent notes, 2,200 characters) and `USER.md` (user profile, 1,375 characters), from
  `$HERMES_HOME/memories/`. They enter as a **frozen snapshot at session start**: a write during a session changes
  the file, not the current prompt. One pair of files per profile, shared by every user of a shared bot.
- **The skills index** (section 2.2).

### 2.2 The skills index: what decides which skill runs
Hermes writes this block into every system prompt:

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
1. **The model sees only the name and about 57 characters of the description.** `SKILL_PROMPT_DESC_LIMIT = 60`
   (`agent/skill_utils.py`): a longer description is cut to 57 characters plus `...`. Words after that are
   invisible when the model chooses. (The 1,024 limit in `skill_manager_tool.py` is only what a write accepts.)
2. **"Even partially relevant → MUST load."** Two skills whose first 57 characters overlap will both look
   relevant, and the model loads one of them, or both. Overlap in the index is the main cause of the wrong skill.
3. **Category = the folder.** `skills/<category>/<name>/SKILL.md` puts the skill under `<category>`; a skill
   directly under `skills/` is in `general`. A `DESCRIPTION.md` in the category folder (frontmatter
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
  - `platforms`: host OS (`linux`, `macos`, `windows`); omitted = all.
- **Bundled skills**: Hermes copies dozens of its own skills into `skills/` at gateway start. They enter the same
  index. `hermes skills opt-out` writes `$HERMES_HOME/.no-bundled-skills`; then only `hermes-agent` is seeded.
- **Same name twice**: the first root wins (project → `$HERMES_HOME/skills` → `skills.create_dir` →
  `skills.external_dirs`). Same name and same path inside one tier: neither loads, the index shows a rename note.

### 2.4 Loading a skill
- `skill_view(name)` returns `SKILL.md` plus `linked_files`: every file under `references/`, `templates/`,
  `assets/`, `scripts/` of that skill, and the hint "call skill_view(name, file_path)". The model therefore knows
  which reference files exist, but not when each one is needed: `SKILL.md` must say that.
- `skill_view(name, "references/terms.md")` returns one file.
- Inside `SKILL.md`, `${HERMES_SKILL_DIR}` is the skill's folder: use it for script paths.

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
- **A short routing table is allowed, and helps** (a few lines: kind of request → skill), because the index shows
  only 57 characters per skill. Keep it to the skills that are chosen directly, and update it with every skill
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
description: "Investigate a server alert or coupling fault."   # <= 57 characters; see 5.3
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
- **Fits in 57 characters.** Everything after is cut off in the index.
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

- **It is a skill.** `skills/<category>/noc-environment/` with `SKILL.md` as an index and the knowledge in
  `references/`. This is the format Hermes loads on demand. A separate knowledge folder outside `skills/` is not
  copied into the pod by `start.sh`, is not listed in `linked_files`, and is reached only if some skill names
  its path: keep it only for large raw exports, and point to it from the index.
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
- Team knowledge never lives in memory: it goes to git, where it is reviewed and versioned.

## 8. Common mistakes and what they cause

| Mistake | What you see |
|---|---|
| Two descriptions that start alike | The wrong skill loads, or two load and conflict |
| Trigger words after character 57 | The right skill is never chosen for that request |
| Knowledge in `SOUL.md` | Long prompt, instructions ignored, more compressions |
| A term defined in two files | Answers that change from day to day |
| Bundled skills left on | Unrelated skills compete with yours in the index |
| `CLAUDE.md` / `AGENTS.md` in the bot's working directory | Coding instructions inside the bot |
| A rule only as text | It is followed most of the time, not always |
| Reference files with no "when" in `SKILL.md` | The model guesses which file to open, or opens none |

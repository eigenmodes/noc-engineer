# knowledgebase: one place for what Rafiki knows (Hermes v0.22.5)

**Goal:** separate **knowledge** (facts about our environment) from **actions** (how to investigate).
Today the facts are spread inside the skills' documentation, copied into several places and drifting apart.
After this plan every fact lives once, in the `knowledgebase` skill, and action skills point to it.

**Why a skill and not a plain folder:** Hermes reads a skill's files with its own tool,
`skill_view(name, file_path)` (verified in v0.22.5). No terminal, no `python -c`, no guessing where files are,
and the same Git → PR → deploy pipeline as every other skill. A plain folder would be read through the terminal
or the file tools, the same path that produced the `python -c` errors.

---

## 1. Target structure

```
SOUL.md                          short, always loaded: identity, rules, routing table
skills/
├── knowledgebase/               FACTS ONLY, no investigation steps
│   ├── SKILL.md                 the index: one line per file, what it covers, when to read it
│   └── references/
│       ├── traffic-path.md      ND Bezeq → Keysight → PA/TBK → Rule → Kafka, what can break at each hop
│       ├── systems.md           each system: what it is, what it shows, how we read it
│       ├── teams.md             ownership: Opal (before Keysight), Meteor, who to contact
│       ├── metrics.md           Rule rate, In rate, In drop, Keysight, Devek, Core util, Kafka bond
│       ├── servers.md           server types, roles, naming
│       ├── glossary.md          internal terms (hermeticity, coupling, enrichment…)
│       └── <area>/…             existing reference docs, grouped by area
├── hermeticity-investigation/   ACTIONS: steps, decision points, what to check
│   └── SKILL.md                 "traffic path: see knowledgebase references/traffic-path.md"
└── …
```

Folder name: `knowledgebase` (the skill name must match the folder name).

## 2. Rules

1. **One fact, one place.** A fact about the environment exists only in `knowledgebase`. Action skills link to
   it (`knowledgebase` → `references/x.md`) and never copy it.
2. **Facts vs steps.** "PA servers receive traffic after Keysight" is a fact (knowledgebase).
   "If In drop rises on one port, check Keysight lines first" is a step (action skill).
3. **One topic per file, about 100–300 lines.** Long files cost tokens every time they load.
4. **No commands that change anything, no secrets, no customer names or IDs.**
5. **No inline shell or code** in any knowledgebase file. It is read-only text.
6. **English for content the model reads**, Hebrew allowed for terms the team uses (keep both: `צימוד (coupling)`).

## 3. File templates

### `skills/knowledgebase/SKILL.md`
```markdown
---
name: knowledgebase
description: Facts about the NOC environment (traffic path, systems, teams and ownership, metrics, servers, glossary). Load before saying where a problem is, which system shows it, or which team owns it. Facts only; investigation steps live in the action skills.
---

# NOC knowledgebase

Read only the file you need: skill_view("knowledgebase", "references/<file>").

| File | Covers | Read when |
|---|---|---|
| references/traffic-path.md | hops from provider to Kafka, what fails where | locating any traffic problem |
| references/teams.md | ownership and contacts | deciding who handles it / escalation |
| references/metrics.md | meaning and normal ranges of each metric | interpreting a graph or an anomaly |
| references/systems.md | what each system shows | choosing where to look |
| references/servers.md | server roles and naming | a server name appears |
| references/glossary.md | internal terms | an unfamiliar term |
| references/<area>/… | <one line per area> | <when> |

If a fact is missing here, say so in the answer. Do not guess.
```

### A reference file (`references/traffic-path.md`)
```markdown
# Traffic path

Last reviewed: YYYY-MM-DD · Owner: <name>

## Hops
1. **ND Bezeq** (upstream provider). Problems here belong to team Opal.
2. **Keysight** lines: …
3. **PA / TBK** servers: …
4. **Rule**: …
5. **Kafka**: …

## What a failure looks like at each hop
| Hop | Symptom in metrics | Typical cause |
|---|---|---|
| Keysight | … | … |
```

### Link from an action skill
```markdown
Before locating the problem, load the traffic path:
skill_view("knowledgebase", "references/traffic-path.md")
```

### SOUL.md (one line in the routing section)
```markdown
Facts about the environment (path, systems, teams, metrics) come from the `knowledgebase` skill. Never answer
where a problem is or who owns it without checking it.
```

## 4. Migration (from today's skills to knowledgebase)

1. **Inventory:** list every fact block in today's SKILL.md files and `references/` folders
   (traffic path, team ownership, metric meanings, server lists). Mark duplicates and contradictions.
2. **Resolve contradictions with the owner** before moving anything: the knowledgebase must be right on day one.
3. **Move** each fact to one knowledgebase file. Group the existing ~200 reference files by area under
   `references/<area>/`, with one index line per area in SKILL.md.
4. **Replace** the copied text in action skills with a link line (section 3).
5. **Description check:** every action skill's `description` says what it does and when, not facts.
6. One Bitbucket PR for the whole migration, reviewed by the team.

## 5. Delivery

- Ships like any skill: Git → image (not the ConfigMap: a knowledgebase this size passes the 1 MiB limit)
  → startup copy to `$HERMES_HOME/skills/`.
- Hermes may patch knowledgebase files (`write_approval: false`). Its changes reach `main` only through the
  capture PR (`skills-learning-via-pr.md`). Review knowledgebase diffs first: a wrong fact affects every answer.

## 6. Validation (Sandbox)

| # | Test | Pass |
|---|---|---|
| 6.1 | Ask "who owns a problem before Keysight?" | answer names Opal; Langfuse shows `skill_view knowledgebase references/teams.md` |
| 6.2 | Ask an investigation question (hermeticity) | trace shows the action skill, then the traffic-path file, not a terminal `cat` |
| 6.3 | Ask about a fact that is not in the knowledgebase | answer says it is missing, no invented fact |
| 6.4 | Token cost | the first `skill_view("knowledgebase")` returns the index and the file list. If the file list is very long, group files under area folders |
| 6.5 | 10 real questions from the last month | same or better answers than today, fewer tool calls |

## 7. Maintenance

- Every reference file has `Last reviewed` and `Owner` at the top.
- Monthly: list files not reviewed for 90+ days.
- New incident type learned → fact goes to knowledgebase, steps go to an action skill.

## What can break / rollback

| Risk | Mitigation |
|---|---|
| Migration drops a fact | inventory first (step 4.1), PR diff review, test 6.5 before production |
| Model does not load the knowledgebase | stronger `description`, the SOUL.md line, test 6.1 |
| Wrong fact merged from a Hermes patch | knowledgebase diffs reviewed first in every PR |
| Index too large | group by area, keep SKILL.md under ~80 lines |

**Rollback:** the migration is one PR. Revert it, and the next deploy restores today's skills.

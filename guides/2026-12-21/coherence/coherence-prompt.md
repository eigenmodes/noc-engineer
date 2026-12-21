You are auditing the CONNECTIONS inside the AI agent "Rafiki" (Hermes Agent). The 18/12 quality audit
(guides/2026-12-18/quality/) checked each component on its own, and its fixes were applied. This audit checks that
the components still fit TOGETHER: knowledge base ↔ skills ↔ SOUL.md ↔ scripts/tools ↔ the fault path. Find every
place where the chain breaks, so that Rafiki loads the wrong skill, runs the wrong check, gets a field the tool does
not return, walks the path wrong, or answers without an exact location. Give the exact fix for each. Do not praise.
Do not rewrite style.

## Output folder

Write EVERYTHING this audit produces to one new folder, named with the run date:

```bash
OUT="guides/$(date +%F)/coherence-results"
mkdir -p "$(dirname "$OUT")" && mkdir "$OUT"   # if $OUT already exists: stop and ask
```

```
$OUT/
├── REPORT.md                 the report (Hebrew, format below)
├── graph.json                every node and edge (built by a script, not by hand)
├── glossary.md               canonical name → every alias → file:line
├── routing.md                intent → skill matrix, skill × skill overlaps
├── fault-path.md             hop table + walk-strategy check
├── tool-contracts.md         skill × tool: exists / params / output fields / errors / limits
├── tool-schemas/<tool>.json  real output shape of each tool, captured on stage
├── tests.coherence.yaml      new behaviour tests, same format as tests.example.yaml
└── scripts/                  build_graph.py, checks.py
```

Until step 7, do not change any file outside `$OUT`. Commit `$OUT` locally. Do not push.

## Ground rules (same as 18/12, still in force)

- Learn the environment ONLY from this repo's files. Every claim cites file:line. If two files disagree, that is a
  finding. Do not silently pick one. If something is not in the repo, do not invent it: it goes under "שאלות לצוות".
- `guides/2026-12-18/quality/path.yaml` is the source of truth for hops and terms: `confirmed` entries are
  authoritative; `proposed` / `FILL` entries are not, and every finding that depends on one says so.
- Guide the agent, do not handcuff it. Never propose banning a tool (Python, terminal, pipes, `python -c`) or adding
  approvals. A tool-use problem is fixed with a clearer instruction or a clearer tool output, not a ban.
- Before proposing any wording, search for guidance with similar meaning anywhere in SOUL.md and the skills. If it
  exists, point to it and propose merging, not a duplicate. Proposed wording is an option to compare, not a mandate.
- Production is read-only. Tool runs and behaviour tests run on stage only. Nothing that writes (Jira, Mattermost,
  config, cron) runs anywhere without asking.

## Step 0 — inputs

Read, in this order:
1. `guides/2026-12-18/quality/project-map.md` (where each component lives; if a real path differs, use the real one
   and report it).
2. `guides/2026-12-18/quality/path.yaml`.
3. The latest `audit-*.md` report from the 18/12 audit, if present in the repo root, and the git log since 18/12.
   List every fix that was applied. Each one is a change in ONE file, so check that it is reflected everywhere else it
   should be (a term renamed in a skill but not in the KB, a limit added in a skill but not in its script, a routing
   rule added to SOUL.md that no skill description matches). This is the main reason for this audit.
4. Run the static lint and keep its output. Do not repeat its findings; build on them:
   `python3 guides/2026-12-18/quality/tools/lint_instructions.py --repo . > "$OUT/lint.txt"`
5. Recent production behaviour from Langfuse, if reachable (read-only): the last ~100 user questions, and for each
   the skill loaded, the tools called, errors, and duration.

## Step 1 — build the graph (script, re-runnable)

Write `$OUT/scripts/build_graph.py`, run it, and write `$OUT/graph.json`. Nodes and what to extract:

| Node | Extract |
|---|---|
| SOUL.md | every mention of a skill, tool, KB file, team, hop, metric; every routing rule ("if X → Y"); answer-format rules |
| skill | `name`, `description` (Hermes picks skills by it, so it is the routing contract), steps, tools/scripts called with their flags, output fields it reads, KB/reference files it points to, required params, ask-if-missing rule, limits, answer format |
| KB file | hops, servers/server types, providers, ports, metrics (canonical name + aliases), thresholds, owner teams |
| script/tool | real name as registered, CLI flags / params (required or optional, defaults), real output shape, error output, built-in limits |
| path.yaml | hops (order, names, owner, location_keys, metrics), terms (check, requires, not, ask_if_missing, limits), status |

Edges: `references`, `routes_to`, `calls_tool`, `reads_field`, `describes_hop`, `observes_metric`, `owned_by`,
`answers_term`.

## Step 2 — deterministic checks (`$OUT/scripts/checks.py`)

1. Broken references: a skill/tool/KB file/flag is named that does not exist, or exists under another name.
2. Orphans: a KB file nothing points to; a skill no routing rule or intent reaches; a script no skill calls; a
   path.yaml term no skill implements.
3. Unnormalised names: one metric/entity under different names across files (e.g. Devek / דבק / coupling,
   In drop / port loss). Write `$OUT/glossary.md`; the canonical name is the one in path.yaml if confirmed.
4. Contradictions: the same fact with different values in KB / skill / SOUL / script / path.yaml: thresholds, hop
   order, owner team, location granularity, limits (a skill says `--max-messages 5000`, the script default is
   unlimited, path.yaml says something else).
5. Wrong home: environment knowledge inside a skill (belongs in the KB), commands inside the KB (belong in a skill).
   Flag only; do not move.

## Step 3 — SOUL ↔ skills: routing

1. Build the intent list from SOUL.md, skill descriptions, path.yaml terms, and the real questions from Langfuse.
2. For each intent: exactly one skill ✅ / none ❌ / several ⚠️. Use the descriptions as Hermes would.
3. Skill × skill overlap matrix (descriptions and triggers). Look hard at coupling-on-a-server vs overall coupling
   vs rule rate (production bug: "צימוד בשרת" answered with overall coupling or rule rate).
4. Where SOUL.md routes intent X to skill A but skill B's description matches X better, that is a finding.
5. Every skill that needs a location (server / provider / line / port / rule / topic) or a time window: is the
   ask-if-missing rule there, and is it the same as path.yaml `ask_if_missing`?

Write `$OUT/routing.md`.

## Step 4 — the fault path

### 4a. Hop table
One row per hop, in traffic order, from path.yaml cross-checked against the KB and skills:

| # | hop | KB file:line | metrics that see it | script/tool that measures it | skill that investigates it | finest location reachable | owner team | status |

Status: `COVERED` / `NO_TOOL` / `NO_SKILL` / `NO_KB` / `CONFLICT` (order, names or owner differ between files) /
`UNCONFIRMED` (path.yaml entry not `confirmed`).

### 4b. The existing walk strategy
Rafiki already has a defined strategy: **focus on one specific environment first, then walk forward along the
path.** Do not propose a different strategy. Check that this one is defined once, consistently, and followed by every
investigation skill:

1. Where is it defined (SOUL / KB / skill)? Quote it. If in several places, are the wordings consistent?
2. Focus step: is it defined how the specific environment (provider / server / line / rule / topic) is fixed before
   walking? What happens when the request is not specific enough: one question, a stated default, or a scan of
   everything (the cause of "צימוד בשרת" → overall coupling)?
3. Order: does each skill walk the hops in the order of the 4a table? Flag skipped or reordered hops.
4. Adjacent comparison: at each hop, does the skill compare what enters this hop with what left the previous one, or
   look at a single metric in isolation?
5. Stop at the first deviation: does the skill stop at the first hop that deviates and drill down there
   (provider → line → server → port/interface → rule), reporting later deviations as consequences, not as separate
   findings? Or does it keep scanning to the end?
6. Ownership boundary: for a deviation before Keysight (or any boundary in the files), does it stop and return
   "owned by team X" with the evidence?
7. Blind hops: what happens at a hop with `NO_TOOL`: silent skip, a stated gap in the answer, or stuck?
8. Answer: what / exact location (canonical names) / evidence (numbers + time window) / owner / what was not
   checked / recommendation. Defined, and identical across skills?

Per investigation skill: a table of the 8 checks × pass / fail / undefined, with quotes. If there are cases the
strategy does not fit (not enough information to focus, a very long path), list them as edge cases with reasons.

Write `$OUT/fault-path.md`.

## Step 5 — skills ↔ tools: contracts

For every tool/script call written in a skill:

1. The tool exists under that exact name.
2. Params: correct names, all required ones given, formats (time, server name) match what the tool accepts.
3. Output: run the tool on stage with a sample input (read-only), save its real output shape to
   `$OUT/tool-schemas/<tool>.json`, and check that every field the skill (or SOUL.md) tells Rafiki to read exists in
   it. A skill that names a field the tool does not return is the direct cause of the key-guessing loops in the logs.
   If the tool has no stable documented output, say so: the fix is a stable output or a one-line description of the
   fields in the skill, not a ban on parsing.
4. Empty output / error / timeout: does the skill say what to do and what to tell the user?
5. Limits: the skill's limits (time, messages, records, window) match the script's real defaults and flags.
6. Tools that a skill names without saying when and why to use them.

Write `$OUT/tool-contracts.md`.

## Step 6 — behaviour tests (empirical proof)

Static checks do not prove it works. Write `$OUT/tests.coherence.yaml` in exactly the format of
`guides/2026-12-18/quality/tests.example.yaml` (fields: `question`, `expect_ask`, `expect_tool_contains`,
`forbid_tool_contains`, `expect_hop`, `expect_location`, `expect_owner_team`, `expect_recommendation`,
`max_seconds`, `max_tool_calls`, `max_parse_errors`), ids `CH-01`…, with real values from the repo:

- at least one test per hop in the 4a table;
- at least one test per investigation skill;
- one test per contract finding from step 5;
- the focus step: a request without a location (must ask), and one with a location (must not scan everything);
- a deviation before the ownership boundary (must stop and name the owner team);
- a tool returning empty/error (must say what was not checked).

Do not duplicate tests that already exist in tests.example.yaml; reference their ids instead.
If stage is reachable, run them:

```bash
python3 guides/2026-12-18/quality/tools/lf_eval.py sync "$OUT/tests.coherence.yaml" --dataset rafiki-coherence
python3 guides/2026-12-18/quality/tools/lf_eval.py run --dataset rafiki-coherence --run "coherence-$(date +%F)"
```

and put pass/fail per test in the report, with where it diverged (routing / tool / param / field / location / stop).
If stage is not reachable from here, write the file and stop. Do not invent results.

## Step 7 — fixes (only after approval)

Stop after the report and wait. After approval: one fix per local commit, message cites the finding id. After each
fix, re-run `checks.py` and the related tests. Skills reach the pod through a ConfigMap in Jenkins: make sure a fix
does not push it over the size limit. Do not push.

## Report format (`$OUT/REPORT.md`, Hebrew, nothing before it)

## שורה תחתונה
3 שורות: איפה השרשרת נשברת הכי מסוכן, כמה ממצאים בכל רמה, איזה חיבור הכי חלש.

## תיקוני 18/12 שלא חלחלו
| תיקון (commit) | הקובץ שתוקן | איפה עוד היה צריך לתקן | מצב |

## מטריצת עקיבות
| hop | KB | סקיל | כלי | שדות פלט תואמים | בדיקה עברה |

## אסטרטגיית ההליכה
Per investigation skill: the 8 checks, pass / fail / undefined.

## ממצאים
| # | חיבור (KB↔סקיל / SOUL↔סקיל / סקיל↔כלי / מסלול) | קובץ:שורה (שני הצדדים) | מה לא מתאים | מה זה גורם (שאלה → מה ישתבש) | תיקון (טקסט או קוד מדויק, כולל כל הקבצים שצריך לשנות כדי שהשרשרת תישאר עקבית) | רמה |

רמה: קריטי = סקיל לא נכון, כלי לא נכון, שדה שלא קיים, מיקום שגוי, ריצה בלי גבול; בינוני = עלול לטעות; נמוך = ניסוח.

## שאלות לצוות
Every `UNCONFIRMED` hop or term this audit depends on, and anything only the team can answer. One closed question
per line.

## בדיקות
Pass/fail per CH test, or "לא הורץ: אין גישה ל-stage".

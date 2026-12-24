# Structure check: SOUL, knowledge base, skills

For Claude Code, in the **work repo** (it has the real `SOUL.md`, skills and knowledge base). Read-only: change
nothing, propose. The standard is `HERMES-INFORMATION-ARCHITECTURE.md` in this folder; quote its section number
for every finding. Report to the owner in Hebrew.

**Goal:** a full map of what Rafiki is told and where, with no gaps, no duplicates, no contradictions, and no
request that could load the wrong skill.

**Start with the script** (read-only, seconds; covers most of steps 1, 4 and 5):
```bash
python3 guides/2026-12-24/check_structure.py --kb <knowledge folder outside skills, if any>
```
It writes `static-report.md` into `$OUT` with the index as the model sees it and every mechanical finding, each with
what to do. Use it as the starting point, then do the judgement parts below (placement, contradictions, routing).

**Two more inputs that save time** (use them if they exist; neither replaces reading the files):
- **A project map** made earlier by a mapping skill (for example graphify: `graphify-out/GRAPH_REPORT.md`,
  `graph.json`). Use it to find candidates fast in steps 1–4: concepts that appear in several files, clusters of
  related files, files nothing links to. Every finding is then confirmed in the files themselves: a map's links
  are partly inferred by a model and are not facts.
- **Langfuse traces** (step 6a): which skills Rafiki really loaded for which requests.

**Findings go to files** (git-ignored):
```bash
OUT=guides/2026-12-22/checks/out/structure-$(date +%F); mkdir -p $OUT
```
One file per step (`step-1-inventory.md` ... `step-6-routing.md`), then `report.md`. A step that cannot run is
written as `blocked` with the reason.

---

## Step 1. Inventory (what exists)

List, as tables:
- **Always tier:** `SOUL.md` (characters, lines), the project context file the bot would load (section 2.1:
  check the bot's working directory up to the git root for `.hermes.md`, `HERMES.md`, `AGENTS.md`, `CLAUDE.md`,
  `.cursorrules`), memory settings in `config.yaml`.
- **Skills:** for every `SKILL.md` under `skills/`: path, category (from the folder), `name`, full description,
  description length, the first 57 characters as the model sees them, conditions (`requires_*`, `fallback_for_*`,
  `session_platforms`, `platforms`), body lines, files under `references/` `templates/` `assets/` `scripts/`.
- **Knowledge outside skills:** every knowledge folder or file not under a skill, with size, and which skill (if
  any) names its path.
- **Disabled and bundled:** `skills.disabled`, `skills.platform_disabled`, whether `hermes skills opt-out` is in
  place (`.no-bundled-skills`), and the bundled skills that would join the index otherwise.

## Step 2. Each piece of information in its place (section 3)

Go through `SOUL.md`, every `SKILL.md` and every knowledge file. Classify every paragraph: identity / rule /
procedure / knowledge / live data / instructions for a coding agent. Report each one that is not where section 3
puts it: where it is, where it belongs, why.

Also check `SOUL.md` against section 4 (one screen, no paths or commands, few hard rules, no skill table).

## Step 3. Duplicates and contradictions (sections 5.5, 6)

- **Same fact in two places:** terms, thresholds, server or component names, procedures, field names. For each:
  both locations, the exact wording of each, same or different.
- **Contradictions:** any two places that say different things about the same subject. Quote both.
- **Terms:** every internal term used anywhere, where it is defined (should be exactly one place), and terms used
  but never defined.
- **Skills restating SOUL**, and router skills that only point elsewhere.

## Step 4. Gaps (sections 3, 6)

- Knowledge files that no `SKILL.md` index line tells the model when to open.
- Reference files named in an index but missing on disk, and files on disk not named in any index.
- Knowledge outside `skills/` that nothing points to, or that does not reach the pod (`deploy/start.sh` copies
  only `SOUL.md`, `config.yaml` and `skills/`).
- `related_skills` that name skills that do not exist; scripts referenced in a `SKILL.md` that do not exist, or
  are referenced without `${HERMES_SKILL_DIR}`.
- Recurring request types (from the knowledge base and from `check-3` / `check-6` files if present) with no skill.

## Step 5. The index as the model sees it (section 2.2, 5.3)

Write out the index exactly as Hermes would render it: per category, `- name: <first 57 characters>...`, bundled
skills included unless opt-out is in place. Then, for every skill:
- Is the trigger inside the first 57 characters?
- Does it start with the words a request would contain?
- Is it one intent?
- **Overlap:** list every pair of skills whose visible descriptions could both fit one request. These pairs are
  the wrong-skill risk.
- Does `## When to Use` have a "Don't use for ... (use X)" line for each overlapping neighbour?

## Step 6. Routing test (does the right skill load?)

### 6a. Real routing, from Langfuse (every trace in the system)
Ask the owner for three values: the Langfuse URL, the public key and the secret key. Put them only as environment
variables on the command line of this one command. Do not write them to a file, the report, git or memory, and do
not repeat them back.
```bash
LANGFUSE_URL=<url> LANGFUSE_PUBLIC_KEY=<pk> LANGFUSE_SECRET_KEY=<sk> \
  python3 guides/2026-12-24/check_structure.py --kb knowledge-base --langfuse
```
It reads every trace (add `--since 2026-12-01` to narrow it). It downloads only tool calls, not the prompts. If it
stops with `LANGFUSE_MISSING`, a value is missing: ask for it. If it cannot reach the address, add `NO_PROXY=<host>`.

It writes, next to the report:
- In the report: skills loaded and knowledge files read, with counts; general questions answered without reading any
  knowledge file; knowledge files never read; a knowledge file an action skill reads in 60% or more of its runs
  (what it needs every time belongs in the tool's output); traces that read 3 or more knowledge files.
- `routing.md`: one line per trace: the question, the skills loaded, the knowledge read, how many tool calls.

From `routing.md` you judge (the script cannot):
- **Wrong first choice:** a skill loaded and then dropped for another one in the same turn.
- **No skill** for a request that one of the skills covers.
- **A skill that does not fit** the request, or two skills loaded that give different instructions.
- **Unused skills:** loaded by no trace (dead, or never chosen because of their description).
Report examples shortened and without customer data. At the end, tell the owner he can rotate the secret key, since
it passed through this chat.

### 6b. Offline test, for skills with few or no traces

For every skill, write 3 requests that should load it and 1 that should not (it belongs to a neighbour from
step 5). Use real wording from the knowledge base or traces, no customer data.

Then test each request **offline**: give the model only the rendered index from step 5 and the request, and ask
which skill it would load first (or none). Use the same model and endpoint Rafiki uses (ask the owner which
endpoint is allowed; never send knowledge base content, only the index and the request). Record a table:

| Request | Expected | Chosen | OK |
|---|---|---|---|

Every miss: which skill was chosen instead, and the fix (description wording, "Don't use for" line, merge, or a
condition such as `session_platforms`). If the owner approves, confirm the worst misses in stage through Rafiki
itself and read the `skill_view` calls in Langfuse.

---

## Report (`report.md`, Hebrew)

1. **Summary:** counts: skills, knowledge files, findings per step, routing score (correct / total).
2. **Fix first:** the findings that cause wrong answers: contradictions, wrong-skill pairs, triggers past
   character 57, knowledge outside the index.
3. **Every finding:** where, what, the section of `HERMES-INFORMATION-ARCHITECTURE.md`, the proposed fix (old →
   new wording where it is text).
4. **Questions to the owner:** one per line.

Nothing is changed before the owner approves, one item at a time. After approved changes, run steps 5 and 6
again and report the new routing score.

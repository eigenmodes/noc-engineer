# Structure suite: how the LLM runs it, analyses it, and asks the owner

For Claude Code (or any coding agent) in the **bot's repo**: the folder with the real `SOUL.md`, `skills/` and
knowledge base. The standard is `../HERMES-INFORMATION-ARCHITECTURE.md`; quote its section for every finding.

**The goal behind every check:** Rafiki gives an accurate answer by a short path, without loops. A finding matters
in proportion to how much it hurts that goal. Rank everything by it.

## Rules

- **Read-only.** Change no skill, knowledge file, `SOUL.md` or config. Propose; the owner approves one item at a time.
- **The owner reads Hebrew,** plain and short: the exact lines to change and one short "why" each. No dense tables,
  no jargon, no stacked caveats. Everything you write for him is in Hebrew.
- **Nothing committed holds customer data:** no names, numbers, servers or question text from traces. Output stays
  in the git-ignored `out/` folder. Examples in the final report are shortened and anonymised.
- **Credentials:** see stage 2. Never in a file, report, git, memory or a reply.
- **Verify before you report.** Every script finding is checked in the file itself. A false positive is dropped and
  counted, not shown.

---

## Stage 1. Find the inputs yourself; ask only what you cannot find

Look first, then ask in one batch (use the question tool if you have one; at most 4 questions):

| Input | Find it by | Ask only if |
|---|---|---|
| Repo root | the folder with `SOUL.md` and `skills/` | there are several candidates |
| Knowledge folder(s) outside `skills/` | run the suite once without `--kb`: check 6 names candidate folders | none or several look right |
| A skill meant to reach all knowledge (e.g. `user-question`) | a skill whose description is about general questions | unclear; then pass `--explain-skill <name>` |
| Langfuse URL and keys | never found, always asked | always (stage 2) |
| Time window for traces | default: all traces | the owner wants a narrower one |

Also ask, once, if no earlier report answers it: **"What are the 3 most common request types Rafiki gets?"** You need
it for checks 8, 9 and 12.

## Stage 2. Run the suite

Ask the owner for the Langfuse URL, public key and secret key. Put them only as environment variables on the command
line of this one command; do not repeat them back.

```bash
LANGFUSE_URL=<url> LANGFUSE_PUBLIC_KEY=<pk> LANGFUSE_SECRET_KEY=<sk> \
  python3 guides/2026-12-24/structure-suite/suite.py --kb <knowledge folder> --langfuse
```

- `LANGFUSE_MISSING`: a value is missing; ask for it. `LANGFUSE_ERROR ... cannot reach`: add `NO_PROXY=<host>`.
  Any other `LANGFUSE_ERROR`: show the owner the message and run without `--langfuse` (checks 8 and 9 show "did not run").
- It downloads tool calls only, never the prompts. `--since 2026-12-01` narrows it.
- Output folder (printed at the end): `00-summary.md`, `check-1-index.md` ... `check-9-procedures.md`, `routing.md`,
  `findings.json`.

## Stage 3. Analyse each check

Read `00-summary.md`, then each check file and `findings.json`. For every finding: open the file, confirm it,
classify it as **real**, **false positive** (drop it) or **owner decision** (becomes a question).

**Check 1, index.** The rendered index is exactly what the model chooses from. For each cut description, write a new
one of at most 57 characters: the words a request would contain come first, one intent. Show old → new. Anything
important that no longer fits moves to `## When to Use` in the body.

**Check 2, overlap.** Read both skills. Decide which one owns which requests. The fix is a "Don't use for ... (use X)"
line in each `## When to Use`, sharper descriptions, or a merge. If you cannot tell who owns a request type, ask.

**Check 3, body.** Missing `## When to Use` means the model gets no "when" after loading. Draft it from the
description, the procedure and real requests in `routing.md`.

**Check 4, links.** A missing file is real breakage. An unindexed reference file means the model never knows when to
open it: draft the index line ("- references/x.md: <when to read>").

**Check 5, SOUL.** Commands and paths belong in skills. A skill named in SOUL that does not exist is a hard error.
**The accuracy rules** are the ones that stop bluffing, and they belong in SOUL because SOUL is loaded every turn:
cite evidence; never invent values, hosts, metrics or results; a failed or empty source is not evidence that things
are fine; say "don't know" and give the next check; for a general question, read the knowledge file first and say
"not documented" if the topic is not there (this one may live in the skill that answers general questions). The
script finds them by keywords, so confirm each one by reading: a rule that is present but buried in a long
paragraph, or that contradicts another line, counts as missing. Propose each missing rule as one English line under
`## Rules`, and keep SOUL to one screen.

**Check 6, knowledge = information, skill = actions.** Use the reference map:
- A knowledge file no skill points to: which skill needs it, at which step? If none does, is it obsolete? (ask)
- A topic skill that does not point to its own knowledge file (the "for reading" list, `לקריאה`, names them by matching names):
  confirm by reading both; draft the pointer line at the step that needs it.
- "For reading" paragraphs: decide for each. **General explanation of a topic** that has its own knowledge file →
  duplicate: propose deleting it and pointing to the file. **A decision rule for this step** ("above X, check Y") →
  it stays, or better, the tool prints the verdict. Never propose moving a decision rule into the knowledge base.
- A skill with no action at all: is it knowledge dressed as a skill?

**Check 7, context.** A `CLAUDE.md` or `AGENTS.md` in the bot's working directory is loaded into every turn.

**Check 8, usage (the strongest evidence).** Counts are in the check file; one line per trace in `routing.md`.
- **Zero knowledge reads** in many traces: first suspect the `file` toolset (`read_file`) or the path in the pod.
- **Answers with specifics and no evidence** (the bluff list): for each, open the trace. Did a number, host, metric,
  time or cause in the answer come from anywhere? Classify each as **invented** (from nowhere), **from earlier in
  the same conversation** (fine, if the earlier turn had evidence), or **false alarm** (for example, the number was
  only an example). Each invented one is a top finding. Find its cause: an accuracy rule missing from SOUL, a skill
  whose Procedure lets it answer before running a tool, or a general question with no knowledge file to read.
- **General questions answered without knowledge:** for each example, is the topic missing from the knowledge base,
  or is it there but no skill line says when to read it?
- **A file an action skill reads almost every time:** what it reads there (a threshold, an interpretation) belongs
  in the tool's output, so the model does not interpret numbers itself. This removes a turn per run.
- **From `routing.md`, judge** (the script cannot): wrong first choice (a skill loaded, then another); no skill for a
  request a skill covers; a skill that does not fit; two skills with different instructions; skills never loaded.
  Look hardest at traces with many tool calls: they are the loops.

**Check 9, hidden procedures (from Langfuse).** Each candidate is a run of steps (tool + subcommand) that Rafiki
repeats in the same order in many traces, re-inventing a procedure nobody wrote. For each:
- **Confirm it is one intent.** Read the example questions (and more in `routing.md`): the same kind of question?
  If the run serves unrelated questions, it is a common building block, not a procedure; say so and move on.
- **Fixed** (the same thing follows ≥80% of the time): design one composite command, for example
  `noc.py diagnose coupling <server>`. Write its name, inputs, the steps it runs (the run itself), and its output
  under the data-source contract: verdict (normal / suspicious / faulty), the evidence, what data was missing or
  stale, and the next check. Saving: about (steps − 1) turns per such question.
- **Varied:** a command for the fixed part, plus a short skill that says, after it, when to go where (from the
  "what follows" counts). Never fold a decision into the script that only the model can make.
- **Immediate retries** in the run (the same step twice in a row) point to a parameter or error message problem in
  that step: read one trace and propose the error message fix in `noc.py`.
- Name the skill that should call the new command (the check lists the skills loaded in those traces), and what it
  stops doing.
- **`skill_manage` attempts** (if listed): Hermes' own prompt tells Rafiki to record a workflow it worked out, so
  these are procedures it noticed itself. Read those traces: what it tried to write is a draft. In the pod it is
  unreviewed and wiped by the next deploy, so it belongs in git, through the owner.

**Check every design against Hermes' own guidance** (quote the source in the report):
- **Skill, not a tool.** `creating-skills.md` ("Should it be a Skill or a Tool?") says to make it a skill when it can
  be expressed as instructions, shell commands and existing tools. A tool, meaning code inside Hermes, is only for
  auth flows, streaming, binary data, or "custom processing logic that must execute precisely every time" with
  that kind of integration. A new `noc.py` subcommand is a skill's helper script, not a tool.
- **Helper script.** The same guide says to "include helper scripts in `scripts/` — don't expect the LLM to write
  parsers inline every time". Call it as `${HERMES_SKILL_DIR}/scripts/...`, use stdlib only, and have it return
  JSON.
- **Extend, don't add.** `hermes-agent-skill-authoring` says: "Prefer extending an existing skill over creating a
  narrow sibling". Hermes' prompt adds: if a loaded skill "was missing steps ... update it". A hidden procedure
  usually means the loaded skill's Procedure is missing those steps. Patch it before proposing a new skill, which
  would be a new overlap risk in checks 1–2.
- **Shape**, if a skill is changed or added: `## When to Use` with "Don't use for", `## Procedure` with numbered
  steps that each have a checkable completion criterion, `## Pitfalls`, `## Verification`. The description shows
  57 characters, trigger words first. No router skill whose body only points to other skills.
- **Not through `skill_manage` in production.** Hermes' default is for the agent to record skills itself. Here,
  skills come from git with review: suite → owner approval → commit → deploy.

Build nothing yet: the design goes to the report, the owner decides.

Then the three checks only you can do:

**Check 10, placement (section 3).** Classify every paragraph of `SOUL.md`, each `SKILL.md` and each knowledge file:
identity / rule / procedure / knowledge / live data / instructions for a coding agent. Report each one not where
section 3 puts it.

**Check 11, duplicates and contradictions (sections 5.5, 6).** The same fact in two places (terms, thresholds,
component names, procedures, field names): quote both, same or different. Any two places that disagree: quote both.
Every internal term: where it is defined (exactly one place), and terms used but never defined. If a project map
exists (for example `graphify-out/GRAPH_REPORT.md`), use it to find candidates fast, then confirm in the files.

**Check 12, offline routing test (for skills with few or no traces).** For each such skill, write 3 requests that
should load it and 1 that belongs to a neighbour, in real wording (from the 3 request types, the knowledge base or
`routing.md`), no customer data. Give a model only the rendered index from check 1 and the request; record which
skill it picks. Use the endpoint Rafiki uses, after the owner names an allowed one; send no knowledge content.
Table: request | expected | chosen | OK. Every miss gets a fix.

## Stage 4. Connect the checks and rank

Evidence is strongest when checks agree. For example: a skill with a cut description (check 1) that also overlaps a
neighbour (check 2) and shows wrong first choices in `routing.md` (check 8) is a proven cause of wrong answers.

Rank by harm to an accurate, short answer:
1. Invented specifics in real answers (check 8, bluff list) and missing accuracy rules (check 5): an inaccurate
   answer is worse than a slow one.
2. Proven wrong routing or loops (checks 8, 9, 12), with their causes in checks 1–3. A hidden procedure in many
   traces (check 9) is usually the cheapest big win: one command replaces several turns.
3. Contradictions (check 11): the model cannot be accurate when two files disagree.
4. Knowledge Rafiki cannot reach, or general questions answered without it (checks 6, 8).
5. Interpretation an action repeats every run (check 8): move it into the tool's output.
6. Hard breakage: missing files, SOUL naming a missing skill (checks 4, 5).
7. Everything else, briefly.

Pick the **top 5** for the report. The rest go to a short list.

## Stage 5. Ask the owner

Ask only what the files cannot answer. Each question is one decision, names the item, shows the evidence in one line
and offers concrete options with your recommendation first. At most 4 per round; the next round waits for answers.
Templates:

- **Overlap:** "Skill A and skill B both fit requests like "<short example>". Who should own them? (A recommended
  because …) / B / split: A for …, B for …"
- **Orphan knowledge:** "No skill points to `<file>`. Which skill needs it, and at which step? / It is obsolete."
- **Description:** "The model sees only "<57 chars>…" of skill X. Approve: "<new>"? / change / leave"
- **Missing knowledge:** "<N> general questions were answered without reading knowledge, for example "<short>".
  Is the topic missing from the knowledge base, or is it in `<file>` under another name?"
- **Repeated interpretation:** "Skill X reads `<file>` in <N>% of runs for <the threshold>. Move it into the tool's
  output (prints normal / suspicious / faulty and why)?"
- **Hidden procedure:** "In <N> questions like "<short example>", Rafiki runs <a → b → c> (avg <K> tools, <S> s).
  Turn it into `<command>` that returns <verdict + evidence>? (recommended) / a skill only / leave"
- **Duplicate explanation:** "Skill X explains <topic>, which `<file>` also explains. Delete it from the skill and
  point to the file?"
- **Contradiction:** "`<file A>` says "<a>", `<file B>` says "<b>". Which is right?"
- **Invented answer:** "In "<short question>" Rafiki answered "<the specific>" with no tool and no knowledge read.
  Add the rule "<missing rule>" to SOUL / make step 1 of `<skill>` run `<tool>` first? (recommended) / it was fine"
- **Context (once):** the 3 most common request types; which skill is meant for general questions.

Do not ask what you can check, do not ask for approval of a whole list at once, do not ask open "what do you think"
questions.

## Stage 6. Final report: `final-report.md` (Hebrew), in the same output folder

1. **Bottom line** (3 lines): the state, the single biggest cause of inaccurate or long answers, and the first fix.
2. **Top 5 fixes:** for each: the evidence (which checks, numbers), the exact change (old → new, file and line), why
   in one line, and "ממתין לאישור".
3. **Questions waiting for the owner,** numbered, in the stage 5 format.
4. **The rest,** one line each.
5. **What was fine,** and **what was not checked** (for example: check 8 did not run).
6. Counts: findings per check, false positives dropped, routing score from check 12, procedure candidates from check 9.

Then tell the owner, in a few Hebrew lines: the bottom line, the first question, and that the secret key passed
through this chat, so he may rotate it.

## Stage 7. After approval

Apply only approved items, one per commit, in the owner's repo, following his git rules. Then run the suite again
(same command), compare `00-summary.md` with the previous run, and report what changed. For routing fixes, check
again in check 8 after a few days of real traffic, or rerun check 12 at once. For a new composite command, check 9 should show the old run of steps
shrinking in the following days.

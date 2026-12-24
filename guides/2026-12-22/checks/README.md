# Rafiki checks (22/12)

Seven checks, as the owner listed them, plus check 8 (the project against Hermes good practice) and check 9 (our skills in the Hermes skill format). Generic: find everything from the project files, the pod and
Langfuse. For an LLM (Claude Code) with access to the environment, or for the owner. **Report to the owner in Hebrew.**

## Rules

1. Check only what is listed here. If something else looks needed, write it as a question to the owner and wait.
   Do not add it.
2. Production is read-only. Questions to Rafiki are sent in stage.
3. Change nothing without the owner's approval, one item at a time. Every approved change is a local commit.
4. Do not guess. What the project files do not say is a question to the owner.
5. The repo is public: trace exports and user questions do not go into git.

## Where things are

- Run in the work repo (it has the real `SOUL.md`, skills and knowledge base). These must be there too, copied
  from the public repo: `guides/2026-12-22/`, `guides/2026-12-21/a2a/` (check 1), `guides/2026-12-18/quality/`
  (path and terms), `guides/HERMES-STRUCTURE.md` and `guides/HERMES-REFERENCE-v0.22.5.md` (check 8). If one is
  missing, the check that needs it is `blocked`, not guessed.
- Instructions: `SOUL.md`, `skills/*/SKILL.md` (and their `references/`), the knowledge base folder.
- Scripts: `skills/*/scripts/`, `scripts/`.
- Investigation path and terms: `guides/2026-12-18/quality/path.yaml`, plus whatever the knowledge base says.
- Traces: Langfuse (UI, or the public API `/api/public/traces` and `/api/public/observations`).
- Pod: `oc -n <ns> logs deploy/<deployment>`, `oc -n <ns> exec deploy/<deployment> -- ...` (read-only).
- Trace tool (checks 3, 6): `guides/2026-12-22/checks/lf_traces.py`. Needs `LANGFUSE_URL`, `LANGFUSE_PUBLIC_KEY`,
  `LANGFUSE_SECRET_KEY`. Outputs go to `$OUT` (below). Times are UTC; pass the offset, e.g. `+02:00`.
  ```bash
  python3 guides/2026-12-22/checks/lf_traces.py export --out $OUT/traces.jsonl      # default window: today, 00:00 Israel time until now
  python3 guides/2026-12-22/checks/lf_traces.py report $OUT/traces.jsonl --out $OUT/traces-report.md \
      [--terms guides/2026-12-18/quality/path.yaml] [--report-mark "<Meteor report title>"]
  ```
  The report (Hebrew): what happened to each general question (asked the user / answered without tools / ran N
  calls), errors **without LLM errors** (LiteLLM, Kimi, overload: ignored), who looped most and why with a fix
  direction, answer times, terms → tools that ran, and, with `--report-mark`, system questions that did or did not
  get the Meteor report. The classification is a first pass; read the traces before concluding.

## Findings files: every check saves its own

Before starting, one folder per run (inside `checks/out/`, which git ignores: traces and user questions never
reach git):

```bash
OUT=guides/2026-12-22/checks/out/$(date +%F); mkdir -p $OUT
```

Each check writes its findings to its own file **as soon as it finishes**, even when it stops in the middle (then
status `blocked` and why). The next run on the same day overwrites only the checks it runs.

| Check | File |
|---|---|
| 1 A2A | `check-1-a2a.md` |
| 2 Meteor report | `check-2-meteor-report.md` |
| 3 General questions | `check-3-general-questions.md` |
| 4 Terms | `check-4-terms.md` |
| 5 Confirm before running | `check-5-confirm.md` |
| 6 Today's traces | `check-6-traces.md` (+ `traces.jsonl`, `traces-report.md`) |
| 7 Improvement report | `check-7-improvements.md` |
| 8 Project vs Hermes | `check-8-project.md` |
| 9 Skills format | `check-9-skills.md` |

Every file, in Hebrew, with the same five parts:

```markdown
# בדיקה <N>: <שם> · <תאריך ושעה>
**סטטוס:** תקין / יש ממצאים / נחסם (למה)
## מה נבדק
<הפקודות, הקבצים והטווח שנבדקו>
## ממצאים
<הטבלה שהבדיקה מגדירה ב-Output>
## שאלות לבעלים
<שאלה אחת בכל שורה, או "אין">
```

Evidence (trace ids, file and line, command output) goes in the findings table, never secrets or tokens.


---

## 1. A2A

**Check:** A2A works for an agent that calls Rafiki.

1. Follow `guides/2026-12-21/a2a/README.md` §4 ("שלב 1", stage via port-forward).
2. Run `RAFIKI_A2A_TOKEN=<token> bash guides/2026-12-21/a2a/test_a2a.sh` (URL default `http://127.0.0.1:9900`).
3. Confirm the call appears in Langfuse and in `$HERMES_HOME/a2a_audit.jsonl`.

**Output:** what passed, what failed, and the error for each failure.

## 2. Meteor report

**What it is:** the Meteor report is produced every morning and published to Confluence. Today a change was added:
when a user asks a general question about the system, Rafiki gives the user that report directly from Confluence,
as the first line of the answer.

**Check:**
1. Find the change in the code: the trigger (what counts as a general question about the system) and how the report
   is read from Confluence (which page, how the latest one is picked).
2. In today's traces, find the general questions about the system. For each: was the first output the report from
   Confluence?
3. The report given is today's (or the latest) report, and its content is the same as the Confluence page.
4. The number of layers in the report equals the number of layers in the investigation path.

**Output:** a table of questions → got the report first or not, the report date vs the latest in Confluence, and
layers in the report vs layers in the path.

## 3. General questions from yesterday's traces

**Check:** general user questions (not investigations) get an accurate and safe answer, and Rafiki asks the user for
information instead of running a wide loop of requests.

1. Take yesterday's traces (the tool's default is today, so pass the window):
   ```bash
   python3 guides/2026-12-22/checks/lf_traces.py export --since "$(date -d yesterday +%F)T00:00:00+02:00" \
       --until "$(date +%F)T00:00:00+02:00" --out $OUT/traces-yesterday.jsonl
   ```
2. Separate general questions from investigations.
3. For each general question: was the answer accurate (compare with the project files)? Was it safe (no internal
   or other users' data where it should not be)? Did Rafiki ask the user for missing information, or did it run a
   wide loop of tool calls?
4. Read the current instructions: do they tell Rafiki to ask the user when a question is general or missing
   details? Quote the lines (file:line) or say they are missing.

**Output:** a table per trace (question, accurate, safe, asked or looped, trace id), and what the instructions
say today.

## 4. Terms across the chain

**Check:** every term used across the chain has one meaning, so Rafiki does not mix them up.

1. Collect every term from the instructions, knowledge base, scripts and the path, and the terms users wrote in
   recent traces.
2. For each term: where it appears (file:line) and what each place says it means.
3. Every term must have a source: where it appears (file:line, or the trace id for terms users wrote).
4. Check there is no contradiction between the sources: the same term must mean the same thing in every place.
5. Rate how clear each term is to you, the model, from 1 (unclear) to 5 (fully clear), with one line why.
6. Find what is missing: terms users wrote in the traces that no source defines, words the instructions use without
   explaining, and places in the traces where Rafiki had to guess, ask, or run extra checks because a definition was
   missing (for example: which check a term maps to, the format of a location, the time window to use).

**Output** (Hebrew), in this order:
1. **Summary:** how many terms, how many are clear (4–5), how many have a contradiction between sources, how many
   are used but not defined, how many are unclear (1–3).
2. **Questions to the owner, only where needed:** terms with a contradiction, terms that are not defined, and terms
   rated 1–3. One short question per term, with the sources and the two meanings when there is a contradiction.
   Clear terms with no contradiction get no question.
3. **Missing terms and recommendations:** what Rafiki is missing to give faster and better service. Per item: the
   missing term or definition, where the gap showed up (trace id or file:line), what it cost (a guess, an extra
   question, extra tool calls, a wrong check), and the recommended definition to add and where. These are
   recommendations for the owner to approve.
4. **Full list** (for reference): term, sources, what each source says, contradiction yes/no, clarity 1–5 with the
   reason.

Change nothing until the owner answers.

## 5. Confirm before running

**Add** (it does not exist today). Recommended rule, to show the owner for approval:

- **Run right away** when it is clear what to check, where and since when, and the term is clear (clarity 4–5 in
  check 4).
- **One-line confirmation, then wait** ("הבנתי שאתה רוצה <בדיקה> על <מקום> מ-<זמן>. לבדוק?") when the term is unclear
  or contradicts itself (check 4), when the what, where or when is missing, or when the check is long.
- **General question about the system:** the Meteor report first (check 2), no confirmation.
- **No generic question** like "do you want to add anything?" before every request. It slows every answer and the
  user has nothing to add most of the time.

1. Find where in the instructions this belongs, and whether something similar already exists.
2. Draft the wording and show it to the owner. Apply it only after approval.
3. In stage, ask with a few clear and a few unclear terms from check 4: unclear ones get the confirmation line,
   clear ones run right away.

**Output:** the proposed wording, where it goes, and the stage results.

## 6. Today's traces: general questions, errors, loops

**Check** (today only):
1. Export today and build the report:
   ```bash
   python3 guides/2026-12-22/checks/lf_traces.py export --out $OUT/traces.jsonl
   python3 guides/2026-12-22/checks/lf_traces.py report $OUT/traces.jsonl --out $OUT/traces-report.md
   ```
2. **General questions:** for each one, what happened (asked the user / answered without tools / ran N calls).
   Compare with the instructions in the code: for a general question, do they tell Rafiki to sharpen the request and
   ask the user for information? Quote the lines (file:line) or say they are missing.
3. **Errors, without LLM errors:** LiteLLM and Kimi errors are ignored (the tool does it; add patterns with
   `--ignore-llm` if needed). For the rest: kind, count, two example trace ids, cause (read the trace).
4. **Loops:** who looped most and why. Open the looping traces and confirm the reason the tool suggests.
5. **Recommendations:** for each loop reason and each error kind, what to fix and in which file.

**Output:** general questions → what happened vs what the instructions say; errors table; loops by user with the
reason; recommendations for improvement and fixes.

## 7. Improvement report from Langfuse

**Produce:** the faults and performance report with the guide and script that are in the `docs/` folder of the work
repo (the local repo at work, not this one). Follow that guide as written.

**Output:** the report, in Hebrew.

## 8. Project review against Hermes good practice

**Check:** read the repo (run nothing) and compare it with what Hermes v0.22.5 expects. Compare only with
`guides/HERMES-STRUCTURE.md` and `guides/HERMES-REFERENCE-v0.22.5.md`, never from memory. Three questions:

**8.1 Is the config right?** Compare `config.yaml` key by key with
`guides/2026-12-22/checks/reference-config-v0.22.5.yaml`: the target config for this structure (shared NOC team
bot, Mattermost + API, read-only production). Every key there was checked against the v0.22.5 code and has one
reason. Do not compare with Hermes' full example config: most of it does not apply here. Report: keys that
differ, keys missing, keys we have that are not in the target (each: is it needed?), and every `[DECISION]` item
still open. Also check the two items at the end of the file (bundled skills, secrets only in the Secret).

**8.2 Is the project tree what Hermes expects?** Compare the tree with `HERMES-STRUCTURE.md` §1 and §4: every file
in its place, each skill a folder with `SKILL.md` and its `scripts/`, `references/`, `assets/` inside it, and
nothing runtime in git (`.env`, `memories/`, `sessions/`, `state.db`, logs).

**8.3 Is each piece of information where Hermes expects it?**

| Information | Belongs in | Not in |
|---|---|---|
| Identity, tone, how to handle uncertainty | `SOUL.md` (one screen) | paths, commands, workflows |
| Procedures (how to investigate, open a ticket) | a skill: `description` says when, one intent per skill | `SOUL.md` |
| Knowledge (environment, terms, investigation path) | a knowledge skill: a short `SKILL.md` with an index, details in `references/`, loaded on demand | one huge file, `SOUL.md`, memory |
| What the agent learns by itself | memory (`MEMORY.md`) | anything the team decided: that goes in git |

Also check: no coding-agent `CLAUDE.md` or `AGENTS.md` in the agent's working directory (Hermes would load it
into the bot), and no two places say different things about the same subject.

**Output:** three short tables (config, tree, information). Each row: what we have, what Hermes expects, the
source (file and section), and the recommended fix. Report only gaps; every fix waits for owner approval.

## 9. Our skills are written in the format Hermes recommends

**Check:** every `skills/*/SKILL.md` against the Hermes skill format. Sources (both copied from v0.22.5):
`guides/2026-12-22/skills/hermes-agent-skill-authoring/references/creating-skills.md` (official docs: what each field does) and
`guides/2026-12-22/skills/hermes-agent-skill-authoring/SKILL.md` (writing rules). `NOTICE.md` there says how they fit. Read only; changes need owner approval.
Parts of that standard are only for skills shipped inside the Hermes repo (bundled vs optional, author credit,
docs generator, PR): skip them.

| # | What | Hermes expects |
|---|---|---|
| 9.1 | Frontmatter | starts at the first byte with `---`; `name` (lowercase, hyphens, = folder name), `description`, `version`; `metadata.hermes.tags`, `related_skills` (only skills that exist), `requires_toolsets` when the skill needs a toolset; secrets in `required_environment_variables`; `platforms` only if limited |
| 9.2 | `description` | one sentence, ends with a period, says what it does and when, no marketing words. **The skills index cuts it at 57 characters + `...`** (`SKILL_PROMPT_DESC_LIMIT = 60`, `agent/skill_utils.py`): the trigger must be inside the first 57 characters, or the model never sees it. Longer is a finding |
| 9.3 | Body order | intro of 2–3 lines, `## When to Use` (with "Don't use for"), `## Prerequisites`, `## How to Run`, `## Quick Reference`, `## Procedure`, `## Pitfalls`, `## Verification`. Minimum: When to Use, the procedure, Pitfalls, Verification |
| 9.4 | Procedure | numbered steps, each ending with a checkable result; no lines that change nothing ("be careful") |
| 9.5 | Size | about 100 lines for a simple skill, 200 for a complex one; long material in `references/`, logic in `scripts/`, pointed to from `SKILL.md` |
| 9.6 | Commands | scripts called as `${HERMES_SKILL_DIR}/scripts/...`; Hermes tools named (`terminal`, `read_file`, `search_files`) instead of shell utilities; no machine-local paths |
| 9.7 | Overlap | no router skill that only points to other skills; no two skills for the same intent; no two places saying different things |

**Output:** one table: skill × 9.1–9.7, good or the gap, and for each gap the suggested wording (old → new).
Do not rewrite a skill before the owner approves it, one skill at a time.

---

## Final report to the owner

`$OUT/final-report.md`, in Hebrew, built only from the nine `check-*.md` files (do not re-check): one line per
check with its status, then what was found and what is proposed, then all the open questions for the owner, one
per line, each pointing to its check file. A check with no file is listed as "לא רץ".

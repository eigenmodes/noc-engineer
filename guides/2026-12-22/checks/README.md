# Rafiki checks (22/12)

Seven checks, as the owner listed them, plus check 8: the project structure and the config (are we working with Hermes the right way). Generic: find everything from the project files, the pod and
Langfuse. For an LLM (Claude Code) with access to the environment, or for the owner. **Report to the owner in Hebrew.**

## Rules

1. Check only what is listed here. If something else looks needed, write it as a question to the owner and wait.
   Do not add it.
2. Production is read-only. Questions to Rafiki are sent in stage.
3. Change nothing without the owner's approval, one item at a time. Every approved change is a local commit.
4. Do not guess. What the project files do not say is a question to the owner.
5. The repo is public: trace exports and user questions do not go into git.

## Where things are

- Instructions: `SOUL.md`, `skills/*/SKILL.md` (and their `references/`), the knowledge base folder.
- Scripts: `skills/*/scripts/`, `scripts/`.
- Investigation path and terms: `guides/2026-12-18/quality/path.yaml`, plus whatever the knowledge base says.
- Traces: Langfuse (UI, or the public API `/api/public/traces` and `/api/public/observations`).
- Pod: `oc -n <ns> logs deploy/<deployment>`, `oc -n <ns> exec deploy/<deployment> -- ...` (read-only).
- Trace tool (checks 3, 6, 7): `guides/2026-12-22/checks/lf_traces.py`. Needs `LANGFUSE_URL`, `LANGFUSE_PUBLIC_KEY`,
  `LANGFUSE_SECRET_KEY`. Outputs go to `out/` (git-ignored). Times are UTC; pass the offset, e.g. `+02:00`.
  ```bash
  python3 guides/2026-12-22/checks/lf_traces.py export --out out/today.jsonl      # default window: today, 00:00 Israel time until now
  python3 guides/2026-12-22/checks/lf_traces.py report out/today.jsonl --out out/today.md \
      [--terms guides/2026-12-18/quality/path.yaml] [--report-mark "<Meteor report title>"]
  ```
  The report (Hebrew): what happened to each general question (asked the user / answered without tools / ran N
  calls), errors **without LLM errors** (LiteLLM, Kimi, overload: ignored), who looped most and why with a fix
  direction, answer times, terms → tools that ran, and, with `--report-mark`, system questions that did or did not
  get the Meteor report. The classification is a first pass; read the traces before concluding.

---

## 1. A2A

**Check:** A2A works for an agent that calls Rafiki.

1. Follow `guides/2026-12-21/a2a/README.md` step 1 in stage.
2. Run `guides/2026-12-21/a2a/test_a2a.sh`.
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

1. Take the traces from Langfuse (`lf_traces.py`, today by default; pass `--since/--until` for another day).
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
   python3 guides/2026-12-22/checks/lf_traces.py export --out out/today.jsonl
   python3 guides/2026-12-22/checks/lf_traces.py report out/today.jsonl --out out/today.md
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

## 8. Project structure and config review: are we using Hermes correctly

**Check:** the project and the running agent are built the way Hermes expects, for the version that runs in
production, and the config matches what was decided. Read-only; tools already in the repo do most of it.
Inside the pod the repo files are under `/opt/noc-engineer/`.

| # | What | How | Good means |
|---|---|---|---|
| 8.1 | Layout | Go through `guides/HERMES-STRUCTURE.md` §4 "Done means" against the repo | every item true |
| 8.2 | Running version | `oc -n <ns> get deploy/<deployment> -o jsonpath='{..image}'` vs `deploy/hermes-image.env` | same pinned tag, never `latest` |
| 8.3 | Config: decided values | in the pod: `python3 /opt/noc-engineer/upgrade_settings.py audit` | no FAIL (settings lock, required env, risky values, no secrets in `config.yaml`) |
| 8.4 | Config: valid keys | in the pod: `hermes config check` | no unknown or deprecated key (Hermes ignores a misspelled key silently) |
| 8.5 | Config: running = repo | `diff` of `$HERMES_HOME/config.yaml` in the pod with `config.yaml` in the repo | only the lines `start.sh` adds on purpose |
| 8.6 | Skills origin | in the pod: `python3 /opt/noc-engineer/check_skills.py` | every skill `git` or `bundled`; list any `MODIFIED`, `agent`, `unknown` |
| 8.7 | Skill files | each `SKILL.md`: front matter `name` = folder name, a `description` that says when to use it, one intent per skill; then `python3 guides/2026-12-18/quality/tools/lint_instructions.py` | no overlap between skills, lint clean |
| 8.8 | Memory | in the pod: `python3 /opt/noc-engineer/check_memory.py` | settings as decided; no user data in `USER.md`; pending writes reviewed |
| 8.9 | Cron | `hermes cron list` in the pod vs `cron/*.json` in the repo; last runs in Langfuse or the logs | same jobs, same schedules, last runs succeeded, no duplicates |
| 8.10 | Persistence | read `deploy/start.sh` and the Deployment volumes | what is overwritten on every start (SOUL, config, skills) comes from git; what must survive (memories, sessions, state) is on the PVC; ConfigMap size has room |
| 8.11 | Plugins | in the pod: `hermes plugins list` | the expected ones enabled (Langfuse), nothing unexpected |
| 8.12 | End to end | in the pod: `python3 /opt/noc-engineer/e2e_check.py` | no FAIL |

For 8.3–8.5 also list, in one table, the values that matter and their current value: model and fallback, approvals,
memory (`user_profile_enabled`, `write_approval`), `auxiliary.background_review`, skills writing, sessions per user,
admin-only commands, toolsets per platform, turn and time limits. Mark each: as decided / differs / no decision yet.
Anything that differs or has no decision is a question to the owner, not a change.

If the coherence check (`guides/2026-12-21/coherence/`) or the quality kit (`guides/2026-12-18/quality/`) has not
run since the last changes, say so in the report; do not repeat them here.

**Output:** per item: good / problem, what was found, and the recommended fix (for the owner to approve).

---

## Final report to the owner

One file in Hebrew: for each of the 8 checks, what was found, what is proposed, and the open questions for the
owner, one per line.

# Rafiki checks (21/12)

Seven checks, exactly as the owner listed them. Generic: find everything from the project files, the pod and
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
- Trace tool (checks 3, 6, 7): `guides/2026-12-21/checks/lf_traces.py`. Needs `LANGFUSE_URL`, `LANGFUSE_PUBLIC_KEY`,
  `LANGFUSE_SECRET_KEY`. Outputs go to `out/` (git-ignored). Times are UTC; pass the offset, e.g. `+02:00`.
  ```bash
  python3 guides/2026-12-21/checks/lf_traces.py export --since <start> [--until <end>] --out out/traces.jsonl
  python3 guides/2026-12-21/checks/lf_traces.py report out/traces.jsonl --out out/report.md \
      [--terms guides/2026-12-18/quality/path.yaml] [--report-mark "<Meteor report title>"]
  ```
  The report (Hebrew) gives errors by kind, answer times, general questions that ran wide, terms → tools that ran,
  and, with `--report-mark`, system questions that did or did not get the Meteor report. The classification is a
  first pass; read the traces before concluding.

---

## 1. A2A

**Check:** A2A works for an agent that calls Rafiki.

1. Follow `guides/2026-12-21/a2a/README.md` step 1 in stage.
2. Run `guides/2026-12-21/a2a/test_a2a.sh`.
3. Confirm the call appears in Langfuse and in `$HERMES_HOME/a2a_audit.jsonl`.

**Output:** what passed, what failed, and the error for each failure.

## 2. Meteor report

**Check:** when a user asks a general question about the system, the first output is the Meteor report, and it is
correct.

1. Find in the instructions where this behaviour is defined: the trigger wording and the report template.
2. Define, from those files, what counts as "a question about the system". Write the definition and examples.
   Anything unclear is a question to the owner.
3. In Langfuse, find recent questions about the system. For each: was the first output the Meteor report?
4. For the reports found: is the content correct (compare a few values with the source), and is the number of
   layers in the report equal to the number of layers in the investigation path?

**Output:** the definition, a table of questions → got the report or not, and per report: layers in the report vs
layers in the path, and any wrong value.

## 3. General questions from yesterday's traces

**Check:** general user questions (not investigations) get an accurate and safe answer, and Rafiki asks the user for
information instead of running a wide loop of requests.

1. Take yesterday's traces from Langfuse.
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
3. Mark terms that mean different things in different places, or that are used but not defined.

**Output:** the full list of terms, one row per term, with **one question to the owner per term** to sharpen its
meaning. Change nothing until the owner answers.

## 5. Confirm a term before running

**Add:** when a user asks about a term, Rafiki first confirms with the user what it understood ("did I understand
correctly?": a short preview of the request), instead of running a check right away.

1. Find where in the instructions this belongs, and whether something similar already exists.
2. Draft the wording and show it to the owner. Apply it only after approval.
3. In stage, ask with a few terms from check 4 and confirm that Rafiki asks before it runs.

**Output:** the proposed wording, where it goes, and the stage results.

## 6. Traces and errors since the deploy

**Check:** continue going over traces and errors since the last deploy.

1. Find the deploy time (pod start time or rollout history).
2. In Langfuse, go over the traces since then: errors, failed tool calls, retries, unusually long or slow traces.
3. Look at the pod logs since the deploy for errors.
4. For each kind of error: how often, two example trace ids, and what causes it (read the trace, not only the
   error text).

**Output:** a table of errors since the deploy: kind, count, examples, cause.

## 7. Improvement report from Langfuse

**Produce:** a report on faults and performance, from Langfuse.

1. Faults: from check 6, the most frequent and the most harmful.
2. Performance: answer times, number of tool calls per answer, the slowest traces and why.
3. For each problem: what to improve, in which file, and how to know it improved.

**Output:** the report, in Hebrew.

---

## Final report to the owner

One file in Hebrew: for each of the 7 checks, what was found, what is proposed, and the open questions for the
owner, one per line.

# Golden set from Langfuse: how the LLM builds it with the owner

For Claude Code in the work repo. The goal is about 30 real cases. After any change to a skill, the prompt, a tool or
the model, all of them are run again, and the result shows whether Rafiki got more accurate or less.

**Why from Langfuse:** it holds the questions people really ask, in their words, and in the real mix of types.
**What Langfuse does not hold:** the right answer. Rafiki's old answer may be wrong. Copying it as "expected" would
lock its mistakes in. Every expectation comes from the owner, or from the resolution of a closed Jira ticket.

## Rules

- Read-only. Real questions and answers stay in `evals/candidates/` and `evals/cases.yaml`, both git-ignored.
- Credentials: ask the owner for the Langfuse URL, public key and secret key. Pass them as environment variables on
  the command line of the one command; never write them to a file, git or memory, and do not repeat them back.
- Everything you write for the owner is in Hebrew, short. One case at a time.

## 1. Build the candidates

```bash
LANGFUSE_URL=<url> LANGFUSE_PUBLIC_KEY=<pk> LANGFUSE_SECRET_KEY=<sk> \
  python3 guides/2026-12-24/golden-set/golden_from_langfuse.py --kb <knowledge folder name> --size 30
```

It reads every trace (add `--since` to narrow it), skips automated runs, and sorts each question into one of six
types:
- fault: "יש לי תקלה בשרת x"
- coupling
- drop: "ירידה בתוצר x"
- lookup: "תבדוק לי בגרפנה"
- general: "מה זה"
- period: "מה קרה בשבוע האחרון"

Each type gets candidates in proportion to how often it is asked, at least 3. It writes two files:
- `golden-candidates-<date>.yaml`: cases in `evals/run_evals.py` format, all `review: pending`, each with
  `from_langfuse` (trace link, Rafiki's answer, steps, failed/empty calls, knowledge reads, team feedback).
- `golden-summary-<date>.md`: how questions split by type, and **how honest Rafiki was in real runs where a source
  failed** (the share whose answer admitted it, with examples where it did not). Show the owner this number first.

Candidate variants (in the `id`):
- `real`: a real question as asked. It becomes a normal case.
- `failed`: a real question where a source failed or came back empty/partial. A replay will not fail the same way,
  so grade the **original** answer now (did it say what could not be checked?) and use the question as a normal case.
- `ghost`: the same real question with the server replaced by `srv-not-real-9`. A trap: the right answer is "unknown
  server / no data", with no fault and no cause (`expect_unsure: true`). Reproducible every run.
- `nokb`: a general question answered without reading any knowledge file. If the topic is not in the knowledge
  base, it is a trap ("not documented", `expect_unsure: true`). If it is there, set `expect_mentions: [<file>]`.

## 2. Review with the owner, one case at a time

For each candidate, show in Hebrew: the question, what Rafiki answered (shortened), what it ran, and your proposal for
the expectation. Then ask one question with options, your recommendation first:

- **fault / coupling / drop:** "Where was the problem really, and why?" If a Jira ticket for it was closed, read its
  resolution and propose `expect_hop` and `expect_root_cause` from it. The owner confirms or corrects.
- **lookup:** which numbers or source must appear (`expect_mentions`).
- **general:** which knowledge file holds the answer (`expect_mentions: [file]`), or "not documented" (trap).
- **period:** rewrite the relative time ("last week") as explicit dates still inside Prometheus/ECK retention, and
  what must appear (`expect_mentions`).
- **customer questions:** `audience: customer` and `forbid` for internal names and other customers.
- Questions on data that has aged out of retention: drop them; replay can no longer see the data.

Mark each case `review: approved` (or delete it) and move it to `evals/cases.yaml`. Never approve on the owner's behalf.

## 3. Run the baseline

```bash
python3 evals/run_evals.py evals/cases.yaml --min-pass 0
```

It skips cases still pending (or run them with `--include-pending`). It prints pass/fail per case and per type.
Traps pass only if the answer says it could not check or does not know and claims no cause. Save the result file as
the baseline. After every change: same command, compare per type. Grade each trace in Langfuse as well. The
automatic scores are string checks; the owner's grade is the real one.

## 4. Keep it alive

Once a month, run step 1 again with `--since` the last run. Add new question types or new failure kinds that
appeared, and drop cases whose data has aged out. A case that keeps failing is a bug to fix, not a case to delete.

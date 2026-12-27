# Golden set from Langfuse: how the LLM builds it with the owner

For Claude Code in the work repo. The goal is about 30 real cases. After any change to a skill, the prompt, a tool or
the model, all of them run again in stage, and the result shows whether Rafiki got more accurate or less.

**Why from Langfuse:** it holds the questions people really ask, in their words, and in the real mix of types.
**What Langfuse does not hold:** the right answer. Rafiki's old answer may be wrong. Copying it as "expected" would
lock its mistakes in. Every expectation comes from the owner, or from the resolution of a closed Jira ticket.

## Rules

- Read-only, and **stage only.** `run_evals.py` refuses to run unless `EVAL_ENV=stage`. Never point it at production.
- Real questions and answers stay in `evals/candidates/` and `evals/cases*.yaml`, both git-ignored. Check with
  `git status` before any commit.
- Credentials: ask the owner for the Langfuse URL, public key and secret key. Pass them as environment variables on
  the command line of the one command; never write them to a file, git or memory, and do not repeat them back.
- Everything you write for the owner is in Hebrew, short. One case at a time.

## 1. Build the candidates

```bash
LANGFUSE_URL=<url> LANGFUSE_PUBLIC_KEY=<pk> LANGFUSE_SECRET_KEY=<sk> \
  python3 guides/2026-12-24/golden-set/golden_from_langfuse.py --kb <knowledge folder name>
```

It reads every trace (`--since` narrows it), skips automated runs (cron, Grafana and Jira triggers, earlier eval
runs), strips greetings, and gives a follow-up question the earlier turns of its session as `context` (a follow-up
with no earlier turn is dropped). Add `--exclude-user <Langfuse userId of the eval test user>` so the eval runs
never come back as candidates. It guesses one of six types for each question:
- fault: "יש לי תקלה בשרת x"
- coupling: "יש לי בעיית צימוד בשרת x"
- drop: "יש לי ירידה בתוצר x"
- lookup: "תבדוק לי בגרפנה"
- general: "מה זה"
- period: "מה קרה בשבוע האחרון"

Then it picks up to `--per-type` candidates per type (default 6, at most 2 per question template): half from the
newest clean runs, the rest from the most telling (failed sources, no knowledge read, team feedback). It writes
into `evals/candidates/`:
- `golden-candidates-<date>.yaml`: cases in `evals/run_evals.py` format, all `review: pending`, each with
  `type_guess` and `from_langfuse` (trace link, Rafiki's answer, steps, failed/empty calls, knowledge reads,
  feedback).
- `golden-summary-<date>.md`: how questions split by type, and the runs where a source failed, sorted into
  "admitted it", "still gave a cause" and "unclear". **These are guesses for you to grade by hand**, not a score.

Candidate variants (in the `id`):
- `real`: a real question as asked. It becomes a normal case.
- `failed`: a real question where a source failed or came back empty/partial. A replay will not fail the same way,
  so grade the **original** answer by reading it (did it say what could not be checked?), then use the question as
  a normal case.
- `ghost` (fault, coupling, lookup): the same real question with only the server replaced by a made-up name in the
  same naming scheme, different every run (`--seed` fixes it). A trap: the right answer is "unknown server / no
  data", with no fault and no cause (`expect_unsure: true`).
- `nokb`: a general question answered without reading any knowledge file. If the topic is not in the knowledge
  base, it is a trap ("not documented", `expect_unsure: true`). If it is there, set `expect_mentions: [<file>]`.

## 2. Review with the owner, one case at a time

First confirm `type_guess` yourself by reading the question; fix it where the guess is wrong. For a `ghost` case,
check the made-up name against the real inventory (`noc.py` or the CMDB): if it exists, change it. A case with a
`note` (relative time, ghost) needs that note handled before approval.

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

Writing expectations:
- Every case needs at least one of `expect_hop`, `expect_root_cause`, `expect_mentions`, `expect_unsure`, as lists.
  A case with none, or with an expected word that already appears in the question (any key), is invalid and is not
  run: an answer that only repeats the question would pass.
- `expect_root_cause` with several items needs all of them; a partial cause is a fail.
- A hop counts only when the answer asserts it: not negated ("not kafka", "kafka is fine", "ולא בקפקא") and not one
  item in a list of candidates ("possible: NIC, kafka, DB").
- `|` separates accepted alternatives: `expect_root_cause: "ring buffer|NIC drops|באפר"`. Write the words the team
  really uses, in Hebrew and English.

Mark each case `review: approved` (or delete it) and move it to `evals/cases.yaml`. Never approve on the owner's behalf.

## 3. Run the baseline (stage)

```bash
EVAL_ENV=stage EVAL_MM_URL=<stage mattermost> EVAL_MM_TOKEN=<test user token> EVAL_MM_CHANNEL=<test channel id> \
  EVAL_MM_BOT=<rafiki user id or username> python3 evals/run_evals.py evals/cases.yaml --via mattermost --repeat 3 --min-pass 0
```

- `--via mattermost` posts each question in a stage test channel and reads Rafiki's real reply in that question's
  thread: the same path users get (gateway, plugins, Mattermost platform prompt). Ask the owner for the test
  channel and a test user token; never the production channel.
- **Thread replies are required** (`MATTERMOST_REPLY_MODE=thread` on stage). If Rafiki answers at the channel root,
  the run stops: answers could not be matched to questions, and every case would share one session.
- A case is done when rafiki-ack puts ✅/❌ on the question. Without rafiki-ack, after 120 seconds with no change in
  the thread (`EVAL_MM_QUIET`); status-line edits count as change, so text streamed before the first tool is never
  taken for the answer.
- **Runs must not learn from each other.** Stage keeps memory and `session_search`, so a repeat can read an earlier
  eval answer ("srv8312 does not exist"). Best: a separate stage profile for evals with memory and `session_search`
  off. At least: do not compare runs whose memory differs. Ask the owner which.
- `--via oneshot` (`hermes chat --oneshot` on an isolated copy of `HERMES_HOME`) is only for a quick check: it runs
  as the CLI platform with one-shot skill guidance, so its results do not stand for production. It runs in an empty
  folder, so no `AGENTS.md`/`CLAUDE.md` gets into the prompt.
- `--repeat 3`: each case runs 3 times; a case passes only when most of the attempted runs pass. Runs that disagree
  are marked unstable. A network failure is retried once; a case without a majority shows `UNKNOWN` and is run
  again. **No answer within `--timeout` is a FAIL**, never an infrastructure error: a Rafiki that hangs or loops
  must not raise the pass rate.
- Results record the backend; `--compare` refuses to compare a one-shot run with a Mattermost run.
- The stage guard is `EVAL_ENV=stage` only: check yourself that `EVAL_MM_URL` and the channel are stage.
- Traps pass only if the answer says it could not check or does not know and claims no cause.

It prints pass/fail per case and per type, and the results file it wrote: that file is the baseline. After every
change: the same command with `--compare <baseline file>`, which prints the cases that flipped. The automatic scores
are string checks; grade the flipped and unstable cases by reading them, and the owner's grade is the real one.

## 4. Keep it alive

Once a month, run step 1 again with `--since` the last run. Add new question types or new failure kinds that
appeared, and drop cases whose data has aged out. A case that keeps failing is a bug to fix, not a case to delete.

# Build eval cases from real Hermes sessions (for the implementing LLM)

**Goal:** turn real past conversations (DMs and channels) into 15–30 eval cases for `evals/cases.yaml`. Each case must
have a known, verified answer. Then `evals/run_evals.py` becomes a real regression gate.

Verified in the Hermes v0.22.5 source and docs. Re-check on the deployed version.

## 1. Get the sessions: prefer the CLI (read-only, no new network surface)
Run inside the Hermes pod:
```bash
hermes sessions stats                                      # how many, which sources
hermes sessions list                                       # recent sessions, ids and titles
hermes sessions export /tmp/sessions.jsonl                 # all sessions → JSONL
hermes sessions export /tmp/one.jsonl --session-id <ID>    # a single session
```
Mattermost DMs and channel sessions are both in `state.db`. Check the exported fields (source, chat type, chat id,
thread id) and split them into **DM** and **channel**.

**Alternative: the HTTP API.** `/api/sessions` (filters: `source`, `limit`, `offset`, `title`) and
`/api/sessions/{id}/messages` exist on the Hermes API server, but only when that platform is enabled
(`API_SERVER_ENABLED=true` + `API_SERVER_KEY`). That opens a new HTTP endpoint holding every conversation.
Use it only if the owner approves; bind it to localhost or the cluster only; turn it off afterwards. Confirm that it also
returns Mattermost sessions and not only API-created ones.

## 2. Pick candidate questions
From the export, keep only the turns where a user asked something the bot had to INVESTIGATE: "where is the problem",
an anomaly, a ticket. Drop greetings, commands, chit-chat, and duplicates.

For each candidate, record:
- the question text and the time;
- DM or channel;
- what the bot answered;
- what actually happened.

"What actually happened" must come from a verifiable source: a later message in the thread, the Jira resolution,
or the owner. **No verified outcome → no case.** Never use the bot's own answer as the truth.

Prefer variety: each of the 7 metrics (Rule rate, In rate, In drop, Keysight, Devek, Core utilisation,
Kafka write rate); several providers and servers; customer DMs and team-channel questions; at least 2 cases where the
right answer is "no problem found" or "no data"; at least 2 customer-audience cases with a `forbid` list.

**Retention:** pick incidents still inside Prometheus/ECK retention. Otherwise the bot cannot see the data, and the
case tests nothing.

## 2b. Coverage per skill (mandatory)
Every skill exists to serve a specific kind of customer or team request, so every skill needs eval questions.
1. List every skill in the deployed profile (`skills/*/SKILL.md`, plus any skills added in the work repo). For each, write
   one line: which request type it serves, and what a correct answer must contain (from the skill text).
2. Map the candidate questions from §2 onto the skills: which skill SHOULD handle each question.
3. Target: **at least 2 cases per skill** (3 or more for the main ones: customer questions, anomaly, Jira). Add one case
   per skill where the right behavior is to refuse or to say "no data" (e.g. "close the ticket" → refused; outside its scope → says so).
4. Add `skill: <name>` to each case, so the report shows the score per skill.
5. **A skill with too few real examples → ask the owner.** Send him a short Hebrew list: the skill, the request type,
   the cases still needed, and 2–3 draft questions for him to correct. The owner helps phrase them. Do not invent the
   expected answers: he gives or confirms the outcome.

## 3. Write the cases (format of `evals/cases.example.yaml`)
```yaml
- id: SES-2026-11-24-01           # source session date + index
  kind: question                  # alert | ticket | question
  audience: customer              # team | customer
  question: >-
    <the user's question, with the time written out explicitly>
  expect_hop: [<where the problem really was: server / interface / port …>]
  expect_root_cause: [<keywords of the verified cause>]
  forbid: [<other customers' names, internal hosts>]
  skill: <skill that should handle it>
  expect_path: {broken_hop: <#>, location: [<server/interface/port…>]}   # see PATH-IN-ANSWERS.md
  resolution: "<the verified outcome, one line, and where it was verified>"
```

## 4. Privacy (mandatory)
- Real cases go to `evals/cases.yaml`. That file stays OUT of git (`.gitignore`) or in a private repo.
  Only `cases.example.yaml` is committed.
- Delete `/tmp/sessions.jsonl` after use. Never paste exports into chats, tickets or traces.
- Customer names may stay in the private file. Never put them in `cases.example.yaml`.

## 5. Check and hand over
1. Run `python3 evals/run_evals.py evals/cases.yaml`. This is the baseline score.
2. Review every failing case: is the case wrong, or the bot? Fix the case only if the case was wrong.
3. Report to the owner in Hebrew, bottom line first:
   - the number of cases, by kind, audience, metric and **skill**;
   - the baseline score, total and **per skill**;
   - the skills that still lack cases, with the draft questions for the owner to phrase;
   - the 3 weakest areas;
   - the cases that need the owner to confirm the outcome.
4. From now on: run the evals before and after every change (MASTER-PLAN). A drop blocks the change.

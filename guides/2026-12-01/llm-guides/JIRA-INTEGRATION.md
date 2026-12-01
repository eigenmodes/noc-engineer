# Jira integration: comment-only poller + context continuity (for the implementing LLM)

Owner's decisions (30/11):
1. The Jira poller goes live directly, with no shadow stage.
2. Rafiki may write to Jira ONLY as comments: no status change, no assignee, no field edits, no close.
   Creating a ticket stays as it is today: preview, then explicit "yes" from the user.
3. Context continuity. When a ticket relates to an investigation, then whoever touches it later must know what was already
   found: the poller, or a person who opens a new chat about it.

Related: `guides/review/JIRA-POLLER.md` has the investigation outcomes and the poller basics. This file overrides it
on stages (no shadow, comment-only) and adds context continuity.
Before writing code, verify every Hermes fact below on the deployed version.

---

## 0. FIRST TASK: audit the existing Jira skill, then talk to the owner (before any code)

A Jira skill and Jira tooling already exist in the owner's environment, e.g. `skills/jira-ticket/` and the create-ticket
code the owner added. Do not rebuild them. Check what they already do, against the list below.

1. Read the existing Jira skill(s) and every script or tool they call. Record each capability with its file and function.
2. Fill this table in `JIRA-SKILL-AUDIT.md` (next to the code). Status: ✅ exists / ⚠ partial / ❌ missing:

| # | Capability needed | Status | Where (file:function) | Gap / note |
|---|---|---|---|---|
| 1 | Search tickets (JQL, project, updated since) | | | |
| 2 | Get a ticket: summary, description, comments, reporter, status | | | |
| 3 | Add a comment (public) | | | |
| 4 | Add an internal / restricted comment (if Jira supports it) | | | |
| 5 | Create a ticket with preview + explicit confirm | | | |
| 6 | Team / custom field on create (department routing) | | | |
| 7 | Set/get issue property `noc.context` (§2) | | | |
| 8 | Labels on create (`INV-…`, `noc-skip` honored) | | | |
| 9 | NO transition / assign / edit / delete exposed (§1) | | | |
| 10 | Write allowlist enforced in the HTTP client | | | |
| 11 | Skip the bot's own comments | | | |
| 12 | Idempotency (no duplicate comment) | | | |
| 13 | Errors: 401/403/404/429/5xx handled, retries, no partial writes | | | |
| 14 | Secrets/redaction in comments and logs | | | |
| 15 | Tenant check (customer of the ticket vs context record) | | | |
| 16 | Hebrew comment format (נצפה/השערה/המלצה) | | | |
| 17 | Skill text: when to use, and when NOT to (no status change, ask before create) | | | |
| 18 | Tests that exist today for the above | | | |

2b. **Owner's must-have scenarios (01/12).** For each scenario, confirm that the existing skill and code can do it
   end to end, or list exactly what is missing:

| # | Scenario | Must do | Status / gap |
|---|---|---|---|
| A | **Create a ticket from an investigation's output** | Title, description = the findings with the path line and evidence; links the `INV-…` record (§2); team field = the right team; preview → explicit "yes" → create | |
| B | **Create a plain ticket the customer asked for** (no investigation) | Collect the missing fields by asking (title, description, team, priority as the project needs); preview → "yes" → create; no invented details | |
| C | **Read the Meteor team's tickets, like the poller** | JQL for the Meteor team (team field / project / component: ask the owner which); list open ones; read summary, description, comments | |
| D | **Comment on them** | `jira-comment` on a Meteor ticket, with the path line and evidence, idempotent; nothing else changes on the ticket | |

   Then put A–D into the report for the owner.

3. **Stop and talk to the owner.** Send a short Hebrew summary, bottom line first:
   - what already exists;
   - what is missing, and what you propose for each gap;
   - anything in the existing skill that conflicts with this guide (for example, a transition call);
   - questions: the Jira version (issue properties? restricted comments?), the bot user's permissions, the project keys,
     and the team field id.
   Make no changes until the owner has answered and approved the adjustments.
4. Only then run §1–§3, reusing the existing code wherever it fits.

---

## 1. Comment-only: enforce it in code, not in the prompt

A skill instruction is a request, not a limit. Enforce in three layers:

| Layer | Rule |
|---|---|
| Tool surface | The Jira tool Rafiki can call exposes `jira-comment`, `jira-get` and `jira-search`, plus ticket creation with confirmation (the owner's existing create code in the work repo; in this repo `noc.py` has `jira-get`, `jira-search`, `jira-comment` only, so `jira-create` must be ADDED here if needed). No transition, assign, edit, link or delete command exists in the tool. Any such code path that exists today is removed or put behind a flag that stays off |
| Switches | `NOC_JIRA_ALLOW_COMMENT=true` (it is `false` by default in `noc.yaml`, which blocks every comment). `NOC_JIRA_ALLOW_CLOSE=false` and `NOC_JIRA_ALLOW_ROUTE=false` stay false (if they exist). Plus a hard allowlist in code: the only write endpoints are `POST /rest/api/2/issue/{key}/comment` and `POST /rest/api/2/issue` (create), plus the context property in §2 |
| Jira account | The bot's Jira user gets "Add comments" and "Browse projects" (plus "Create issues" where creation is used). It does NOT get "Transition", "Edit" or "Assign". Ask the Jira admin. Then even a bug cannot change status |

Comment content (Hebrew, short, evidence first):
```
🔎 Rafiki · INV-2026-1130-07
מסלול: <path line, see PATH-IN-ANSWERS.md>
נצפה: <fact + evidence link>
השערה: <if any, labelled>
המלצה: <next step, who>
```
Never put internal ids, hostnames of other customers, or secrets in a public comment.
Internal references go in the hidden context (§2), or in an internal-only comment if the Jira setup supports
restricted visibility. Verify which exists.

---

## 2. Context continuity

### 2.1 What to store, and why not only the session id
Verified in the Hermes source (v0.22.5):
- **Compression rotates the session id.** Context compression creates a child session; the parent → child lineage is
  kept (`agent/conversation_compression.py`).
- **Resume follows the chain.** `hermes -z "<prompt>" -r <session_id>` (oneshot resume) resolves through the
  compression chain to the live tip (`resolve_resume_session_id`). It refuses an unsafe resume (`assert_resume_safe`)
  and fails on an unknown id; it never silently starts fresh (`hermes_cli/oneshot.py::_load_resume_target`).
- **Sessions can be large and shared.** A channel session holds everyone's conversation.

So a session id alone is a fragile pointer. Store a **context record**, and treat the session id as one pointer inside it.

**Context record**: `HERMES_HOME/data/noc/investigations/INV-<id>.json`, written atomically:
```json
{
  "inv_id": "INV-2026-1130-07",
  "created_at": "2026-11-30T09:12:00Z",
  "origin": {"platform": "mattermost", "channel_id": "...", "thread_root_id": "...", "permalink": "https://<mm>/..."},
  "hermes_session_id": "<id at the time of the finding>",
  "tenant": "<customer or 'internal'>",
  "question": "<what was asked>",
  "summary": "<2-4 lines, what is known>",
  "facts": [{"text": "...", "evidence": "<grafana/query/log link>"}],
  "hypotheses": [{"text": "...", "confidence": "low|medium|high"}],
  "open_questions": ["..."],
  "jira": {"key": "NOC-123", "linked_at": "..."},
  "updated_at": "..."
}
```

**Link it to Jira** (hidden from customers):
- Preferred: a Jira **issue property** `noc.context` = `{"inv_id": ..., "record": "INV-....json", "session_id": ..., "permalink": ...}`
  via `PUT /rest/api/2/issue/{key}/properties/noc.context`. Issue properties are stored as JSON and not shown in the UI.
  Verify the Jira version supports them, and that the bot user may set them.
- Fallback: an internal-only comment with a marker line `[[noc-context:INV-2026-1130-07]]`.
- Also put `INV-…` in a label or in the description, so a person can search for it.

### 2.2 When the record is written
- **Rafiki creates the ticket** (after the user's "yes"): write or update the record, then create the ticket, then set the property.
  Same operation; if the property fails, add the internal-comment fallback.
- **Rafiki finishes a chat investigation:** write the record, even with no ticket. Post `INV-…` in the thread
  ("אם תפתחו קריאה, ציינו INV-…").
- **A customer opens the ticket themselves:** the poller looks for `INV-…`, a Mattermost permalink, or a session id in
  the summary/description/comments. Found → link it (set the property). Not found → normal new investigation.
- **Every Rafiki comment** appends to the record (`facts`, `open_questions`, `updated_at`).

### 2.3 Continuing from the context
**The poller meets a ticket that has context:**
1. Load the record through the property or the marker.
2. Start a NEW run for the ticket. Do not resume the live chat session by default: a person may be talking in it now,
   and a channel session carries unrelated history.
3. Inject into that run: the record's summary, facts, hypotheses and open questions; the ticket text; comments made since
   `updated_at`. The prompt says: "Continue from this context. Do not repeat checks already done unless the data is
   older than X minutes."
4. Optional, only if the origin was a DM or a dedicated thread AND that session is idle: `hermes -z … -r <session_id>`.
   Resume follows compression. If it refuses (unsafe or unknown id), fall back to step 2. Never let two writers into one
   session.

**A person opens a new chat about the ticket** ("תמשיך את NOC-123" or "INV-…"):
- The skill tells Rafiki to run `noc.py jira-context NOC-123` (a NEW command to add; it does not exist yet). It returns the record plus new comments.
  Rafiki says in one line what is already known, then continues.

**Tenant isolation:** load a record only if its `tenant` matches the ticket's customer (or the asker is internal staff).
Never inject one customer's record into another customer's run.

---

## 3. The poller (live from day one)
- JQL, configurable: the project(s), `updated >= <watermark>`, not closed, not labelled `noc-skip`.
- Watermark in `HERMES_HOME/data/noc/jira_watermark.json`, advanced only after a successful run (atomic write).
- Skip events made by the bot's own user (own comments must not retrigger).
- `per_run` small (1–3), so a burst cannot flood the LLM.
- **Idempotency:** before commenting, check the ticket for an existing Rafiki comment with the same `INV-…` and the same
  content hash. If it exists, do not post again.
- Gate script: `{"wakeAgent": false}` when nothing is new. Error gate: one error message to the home channel per outage.
- Outcomes (from JIRA-POLLER.md) become the comment's "המלצה". A human acts on them: close, route, ask the customer.

---

## 4. Tests

### 4.1 Unit tests (no network)
- JQL builder and watermark: advance only on success; restart resumes from the last watermark.
- Own-user filter: own comments are ignored.
- Idempotency: the same INV + hash → no second comment.
- Comment formatter: sections present (נצפה/השערה/המלצה); no internal ids/hostnames/secrets in public text (redaction test).
- Context record: atomic write; schema validation; merge/append of facts; `updated_at` moves.
- Link detection: finds `INV-…`, Mattermost permalinks and session ids in free text (several formats); ignores look-alikes.
- Tenant guard: a record of tenant A is never returned for a ticket of tenant B.

### 4.2 Enforcement tests (comment-only)
- The tool has no transition/assign/edit command (assert on the tool's command list).
- The HTTP client refuses any write outside the allowlist: a fake call to `/transitions` raises before the request.
- Against a Jira TEST project: with the bot's credentials, a transition attempt returns 403 (proves the Jira permission layer).

### 4.3 Contract tests (recorded Jira responses)
- Search, get, comment, create and property set/get, replayed from saved real responses of the test project. Also the shape
  of errors (400/401/403/404/429/5xx).

### 4.4 Integration on a Jira TEST project (real API, test data)
- New ticket → exactly one Rafiki comment within one poll interval.
- Ticket updated by a person → a follow-up comment uses the context (refers to the earlier finding, does not repeat it).
- Ticket updated by the bot only → no new comment.
- Two poller runs at the same time (manually triggered) → still one comment.
- Ticket created by Rafiki from chat → the property is set, the record exists, `inv_id` matches, the label is present.
- Customer-created ticket that contains `INV-…` → linked on the first poll.

### 4.4b Owner's end-to-end acceptance (Meteor team)
On the real Jira, after the owner approves (or on the TEST project if one mirrors the Meteor setup):
1. **Create from an investigation** (scenario A): a chat investigation → "תפתח משימה לצוות מטאור" → preview → "כן". The
   ticket exists with the findings, the path line, the `INV-…` label and the `noc.context` property, and the team field = Meteor.
2. **Create a plain request** (scenario B): "תפתח משימה לצוות מטאור: <customer request>". The bot asks for any missing
   field, shows a preview, creates on "כן", and invents nothing.
3. **The poller pulls ALL open Meteor tickets** (scenario C). Its JQL returns the same set as the Jira UI filter for the
   Meteor team (compare counts and keys). Nothing is missed, and closed or `noc-skip` tickets are excluded.
4. **The poller investigates and comments on an open ticket** (scenario D). For an open Meteor ticket: one investigation
   run, then ONE comment with the path line + evidence. A second poll adds nothing. The ticket status, assignee and fields are unchanged.
5. Report the keys used, and screenshots or links of the comments, to the owner.

### 4.5 Context continuity
- Create an investigation in a DM → force compression (long conversation, or the compression command) → poller resume
  with the stored session id lands on the compressed tip (verify `resolve_resume_session_id`).
- Session id unknown or pruned → falls back to the record; the comment still uses the record's facts.
- Live session busy (a person chatting) → the poller does NOT resume it; it starts a new run.
- A new chat: "תמשיך את NOC-123" → the first reply summarizes the known facts correctly, from the record.

### 4.6 Failure injection
- Jira 500/timeout during comment → no partial state; the watermark does not advance; the next run posts exactly once.
- LLM 503 (and fallback down) → no comment; one error notice; the next run retries.
- Record file corrupt/missing → treated as "no context", logged, the ticket is still handled.
- Property set fails → internal-comment fallback written.

### 4.7 Quality (offline replay, not in production)
- 10 real past tickets replayed through the investigation in dry-run (print, do not post). Owner grades:
  - correct location (provider/server/interface/port);
  - evidence present;
  - useful recommendation;
  - no repeated work when context exists.
  Add the ones that fail to `evals/`.

---

## 5. Done when
- §0 audit done (including scenarios A–D) and adjustments approved by the owner.
- §4.4b acceptance passed on the Meteor team's tickets.
- All tests in §4 pass. The Jira permission test shows 403 on transition.
- The poller is live with comment-only behavior, and is idempotent across restarts.
- 3 real tickets were handled with context: one created from chat, one customer-created with an `INV-…`, and one followed
  up in a new chat.
- Report to the owner in Hebrew, bottom line first, with: what was enforced and where; the test results; any Jira feature
  that was missing (issue properties, restricted comments) and the fallback used.

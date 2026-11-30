# Rafiki: Architecture

| | |
|---|---|
| **System** | Rafiki, the NOC agent (repo `noc-engineer`, Hermes profile) |
| **Status** | Pilot in production use; hardening in progress (`guides/2026-11-30/MASTER-PLAN.md`) |
| **Runtime** | Hermes Agent v0.22.5 (Nous Research); target v0.23.5 |
| **Owner** | Nir Alon, NOC |
| **Last reviewed** | 2026-11-30 |

Legend used below: **[Live]** is running today. **[Planned]** is designed and in the current plan, not yet deployed.

---

## 1. Context and goals

The network path is long. Any small failure along it (a port, an interface, a Kafka writer, a Keysight line) reaches the
customer as a hermeticity or coupling (דבק) problem. Locating it means correlating many sources by hand.

**Goals**
- G1: answer "where is the problem" in chat, with the exact location (provider · server · interface/port/queue · topic),
  the onset time and evidence.
- G2: detect anomalies proactively and report each event once, clearly.
- G3: give the team a daily picture (open / resolved / repeating).
- G4: handle customer Jira tickets: investigate, comment and route. Writes are limited to comments.
- G5: run fully inside the organization, read-only on production.

**Non-goals**
- Changing production (restarts, config pushes, firewall). Rafiki recommends; people act.
- Replacing the monitoring stack. Rafiki reads it.
- Autonomous ticket closing (deferred; comment-only today).

**Quality attributes (priority order):** correctness with evidence > safety (read-only, tenant isolation) >
responsiveness > availability > cost.

---

## 2. System context (C4 level 1)

```mermaid
flowchart RL
  team["NOC team<br/>(Mattermost channel)"]
  cust["Customers / developers<br/>(Mattermost DM, Jira)"]
  rafiki(["Rafiki<br/>NOC agent"])
  llm["Internal LLM<br/>DeepSeek V4 (vLLM)<br/>kimi-3k [Planned fallback]"]
  obs["Monitoring & data<br/>Prometheus/Thanos, Grafana, ECK,<br/>Kafka, Keysight, NetClass, King"]
  jira["Jira"]
  lf["Langfuse<br/>(self-hosted)"]

  team <--> rafiki
  cust <--> rafiki
  rafiki -->|prompts, tool loop| llm
  rafiki -->|read-only queries| obs
  rafiki -->|read, comment, create-with-confirm| jira
  rafiki -->|traces| lf
```

Everything is on-prem. No external SaaS is called.

---

## 3. Containers (C4 level 2)

```mermaid
flowchart TB
  subgraph k8s["Kubernetes / OpenShift namespace"]
    subgraph pod["Pod: hermes-noc (replicas: 1, strategy: Recreate)"]
      gw["Hermes Gateway<br/>Mattermost adapter (WebSocket)<br/>session store, agent loop"]
      cron["Hermes cron scheduler<br/>(in-process)"]
      scripts["Gate scripts<br/>scripts/*.py (wakeAgent)"]
      tools["NOC tools<br/>skills/noc-tools/scripts/noc.py, noclib"]
      lfplug["Langfuse plugin<br/>(capture: sanitized)"]
      health["Health exporter<br/>OTLP metrics"]
    end
    pvc[("PVC: HERMES_HOME<br/>state.db (SQLite), memory,<br/>cron state, data/noc/*")]
  end
  mm["Mattermost"]
  vllm["vLLM: DeepSeek V4"]
  srcs["Prometheus/Thanos · Grafana · ECK ·<br/>Kafka · Keysight · NetClass · King"]
  jira["Jira"]
  lf["Langfuse"]
  otel["OTel collector → Prometheus"]

  mm <--> gw
  cron --> scripts
  scripts -->|"wake only on new findings"| gw
  gw -->|OpenAI-compatible API| vllm
  gw --> tools
  tools --> srcs
  tools --> jira
  gw --- pvc
  cron --- pvc
  lfplug --> lf
  health --> otel
```

| Container | Responsibility | Tech | Status |
|---|---|---|---|
| Hermes Gateway | Mattermost I/O, session routing, agent loop, approvals | Hermes v0.22.5 (Python) | Live |
| Cron scheduler | Runs jobs: anomaly scan `*/5`, daily summary `0 9`, Grafana alerts `*/2`, Jira tickets `*/5` | Hermes cron, `cron/*.json` | Live (Jira: per plan) |
| Gate scripts | Cheap deterministic pre-check; print `{"wakeAgent": false}` when nothing is new | Python, `scripts/` | Live |
| NOC tools | Read-only queries to data sources; Jira comment/create | `noc.py`, `noclib.py`, `noc.yaml` | Live |
| Skills | Per-role procedures: `customer-question`, `anomaly-scan`, `daily-summary`, `grafana-alert`, `jira-ticket`, `noc-environment`, `noc-tools` | Markdown skills | Live |
| State | Sessions, memory, cron state, watermarks, context records | SQLite on PVC + JSON files | Live |
| Observability | Per-turn traces; liveness metrics | Langfuse plugin; OTLP → Prometheus | Live |
| LLM | Reasoning and phrasing | DeepSeek V4 on vLLM, thinking on | Live; fallback kimi-3k Planned |

---

## 4. Key flows

### 4.1 Question in chat
```mermaid
sequenceDiagram
  actor U as User (Mattermost)
  participant G as Gateway
  participant S as Session store
  participant L as LLM (DeepSeek V4)
  participant T as noc.py tools
  participant D as Data sources
  U->>G: @Rafiki "ירידה בתוצר בשרת A?"
  G->>S: resolve session (DM / channel / thread)
  G->>L: system + skill + history + question
  loop until answer (target ≤ 3 calls)
    L-->>G: tool calls (parallel when independent)
    G->>T: run (read-only)
    T->>D: queries
    D-->>T: data
    T-->>G: compact result
    G->>L: tool results
  end
  L-->>G: answer with location + evidence
  G-->>U: streamed reply (heartbeat every 30 s [Planned])
  G--)G: trace → Langfuse
```
**Latency model:** time ≈ model calls × (vLLM queue wait + thinking) + tool time. The main lever is fewer model calls
(MASTER-PLAN item 1).

### 4.2 Proactive anomaly scan
```mermaid
sequenceDiagram
  participant C as Cron (*/5)
  participant S as anomaly_scan.py
  participant P as Prometheus/Grafana
  participant G as Gateway + LLM
  participant M as Mattermost
  C->>S: run
  S->>P: 7 metrics, now vs same time last week
  alt nothing new
    S-->>C: {"wakeAgent": false} (no LLM call)
  else new event(s)
    S-->>G: findings (severity, location, delta) decided in code
    G->>M: one message per event (thread for updates)
  end
```
Metrics: Rule rate, In rate, In drop, Keysight (lines/active ports), Devek (coupling), Core utilisation, Kafka write rate.
The metric catalog normalizes names and locations **[Planned, item 3]**.

### 4.3 Jira ticket with context continuity [Planned, items 4–6]
```mermaid
sequenceDiagram
  participant P as Jira poller (cron)
  participant J as Jira
  participant R as Context record (INV-*.json)
  participant G as Gateway + LLM
  P->>J: JQL updated >= watermark, not closed
  J-->>P: ticket NOC-123
  P->>J: get property noc.context
  alt has INV
    P->>R: load summary, facts, open questions
    P->>G: NEW run with injected context (resume session only if idle)
  else no context
    P->>G: new investigation
  end
  G->>J: comment only (idempotent: INV + hash)
  G->>R: append facts, updated_at
  P->>P: advance watermark on success
```

---

## 5. Sessions, state and concurrency

| Aspect | Behavior (verified in the Hermes source) |
|---|---|
| Session key | `platform:chat_type:chat_id[:thread_id][:user]`. DM = per user. Channel = one shared session (`group_sessions_per_user: false`, intended). Thread = per thread |
| Persistent memory | Per profile, injected into all sessions. **Cross-user leak path.** Decision pending: disable on customer-facing profiles |
| Concurrency | One thread per turn. No cross-session queue. `max_concurrent_sessions` rejects; it does not queue. Bottleneck = the LLM server |
| Same-session follow-up | `display.busy_input_mode` (default `interrupt`); target `queue` |
| Restart | A mid-turn restart pauses the session (`/discard` / `/reset`). Target: drain 60 s + grace 90 s |
| Compression | Rotates the session id (parent → child). `-r <id>` resume follows the chain |
| Single writer | One gateway per `state.db`, which forces `replicas: 1` + `Recreate` |

State on the PVC: `state.db` (sessions), memory files, cron state, `data/noc/` (scan baselines, error gates,
Jira watermark, `investigations/INV-*.json` **[Planned]**). Backups: daily, and mandatory before any upgrade.

---

## 6. Security model

| Control | Where it is enforced |
|---|---|
| Read-only on production | Read-only credentials per source (Prometheus token, ECK user, Grafana viewer) |
| Dangerous commands | `approvals.mode: manual`. `cron_mode`, `single_query_mode` and `unattended_mode`: `deny`. Deny list (kubectl/oc/helm/argocd/psql/ssh/curl writes…) |
| Jira writes | Comment-only: tool surface + write allowlist in the client + the Jira user's permissions. Create only after a preview and an explicit "yes" (`NOC_JIRA_ALLOW_COMMENT` switch today) |
| Who can talk to it | `MATTERMOST_ALLOWED_USERS` |
| Data residency | Internal LLM, internal Langfuse. No external calls |
| Traces | Langfuse `capture: sanitized` |
| Tenant isolation | Separate DM sessions. Context records are tenant-checked **[Planned]**. Memory policy pending |
| Secrets | k8s Secret / env only. Never in git, config or traces |

Principle: **the model is never the security boundary.** Every restriction holds even if the model ignores its
instructions.

---

## 7. Observability

| Question | Tool |
|---|---|
| Why was this answer wrong or slow? | Langfuse trace: model calls, tool calls, queries, tokens, latency |
| Is the bot alive? | Prometheus alerts: `hermes_gateway_up`, `hermes_platform_up{hermes_platform="mattermost"}`, cron heartbeat age |
| Did a deploy break it? | `deploy/e2e_check.py` (model, tools, Mattermost, tracing) |
| Did quality regress? | `evals/run_evals.py` before every change |
| Are alerts understandable? | Weekly 5-second test, unmapped-value count, repeats per event |

Langfuse cannot detect a dead bot (no turns = no traces). That is why the three liveness alerts exist.

---

## 8. Deployment and configuration

- Image pinned by tag (`deploy/hermes-image.env`); never `latest`.
- `deploy/start.sh` lays out the profile on every start: `config.yaml`, skills and cron from git, Langfuse plugin install,
  `cron_settings.py`.
- Config lives in git (`config.yaml`, `distribution.yaml`). Hand edits in the pod are overwritten on restart.
- Settings guard: `deploy/settings-lock.yaml` + `deploy/upgrade_settings.py` (snapshot / check / apply / diff-defaults)
  keep our settings across Hermes upgrades.
- Rollback = the previous image + the backup restore (`state.db` migrations are one-way).

Repository layout:
```
noc-engineer/
├── SOUL.md            persona and answer rules
├── config.yaml        Hermes config: model, approvals, cron, monitoring
├── distribution.yaml  profile manifest, required env
├── skills/            per-role procedures + noc-tools (noc.py)
├── cron/              scheduled jobs
├── scripts/           gate scripts (wakeAgent)
├── deploy/            Docker, k8s, monitoring, Langfuse, e2e, settings guard
├── evals/             quality cases
├── assets/            brand, images, video, capability doc
└── guides/            LLM implementation guides, plans, decks
```

---

## 9. Failure modes

| Failure | Effect | Detection | Mitigation |
|---|---|---|---|
| LLM overloaded (503/429) | Slow or no answer | Langfuse errors, user reports | Fallback kimi-3k **[Planned]**; fewer calls per turn |
| Gateway crash | Bot silent | `hermes_gateway_up` alert | k8s restart; PVC state survives |
| Mattermost disconnect | Bot deaf | `hermes_platform_up` alert | Adapter reconnect; alert if it persists |
| Cron stalls | No proactive alerts | Heartbeat-age alert | Restart; error gate posts once |
| Data source down | Blind investigation | Error gate message, tool errors | One notice per outage; answer says what is unchecked |
| Mid-turn restart | Paused chat, `/discard` | User-visible | Graceful restart + drain **[Planned]** |
| Runaway tool loop | Very slow answer | Langfuse model-call count | `agent.max_turns`, composite tools **[Planned]** |
| Duplicate Jira comment | Noise for the customer | Idempotency key | INV + hash check **[Planned]** |
| Memory leak across users | Privacy | Isolation test I-4 | Memory off on customer profiles (decision) |

---

## 10. Architecture decisions (ADR summary)

| ADR | Decision | Rationale | Trade-off |
|---|---|---|---|
| 001 | Hermes Agent as the runtime | Gateway, sessions, cron, skills, approvals and plugins out of the box | Bound to its release cadence; upgrades need a settings guard |
| 002 | One gateway replica, `Recreate` | One writer per SQLite `state.db` | No horizontal scale; availability = restart time |
| 003 | `group_sessions_per_user: false` | The team shares channel context | Concurrent channel requests share one session |
| 004 | **The code decides, the model phrases** | Severity, location and dedupe must be deterministic and testable | More code in scripts and the catalog |
| 005 | Gate scripts before the LLM (wakeAgent) | Most scans find nothing, so no tokens are spent and there is no noise | Logic split between the script and the skill |
| 006 | Internal LLM only | Customer data stays in the organization | Capacity limits at peak |
| 007 | Read-only + Jira comment-only, enforced outside the prompt | The model must not be the security boundary | Humans close and route tickets |
| 008 | Langfuse for turns + 3 Prometheus liveness alerts | Each covers what the other cannot | Two tools to operate |
| 009 | Context record per investigation (session id is only a pointer) | Session ids rotate on compression; sessions are shared | Extra state on the PVC |
| 010 | No durable job queue yet | The current volume does not need it | Revisit when the investigation load grows (`guides/review/INVESTIGATION-ORCHESTRATION.md`) |

---

## 11. Risks and technical debt

1. **LLM capacity at peak.** The dominant latency factor. Needs a capacity agreement or a separate fast model for chat.
2. **Shared persistent memory.** Open privacy decision.
3. **Many model calls per turn.** Composite tools and parallel calls are not built yet.
4. **Alert messages are not normalized yet.** The catalog is a draft and needs a simulation.
5. **Single replica.** Restarts are user-visible until the graceful-restart work lands.
6. **The work repository and this repository differ.** Guides are written to be adapted there, not copied.

---

## 12. Roadmap

The current plan is `guides/2026-11-30/MASTER-PLAN.md`:
1. Fewer model calls and visible progress.
2. Liveness alerts.
3. Report structure.
4. The Jira poller.
5. Comment-only Jira.
6. Session/context continuity.

Then: the Hermes upgrade, isolation and load tests, and later a durable investigation queue.

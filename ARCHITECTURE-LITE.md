# Rafiki: architecture at a glance

```mermaid
flowchart RL
  U["Mattermost<br/>channel · DM"] <--> G
  C["Cron<br/>scan */5 · 09:00 · Grafana */2 · Jira */5"] --> GS["Gate scripts<br/>wakeAgent"] --> G
  subgraph POD["k8s pod · 1 replica"]
    G["Hermes Gateway<br/>sessions · skills · approvals"]
  end
  G <--> L["LLM<br/>DeepSeek V4 · kimi-3k fallback"]
  G --> T["noc.py · MCP<br/>read-only"]
  T --> D["Prometheus/Thanos · Grafana · ECK<br/>Kafka · Keysight · NetClass · King"]
  T --> J["Jira<br/>comment-only"]
  G --> O["Langfuse · Prometheus alerts"]
  G --- S[("PVC<br/>SQLite state.db · data/noc")]
```

## Stack
| Layer | Technology |
|---|---|
| Agent runtime | Hermes Agent v0.22.5 (Python) → v0.23.5 |
| LLM | DeepSeek V4 on vLLM (OpenAI-compatible), thinking on · fallback kimi-3k |
| Chat | Mattermost (WebSocket, bot account) |
| Scheduling | Hermes cron + Python gate scripts |
| Tools | `noc.py` / `noclib` (Python), MCP |
| Data sources | Prometheus/Thanos, Grafana, ECK (Elasticsearch), Kafka, Keysight, NetClass, King |
| Ticketing | Jira REST API (comment-only) |
| State | SQLite (`state.db`), JSON files on a PVC |
| Tracing | Langfuse (self-hosted), Hermes plugin |
| Monitoring | Prometheus metrics via OTLP, 3 liveness alerts |
| Deploy | Docker image `nousresearch/hermes-agent:<tag>`, Kubernetes / OpenShift, `Recreate` |
| Quality | `e2e_check.py`, `evals/`, pytest |

## Principles
- The code decides (severity, location, dedupe); the model phrases.
- Read-only on production; the only Jira write is a comment.
- Everything runs in-house.
- One gateway, state on a PVC, a pinned image.

Full version: [`ARCHITECTURE.md`](ARCHITECTURE.md)

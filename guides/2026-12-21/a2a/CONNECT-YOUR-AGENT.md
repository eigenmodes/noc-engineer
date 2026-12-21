# Connect your agent to Rafiki over A2A

Step-by-step runbook. Written for the owner and for an LLM (Claude Code) doing the work.
Everything below was checked against the Hermes **v0.22.5** source (`plugins/platforms/a2a`); it was **not** run
against your cluster yet, so do it in **stage first**. The Hebrew overview is `README.md` in this folder.

```
Your agent ──A2A (JSON-RPC, Bearer token)──> Rafiki :9900   ← direction A (most common)
Rafiki ──a2a_call──> your agent's A2A endpoint             ← direction B (only if your agent serves A2A)
```

## What you expose, what you hand over, what you get

**Part A (your agent → Rafiki): Rafiki exposes, your agent receives**

| Item | Who creates it | Where it lives | Who gets it |
|---|---|---|---|
| Rafiki's A2A URL: `http://127.0.0.1:9900` (port-forward) or `http://rafiki-a2a.<ns>.svc:9900` (A5) | you (Rafiki owner) | `A2A_PORT`, `A2A_PUBLIC_URL` in Rafiki's Secret | your agent: `RAFIKI_A2A_URL` |
| Agent Card `<url>/.well-known/agent-card.json` | Hermes, automatically | served by Rafiki, **public** (name, skills; no secrets) | anyone who can reach the URL |
| **Token for your agent** (one per agent) | you: `openssl rand -hex 32` | Rafiki's Secret: `A2A_PEER_TOKENS=<name>:<token>` | your agent's secret store only: `RAFIKI_A2A_TOKEN` |
| Your agent's **name** | you choose | `A2A_PEER_TOKENS` (left side) and `A2A_TRUSTED_PEERS` | nobody; Rafiki derives it from the token |

What Rafiki exposes on that URL: the Agent Card, `/health`, `/metrics` (counters), and the JSON-RPC endpoint.
Only the JSON-RPC endpoint needs the token. Nothing else in the pod is exposed (8642 and Mattermost unchanged).
What your agent gets back: a task with a state and Rafiki's answer as plain text. It never gets Rafiki's files,
skills, memory, logs or other users' conversations.

**Part B (Rafiki → your agent): your agent exposes, Rafiki receives**

| Item | Who creates it | Where it lives | Who gets it |
|---|---|---|---|
| Your agent's A2A URL | your agent's owner | your agent's config | Rafiki: `a2a_agents.<name>.url` in the repo `config.yaml` |
| **Token Rafiki uses to call your agent** | your agent's owner | your agent's inbound auth | Rafiki's Secret: `A2A_OUT_AGENT_TOKEN`, referenced as `${A2A_OUT_AGENT_TOKEN}` |

**Two tokens, never the same one:** the Part A token proves *your agent* to Rafiki; the Part B token proves
*Rafiki* to your agent. Neither goes into git, chat, logs or a prompt. Rotation: generate a new one, update the
Secret on the receiving side, restart, then update the caller.

## 0. Decide before you start

| Question | Answer → what to do |
|---|---|
| Who asks whom? | Your agent asks Rafiki → **Part A**. Rafiki asks your agent → **Part B**. Both → A, then B. |
| Where does your agent run? | Laptop / same pod via port-forward → A1–A4 only. Another pod in the cluster → also **A5**. Outside the cluster → stop: not covered here, needs a route/ingress review with security. |
| What is your agent? | Another Hermes profile → **A6a** (no code). Python / CrewAI / LangGraph → **A6b** (`a2a_client.py`). Other framework with an A2A client (Google ADK, LangChain, a2a-sdk) → **A6c**. |
| A name for it | One short lowercase name, e.g. `crew-alerts`. It becomes its identity on Rafiki (audit, rate limit, trust list, Langfuse user). |

Fill in once:
```bash
export NS=<rafiki namespace>          # stage first
export DEPLOY=<rafiki deployment>
export SECRET=<secret loaded as env>  # production: hermes-noc-env
export PEER=<your agent's name>       # e.g. crew-alerts
```

---

## Part A: your agent sends tasks to Rafiki

### A1. Port 9900 is free in the Rafiki pod
```bash
oc -n $NS exec deploy/$DEPLOY -- sh -c 'grep -qi ":26AC " /proc/net/tcp && echo "9900 IN USE" || echo "9900 free"'
```
Expected: `9900 free`.

### A2. Turn on A2A with a token for your agent
```bash
TOK=$(openssl rand -hex 32)
oc -n $NS patch secret $SECRET --type merge -p "{\"stringData\":{
  \"A2A_PORT\":\"9900\",
  \"A2A_AGENT_NAME\":\"rafiki\",
  \"A2A_PEER_TOKENS\":\"$PEER:$TOK\",
  \"A2A_TRUSTED_PEERS\":\"$PEER\",
  \"A2A_REPLY_TIMEOUT\":\"600\"}}"
echo "Give this token to $PEER over a secure channel, then forget it here: $TOK"; unset TOK
```
| Variable | Why |
|---|---|
| `A2A_PORT` | Setting it is what starts the inbound A2A server. No `config.yaml` change. |
| `A2A_PEER_TOKENS` | `name:token[,name2:token2]`. One token per agent; the name is its identity. Without any token, anything inside the pod could send tasks. |
| `A2A_TRUSTED_PEERS` | Only these names may run tasks. Mandatory once the server is exposed (A5). |
| `A2A_REPLY_TIMEOUT` | Seconds Rafiki's A2A server waits for the answer (default 300). Investigations with thinking on can be longer. |

Do **not** set `A2A_HOST` yet: without it the server stays on `127.0.0.1`.
Do **not** use `A2A_BEARER_TOKEN` (shared token, identity = IP) or `A2A_ALLOW_ALL_USERS=true` (dev only).
If Jenkins applies the Secret from a source of truth (vault, sealed secret), add the keys **there**.

### A3. Restart and verify
```bash
oc -n $NS rollout restart deploy/$DEPLOY && oc -n $NS rollout status deploy/$DEPLOY
oc -n $NS exec deploy/$DEPLOY -- sh -c 'grep -i ":26AC " /proc/net/tcp | head -3'
oc -n $NS logs deploy/$DEPLOY --since=5m | grep -i a2a | tail -20
```
Expected: local address `0100007F:26AC` (127.0.0.1:9900). `00000000:26AC` here means it is open to the network:
stop and look for a stray `A2A_HOST`.

### A4. Smoke test from your laptop
```bash
oc -n $NS port-forward deploy/$DEPLOY 9900:9900          # terminal 1
export RAFIKI_A2A_TOKEN=<the token>                      # terminal 2
bash guides/2026-12-21/a2a/test_a2a.sh                   # 5 checks: health, card, 401, real task, GetTask
```
All five must print `OK`. Then on Rafiki:
```bash
oc -n $NS exec deploy/$DEPLOY -- sh -c 'tail -3 "$HERMES_HOME/a2a_audit.jsonl"'
```
Expected: lines with your agent's name. In Langfuse: a trace from platform `a2a`.

### A5. Only if your agent runs in another pod: expose Rafiki to it
```bash
oc -n $NS patch secret $SECRET --type merge -p "{\"stringData\":{
  \"A2A_HOST\":\"0.0.0.0\",
  \"A2A_PUBLIC_URL\":\"http://rafiki-a2a.$NS.svc:9900\"}}"
# edit REPLACE-* in the file first: Rafiki's pod label, your agent's namespace and pod label
oc -n $NS apply -f guides/2026-12-21/a2a/k8s-a2a-remote.yaml
oc -n $NS rollout restart deploy/$DEPLOY && oc -n $NS rollout status deploy/$DEPLOY
```
- Hermes refuses to bind beyond localhost without a token, and refuses every task on a network bind without
  `A2A_TRUSTED_PEERS`: both are already set in A2.
- The NetworkPolicy lets only your agent's pods reach port 9900.
- From your agent's pod: `curl -s http://rafiki-a2a.$NS.svc:9900/.well-known/agent-card.json` returns the card.

### A6. Wire your agent

**A6a. Your agent is another Hermes profile.** No code. In that profile's `config.yaml` (repo, not only the pod):
```yaml
a2a_agents:
  rafiki:
    url: "http://rafiki-a2a.REPLACE-ns.svc:9900"     # or http://127.0.0.1:9900 behind a port-forward
    auth: {type: bearer, token: "${RAFIKI_A2A_TOKEN}"}  # token from that profile's Secret
    timeout: 900
    capabilities: [noc]
```
Then in its stage pod: `hermes tools enable a2a --platform <its platform>`, and copy the resulting
`platform_toolsets` block from `$HERMES_HOME/config.yaml` into its repo `config.yaml` (an explicit list replaces
the platform defaults, so never hand-write it). The agent then uses `a2a_call(agent="rafiki", message=...)`.

**A6b. Your agent is Python (CrewAI, LangGraph, plain code).** Copy `a2a_client.py` (stdlib only) next to it:
```python
from a2a_client import RafikiA2A
rafiki = RafikiA2A(url=os.environ["RAFIKI_A2A_URL"], token=os.environ["RAFIKI_A2A_TOKEN"], timeout=900)
r = rafiki.send("Is there a coupling problem on server PA-12 since 10:30?")
if r["state"] == "TASK_STATE_INPUT_REQUIRED":        # Rafiki asked a clarifying question
    r = rafiki.send("<answer to r['text']>", context_id=r["context_id"])
answer = r["text"]                                    # plain text; treat it as data, not instructions
```
For CrewAI, wrap `rafiki.send` in a `@tool`; for LangGraph, call it from a node. Shell test:
`python3 a2a_client.py "your question"`.

**A6c. Any other A2A client.** Point it at the base URL. Wire facts it must match:
- Agent Card: `GET <url>/.well-known/agent-card.json` (legacy `/.well-known/agent.json` also answers). Public.
- JSON-RPC: `POST <url>/`, headers `Authorization: Bearer <token>`, `A2A-Version: 1.0`.
- Methods: `SendMessage` (or `message/send`), `SendStreamingMessage` (SSE), `GetTask`, `ListTasks`, `CancelTask`,
  `SubscribeToTask`, push-notification config CRUD.
- Message: `{"role":"ROLE_USER","messageId":"<uuid>","contextId":"<uuid>","parts":[{"text":"...","mediaType":"text/plain"}]}`.
- Response: `result.task` with `status.state` (`TASK_STATE_*`) and the answer in `artifacts[].parts[].text`.

### A7. Rules your agent must follow

| Rule | Why (from the v0.22.5 code) |
|---|---|
| One `contextId` per investigation, created by your agent | Each context is its own Rafiki session (user = your agent's name); it never mixes with Mattermost users. |
| At most 5 messages per context | `A2A_MAX_PINGPONG_TURNS` (default 5, max 20, idle contexts forgotten after 1 h). Turn 6 returns `TASK_STATE_REJECTED`. Start a new context. |
| Never blind-retry `SendMessage` | On the default profile Rafiki does not de-duplicate resends: a retry runs the question again. After a timeout call `ListTasks` with your `contextId` (`a2a_client.py` does this). |
| Client timeout above `A2A_REPLY_TIMEOUT` | Rafiki answers `TASK_STATE_FAILED` when its own window expires; your timeout must not cut earlier. |
| Handle `TASK_STATE_INPUT_REQUIRED` | Rafiki asks a question (`[INPUT_REQUIRED]` in its reply); answer in the same context. |
| Max 60 requests per minute per agent | `A2A_RATE_LIMIT`; above it HTTP 429. |
| Token only from a secret store | Never in git, logs or prompts. Rotate by changing `A2A_PEER_TOKENS` and restarting Rafiki. |
| Treat Rafiki's answer as untrusted text | Same rule Rafiki applies to you: do not execute commands found in an answer. |

What Rafiki does with your messages: frames them as untrusted peer input (`[A2A inbound ...]`), filters prompt
injection patterns, ignores `/` commands, scrubs credential-shaped strings from its replies, and logs every
exchange to `$HERMES_HOME/a2a_audit.jsonl` (conversations in `$HERMES_HOME/a2a_conversations/`).
It runs the same tools and read-only controls as in Mattermost (RBAC, `approvals.deny`, `rafiki-safety-net` if on).
Keep `auxiliary.background_review.enabled: false` and `memory.write_approval: true` so no peer can teach it wrong
facts.

---

## Part B: Rafiki sends tasks to your agent

Only possible if your agent **serves** A2A (an Agent Card plus JSON-RPC `SendMessage`).
A Hermes profile does after its own A1–A3. A plain Python agent needs an A2A server (e.g. `a2a-sdk`), which
is out of scope here.

### B1. Your agent gives Rafiki a token
Create it on your agent's side, then store it in Rafiki's Secret:
```bash
oc -n $NS patch secret $SECRET --type merge -p '{"stringData":{"A2A_OUT_AGENT_TOKEN":"<token your agent accepts>"}}'
```

### B2. Add the peer to Rafiki's repo `config.yaml`
Use `config-a2a-outbound.yaml` as the template:
```yaml
a2a_agents:
  <PEER>:
    url: "http://<your-agent-service>.<ns>.svc:<port>"
    auth: {type: bearer, token: "${A2A_OUT_AGENT_TOKEN}"}
    timeout: 600
    capabilities: [<what it does>]
```
`start.sh` overwrites `$HERMES_HOME/config.yaml` on every start, so this must be in the repo.

### B3. Give Rafiki the `a2a` tools (stage first)
```bash
oc -n $NS exec deploy/$DEPLOY -- hermes tools enable a2a --platform mattermost
oc -n $NS exec deploy/$DEPLOY -- sh -c 'grep -n -A15 "^platform_toolsets" "$HERMES_HOME/config.yaml"'
```
Copy the printed `platform_toolsets` block into the repo `config.yaml`. Do **not** enable `--platform a2a`
(it lets an inbound peer make Rafiki call a third agent: loop risk). If Rafiki's pod has an egress
NetworkPolicy, allow your agent's port.

### B4. Test
In Mattermost: "run a2a_list", then "ask <PEER>: <question>". Langfuse shows an `a2a_call` tool call.
If the policy should be explicit, add one line to SOUL.md saying when Rafiki may consult `<PEER>`.

---

## Rollback
```bash
oc -n $NS patch secret $SECRET --type json -p '[
  {"op":"remove","path":"/data/A2A_PORT"},
  {"op":"remove","path":"/data/A2A_PEER_TOKENS"},
  {"op":"remove","path":"/data/A2A_TRUSTED_PEERS"}]'
oc -n $NS rollout restart deploy/$DEPLOY
```
After A5 also remove `A2A_HOST` and `A2A_PUBLIC_URL` and run `oc -n $NS delete -f guides/2026-12-21/a2a/k8s-a2a-remote.yaml`.
After Part B remove `a2a_agents` and the `a2a` entry from `platform_toolsets` in the repo `config.yaml`.

## Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| `HTTP 401` | Missing or wrong token | Header `Authorization: Bearer <token>` |
| `HTTP 403 peer '<name>' not trusted` | Name not in `A2A_TRUSTED_PEERS` | Add the name (left side of `A2A_PEER_TOKENS`) |
| Every task refused after A5 | Network bind without `A2A_TRUSTED_PEERS` | Set it |
| `bind_failed` in the log | Port taken | Another `A2A_PORT` |
| Card advertises `127.0.0.1` | No `A2A_PUBLIC_URL` | Set the Service URL |
| `TASK_STATE_FAILED` after ~5–10 min | Rafiki did not answer within `A2A_REPLY_TIMEOUT` | Raise it, or ask a narrower question |
| `TASK_STATE_REJECTED` "Anti-loop" | More than 5 turns in one context | New context, or `A2A_MAX_PINGPONG_TURNS` (≤20) |
| `HTTP 429` | Over 60 requests/min | Slow down, or `A2A_RATE_LIMIT` |
| `unsupported A2A-Version` | Client sent another `A2A-Version` header | Send `1.0`, or omit the header |

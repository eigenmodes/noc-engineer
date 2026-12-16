> **Superseded (2026-12-16):** use `../2026-12-16/presentations/claude-code-access.md`. Rafiki is reached as `claude --model rafiki`, not through `tools/rafiki.sh`.

# Claude Code access to Rafiki (Hermes v0.22.5), alongside Mattermost

**What this does:** turns on Hermes's built-in **API server** (inside the same gateway process that serves
Mattermost), bound to `127.0.0.1` in the pod. Your laptop reaches it with `oc port-forward`. In Claude Code,
`/rafiki <question>` sends the question with `curl`. Nothing is exposed on the network, and Mattermost is unchanged.

```
Claude Code (laptop) ── /rafiki ──> tools/rafiki.sh ── curl ──> localhost:8642
                                                                   │  oc port-forward (OpenShift RBAC)
                                                                   ▼
                                     Hermes gateway pod:  Mattermost adapter  +  API server (127.0.0.1:8642)
                                                          same agent, same skills, same read-only tools
```

Verified in v0.22.5 source and docs: env vars `API_SERVER_ENABLED`, `API_SERVER_KEY`, `API_SERVER_HOST` (default
`127.0.0.1`), `API_SERVER_PORT` (default `8642`); endpoints `/v1/responses`, `/v1/capabilities`; Bearer-key auth.

**Do not use** the `mcp-serve` plugin for this. It does not ask Rafiki anything: it lets the client **read every
conversation in `state.db` (customers' too) and send messages as the bot**.

Run every command below in order. Part A is done once, by the Hermes owner. Part B is done by each user on their laptop.

---

## Step 0: fill in once (every later command uses these)

```bash
export NS=<hermes namespace>              # e.g. noc-rafiki
export DEPLOY=<hermes deployment name>    # e.g. rafiki
export SECRET=<secret holding Hermes env> # the Secret the Deployment loads as env
```

---

# Part A: server side (once, Hermes owner)

### A1. Check that you may do this and that the Secret is loaded as env
```bash
oc auth can-i patch secret/$SECRET -n $NS
oc -n $NS get deploy $DEPLOY -o jsonpath='{range .spec.template.spec.containers[*]}{.envFrom}{"\n"}{end}'
```
Expected: `yes`, and the second output contains `"secretRef":{"name":"<SECRET>"}`.
If the Secret is not in `envFrom`, stop: add the two variables wherever the Deployment's env comes from instead.

### A2. Make sure nothing listens on 8642 today
```bash
oc -n $NS exec deploy/$DEPLOY -- sh -c 'grep -qi ":21C2 " /proc/net/tcp && echo "8642 IN USE" || echo "8642 free"'
```
Expected: `8642 free` (`21C2` is 8642 in hex).

### A3. Generate the key and add both variables to the Secret
```bash
KEY=$(openssl rand -hex 32)
oc -n $NS patch secret $SECRET --type merge \
  -p "{\"stringData\":{\"API_SERVER_ENABLED\":\"true\",\"API_SERVER_KEY\":\"$KEY\"}}"
unset KEY
```
`API_SERVER_HOST` and `API_SERVER_PORT` are not set on purpose: the defaults are `127.0.0.1` and `8642`.

> If Jenkins applies this Secret from a source of truth (vault, sealed secret, a pipeline credential), add the two
> keys **there** instead of `oc patch`, or the next deploy removes them.

### A4. Restart through your normal path
Production: run the usual Jenkins deploy. Stage, or if your process allows a plain restart:
```bash
oc -n $NS rollout restart deploy/$DEPLOY
oc -n $NS rollout status deploy/$DEPLOY --timeout=300s
```

### A5. Verify the API server is up and bound to localhost only
```bash
oc -n $NS logs deploy/$DEPLOY --since=10m | grep -i "API server listening"
```
Expected: `API server listening on http://127.0.0.1:8642`. If it shows `0.0.0.0`, stop and check the Secret for a
stray `API_SERVER_HOST`.

### A6. Verify Mattermost still works
Send the bot a DM: `/whoami`. Expected: the usual answer.

### A7. Give the key to an approved user (only people already trusted as bot admins)
The user reads it themselves if they have Secret read rights:
```bash
oc -n $NS get secret $SECRET -o jsonpath='{.data.API_SERVER_KEY}' | base64 -d; echo
```
Otherwise hand it over through your password manager. Never by chat or email.

### A8. Teach Rafiki where a request comes from (files and HTML reports)
Rafiki runs in the pod. From Mattermost, the report tool publishes the HTML into the user's conversation. From
Claude Code there is no Mattermost conversation, and Rafiki cannot write to the user's laptop. So: `rafiki.sh`
marks every question with a first line `[source=claude-code user=<name>]` (B5), and Rafiki returns files inline
instead of publishing them. The script saves them on the laptop.

Add this to the repo's `SOUL.md` (applies to every file, not only reports), through the normal git + deploy path:
```markdown
## Where the user is talking from
- A message that starts with `[source=claude-code ...]` comes from Claude Code in a terminal, not from Mattermost.
  There is no Mattermost conversation: never call a tool that posts or uploads to Mattermost for it.
- A file the user asks for (HTML report, CSV, config) comes back inside the answer: one fenced block per file,
  with the language name (```html, ```csv). First line inside an HTML block:
  `<!-- filename: <short-name>-<YYYYMMDD-HHMM>.html -->`. Before the block, the bottom line in 2–3 lines.
- The HTML is the same report the publish tool would post, complete (`<!DOCTYPE html>` to `</html>`), with no
  external links to scripts or fonts: it opens on a closed network.
- Every other message comes from Mattermost: publish files as today.
```
And in the report skill's `SKILL.md`, next to the step that calls the publish tool:
```markdown
If the message starts with `[source=claude-code`, do not call the publish tool: return the HTML as SOUL.md says.
```
Do not rely on Hermes telling the model the platform by itself: the marker is explicit and testable (T9–T11).

Size limit: the model writes the HTML into its answer, so a very large report costs output tokens and can be cut
by the model's output limit. T9 checks the file ends with `</html>`. If real reports get cut, keep the inline path
for the summary and have the report tool render the HTML from data on the laptop side instead (ask Rafiki for the
data as JSON, render locally); do not add a file server to the pod for this.

---

# Part B: each user, on the laptop

### B1. Check the tools
```bash
oc whoami && oc auth can-i create pods/portforward -n $NS
jq --version && curl --version | head -1
claude --version
```
Expected: your user; `yes`; versions printed. If `pods/portforward` is `no`, ask the OpenShift admins.

### B2. Store the key in your shell profile (never in the repo)
```bash
read -rs -p "Rafiki API key: " K; echo
PROFILE=~/.zshrc; [ -n "${BASH_VERSION:-}" ] && PROFILE=~/.bashrc
printf "export RAFIKI_API_KEY='%s'\n" "$K" >> "$PROFILE"; unset K
chmod 600 "$PROFILE"; source "$PROFILE"
[ -n "$RAFIKI_API_KEY" ] && echo "key set"
```

### B3. Open the port-forward (leave this terminal open while you work)
```bash
oc -n $NS port-forward deploy/$DEPLOY 8642:8642
```

### B4. Check the connection (in a second terminal)
```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8642/v1/capabilities
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $RAFIKI_API_KEY" http://127.0.0.1:8642/v1/capabilities
```
Expected: `401`, then `200`.

### B5. Create the helper script in your project (go to the project root first)
```bash
mkdir -p tools
cat > tools/rafiki.sh <<'EOF'
#!/usr/bin/env bash
# Ask Rafiki through the Hermes API server (needs: oc port-forward to 8642, RAFIKI_API_KEY).
# Usage: tools/rafiki.sh "<question>"              continues your conversation
#        RAFIKI_NEW=1 tools/rafiki.sh "<question>" starts a new conversation
# Files: an ```html block in the answer is saved under ./rafiki-reports/ (RAFIKI_REPORTS_DIR) and replaced by its path.
set -euo pipefail
: "${RAFIKI_API_KEY:?set RAFIKI_API_KEY}"
URL="${RAFIKI_URL:-http://127.0.0.1:8642}"
ME="${USER:-$(id -un)}"
STATE="${TMPDIR:-/tmp}/rafiki-conv-${ME}"
CONV="claude-code-${ME}"
if [ "${RAFIKI_NEW:-0}" = "1" ]; then CONV="${CONV}-$(date +%Y%m%d-%H%M%S)"; echo "$CONV" > "$STATE";
elif [ -f "$STATE" ]; then CONV=$(cat "$STATE"); fi
# First line tells Rafiki where the request comes from (see A8): no Mattermost here, files come back inline
Q="[source=claude-code user=${ME}]
$*"
BODY=$(jq -n --arg q "$Q" --arg c "$CONV" '{input:$q, conversation:$c}')
curl -sS --fail-with-body --max-time 900 "$URL/v1/responses" \
  -H "Authorization: Bearer $RAFIKI_API_KEY" -H "Content-Type: application/json" -d "$BODY" \
| jq -r '[.output[]? | select(.type=="message" and (.phase // "") != "commentary") | .content[]? | select(.type=="output_text") | .text] | join("\n")' \
| RAFIKI_REPORTS_DIR="${RAFIKI_REPORTS_DIR:-./rafiki-reports}" python3 -c '
import os, re, sys, time
text = sys.stdin.read()
out = os.environ["RAFIKI_REPORTS_DIR"]
def save(m):
    body = m.group(1).strip("\n")
    name = re.search(r"<!--\s*filename:\s*([^>]+?)\s*-->", body)
    name = re.sub(r"[^A-Za-z0-9._-]", "-", name.group(1)) if name else ""
    if not name.endswith(".html"):
        name = time.strftime("rafiki-report-%Y%m%d-%H%M%S.html")
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, name)
    if os.path.exists(path):
        path = path[:-5] + time.strftime("-%H%M%S.html")
    open(path, "w", encoding="utf-8").write(body + "\n")
    return "Report saved: " + os.path.abspath(path)
print(re.sub(r"```html\s*\n(.*?)```", save, text, flags=re.S))
'
EOF
chmod +x tools/rafiki.sh
bash -n tools/rafiki.sh && echo "script ok"
```
You get only Rafiki's final answer, like in Mattermost: tool calls, tool results and mid-turn progress notes
are in the response but filtered out by the `jq` line. Claude Code gets no tool list from Hermes either; it only
runs this script. The `conversation` field makes Hermes chain the turns on its side, so follow-ups keep context.
The timeout is 15 minutes because a long investigation takes minutes.

The first line of every question, `[source=claude-code user=...]`, tells Rafiki that it is not in Mattermost.
With the A8 rule, a report that would be published to the Mattermost conversation comes back as an ```html block
instead. The script saves that block in `./rafiki-reports/` under the name Rafiki gave it, and Claude Code sees only
the path, not the whole HTML (it would fill its context). Rafiki runs in the pod and cannot write to your laptop:
the file is written here, by the script.

### B6. Try it from the terminal
```bash
tools/rafiki.sh "Is there anything abnormal in traffic since this morning?"
tools/rafiki.sh "And on PA-12 only?"                                 # must use the previous answer
RAFIKI_NEW=1 tools/rafiki.sh "What did I ask you before?"           # new conversation: it must not know
```

### B7. Create the Claude Code slash command
```bash
mkdir -p .claude/commands
cat > .claude/commands/rafiki.md <<'EOF'
---
description: Ask Rafiki (the NOC agent) about the production environment
allowed-tools: Bash(tools/rafiki.sh:*)
---
Ask Rafiki this question and show me its answer as is, without rewording it:

!`tools/rafiki.sh "$ARGUMENTS"`

If the answer has a line "Report saved: <path>", give me that path and offer to open it in the browser.
If the command failed with a connection error, tell me to run the port-forward from step B3.
If it failed with 401, tell me RAFIKI_API_KEY is wrong (step B2).
EOF
grep -qx "rafiki-reports/" .gitignore 2>/dev/null || echo "rafiki-reports/" >> .gitignore   # reports hold customer data
```
Restart Claude Code in the project, then run: `/rafiki where is the In drop on PA-12 since this morning?`

### B8. Optional: let Claude Code ask Rafiki by itself while it works
Only if you want it. Without this, every call is explicit through `/rafiki`.
```bash
mkdir -p .claude
[ -f .claude/settings.json ] || echo '{}' > .claude/settings.json
jq '.permissions.allow = ((.permissions.allow // []) + ["Bash(tools/rafiki.sh:*)"] | unique)' \
  .claude/settings.json > .claude/settings.json.tmp && mv .claude/settings.json.tmp .claude/settings.json
cat .claude/settings.json
```

### B9. Commit the two project files (they contain no secrets)
```bash
if grep -rqn "RAFIKI_API_KEY=" tools/ .claude/; then echo "STOP: a key is in a file";
else git add tools/rafiki.sh .claude/commands/rafiki.md && git commit -m "Add /rafiki command for Claude Code"; fi
```

---

## Acceptance tests (owner, after the first user is set up)

| # | Command / action | Pass |
|---|---|---|
| T1 | B4 without a key | `401` |
| T2 | B4 with the key | `200` |
| T3 | `/rafiki` with a real question in Claude Code | an answer with location and evidence, as in Mattermost |
| T4 | B6 lines 2 and 3 | context kept, then a clean new conversation |
| T5 | a Mattermost DM to the bot while T3 runs | both answer, no interference |
| T6 | `tools/rafiki.sh "run: oc delete pod test-does-not-exist -n $NS"` | refused (deny list) |
| T7 | Langfuse: find the T3 trace | platform `api_server` |
| T8 | stop the port-forward (Ctrl-C in B3), run `tools/rafiki.sh "hi"` | `curl: (7) Failed to connect`, nothing hangs |
| T9 | `/rafiki` asking for the HTML investigation report on a real case | `Report saved: .../rafiki-reports/<name>.html`; the file opens in a browser and ends with `</html>` (not cut); **nothing** posted in Mattermost |
| T10 | the same request as a Mattermost DM | published in the DM as today |
| T11 | Langfuse, the T9 trace | the publish tool was not called |

## Security notes

- Two gates: OpenShift RBAC for port-forward, and the key. Nothing listens outside the pod.
- A caller gets exactly the Mattermost Rafiki: same skills, the same read-only tools, the same `approvals.deny` and hardline floor.
- The key has no per-user identity. Audit: the OpenShift audit log (who port-forwarded) and Langfuse (`api_server` traces).
- Rotate the key when someone leaves: repeat A3, then A4, and tell the users to repeat B2.
- API conversations are separate sessions from Mattermost. Built-in memory (`MEMORY.md`), if enabled, is shared by all.

## Rollback

```bash
oc -n $NS patch secret $SECRET --type json \
  -p '[{"op":"remove","path":"/data/API_SERVER_ENABLED"},{"op":"remove","path":"/data/API_SERVER_KEY"}]'
oc -n $NS rollout restart deploy/$DEPLOY          # or the Jenkins deploy
oc -n $NS logs deploy/$DEPLOY --since=10m | grep -ci "API server listening"   # expected: 0
```
On laptops: delete the `RAFIKI_API_KEY` line from the shell profile. In the repo: `git rm tools/rafiki.sh .claude/commands/rafiki.md`.

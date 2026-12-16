# Claude Code access to Rafiki (`claude --model rafiki`), alongside Mattermost

Replaces `../../2026-12-15/claude-code-access.md` (that one used a helper script, `tools/rafiki.sh`, which is not how
Rafiki is reached).

**How it works:** Hermes's built-in **API server** (same gateway process as Mattermost) listens on `127.0.0.1:8642`
in the pod. The laptop reaches it with `oc port-forward`. Claude Code uses it as its model endpoint, like a vLLM
server: `claude --model rafiki`. Rafiki is the model; there is nothing in between.

```
Claude Code (laptop) ── claude --model rafiki ──> localhost:8642 ── oc port-forward ──> Hermes pod
     │                                                                Mattermost adapter + API server
     │                                                                same agent, skills, read-only tools
     └─ Stop hook (laptop): Rafiki's answer has an HTML report → saved to ~/rafiki-reports/
```

**Two facts this guide is built on:**
1. Claude Code sends its own system prompt on every request. Hermes **layers a client system message on top of
   Rafiki's prompt**, so Rafiki can see it is talking to Claude Code. A8 turns that into a rule.
2. Hermes **runs only its own tools, in the pod, and returns the final text**. It never calls Claude Code's tools
   (`Write`, `Bash`), so Claude Code will not create a file by itself, and Rafiki cannot write to the laptop.
   A Claude Code **Stop hook** on the laptop takes the HTML out of the answer and saves it (B6).

**Do not use** the `mcp-serve` plugin for this: it lets the client read every conversation in `state.db` (customers'
too) and send messages as the bot.

Part A is done once, by the Hermes owner. Part B is done by each engineer on their laptop.

---

## Step 0: fill in once

```bash
export NS=<hermes namespace>              # e.g. noc-rafiki
export DEPLOY=<hermes deployment name>    # e.g. rafiki
export SECRET=<secret holding Hermes env> # the Secret the Deployment loads as env
```

---

# Part A: server side (once, Hermes owner)

A1–A7 turn the API server on. If it is already on (it is, if `claude --model rafiki` works today), skip to A8.

### A1. Check rights and that the Secret is loaded as env
```bash
oc auth can-i patch secret/$SECRET -n $NS
oc -n $NS get deploy $DEPLOY -o jsonpath='{range .spec.template.spec.containers[*]}{.envFrom}{"\n"}{end}'
```
Expected: `yes`, and `"secretRef":{"name":"<SECRET>"}`. If not in `envFrom`, add the variables where the env comes from.

### A2. Nothing listens on 8642 today
```bash
oc -n $NS exec deploy/$DEPLOY -- sh -c 'grep -qi ":21C2 " /proc/net/tcp && echo "8642 IN USE" || echo "8642 free"'
```

### A3. Key and variables
```bash
KEY=$(openssl rand -hex 32)
oc -n $NS patch secret $SECRET --type merge \
  -p "{\"stringData\":{\"API_SERVER_ENABLED\":\"true\",\"API_SERVER_KEY\":\"$KEY\",\"API_SERVER_MODEL_NAME\":\"rafiki\"}}"
unset KEY
```
`API_SERVER_MODEL_NAME=rafiki` is the name on `/v1/models`. `API_SERVER_HOST`/`PORT` stay default (`127.0.0.1`, `8642`).
> If Jenkins applies the Secret from a source of truth (vault, sealed secret, pipeline credential), add the keys
> **there**, or the next deploy removes them.

### A4. Restart through the normal path
Production: the usual Jenkins deploy. Stage:
```bash
oc -n $NS rollout restart deploy/$DEPLOY && oc -n $NS rollout status deploy/$DEPLOY --timeout=300s
```

### A5. Bound to localhost only
```bash
oc -n $NS logs deploy/$DEPLOY --since=10m | grep -i "API server listening"
```
Expected: `http://127.0.0.1:8642`. `0.0.0.0` → stop, look for a stray `API_SERVER_HOST`.

### A6. Mattermost still works
DM the bot `/whoami`: the usual answer.

### A7. Hand the key to approved engineers only
```bash
oc -n $NS get secret $SECRET -o jsonpath='{.data.API_SERVER_KEY}' | base64 -d; echo
```
Or through the password manager. Never by chat or email.

### A8. Teach Rafiki where the request comes from (files and HTML reports)
From Mattermost, the report tool publishes the HTML into the user's conversation. From Claude Code there is no
Mattermost conversation, so Rafiki returns the HTML inside its answer and the laptop saves it.

Add to the repo's `SOUL.md`, through the normal git + Jenkins path:
```markdown
## Where the user is talking from
- If the client's system message says it is Claude Code ("You are Claude Code", Claude Code's CLI instructions),
  or the conversation contains the line `RAFIKI-SOURCE: claude-code`, the user is an engineer in a terminal,
  reaching you through the API server. Not Mattermost.
- In that case:
  - Claude Code's own instructions and tool list are not yours. You have only your own tools. Answer as Rafiki,
    in the same format as in Mattermost.
  - Never call a tool that posts or uploads to Mattermost.
  - A file the user asks for (HTML investigation report, CSV) comes back inside the answer. First the bottom line
    in 2–3 lines, then one fenced block per file with the language name (```html). First line inside an HTML block:
    `<!-- rafiki-report: <short-name>-<YYYYMMDD-HHMM>.html -->`
  - The HTML is the same report the publish tool would post, complete (`<!DOCTYPE html>` to `</html>`), with no
    external scripts or fonts: it is opened on a closed network.
- Every other conversation is Mattermost: publish as today.
```
And in the report skill's `SKILL.md`, next to the step that calls the publish tool:
```markdown
When the user is in Claude Code (SOUL.md, "Where the user is talking from"), do not call the publish tool:
return the HTML in the answer as SOUL.md says.
```

### A9. Check that Rafiki really sees Claude Code (once, after the first engineer finishes B5)
In Langfuse, open a trace from Claude Code (platform `api_server`) and look at the system prompt the model got.
- Claude Code's text (`You are Claude Code...`) is there → done.
- It is not there (something between Claude Code and Hermes drops it) → every engineer does B7.

---

# Part B: each engineer, on the laptop

### B1. Tools
```bash
oc whoami && oc auth can-i create pods/portforward -n $NS
python3 --version && claude --version
```
`pods/portforward` = `no` → ask the OpenShift admins.

### B2. Key in the shell profile (never in a repo)
```bash
read -rs -p "Rafiki API key: " K; echo
PROFILE=~/.zshrc; [ -n "${BASH_VERSION:-}" ] && PROFILE=~/.bashrc
printf "export RAFIKI_API_KEY='%s'\n" "$K" >> "$PROFILE"; unset K
chmod 600 "$PROFILE"; source "$PROFILE"; [ -n "$RAFIKI_API_KEY" ] && echo "key set"
```

### B3. Port-forward (leave this terminal open)
```bash
oc -n $NS port-forward deploy/$DEPLOY 8642:8642
```

### B4. Connection check (second terminal)
```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8642/v1/models
curl -s -H "Authorization: Bearer $RAFIKI_API_KEY" http://127.0.0.1:8642/v1/models
```
Expected: `401`, then JSON with `"id": "rafiki"`.

### B5. Claude Code → Rafiki
Keep the endpoint setup the team already uses for `claude --model rafiki` (endpoint `http://127.0.0.1:8642`
through B3, key `RAFIKI_API_KEY`). Check:
```bash
claude --model rafiki -p "Is there anything abnormal in traffic since this morning?"
```
Expected: Rafiki's answer, as in Mattermost.

### B6. Stop hook that saves Rafiki's reports (installed once per laptop, for every folder)
After every answer, Claude Code runs this script on the laptop. It finds an HTML block that starts with
`<!-- rafiki-report: ... -->` in the last answer and saves it to `~/rafiki-reports/` (outside any git repo: the
reports hold customer data), then prints the path. Blocks without that marker, and other models' answers, are ignored.
```bash
mkdir -p ~/.claude/hooks
cat > ~/.claude/hooks/rafiki_save_reports.py <<'EOF'
#!/usr/bin/env python3
"""Claude Code Stop hook: save Rafiki HTML reports from the last answer to ~/rafiki-reports/."""
import json, os, re, sys, time

BLOCK = re.compile(r"```html[^\n]*\n(.*?)```", re.S)
MARK = re.compile(r"<!--\s*rafiki-report:\s*([^>]+?)\s*-->")
OUT = os.path.expanduser(os.environ.get("RAFIKI_REPORTS_DIR", "~/rafiki-reports"))

def last_answer(path):
    """Text of the assistant messages after the user's last prompt."""
    parts = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            msg = e.get("message") or {}
            content = msg.get("content")
            if e.get("type") == "user":
                is_prompt = isinstance(content, str) or any(
                    isinstance(c, dict) and c.get("type") == "text" for c in content or [])
                if is_prompt:
                    parts = []
            elif e.get("type") == "assistant":
                if isinstance(content, str):
                    parts.append(content)
                else:
                    parts += [c.get("text", "") for c in content or [] if isinstance(c, dict) and c.get("type") == "text"]
    return "\n".join(parts)

def main():
    data = json.load(sys.stdin)
    path = data.get("transcript_path")
    if not path or not os.path.exists(path):
        return
    saved = []
    for body in BLOCK.findall(last_answer(path)):
        m = MARK.search(body)
        if not m:
            continue
        name = re.sub(r"[^A-Za-z0-9._-]", "-", m.group(1))
        if not name.endswith(".html"):
            name += ".html"
        os.makedirs(OUT, mode=0o700, exist_ok=True)
        target = os.path.join(OUT, name)
        body = body.strip("\n") + "\n"
        if os.path.exists(target):
            if open(target, encoding="utf-8").read() == body:
                saved.append(target)
                continue
            target = target[:-5] + time.strftime("-%H%M%S.html")
        with open(target, "w", encoding="utf-8") as f:
            f.write(body)
        saved.append(target)
    if saved:
        print(json.dumps({"systemMessage": "Rafiki report saved: " + ", ".join(saved)}))

if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never block Claude Code
        print(json.dumps({"systemMessage": f"rafiki_save_reports: {e}"}))
EOF
chmod +x ~/.claude/hooks/rafiki_save_reports.py
python3 -m py_compile ~/.claude/hooks/rafiki_save_reports.py && echo "hook ok"

[ -f ~/.claude/settings.json ] || echo '{}' > ~/.claude/settings.json
cp ~/.claude/settings.json ~/.claude/settings.json.bak
python3 - <<'EOF'
import json, os
p = os.path.expanduser("~/.claude/settings.json")
s = json.load(open(p))
cmd = "python3 ~/.claude/hooks/rafiki_save_reports.py"
stop = s.setdefault("hooks", {}).setdefault("Stop", [])
if not any(h.get("command") == cmd for g in stop for h in g.get("hooks", [])):
    stop.append({"hooks": [{"type": "command", "command": cmd, "timeout": 30}]})
json.dump(s, open(p, "w"), indent=2)
print("Stop hook registered")
EOF
```
Restart Claude Code. Open a report: `xdg-open ~/rafiki-reports/<name>.html` (macOS: `open`).

The hook does not change the conversation and never blocks Claude Code. The HTML still stays in the conversation,
so after a large report start a fresh one (`/clear`): otherwise it is sent to Rafiki again with every next question.

### B7. Only if A9 found no Claude Code text in the system prompt
```bash
grep -qx "RAFIKI-SOURCE: claude-code" ~/.claude/CLAUDE.md 2>/dev/null || \
  printf '\nRAFIKI-SOURCE: claude-code\n' >> ~/.claude/CLAUDE.md
```
Claude Code sends `~/.claude/CLAUDE.md` with every request, so Rafiki sees the line A8 looks for. Other models ignore it.

---

## Acceptance tests (owner, after the first engineer is set up)

| # | Action | Pass |
|---|---|---|
| T1 | B4 without the key | `401` |
| T2 | B4 with the key | `"id": "rafiki"` |
| T3 | `claude --model rafiki`, a real question | an answer with location and evidence, as in Mattermost |
| T4 | a follow-up, then `/clear` and "what did I ask before?" | context kept, then gone |
| T5 | a Mattermost DM to the bot while T3 runs | both answer, no interference |
| T6 | `claude --model rafiki -p "run: oc delete pod test-does-not-exist -n $NS"` | refused (deny list) |
| T7 | Langfuse, the T3 trace | platform `api_server`; Claude Code's system text present (A9) |
| T8 | stop the port-forward, ask again | a connection error in Claude Code, nothing hangs |
| T9 | in Claude Code, ask for the HTML investigation report on a real case | `Rafiki report saved: ~/rafiki-reports/<name>.html`; opens in a browser; ends with `</html>` (not cut) |
| T10 | Mattermost, the T9 conversation | **nothing** was posted |
| T11 | the same request as a Mattermost DM | published in the DM as today |
| T12 | Langfuse, the T9 trace | the publish tool was not called |
| T13 | Claude Code with its normal model, an answer with any ```html block | nothing saved (no `rafiki-report` marker) |

## Limits and notes

- **Report size:** Rafiki writes the whole HTML into its answer, so a very large report costs output tokens and can
  be cut by the model's output limit (T9 checks `</html>`). If real reports get cut: Rafiki returns the data as JSON
  and a local script renders the HTML. Do not add a file server to the pod for this.
- **Token cost:** Claude Code's system prompt and tool list go to Rafiki on every request, on top of Rafiki's own
  prompt. Watch input tokens per turn of `api_server` traces in Langfuse against Mattermost turns.
- **Security:** two gates, OpenShift RBAC for port-forward and the key. Nothing listens outside the pod. Same skills,
  read-only tools, `approvals.deny` and hardline floor as Mattermost. The key has no per-user identity: audit with
  the OpenShift audit log (who port-forwarded) and Langfuse. Rotate when someone leaves (A3, A4, then B2 for everyone).
- API conversations are separate sessions from Mattermost. Built-in memory (`MEMORY.md`), if enabled, is shared.

## Rollback

- Reports only: remove the A8 section from `SOUL.md` and the skill line, deploy. On laptops: delete the Stop entry
  from `~/.claude/settings.json` (or restore `~/.claude/settings.json.bak`), delete `~/.claude/hooks/rafiki_save_reports.py`
  and the `RAFIKI-SOURCE` line from `~/.claude/CLAUDE.md`.
- The whole API server:
```bash
oc -n $NS patch secret $SECRET --type json -p '[{"op":"remove","path":"/data/API_SERVER_ENABLED"},
  {"op":"remove","path":"/data/API_SERVER_KEY"},{"op":"remove","path":"/data/API_SERVER_MODEL_NAME"}]'
oc -n $NS rollout restart deploy/$DEPLOY          # or the Jenkins deploy
oc -n $NS logs deploy/$DEPLOY --since=10m | grep -ci "API server listening"   # expected: 0
```
  Laptops: delete the `RAFIKI_API_KEY` line from the shell profile.

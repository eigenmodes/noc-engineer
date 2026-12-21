#!/usr/bin/env bash
# A2A smoke test for Rafiki (Hermes v0.22.5, plugins/platforms/a2a).
# Run on your laptop while `oc -n $NS port-forward deploy/$DEPLOY 9900:9900` is open.
#   export RAFIKI_A2A_TOKEN=<token from A2A_PEER_TOKENS>
#   bash guides/2026-12-21/a2a/test_a2a.sh [URL]          # URL default: http://127.0.0.1:9900
set -u
URL="${1:-http://127.0.0.1:9900}"
TOKEN="${RAFIKI_A2A_TOKEN:-}"
QUESTION="${A2A_TEST_QUESTION:-מה אתה יודע לבדוק? בשלוש שורות}"
pass=0; fail=0
ok()  { echo "OK    $1"; pass=$((pass+1)); }
bad() { echo "FAIL  $1"; fail=$((fail+1)); }
json() { python3 -c "import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1], {}, {'d': d}))" "$1" 2>/dev/null; }

[ -n "$TOKEN" ] || { echo "Set RAFIKI_A2A_TOKEN first (the token from A2A_PEER_TOKENS)."; exit 2; }

# 1. health
code=$(curl -s -o /dev/null -w '%{http_code}' "$URL/health")
[ "$code" = "200" ] && ok "health (200)" || bad "health: HTTP $code (is the port-forward open? is A2A_PORT set?)"

# 2. agent card
card=$(curl -s "$URL/.well-known/agent-card.json")
name=$(echo "$card" | json "d.get('name','')")
skills=$(echo "$card" | json "len(d.get('skills',[]))")
[ -n "$name" ] && ok "agent card: name=$name, skills=$skills" || bad "agent card not returned"

# 3. no token -> 401
code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$URL/" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":0,"method":"GetTask","params":{"id":"x"}}')
[ "$code" = "401" ] && ok "request without token rejected (401)" \
  || bad "request without token got HTTP $code (expected 401: is A2A_PEER_TOKENS set?)"

# 4. real task
mid=$(python3 -c 'import uuid; print(uuid.uuid4().hex)')
body=$(python3 -c 'import json,sys; print(json.dumps({"jsonrpc":"2.0","id":1,"method":"SendMessage","params":{"message":{
  "role":"ROLE_USER","messageId":sys.argv[1],"parts":[{"text":sys.argv[2],"mediaType":"text/plain"}]}}}, ensure_ascii=False))' "$mid" "$QUESTION")
echo "      sending a task, waiting for Rafiki (up to A2A_REPLY_TIMEOUT)..."
resp=$(curl -s -m 900 -X POST "$URL/" -H 'Content-Type: application/json' -H 'A2A-Version: 1.0' \
  -H "Authorization: Bearer $TOKEN" -d "$body")
err=$(echo "$resp" | json "d.get('error',{}).get('message','')")
task_id=$(echo "$resp" | json "d['result']['task']['id']")
state=$(echo "$resp" | json "d['result']['task']['status']['state']")
answer=$(echo "$resp" | json "' '.join(p.get('text','') for a in d['result']['task'].get('artifacts',[]) for p in a.get('parts',[]))")
if [ "$state" = "TASK_STATE_COMPLETED" ]; then
  ok "task completed ($task_id)"; echo "      answer: ${answer:0:400}"
else
  bad "task state=${state:-none} ${err:+error=$err}"; echo "      raw: ${resp:0:400}"
fi

# 5. GetTask
if [ -n "$task_id" ]; then
  got=$(curl -s -X POST "$URL/" -H 'Content-Type: application/json' -H "Authorization: Bearer $TOKEN" \
    -d "{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"GetTask\",\"params\":{\"id\":\"$task_id\"}}" | json "d['result']['status']['state']")
  [ -n "$got" ] && ok "GetTask returns the task (state=$got)" || bad "GetTask did not return the task"
else
  bad "GetTask skipped (no task id)"
fi

echo; echo "passed $pass, failed $fail"
[ "$fail" -eq 0 ]

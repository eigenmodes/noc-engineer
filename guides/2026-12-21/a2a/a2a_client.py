#!/usr/bin/env python3
"""Minimal A2A v1.0 client for talking to Rafiki (Hermes v0.22.5, plugins/platforms/a2a). Stdlib only.

Use it as a library inside your agent, or from the shell:
    export RAFIKI_A2A_URL=http://127.0.0.1:9900        # or the Service URL (step 2)
    export RAFIKI_A2A_TOKEN=<this agent's token from A2A_PEER_TOKENS>
    python3 a2a_client.py "Is there a coupling problem on server PA-12 since 10:30?"
    python3 a2a_client.py --context <id> "Only port 3"   # continue the same conversation

Rules this client follows (see CONNECT-YOUR-AGENT.md):
  * One contextId per investigation. The client creates it, so a lost response can be found again.
  * Never blind-retry SendMessage: Rafiki would run the question twice. After a timeout, look the task up
    with ListTasks(contextId) first.
  * Rafiki allows A2A_MAX_PINGPONG_TURNS turns per context (default 5). Start a new context after that.
  * TASK_STATE_INPUT_REQUIRED means Rafiki asked a question: answer it with send(..., context_id=same).
"""
import argparse
import json
import os
import socket
import sys
import urllib.error
import urllib.request
import uuid

DONE = {"TASK_STATE_COMPLETED", "TASK_STATE_FAILED", "TASK_STATE_REJECTED", "TASK_STATE_CANCELED",
        "TASK_STATE_INPUT_REQUIRED"}


class A2AError(RuntimeError):
    pass


class RafikiA2A:
    def __init__(self, url: str, token: str, timeout: float = 900):
        self.url = url.rstrip("/")
        self.token = token
        self.timeout = timeout          # keep it above Rafiki's A2A_REPLY_TIMEOUT

    # --- transport -------------------------------------------------------------------------------
    def _rpc(self, method: str, params: dict, timeout: float) -> dict:
        body = json.dumps({"jsonrpc": "2.0", "id": uuid.uuid4().hex, "method": method, "params": params}).encode()
        req = urllib.request.Request(self.url + "/", data=body, method="POST", headers={
            "Content-Type": "application/json", "A2A-Version": "1.0", "Authorization": f"Bearer {self.token}"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                resp = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            raise A2AError(f"HTTP {e.code} on {method}: {detail}") from None
        if "error" in resp:
            raise A2AError(f"{method}: {resp['error'].get('message')} (code {resp['error'].get('code')})")
        return resp.get("result") or {}

    @staticmethod
    def _summary(task: dict) -> dict:
        status = task.get("status") or {}
        parts = [p.get("text", "") for a in task.get("artifacts") or [] for p in a.get("parts", [])]
        if not any(parts):
            parts = [p.get("text", "") for p in (status.get("message") or {}).get("parts", [])]
        return {"task_id": task.get("id"), "context_id": task.get("contextId"), "state": status.get("state"),
                "text": "\n".join(p for p in parts if p)}

    # --- API -------------------------------------------------------------------------------------
    def card(self) -> dict:
        with urllib.request.urlopen(self.url + "/.well-known/agent-card.json", timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))

    def send(self, text: str, context_id: str = "") -> dict:
        """Send one question and wait for Rafiki's answer. Returns task_id, context_id, state, text."""
        context_id = context_id or uuid.uuid4().hex
        message = {"role": "ROLE_USER", "messageId": uuid.uuid4().hex, "contextId": context_id,
                   "parts": [{"text": text, "mediaType": "text/plain"}]}
        try:
            result = self._rpc("SendMessage", {"message": message}, self.timeout)
        except (socket.timeout, TimeoutError, urllib.error.URLError) as e:
            # Do NOT resend: find the task Rafiki already accepted in this context.
            found = self.latest(context_id)
            if found:
                return found
            raise A2AError(f"no answer and no task found in context {context_id}: {e}") from None
        task = result.get("task") or result
        return self._summary(task)

    def get(self, task_id: str) -> dict:
        return self._summary(self._rpc("GetTask", {"id": task_id}, 30))

    def latest(self, context_id: str) -> dict:
        tasks = self._rpc("ListTasks", {"contextId": context_id, "pageSize": 50}, 30).get("tasks") or []
        return self._summary(tasks[-1]) if tasks else {}


def main() -> int:
    ap = argparse.ArgumentParser(description="Ask Rafiki over A2A")
    ap.add_argument("text")
    ap.add_argument("--context", default="", help="contextId to continue a conversation")
    ap.add_argument("--url", default=os.environ.get("RAFIKI_A2A_URL", "http://127.0.0.1:9900"))
    args = ap.parse_args()
    token = os.environ.get("RAFIKI_A2A_TOKEN")
    if not token:
        print("Set RAFIKI_A2A_TOKEN", file=sys.stderr)
        return 2
    try:
        r = RafikiA2A(args.url, token).send(args.text, args.context)
    except A2AError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"state:   {r['state']}\ncontext: {r['context_id']}\ntask:    {r['task_id']}\n\n{r['text']}")
    if r["state"] == "TASK_STATE_INPUT_REQUIRED":
        print(f"\nRafiki needs more information. Answer with: --context {r['context_id']} \"<answer>\"")
    return 0 if r["state"] in ("TASK_STATE_COMPLETED", "TASK_STATE_INPUT_REQUIRED") else 1


if __name__ == "__main__":
    sys.exit(main())

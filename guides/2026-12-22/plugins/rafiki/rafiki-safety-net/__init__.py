"""rafiki-safety-net: second layer behind read-only RBAC. Blocks only clearly destructive commands.

The first layer is the credentials: read-only service accounts. This plugin catches what slips through,
and tells the model to give the command to the user as a recommendation instead of running it.
It does not touch reads, Python, pipes or any other tool.

Env:
  RAFIKI_SAFETY_MODE   block (default) | log (stage: only log what would be blocked)
  RAFIKI_SAFETY_ALLOW  regex; a command that matches it is never blocked (e.g. a sandbox namespace)
  RAFIKI_SAFETY_EXTRA  extra patterns, separated by ";;"
"""
import json
import logging
import os
import re
from pathlib import Path

log = logging.getLogger("rafiki-safety-net")

# kubectl/oc: the verb must be the subcommand (only flags before it), so `oc get pods -l label=x`
# or `kubectl logs deploy/apply-svc` are not caught.
_K = r"\b(kubectl|oc)\s+((-n|--namespace|--context|--kubeconfig|-c)\s+\S+\s+|--?[\w-]+(=\S+)?\s+)*"
PATTERNS = [
    _K + r"(delete|scale|drain|cordon|uncordon|patch|replace|apply|edit|annotate|label|set|create|expose|taint)\b",
    _K + r"rollout\s+(restart|undo|pause|resume)\b",
    r"\bhelm\s+(uninstall|delete|upgrade|rollback|install)\b",
    r"(?i)\b(drop|truncate)\s+(table|database|schema|index)\b",
    r"(?i)\bdelete\s+from\b",
    r"(?i)\balter\s+table\b",
    r"\bkafka-topics(\.sh)?\b.*--(delete|alter)\b",
    r"\bkafka-consumer-groups(\.sh)?\b.*--reset-offsets\b.*--execute\b",
    r"\bkafka-configs(\.sh)?\b.*--alter\b",
    r"(?i)\bcurl\b.*(-X\s*|--request\s+)(DELETE|PUT)\b",
]


def _compiled():
    pats = list(PATTERNS) + [p for p in os.environ.get("RAFIKI_SAFETY_EXTRA", "").split(";;") if p.strip()]
    return [re.compile(p) for p in pats]


def _command(args):
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            return args
    if isinstance(args, dict):
        return str(args.get("command") or args.get("code") or "")
    return ""


def check(command):
    """Return the matching pattern, or None."""
    allow = os.environ.get("RAFIKI_SAFETY_ALLOW")
    if not command or (allow and re.search(allow, command)):
        return None
    for p in _compiled():
        if p.search(command):
            return p.pattern
    return None


def on_pre_tool_call(tool_name=None, args=None, **kw):
    try:
        cmd = _command(args)
        hit = check(cmd)
        if not hit:
            return None
        mode = os.environ.get("RAFIKI_SAFETY_MODE", "block")
        _record(tool_name, cmd, hit, mode, kw)
        if mode != "block":
            return None
        return {"action": "block",
                "message": ("rafiki-safety-net: production is read-only, so this command was not run. "
                            "Give it to the user as a recommendation (what it does and why), and continue the "
                            "investigation with read-only checks.")}
    except Exception as e:
        log.warning("rafiki-safety-net: check failed (fail-open): %s", e)
        return None


def _record(tool, cmd, pattern, mode, kw):
    log.warning("rafiki-safety-net [%s]: %s matched %s", mode, cmd[:200], pattern)
    try:
        d = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes") / "rafiki-safety-net"
        d.mkdir(parents=True, exist_ok=True)
        with (d / "blocked.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"mode": mode, "tool": tool, "command": cmd[:500], "pattern": pattern,
                                 "session": str(kw.get("session_id") or kw.get("task_id") or "")},
                                ensure_ascii=False) + "\n")
    except Exception:
        pass


def register(ctx):
    try:
        ctx.register_hook("pre_tool_call", on_pre_tool_call)
    except Exception as e:
        log.warning("rafiki-safety-net: pre_tool_call not available in this Hermes version: %s", e)

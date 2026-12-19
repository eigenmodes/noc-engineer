"""rafiki-quality: observe-only quality metrics for every turn.

Counts, per turn: tool calls, tool results that carry a parse error (KeyError, Traceback, ...), the longest
streak of consecutive failing calls (a key-guessing loop), calls that pipe output into an interpreter
(measured, not judged: Python is allowed), repeated identical calls, the slowest tool and the turn time.

Sinks (both fail-open, neither touches the agent loop):
  1. JSONL: $HERMES_HOME/rafiki-quality/turns.jsonl (rotates at RAFIKI_QUALITY_MAX_MB, default 20).
  2. Langfuse session scores (rq_*), when Langfuse keys are set and RAFIKI_QUALITY_LANGFUSE is not "0".
     Posted in a background thread with a 3 s timeout.
"""
import base64
import json
import logging
import os
import re
import threading
import time
import urllib.request
from pathlib import Path

log = logging.getLogger("rafiki-quality")

PARSE_ERROR = re.compile(
    r"Traceback \(most recent call last\)|\bKeyError\b|JSONDecodeError|string indices must be integers"
    r"|'NoneType' object is not subscriptable|list indices must be integers|\bjq: error\b")
INTERPRETER = re.compile(r"\bpython3?\s+-c\b|\|\s*(python3?|jq)\b")
GUESS_STREAK = 3

_lock = threading.Lock()
_turns = {}
_warned = set()


def _sid(kw):
    return str(kw.get("session_id") or kw.get("session_key") or kw.get("task_id") or "default")


def _text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False, default=str)
    except Exception:
        return str(value)


def _command(args):
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            return args
    if isinstance(args, dict):
        return str(args.get("command") or args.get("code") or _text(args))
    return _text(args)


def _new_turn(kw):
    return {"session_id": _sid(kw), "platform": kw.get("platform"), "started": time.time(),
            "tool_calls": 0, "parse_errors": 0, "streak": 0, "max_streak": 0, "interpreter_calls": 0,
            "repeated_calls": 0, "slowest_tool": None, "slowest_seconds": 0.0, "_seen": set(), "_starts": []}


def _turn(kw):
    sid = _sid(kw)
    with _lock:
        t = _turns.get(sid)
        if t is None:
            t = _turns[sid] = _new_turn(kw)
        return t


def on_pre_llm_call(**kw):
    try:
        with _lock:
            _turns[_sid(kw)] = _new_turn(kw)
    except Exception as e:
        _warn_once("pre_llm_call", e)
    return None


def on_pre_tool_call(tool_name=None, args=None, **kw):
    try:
        t = _turn(kw)
        with _lock:
            t["_starts"].append((tool_name, time.time()))
    except Exception as e:
        _warn_once("pre_tool_call", e)
    return None


def on_post_tool_call(tool_name=None, args=None, result=None, **kw):
    try:
        t = _turn(kw)
        cmd = _command(args)
        failed = bool(PARSE_ERROR.search(_text(result)[-20000:]))
        with _lock:
            t["tool_calls"] += 1
            started = None
            for i in range(len(t["_starts"]) - 1, -1, -1):
                if t["_starts"][i][0] == tool_name:
                    started = t["_starts"].pop(i)[1]
                    break
            if started is not None:
                secs = time.time() - started
                if secs > t["slowest_seconds"]:
                    t["slowest_seconds"], t["slowest_tool"] = round(secs, 1), tool_name
            key = f"{tool_name}|{cmd}"
            if key in t["_seen"]:
                t["repeated_calls"] += 1
            t["_seen"].add(key)
            if INTERPRETER.search(cmd):
                t["interpreter_calls"] += 1
            if failed:
                t["parse_errors"] += 1
                t["streak"] += 1
                t["max_streak"] = max(t["max_streak"], t["streak"])
            else:
                t["streak"] = 0
    except Exception as e:
        _warn_once("post_tool_call", e)
    return None


def on_session_end(**kw):
    try:
        with _lock:
            t = _turns.pop(_sid(kw), None)
        if not t or not t["tool_calls"]:
            return None
        record = {k: v for k, v in t.items() if not k.startswith("_") and k not in ("streak",)}
        record["turn_seconds"] = round(time.time() - t["started"], 1)
        record["guess_loop"] = t["max_streak"] >= GUESS_STREAK
        record["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        _write_jsonl(record)
        _send_scores(record)
    except Exception as e:
        _warn_once("on_session_end", e)
    return None


def _home():
    return Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")


def _write_jsonl(record):
    d = _home() / "rafiki-quality"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "turns.jsonl"
    max_bytes = float(os.environ.get("RAFIKI_QUALITY_MAX_MB", "20")) * 1024 * 1024
    with _lock:
        if f.exists() and f.stat().st_size > max_bytes:
            f.replace(d / "turns.jsonl.1")
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _langfuse():
    pk = os.environ.get("HERMES_LANGFUSE_PUBLIC_KEY") or os.environ.get("LANGFUSE_PUBLIC_KEY")
    sk = os.environ.get("HERMES_LANGFUSE_SECRET_KEY") or os.environ.get("LANGFUSE_SECRET_KEY")
    host = (os.environ.get("HERMES_LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_BASE_URL")
            or os.environ.get("LANGFUSE_HOST") or "").rstrip("/")
    if not (pk and sk and host) or os.environ.get("RAFIKI_QUALITY_LANGFUSE", "1") == "0":
        return None
    return host, base64.b64encode(f"{pk}:{sk}".encode()).decode()


def _send_scores(record):
    lf = _langfuse()
    if not lf or record["session_id"] == "default":
        return
    scores = [("rq_tool_calls", record["tool_calls"]), ("rq_parse_errors", record["parse_errors"]),
              ("rq_guess_loop", 1 if record["guess_loop"] else 0), ("rq_turn_seconds", record["turn_seconds"])]
    threading.Thread(target=_post_scores, args=(lf, record["session_id"], scores), daemon=True).start()


def _post_scores(lf, session_id, scores):
    host, auth = lf
    for name, value in scores:
        body = json.dumps({"name": name, "value": value, "sessionId": session_id, "dataType": "NUMERIC",
                           "comment": "rafiki-quality"}).encode()
        req = urllib.request.Request(f"{host}/api/public/scores", data=body, method="POST",
                                     headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=3).read()
        except Exception as e:
            _warn_once("langfuse", e)
            return


def _warn_once(where, err):
    if where not in _warned:
        _warned.add(where)
        log.warning("rafiki-quality: %s failed (fail-open, logged once): %s", where, err)


def register(ctx):
    for hook, fn in (("pre_llm_call", on_pre_llm_call), ("pre_tool_call", on_pre_tool_call),
                     ("post_tool_call", on_post_tool_call), ("on_session_end", on_session_end)):
        try:
            ctx.register_hook(hook, fn)
        except Exception as e:
            log.warning("rafiki-quality: hook %s not available in this Hermes version: %s", hook, e)

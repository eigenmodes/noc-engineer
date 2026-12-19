"""rafiki-long-run: tell the team when a tool call or a turn runs long. Never stops or blocks anything.

A timer starts with each tool call and each turn. If it is still running at the threshold, an alert goes to
the log, to $HERMES_HOME/rafiki-long-run/alerts.jsonl and, if RAFIKI_LONGRUN_WEBHOOK is set, to a Mattermost
incoming webhook (the team channel). Repeats every RAFIKI_LONGRUN_REPEAT_MIN while it keeps running.

Env:
  RAFIKI_LONGRUN_TOOL_MIN    tool-call threshold, minutes (default 10)
  RAFIKI_LONGRUN_TURN_MIN    turn threshold, minutes (default 15)
  RAFIKI_LONGRUN_REPEAT_MIN  repeat interval, minutes (default 10; 0 = alert once)
  RAFIKI_LONGRUN_WEBHOOK     Mattermost incoming-webhook URL (optional)
"""
import json
import logging
import os
import re
import threading
import time
import urllib.request
from pathlib import Path

log = logging.getLogger("rafiki-long-run")
SECRET = re.compile(r"(?i)(token|password|passwd|secret|api[_-]?key|authorization)(\s*[=:]\s*|\s+)(\S+)")

_lock = threading.Lock()
_timers = {}   # (session, kind, n) -> Timer
_open = {}     # session -> list of (n, tool_name)
_counter = [0]


def _env_min(name, default):
    try:
        return float(os.environ.get(name, default)) * 60
    except ValueError:
        return float(default) * 60


def _sid(kw):
    return str(kw.get("session_id") or kw.get("session_key") or kw.get("task_id") or "default")


def _command(args):
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            return args
    if isinstance(args, dict):
        return str(args.get("command") or args.get("code") or json.dumps(args, ensure_ascii=False, default=str))
    return str(args)


def _redact(text):
    return SECRET.sub(lambda m: m.group(1) + m.group(2) + "***", text)


def _alert(key, info, started):
    try:
        minutes = round((time.time() - started) / 60, 1)
        what = f"tool `{info['tool']}`" if info["kind"] == "tool" else "a turn"
        text = (f":hourglass: Rafiki: {what} has been running {minutes} min"
                f" (session {info['session']}, platform {info.get('platform') or '?'}, user {info.get('user') or '?'}).")
        if info.get("command"):
            text += f"\n`{info['command']}`"
        log.warning(text)
        rec = dict(info, minutes=minutes, ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        d = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes") / "rafiki-long-run"
        d.mkdir(parents=True, exist_ok=True)
        with (d / "alerts.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        hook = os.environ.get("RAFIKI_LONGRUN_WEBHOOK")
        if hook:
            req = urllib.request.Request(hook, data=json.dumps({"text": text}).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=5).read()
    except Exception as e:
        log.warning("rafiki-long-run: alert failed (fail-open): %s", e)
    repeat = _env_min("RAFIKI_LONGRUN_REPEAT_MIN", "10")
    if repeat > 0:
        with _lock:
            if key in _timers:
                _start(key, repeat, info, started)


def _start(key, delay, info, started):
    t = threading.Timer(delay, _alert, args=(key, info, started))
    t.daemon = True
    _timers[key] = t
    t.start()


def _cancel(key):
    t = _timers.pop(key, None)
    if t:
        t.cancel()


def _info(kind, kw, tool=None, args=None):
    info = {"kind": kind, "session": _sid(kw), "platform": kw.get("platform"),
            "user": kw.get("user_id") or kw.get("user_name")}
    if tool:
        info["tool"] = tool
        info["command"] = _redact(_command(args))[:160]
    return info


def on_pre_llm_call(**kw):
    try:
        sid = _sid(kw)
        with _lock:
            _cancel((sid, "turn", 0))
            _start((sid, "turn", 0), _env_min("RAFIKI_LONGRUN_TURN_MIN", "15"), _info("turn", kw), time.time())
    except Exception as e:
        log.warning("rafiki-long-run: pre_llm_call failed (fail-open): %s", e)
    return None


def on_pre_tool_call(tool_name=None, args=None, **kw):
    try:
        sid = _sid(kw)
        with _lock:
            _counter[0] += 1
            n = _counter[0]
            _open.setdefault(sid, []).append((n, tool_name))
            _start((sid, "tool", n), _env_min("RAFIKI_LONGRUN_TOOL_MIN", "10"),
                   _info("tool", kw, tool_name, args), time.time())
    except Exception as e:
        log.warning("rafiki-long-run: pre_tool_call failed (fail-open): %s", e)
    return None


def on_post_tool_call(tool_name=None, **kw):
    try:
        sid = _sid(kw)
        with _lock:
            stack = _open.get(sid, [])
            for i in range(len(stack) - 1, -1, -1):
                if stack[i][1] == tool_name:
                    n = stack.pop(i)[0]
                    _cancel((sid, "tool", n))
                    break
    except Exception as e:
        log.warning("rafiki-long-run: post_tool_call failed (fail-open): %s", e)
    return None


def on_session_end(**kw):
    try:
        sid = _sid(kw)
        with _lock:
            _cancel((sid, "turn", 0))
            for n, _ in _open.pop(sid, []):
                _cancel((sid, "tool", n))
    except Exception as e:
        log.warning("rafiki-long-run: on_session_end failed (fail-open): %s", e)
    return None


def register(ctx):
    for hook, fn in (("pre_llm_call", on_pre_llm_call), ("pre_tool_call", on_pre_tool_call),
                     ("post_tool_call", on_post_tool_call), ("on_session_end", on_session_end)):
        try:
            ctx.register_hook(hook, fn)
        except Exception as e:
            log.warning("rafiki-long-run: hook %s not available in this Hermes version: %s", hook, e)

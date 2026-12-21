"""rafiki-fields: one header line on large JSON tool results, listing the fields that are present.

The model sees the real field names up front, so it does not need to guess keys with python -c.
The result itself is unchanged below the header; Python and every other tool stay available.

Env:
  RAFIKI_FIELDS_MIN_CHARS  only results at least this long (default 2000)
  RAFIKI_FIELDS_TOOLS      comma list of tool names to touch (default: all)
"""
import json
import logging
import os

log = logging.getLogger("rafiki-fields")
MARK = "[rafiki-fields]"
MAX_KEYS = 25
_warned = set()


def _keys(items):
    seen = []
    for it in items[:50]:
        if isinstance(it, dict):
            for k in it:
                if k not in seen:
                    seen.append(str(k))
    return seen


def _fmt(keys):
    more = f" (+{len(keys) - MAX_KEYS} more)" if len(keys) > MAX_KEYS else ""
    return ", ".join(keys[:MAX_KEYS]) + more


def describe(obj):
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj[:50]):
            return f"list of {len(obj)} objects; fields: {_fmt(_keys(obj))}"
        return f"list of {len(obj)} values"
    if isinstance(obj, dict):
        parts = [f"object; fields: {_fmt([str(k) for k in obj])}"]
        for k, v in list(obj.items())[:MAX_KEYS]:
            if isinstance(v, list) and v and isinstance(v[0], dict):
                parts.append(f"{k}: {len(v)} objects with fields {_fmt(_keys(v))}")
            elif isinstance(v, dict) and len(v) > 1:
                parts.append(f"{k}: object with fields {_fmt([str(x) for x in v])}")
        return "; ".join(parts[:6])
    return None


def _parse(text):
    s = text.strip()
    if not s or s[0] not in "[{":
        return None
    try:
        return json.loads(s)
    except Exception:
        return None


def on_transform_tool_result(tool_name=None, result=None, **kw):
    try:
        if not isinstance(result, str) or MARK in result[:200]:
            return None
        if len(result) < int(os.environ.get("RAFIKI_FIELDS_MIN_CHARS", "2000")):
            return None
        allowed = [t.strip() for t in os.environ.get("RAFIKI_FIELDS_TOOLS", "").split(",") if t.strip()]
        if allowed and tool_name not in allowed:
            return None
        obj = _parse(result)
        # terminal-style wrapper: {"output": "<json text>", "exit_code": 0}
        if isinstance(obj, dict) and isinstance(obj.get("output"), str):
            inner = _parse(obj["output"])
            if inner is not None:
                obj = inner
        if obj is None:
            return None
        desc = describe(obj)
        if not desc:
            return None
        header = f"{MARK} {desc}. These are the field names in this output."
        return header[:600] + "\n" + result
    except Exception as e:
        if "t" not in _warned:
            _warned.add("t")
            log.warning("rafiki-fields: failed (fail-open, logged once): %s", e)
        return None


def register(ctx):
    try:
        ctx.register_hook("transform_tool_result", on_transform_tool_result)
    except Exception as e:
        log.warning("rafiki-fields: transform_tool_result not available in this Hermes version: %s", e)

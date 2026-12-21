"""rafiki-context: one short context line per turn, injected into the user message (not the system prompt,
so the prompt cache is kept).

Example: "[context] source: Claude Code | local time: 2026-12-19 22:55 (Asia/Jerusalem)"

Env:
  RAFIKI_CONTEXT_PLATFORMS  platform=label pairs (default "api_server=Claude Code,mattermost=Mattermost,cli=CLI")
  RAFIKI_CONTEXT_TZ         time zone (default Asia/Jerusalem)
  RAFIKI_CONTEXT_EXTRA      a fixed line to add (optional, keep it short)
"""
import logging
import os
from datetime import datetime

log = logging.getLogger("rafiki-context")
DEFAULT_PLATFORMS = "api_server=Claude Code,mattermost=Mattermost,cli=CLI"


def _labels():
    out = {}
    for pair in os.environ.get("RAFIKI_CONTEXT_PLATFORMS", DEFAULT_PLATFORMS).split(","):
        if "=" in pair:
            k, v = pair.split("=", 1)
            out[k.strip().lower()] = v.strip()
    return out


def _now():
    tz = os.environ.get("RAFIKI_CONTEXT_TZ", "Asia/Jerusalem")
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(tz)).strftime("%Y-%m-%d %H:%M") + f" ({tz})"
    except Exception:
        return datetime.now().strftime("%Y-%m-%d %H:%M")


def build_line(**kw):
    parts = []
    platform = str(kw.get("platform") or kw.get("source") or "").lower()
    if platform:
        parts.append("source: " + _labels().get(platform, platform))
    parts.append("local time: " + _now())
    extra = os.environ.get("RAFIKI_CONTEXT_EXTRA", "").strip()
    if extra:
        parts.append(extra[:200])
    return "[context] " + " | ".join(parts)


def on_pre_llm_call(**kw):
    try:
        return {"context": build_line(**kw)}
    except Exception as e:
        log.warning("rafiki-context: failed (fail-open): %s", e)
        return None


def register(ctx):
    try:
        ctx.register_hook("pre_llm_call", on_pre_llm_call)
    except Exception as e:
        log.warning("rafiki-context: pre_llm_call not available in this Hermes version: %s", e)

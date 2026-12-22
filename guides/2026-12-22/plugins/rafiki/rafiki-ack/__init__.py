"""rafiki-ack: show in Mattermost that Rafiki took a message, without filling the channel.

Per user message:
- post_gateway_admission (after auth, before the agent starts, also when the message waits in the queue):
  👀 reaction on the user's post, and one short status message:
    "👀 קיבלתי, מתחיל לבדוק."                                  (nothing else running in this channel)
    "⏳ קיבלתי. מסיים שאלה קודמת בערוץ ומיד עובר אליך."         (an earlier question is still running)
- pre_llm_call (the turn starts): a queued message's status becomes "👀 מתחיל לבדוק."
- on_session_end (the turn ends): 👀 comes off and ✅ / ❌ goes on. The status message is deleted when the answer
  arrived (the answer is the message), and kept when the turn failed ("❌ ...") or was stopped ("⏹️ ...").
  Messages that waited in the queue and were answered in this turn get the same result.

The status message is edited in place, never a second message. Hermes v0.22.5 gives Discord and Telegram reactions
built in, not Mattermost. Same bot token as the Mattermost adapter (MATTERMOST_URL, MATTERMOST_TOKEN); Mattermost
REST API v4 (reactions, posts). All calls run in order on one background thread with a short timeout, so a slow
Mattermost never delays a turn. Any failure is logged and ignored.

Env (all optional):
  RAFIKI_ACK_MESSAGES     0 = reactions only, no status message (default 1)
  RAFIKI_ACK_KEEP_DONE    1 = keep the status message as "✅ סיימתי, התשובה למטה." instead of deleting it (default 0)
  RAFIKI_ACK_THREAD       1 = status message as a reply in the user's thread (default: MATTERMOST_REPLY_MODE=thread)
  RAFIKI_ACK_START / RAFIKI_ACK_DONE / RAFIKI_ACK_FAIL   reaction emoji names (default eyes / white_check_mark / x)
  RAFIKI_ACK_TIMEOUT      seconds per API call (default 3)
"""
import json
import logging
import os
import queue
import threading
import time
import urllib.request

log = logging.getLogger("rafiki-ack")

TEXT = {
    "start": "👀 קיבלתי, מתחיל לבדוק.",
    "queued": "⏳ קיבלתי. מסיים שאלה קודמת בערוץ ומיד עובר אליך.",
    "running": "👀 מתחיל לבדוק.",
    "done": "✅ סיימתי, התשובה למטה.",
    "failed": "❌ לא הצלחתי להשלים את הבדיקה. אפשר לנסות שוב, ואם זה חוזר, לפנות לצוות.",
    "stopped": "⏹️ עצרתי לפי בקשתך.",
}

_lock = threading.Lock()
_pending = {}            # chat_id -> [(post_id, admitted_at)]
_status = {}             # post_id -> {"msg": status post id or None, "queued": bool}
_bot_id = [None]
_TTL = 3600              # forget a post after an hour (a turn that never ended)
SYNC = False             # tests: run API calls inline
_jobs = queue.Queue()
_worker = [None]


def _env(name, default):
    return os.environ.get(name, "").strip() or default


def _on(name, default):
    return _env(name, default) == "1"


def _api(method, path, payload=None):
    """One Mattermost API call. Returns parsed JSON or None. Never raises."""
    base, token = _env("MATTERMOST_URL", "").rstrip("/"), _env("MATTERMOST_TOKEN", "")
    if not base or not token:
        return None
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{base}/api/v4/{path}", data=data, method=method,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=float(_env("RAFIKI_ACK_TIMEOUT", "3"))) as r:
            body = r.read()
            return json.loads(body) if body else {}
    except Exception as e:  # a status line is never worth breaking a turn
        log.debug("rafiki-ack: %s %s failed: %s", method, path, e)
        return None


def _me():
    if _bot_id[0] is None:
        me = _api("GET", "users/me")
        if isinstance(me, dict) and me.get("id"):
            _bot_id[0] = me["id"]
    return _bot_id[0]


def _react(post_id, emoji):
    if _me():
        _api("POST", "reactions", {"user_id": _bot_id[0], "post_id": post_id, "emoji_name": emoji})


def _unreact(post_id, emoji):
    if _me():
        _api("DELETE", f"users/{_bot_id[0]}/posts/{post_id}/reactions/{emoji}")


def _loop():
    while True:
        fn, args = _jobs.get()
        try:
            fn(*args)
        except Exception as e:
            log.debug("rafiki-ack: job failed: %s", e)


def _run(fn, *args):
    """Run API work in order (an end never overtakes its own start)."""
    if SYNC:
        fn(*args)
        return
    if _worker[0] is None or not _worker[0].is_alive():
        _worker[0] = threading.Thread(target=_loop, daemon=True, name="rafiki-ack")
        _worker[0].start()
    _jobs.put((fn, args))


def _session_env(name):
    try:
        from gateway.session_context import get_session_env
        return get_session_env(name, "")
    except Exception:
        return os.environ.get(name, "")


def _prune(now):
    for chat in list(_pending):
        keep = [(p, t) for p, t in _pending[chat] if now - t < _TTL]
        for p, t in _pending[chat]:
            if (p, t) not in keep:
                _status.pop(p, None)
        if keep:
            _pending[chat] = keep
        else:
            del _pending[chat]


def _thread_mode():
    return _on("RAFIKI_ACK_THREAD", "1" if _env("MATTERMOST_REPLY_MODE", "off").lower() == "thread" else "0")


def _start(post_id, chat_id, root_id, queued):
    _react(post_id, _env("RAFIKI_ACK_START", "eyes"))
    if not _on("RAFIKI_ACK_MESSAGES", "1") or not chat_id:
        return
    payload = {"channel_id": chat_id, "message": TEXT["queued" if queued else "start"]}
    if _thread_mode():
        payload["root_id"] = root_id or post_id
    res = _api("POST", "posts", payload)
    with _lock:
        if post_id in _status and isinstance(res, dict):
            _status[post_id]["msg"] = res.get("id")


def on_admission(platform="", source=None, message_id="", **kw):
    try:
        if str(platform).lower() != "mattermost" or not message_id:
            return None
        src = source or {}
        chat, post = str(src.get("chat_id") or ""), str(message_id)
        now = time.time()
        with _lock:
            _prune(now)
            queued = bool(_pending.get(chat))
            _pending.setdefault(chat, []).append((post, now))
            _status[post] = {"msg": None, "queued": queued}
        _run(_start, post, chat, str(src.get("thread_id") or ""), queued)
    except Exception as e:
        log.warning("rafiki-ack: admission hook failed: %s", e)
    return None  # never "handled": the turn runs as usual


def _edit(post_id, text):
    with _lock:
        msg = (_status.get(post_id) or {}).get("msg")
    if msg:
        _api("PUT", f"posts/{msg}/patch", {"message": text})


def on_pre_llm_call(**kw):
    """A queued message's turn has started: '⏳ ...' becomes '👀 מתחיל לבדוק.'"""
    try:
        if str(kw.get("platform") or _session_env("HERMES_SESSION_PLATFORM")).lower() != "mattermost":
            return None
        post = str(kw.get("message_id") or _session_env("HERMES_SESSION_MESSAGE_ID"))
        with _lock:
            st = _status.get(post)
            if not st or not st["queued"]:
                return None
            st["queued"] = False
        _run(_edit, post, TEXT["running"])
    except Exception as e:
        log.warning("rafiki-ack: pre_llm_call hook failed: %s", e)
    return None


def _finish(posts, outcome):
    start, emoji = _env("RAFIKI_ACK_START", "eyes"), {
        "done": _env("RAFIKI_ACK_DONE", "white_check_mark"), "failed": _env("RAFIKI_ACK_FAIL", "x"), "stopped": ""}
    for post in posts:
        _unreact(post, start)
        if emoji[outcome]:
            _react(post, emoji[outcome])
        with _lock:
            msg = (_status.pop(post, None) or {}).get("msg")
        if not msg:
            continue
        if outcome == "done" and not _on("RAFIKI_ACK_KEEP_DONE", "0"):
            _api("DELETE", f"posts/{msg}")
        else:
            _api("PUT", f"posts/{msg}/patch", {"message": TEXT[outcome]})


def on_session_end(platform="", failed=False, interrupted=False, completed=True, **kw):
    try:
        if str(platform or _session_env("HERMES_SESSION_PLATFORM")).lower() != "mattermost":
            return None
        chat = str(kw.get("chat_id") or _session_env("HERMES_SESSION_CHAT_ID"))
        anchor = str(kw.get("message_id") or _session_env("HERMES_SESSION_MESSAGE_ID"))
        with _lock:
            waiting = _pending.get(chat, [])
            when = next((t for p, t in waiting if p == anchor), None)
            if when is None:
                posts = [anchor] if anchor else []
            else:  # this turn's message and everything that waited before it; later ones keep 👀
                posts = [p for p, t in waiting if t <= when]
                _pending[chat] = [(p, t) for p, t in waiting if t > when]
                if not _pending[chat]:
                    del _pending[chat]
        if not posts:
            return None
        outcome = "stopped" if interrupted else ("failed" if failed or not completed else "done")
        _run(_finish, posts, outcome)
    except Exception as e:
        log.warning("rafiki-ack: session-end hook failed: %s", e)
    return None


def register(ctx):
    for hook, fn in (("post_gateway_admission", on_admission), ("pre_llm_call", on_pre_llm_call),
                     ("on_session_end", on_session_end)):
        try:
            ctx.register_hook(hook, fn)
        except Exception as e:
            log.warning("rafiki-ack: hook %s not available in this Hermes version: %s", hook, e)

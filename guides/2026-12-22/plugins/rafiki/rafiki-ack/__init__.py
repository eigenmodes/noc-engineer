"""rafiki-ack: reactions on the user's Mattermost message, so people see Rafiki took it. No new messages.

- post_gateway_admission (once per message, after auth, before the agent starts, also when the message waits in
  the queue): add 👀 to the user's post.
- on_session_end (end of each turn): take 👀 off and add ✅, or ❌ when the turn failed. An interrupted turn
  (/stop) only loses the 👀. Messages that waited in the queue and were answered in this turn get the same mark.

Hermes v0.22.5 gives Discord and Telegram these reactions built in, not Mattermost. Uses the same bot token as the
Mattermost adapter (MATTERMOST_URL, MATTERMOST_TOKEN), and the Mattermost REST API (POST /api/v4/reactions,
DELETE /api/v4/users/<id>/posts/<post>/reactions/<emoji>). Calls run in a background thread with a short timeout,
so a slow Mattermost never delays the turn. Any failure is logged and ignored.

Env (all optional):
  RAFIKI_ACK_START / RAFIKI_ACK_DONE / RAFIKI_ACK_FAIL   emoji names (default eyes / white_check_mark / x)
  RAFIKI_ACK_KEEP_START   1 = leave the 👀 next to the final mark (default 0)
  RAFIKI_ACK_TIMEOUT      seconds per API call (default 3)
"""
import json
import logging
import os
import threading
import time
import urllib.request

log = logging.getLogger("rafiki-ack")

_lock = threading.Lock()
_pending = {}            # chat_id -> [(post_id, admitted_at)]
_bot_id = [None]
_TTL = 3600              # forget a post after an hour (a turn that never ended)
SYNC = False             # tests: run API calls inline


def _env(name, default):
    return os.environ.get(name, "").strip() or default


def _base():
    url = _env("MATTERMOST_URL", "")
    return url.rstrip("/") if url else ""


def _api(method, path, payload=None):
    """One Mattermost API call. Returns parsed JSON or None. Never raises."""
    base, token = _base(), _env("MATTERMOST_TOKEN", "")
    if not base or not token:
        return None
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{base}/api/v4/{path}", data=data, method=method,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=float(_env("RAFIKI_ACK_TIMEOUT", "3"))) as r:
            body = r.read()
            return json.loads(body) if body else {}
    except Exception as e:  # a reaction is never worth breaking a turn
        log.debug("rafiki-ack: %s %s failed: %s", method, path, e)
        return None


def _me():
    if _bot_id[0] is None:
        me = _api("GET", "users/me")
        if isinstance(me, dict) and me.get("id"):
            _bot_id[0] = me["id"]
    return _bot_id[0]


def _react(post_id, emoji):
    uid = _me()
    if uid:
        _api("POST", "reactions", {"user_id": uid, "post_id": post_id, "emoji_name": emoji})


def _unreact(post_id, emoji):
    uid = _me()
    if uid:
        _api("DELETE", f"users/{uid}/posts/{post_id}/reactions/{emoji}")


def _run(fn, *args):
    if SYNC:
        fn(*args)
        return
    threading.Thread(target=fn, args=args, daemon=True, name="rafiki-ack").start()


def _session_env(name):
    try:
        from gateway.session_context import get_session_env
        return get_session_env(name, "")
    except Exception:
        return os.environ.get(name, "")


def _prune(now):
    for chat in list(_pending):
        _pending[chat] = [(p, t) for p, t in _pending[chat] if now - t < _TTL]
        if not _pending[chat]:
            del _pending[chat]


def on_admission(platform="", source=None, message_id="", **kw):
    try:
        if str(platform).lower() != "mattermost" or not message_id:
            return None
        chat = str((source or {}).get("chat_id") or "")
        now = time.time()
        with _lock:
            _prune(now)
            _pending.setdefault(chat, []).append((str(message_id), now))
        _run(_react, str(message_id), _env("RAFIKI_ACK_START", "eyes"))
    except Exception as e:
        log.warning("rafiki-ack: admission hook failed: %s", e)
    return None  # never "handled": the turn runs as usual


def _finish(posts, mark):
    start, keep = _env("RAFIKI_ACK_START", "eyes"), _env("RAFIKI_ACK_KEEP_START", "0") == "1"
    for post in posts:
        if not keep:
            _unreact(post, start)
        if mark:
            _react(post, mark)


def on_session_end(platform="", failed=False, interrupted=False, completed=True, **kw):
    try:
        if str(platform or _session_env("HERMES_SESSION_PLATFORM")).lower() != "mattermost":
            return None
        chat = str(kw.get("chat_id") or _session_env("HERMES_SESSION_CHAT_ID"))
        anchor = str(kw.get("message_id") or _session_env("HERMES_SESSION_MESSAGE_ID"))
        with _lock:
            queue = _pending.get(chat, [])
            when = next((t for p, t in queue if p == anchor), None)
            if when is None:
                posts = [anchor] if anchor else []
            else:  # this turn's message and everything that waited before it; later ones keep 👀
                posts = [p for p, t in queue if t <= when]
                _pending[chat] = [(p, t) for p, t in queue if t > when]
                if not _pending[chat]:
                    del _pending[chat]
        if not posts:
            return None
        if interrupted:
            mark = ""
        elif failed or not completed:
            mark = _env("RAFIKI_ACK_FAIL", "x")
        else:
            mark = _env("RAFIKI_ACK_DONE", "white_check_mark")
        _run(_finish, posts, mark)
    except Exception as e:
        log.warning("rafiki-ack: session-end hook failed: %s", e)
    return None


def register(ctx):
    for hook, fn in (("post_gateway_admission", on_admission), ("on_session_end", on_session_end)):
        try:
            ctx.register_hook(hook, fn)
        except Exception as e:
            log.warning("rafiki-ack: hook %s not available in this Hermes version: %s", hook, e)

"""rafiki-ack: show in Mattermost that Rafiki took a message, without filling the channel.

Per user message:
- post_gateway_admission (after auth, before the agent starts, also when the message waits in the queue):
  👀 reaction on the user's post, and one short status message:
    "👀 קיבלתי, מתחיל לבדוק."                                  (nothing else running in this channel)
    "⏳ קיבלתי. מסיים שאלה קודמת בערוץ ומיד עובר אליך."         (an earlier question is still running)
- pre_llm_call (the turn starts): a queued message's status becomes "👀 מתחיל לבדוק."
- pre_tool_call / post_tool_call (1.2): the same status line shows the step Rafiki is on right now, for everyone:
    "⏳ מריץ noc.py metrics · פעולה 4 · 38 שנ׳"            (one line, replaced in place, at most every 2 seconds;
  the clock keeps moving every 10 seconds while one step runs long). At the end, when tools ran, the line becomes
  "✅ הסתיים · 6 פעולות · 52 שנ׳" (total run time) instead of being deleted.
  The label is built from the call itself, with no mapping to maintain: a script and its subcommand without path or
  arguments (no servers, queries or URLs), the guide a skill opens, the file name it reads. An optional JSON file
  renames labels into plain words ("noc.py metrics" -> "בודק מטריקות"). Failed calls are counted on the line.
- on_session_end (the turn ends): 👀 comes off and ✅ / ❌ goes on. When tools ran, the status line becomes the summary
  "✅ הסתיים · N פעולות · <time>" (RAFIKI_ACK_SUMMARY=1, the default); a plain answer deletes it. A failed turn
  keeps "❌ ..." and a stopped one "⏹️ ...". Questions are tracked per Hermes session (a thread is its own session),
  so two threads in one channel never finish each other's status. Hermes gives each queued text message its own
  turn, so a question of the same session still waiting when a later one ends never got its end: it gets ❌.
- agent_loop_stopped (/stop): the running question and the ones queued behind it get "⏹️ הבדיקה נעצרה."
- Watchdog: a session with no hook activity for RAFIKI_ACK_STALE seconds (default 1200) gets ❌ on its questions, so
  a turn that died without on_session_end (LLM retries exhausted, a refused message, /stop before the agent
  started) never keeps 👀 and a running clock.
- Unload/reload: the plugin's threads stop with it (on_unload), and its open lines get "⏹️" (5 seconds at most).
Known limits: Hermes fires on_session_end just before it delivers the answer, so ✅ can appear a moment early.
After a gateway restart, messages Hermes replays skip admission, so their old 👀 stays. With Hermes' default
busy_input_mode "interrupt", a new message stops the running one, which then shows "⏹️".

The status message is edited in place, never a second message. Hermes v0.22.5 gives Discord and Telegram reactions
built in, not Mattermost. Same bot token as the Mattermost adapter (MATTERMOST_URL, MATTERMOST_TOKEN); Mattermost
REST API v4 (reactions, posts). All calls run in order on one background thread with a short timeout, so a slow
Mattermost never delays a turn. Any failure is logged and ignored.

Env (all optional):
  RAFIKI_ACK_MESSAGES     0 = reactions only, no status message (default 1)
  RAFIKI_ACK_KEEP_DONE    1 = keep the status message as "✅ סיימתי, התשובה למטה." instead of deleting it (default 0)
  RAFIKI_ACK_THREAD       1 = status message as a reply under the user's post even when Hermes would answer at the
                          root (default: follow Hermes: in the thread when the source has one)
  RAFIKI_ACK_STALE        seconds without any hook activity in a session before its questions get ❌ (default 1200)
  RAFIKI_ACK_START / RAFIKI_ACK_DONE / RAFIKI_ACK_FAIL   reaction emoji names (default eyes / white_check_mark / x)
  RAFIKI_ACK_TIMEOUT      seconds per API call (default 3)
  RAFIKI_ACK_STEPS        0 = no current-step line, only the start/end status (default 1)
  RAFIKI_ACK_STEP_EVERY   minimum seconds between two edits of the line (default 2)
  RAFIKI_ACK_TICK         seconds between clock updates while one step runs long (default 10; 0 = off)
  RAFIKI_ACK_SUMMARY      1 = at the end keep one line "✅ הסתיים · N פעולות · 52 שנ׳" instead of deleting the status
                          (only when tools ran; default 1). Failed runs always keep their line, with totals.
                          A failed call is any tool result whose status is not "ok" (error, blocked).
  RAFIKI_ACK_LABELS       path to a JSON file {"noc.py metrics": "בודק מטריקות", "skill:measure-hermeticity": "..."}
                          (default: labels.json next to this file, if it exists; it is copied with the plugin)
"""
import json
import logging
import os
import queue
import re
import shlex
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
    "stopped": "⏹️ הבדיקה נעצרה.",
    "step": "⏳ {label} · פעולה {n} · {elapsed}",
    "step_failed": " · {f} נכשלו",
    "last_step": " · צעד אחרון: {label}",
    "summary": "✅ הסתיים · {n} פעולות · {elapsed}",
    "totals": " · {n} פעולות · {elapsed}",
}
# Core Hermes tools -> plain words. Anything else (MCP and plugin tools) shows as "מפעיל <tool>".
TOOL_WORDS = {
    "read_file": "קורא {file}", "search_files": "מחפש בקבצים", "skill_view": "פותח את המדריך {name}",
    "skills_list": "בודק אילו מדריכים יש", "web_search": "מחפש ברשת", "web_extract": "קורא דף ברשת",
    "execute_code": "מריץ קוד", "session_search": "מחפש בשיחות קודמות", "write_file": "כותב קובץ",
    "patch": "מעדכן קובץ", "send_message": "שולח הודעה",
}
HIDDEN = {"todo_list", "todo", "memory", "clarify"}   # bookkeeping, not a step the user cares about
WRAPPERS = {"python", "python3", "bash", "sh", "sudo", "env", "exec", "timeout", "nice", "uv", "uvx"}
# a subcommand is shown only for our scripts and for tools whose second word is a verb, never a host or a user
SUB_OK = {"oc", "kubectl", "git", "helm", "docker", "podman", "systemctl", "journalctl", "noc"}
VALUE_FLAGS = {"-u", "-g", "-C", "-n", "-s", "-k", "--user", "--group", "--signal"}   # wrapper flags that take a value

_lock = threading.Lock()
_pending = {}            # session key (falls back to chat id) -> [(post_id, admitted_at)]
_status = {}             # post_id -> {"msg", "queued", "label", "n", "failed", "t0", "shown", "last_edit", "timer",
                         #             "flush_queued", "skey"}
_sessions = {}           # session_id -> post_id of the turn running in it
_turns = {}              # turn_id -> post_id (tool calls from other runs on the same session are ignored)
_bot_id = [None]
_TTL = 3600              # forget a post after an hour (a turn that never ended)
_QUEUE_WINDOW = 900      # an earlier question counts as "still running" for 15 minutes at most
_stop = threading.Event()  # set on plugin unload: the worker and ticker threads exit
SYNC = False             # tests: run API calls inline
_jobs = queue.Queue()
_worker = [None]


def _env(name, default):
    return os.environ.get(name, "").strip() or default


def _on(name, default):
    return _env(name, default) == "1"


RLI, LRI, PDI = "\u2067", "\u2066", "\u2069"
LATIN = re.compile(r"[A-Za-z][A-Za-z0-9_.\-/]*(?: [A-Za-z0-9_.\-/]+)*")


def _rtl(text):
    """Hebrew status lines with English tokens (noc.py metrics, file names) stay in order in Mattermost, whatever
    the client's direction: the whole line is an RTL isolate, each English run an LTR isolate inside it."""
    text = str(text).replace(RLI, "").replace(LRI, "").replace(PDI, "")
    return RLI + LATIN.sub(lambda m: LRI + m.group(0) + PDI, text) + PDI


def _api(method, path, payload=None):
    """One Mattermost API call. Returns parsed JSON or None. Never raises."""
    if isinstance(payload, dict) and isinstance(payload.get("message"), str):
        payload = dict(payload, message=_rtl(payload["message"]))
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
    while not _stop.is_set():
        fn, args = _jobs.get()
        if fn is None:
            break
        try:
            fn(*args)
        except Exception as e:
            log.debug("rafiki-ack: job failed: %s", e)


def _run(fn, *args):
    """Run API work in order (an end never overtakes its own start)."""
    if SYNC:
        fn(*args)
        return
    if _stop.is_set():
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


_labels_cache = [None, None]   # (path, dict)


def _custom_labels():
    beside = os.path.join(os.path.dirname(os.path.abspath(__file__)), "labels.json")
    path = _env("RAFIKI_ACK_LABELS", beside if os.path.isfile(beside) else "")
    if not path:
        return {}
    if _labels_cache[0] != path:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            _labels_cache[:] = [path, {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}]
        except Exception as e:
            log.warning("rafiki-ack: cannot read RAFIKI_ACK_LABELS %s: %s", path, e)
            _labels_cache[:] = [path, {}]
    return _labels_cache[1]


SILENT = {"cd", "export", "set", "source", ".", "echo", "true", "printf", "unset"}


def _command_label(command):
    """'cd x && python3 /long/path/noc.py metrics '<q>' --start -1h' -> 'noc.py metrics'. No paths, no arguments."""
    for segment in re.split(r"\s*(?:&&|\|\||;|\|)\s*", str(command).strip()):
        try:
            words = shlex.split(segment)
        except ValueError:
            words = segment.split()
        i = 0
        while i < len(words) and (re.fullmatch(r"[A-Za-z_]\w*=.*", words[i]) or words[i] in WRAPPERS
                                  or words[i].startswith("-") or re.fullmatch(r"\d+[smh]?", words[i])):
            i += 2 if words[i] in VALUE_FLAGS else 1
        if i >= len(words) or words[i] in SILENT:
            continue
        head = os.path.basename(words[i])[:40]
        sub = words[i + 1] if i + 1 < len(words) else ""
        show_sub = head.endswith((".py", ".sh")) or head in SUB_OK
        return f"{head} {sub}" if show_sub and re.fullmatch(r"[a-z][a-z0-9_-]{1,30}", sub) else head
    return ""


def _label(tool, args):
    """What the user sees for one call. Returns '' for calls not worth a line."""
    args = args if isinstance(args, dict) else {}
    custom = _custom_labels()
    if tool in HIDDEN:
        return ""
    if tool == "terminal":
        key = _command_label(args.get("command", ""))
        return custom.get(key) or (f"מריץ {key}" if key else "מריץ פקודה")
    if tool == "skill_view":
        name = str(args.get("name") or "")[:40]
        if args.get("file_path"):
            return f"קורא {os.path.basename(str(args['file_path']))[:40]}"
        return custom.get(f"skill:{name}") or TOOL_WORDS["skill_view"].format(name=name)
    if tool == "read_file":
        f = os.path.basename(str(args.get("path") or args.get("file") or ""))[:40]
        return custom.get(f"file:{f}") or TOOL_WORDS["read_file"].format(file=f)
    if tool in TOOL_WORDS:
        return custom.get(tool) or TOOL_WORDS[tool].format(name="", file="").strip()
    return custom.get(tool) or f"מפעיל {tool[:40]}"


def _elapsed(sec):
    sec = int(sec)
    return f"{sec} שנ׳" if sec < 60 else f"{sec // 60}:{sec % 60:02d} דק׳"


def _step_text(st):
    text = TEXT["step"].format(label=st["label"], n=st["n"], elapsed=_elapsed(time.time() - st["t0"]))
    return text + (TEXT["step_failed"].format(f=st["failed"]) if st["failed"] else "")


def _flush(post_id):
    with _lock:
        st = _status.get(post_id)
        if not st:
            return
        st["timer"], st["flush_queued"] = None, False     # cleared first, so a skipped flush never blocks the next
        if not st.get("msg") or not st.get("label"):
            return
        text = _step_text(st)
        if text == st.get("shown"):
            return
        st["shown"], st["last_edit"], msg = text, time.time(), st["msg"]
    _api("PUT", f"posts/{msg}/patch", {"message": text})


_ticker = [None]


def _tick_once(now):
    """Watchdog first (sessions with no hook activity for RAFIKI_ACK_STALE seconds), then the clock refresh."""
    stale_after = float(_env("RAFIKI_ACK_STALE", "1200"))
    with _lock:
        last = {}
        for p, st in _status.items():
            k = st.get("skey")
            last[k] = max(last.get(k, 0), st.get("touched", 0))
        dead = [p for p, st in _status.items() if now - last[st.get("skey")] > stale_after]
        for p in dead:
            k = _status[p].get("skey")
            if k in _pending:
                _pending[k] = [(q, t) for q, t in _pending[k] if q != p]
                if not _pending[k]:
                    del _pending[k]
    if dead:
        _run(_finish, dead, "failed")
    every = float(_env("RAFIKI_ACK_TICK", "10"))
    if every <= 0 or not _on("RAFIKI_ACK_STEPS", "1"):
        return
    with _lock:
        due = [p for p, st in _status.items() if p not in dead and st.get("msg") and st.get("label")
               and not st.get("timer") and not st.get("flush_queued") and now - st.get("last_edit", 0) >= every]
        for p in due:
            _status[p]["flush_queued"] = True     # one queued edit per post, even if Mattermost is slow
    for p in due:
        _run(_flush, p)


def _tick_loop():
    """One thread for every running question: the watchdog, and the clock on the status line during a long step."""
    while not _stop.wait(1):
        try:
            _tick_once(time.time())
        except Exception as e:   # the ticker must never die
            log.warning("rafiki-ack: ticker: %s", e)


def _start_ticker():
    if SYNC:
        return
    if _ticker[0] is None or not _ticker[0].is_alive():
        _ticker[0] = threading.Thread(target=_tick_loop, daemon=True, name="rafiki-ack-tick")
        _ticker[0].start()


def _schedule(post_id):
    """Edit soon, at most once every RAFIKI_ACK_STEP_EVERY seconds; the latest step wins."""
    if SYNC:
        _flush(post_id)
        return
    with _lock:
        st = _status.get(post_id)
        if not st or st.get("timer"):
            return
        wait = max(0.0, float(_env("RAFIKI_ACK_STEP_EVERY", "2")) - (time.time() - st.get("last_edit", 0)))
        t = threading.Timer(wait, _run, (_flush, post_id))
        t.daemon = True
        st["timer"] = t
    t.start()


def _forget(post):
    st = _status.pop(post, None) or {}
    for d in (_sessions, _turns):
        for k in [k for k, v in d.items() if v == post]:
            del d[k]
    return st


def _prune(now):
    for key in list(_pending):
        keep = [(p, t) for p, t in _pending[key] if now - t < _TTL]
        for p, t in _pending[key]:
            if (p, t) not in keep:
                _forget(p)
        if keep:
            _pending[key] = keep
        else:
            del _pending[key]


def _start(post_id, chat_id, root_id, queued):
    _react(post_id, _env("RAFIKI_ACK_START", "eyes"))
    if not _on("RAFIKI_ACK_MESSAGES", "1") or not chat_id:
        return
    payload = {"channel_id": chat_id, "message": TEXT["queued" if queued else "start"]}
    if root_id:          # Hermes' own thread for this message (a reply's root, or the post itself in thread mode)
        payload["root_id"] = root_id
    elif _on("RAFIKI_ACK_THREAD", "0"):
        payload["root_id"] = post_id
    res = _api("POST", "posts", payload)
    with _lock:
        if post_id in _status and isinstance(res, dict):
            _status[post_id]["msg"] = res.get("id")


def on_admission(platform="", source=None, message_id="", session_key="", **kw):
    try:
        if str(platform).lower() != "mattermost" or not message_id:
            return None
        src = source or {}
        chat, post = str(src.get("chat_id") or ""), str(message_id)
        key = str(session_key or chat)   # Hermes runs one turn at a time per session (a thread is its own session)
        now = time.time()
        with _lock:
            _prune(now)
            queued = any(now - t < _QUEUE_WINDOW for _, t in _pending.get(key, []))
            _pending.setdefault(key, []).append((post, now))
            _status[post] = {"msg": None, "queued": queued, "label": "", "n": 0, "failed": 0, "t0": now,
                             "shown": None, "last_edit": 0, "timer": None, "flush_queued": False, "skey": key,
                             "touched": now}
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
            if not st:
                return None
            if kw.get("session_id"):
                _sessions[str(kw["session_id"])] = post
            if kw.get("turn_id"):
                _turns[str(kw["turn_id"])] = post
            st["t0"] = st["touched"] = time.time()
            if not st["queued"]:
                return None
            st["queued"] = False
        _run(_edit, post, TEXT["running"])
    except Exception as e:
        log.warning("rafiki-ack: pre_llm_call hook failed: %s", e)
    return None


def _post_for(session_id, turn_id=None):
    if turn_id:
        # A run that never went through pre_llm_call (e.g. the background review fork, which reuses the session id)
        # has a turn id we never saw: its tool calls are not this question's steps.
        post = _turns.get(str(turn_id))
        return post if post in _status else None
    post = _sessions.get(str(session_id or ""))
    if post and post in _status:
        return post
    post = _session_env("HERMES_SESSION_MESSAGE_ID")   # e.g. a new session id after compression
    if post in _status:
        if session_id:
            _sessions[str(session_id)] = post
        return post
    return None


def on_pre_tool_call(tool_name="", args=None, session_id="", **kw):
    """The step Rafiki is on right now. Only records and schedules: Hermes waits for this hook."""
    try:
        if not _on("RAFIKI_ACK_STEPS", "1") or not _on("RAFIKI_ACK_MESSAGES", "1"):
            return None
        label = _label(str(tool_name), args)
        if not label:
            return None
        with _lock:
            post = _post_for(session_id, kw.get("turn_id"))
            if not post:
                return None
            st = _status[post]
            st["label"], st["n"], st["touched"] = label, st["n"] + 1, time.time()
        _schedule(post)
    except Exception as e:
        log.warning("rafiki-ack: pre_tool_call hook failed: %s", e)
    return None   # never a directive: the tool runs as usual


def on_post_tool_call(tool_name="", session_id="", status="ok", **kw):
    try:
        if not _on("RAFIKI_ACK_STEPS", "1"):
            return None
        with _lock:
            post = _post_for(session_id, kw.get("turn_id"))
            if not post:
                return None
            _status[post]["touched"] = time.time()
            if str(status or "ok") == "ok" or str(tool_name) in HIDDEN:   # Hermes sends ok / error / blocked
                return None
            _status[post]["failed"] += 1
        _schedule(post)
    except Exception as e:
        log.warning("rafiki-ack: post_tool_call hook failed: %s", e)
    return None


def _finish(posts, outcome, deadline=None):
    start, emoji = _env("RAFIKI_ACK_START", "eyes"), {
        "done": _env("RAFIKI_ACK_DONE", "white_check_mark"), "failed": _env("RAFIKI_ACK_FAIL", "x"), "stopped": ""}
    for post in posts:
        if deadline and time.time() > deadline:
            break
        _unreact(post, start)
        if emoji[outcome]:
            _react(post, emoji[outcome])
        with _lock:
            st = _forget(post)
        if st.get("timer"):
            st["timer"].cancel()
        msg = st.get("msg")
        if not msg:
            continue
        n, took = st.get("n", 0), _elapsed(time.time() - st.get("t0", time.time()))
        failed = TEXT["step_failed"].format(f=st["failed"]) if st.get("failed") else ""
        if outcome == "done" and n and _on("RAFIKI_ACK_SUMMARY", "1"):
            _api("PUT", f"posts/{msg}/patch", {"message": TEXT["summary"].format(n=n, elapsed=took) + failed})
        elif outcome == "done" and not _on("RAFIKI_ACK_KEEP_DONE", "0"):
            _api("DELETE", f"posts/{msg}")
        else:
            last = TEXT["last_step"].format(label=st["label"]) if outcome == "failed" and st.get("label") else ""
            totals = TEXT["totals"].format(n=n, elapsed=took) + failed if n and outcome != "done" else ""
            _api("PUT", f"posts/{msg}/patch", {"message": TEXT[outcome] + totals + last})


def on_session_end(platform="", failed=False, interrupted=False, completed=True, **kw):
    try:
        if str(platform or _session_env("HERMES_SESSION_PLATFORM")).lower() != "mattermost":
            return None
        anchor = str(kw.get("message_id") or "")
        with _lock:
            if not anchor and kw.get("turn_id"):
                anchor = _turns.get(str(kw["turn_id"]), "")
            anchor = anchor or str(_session_env("HERMES_SESSION_MESSAGE_ID") or "")
            key = (_status.get(anchor) or {}).get("skey") or str(
                _session_env("HERMES_SESSION_KEY") or kw.get("chat_id") or _session_env("HERMES_SESSION_CHAT_ID"))
            waiting = _pending.get(key, [])
            when = next((t for p, t in waiting if p == anchor), None)
            if when is None:
                posts = [anchor] if anchor else []
            else:  # this turn's message and everything that waited before it in the same session
                posts = [p for p, t in waiting if t <= when]
                _pending[key] = [(p, t) for p, t in waiting if t > when]
                if not _pending[key]:
                    del _pending[key]
        if not posts:
            return None
        # completed is False also when the iteration budget ran out but a summary answer was still delivered:
        # only "failed" means the user got no answer
        outcome = "stopped" if interrupted else ("failed" if failed else "done")
        earlier = [p for p in posts if p != anchor]
        if earlier:        # each queued text gets its own turn: an earlier one still open never got its end
            _run(_finish, earlier, "failed")
        if anchor in posts:
            _run(_finish, [anchor], outcome)
    except Exception as e:
        log.warning("rafiki-ack: session-end hook failed: %s", e)
    return None


def on_loop_stopped(session_key="", platform="", **kw):
    """/stop (or /new) ended the running turn and dropped the messages queued behind it: mark them all stopped."""
    try:
        if str(platform).lower() != "mattermost" or not session_key:
            return None
        with _lock:
            posts = [p for p, _ in _pending.pop(str(session_key), [])]
        if posts:
            _run(_finish, posts, "stopped")
    except Exception as e:
        log.warning("rafiki-ack: loop-stopped hook failed: %s", e)
    return None


def unload():
    """Plugin unload or reload: stop the threads of THIS copy, so an old ticker never keeps editing lines, and mark its
    open lines stopped (5 seconds at most, so an unreachable Mattermost cannot hold the reload)."""
    _stop.set()
    _jobs.put((None, ()))
    with _lock:
        for st in _status.values():
            if st.get("timer"):
                st["timer"].cancel()
        open_posts = list(_status)
    try:
        _finish(open_posts, "stopped", deadline=time.time() + 5)
    except Exception as e:
        log.warning("rafiki-ack: unload: %s", e)
    with _lock:
        _status.clear()
        _pending.clear()
        _sessions.clear()
        _turns.clear()


def register(ctx):
    _stop.clear()
    _start_ticker()
    for hook, fn in (("post_gateway_admission", on_admission), ("pre_llm_call", on_pre_llm_call),
                     ("pre_tool_call", on_pre_tool_call), ("post_tool_call", on_post_tool_call),
                     ("on_session_end", on_session_end), ("agent_loop_stopped", on_loop_stopped)):
        try:
            ctx.register_hook(hook, fn)
        except Exception as e:
            log.warning("rafiki-ack: hook %s not available in this Hermes version: %s", hook, e)
    try:
        ctx.on_unload(unload)
    except Exception as e:
        log.warning("rafiki-ack: on_unload not available: %s", e)

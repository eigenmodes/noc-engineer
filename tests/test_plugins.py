"""Plugins under guides/2026-12-22/plugins/rafiki/: loaded with a fake ctx, hooks called the way Hermes calls them (keyword args)."""
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "guides" / "2026-12-22" / "plugins" / "rafiki"


class Ctx:
    def __init__(self):
        self.hooks = {}
        self.unloads = []

    def register_hook(self, name, fn):
        self.hooks.setdefault(name, []).append(fn)

    def on_unload(self, callback):
        self.unloads.append(callback)


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / name / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    ctx = Ctx()
    mod.register(ctx)
    _loaded.append(ctx)
    return mod, ctx


_loaded = []


@pytest.fixture(autouse=True)
def unload_after_test():
    """Each test loads a fresh copy; unload it after, as Hermes does, so its threads never touch the next test."""
    yield
    while _loaded:
        for cb in _loaded.pop().unloads:
            cb()


def fire(ctx, hook, **kw):
    return [fn(**kw) for fn in ctx.hooks.get(hook, [])]


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    for k in ("HERMES_LANGFUSE_PUBLIC_KEY", "LANGFUSE_PUBLIC_KEY", "RAFIKI_LONGRUN_WEBHOOK"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def test_every_plugin_has_manifest_matching_hooks():
    import yaml
    for d in sorted(p for p in ROOT.iterdir() if p.is_dir()):
        manifest = yaml.safe_load((d / "plugin.yaml").read_text())
        assert manifest["name"] == d.name
        _, ctx = load(d.name)
        assert set(ctx.hooks) == set(manifest["provides_hooks"]), d.name


def test_quality_counts_guess_loop(home):
    _, ctx = load("rafiki-quality")
    kw = {"session_id": "s1", "platform": "mattermost"}
    fire(ctx, "pre_llm_call", **kw)
    for i in range(3):
        fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": f"x | python3 -c 'd[\"k{i}\"]'"}, **kw)
        fire(ctx, "post_tool_call", tool_name="terminal", args={"command": f"x | python3 -c 'd[\"k{i}\"]'"},
             result="Traceback (most recent call last):\nKeyError: 'k'", **kw)
    fire(ctx, "post_tool_call", tool_name="terminal", args={"command": "ok"}, result="fine", **kw)
    fire(ctx, "on_session_end", **kw)
    rec = json.loads((home / "rafiki-quality" / "turns.jsonl").read_text().splitlines()[-1])
    assert rec["tool_calls"] == 4 and rec["parse_errors"] == 3 and rec["guess_loop"] is True
    assert rec["interpreter_calls"] == 3


def test_quality_python_without_errors_is_fine(home):
    _, ctx = load("rafiki-quality")
    kw = {"session_id": "s2"}
    fire(ctx, "pre_llm_call", **kw)
    fire(ctx, "post_tool_call", tool_name="terminal", args={"command": "python3 -c 'print(1)'"}, result="1", **kw)
    fire(ctx, "on_session_end", **kw)
    rec = json.loads((home / "rafiki-quality" / "turns.jsonl").read_text())
    assert rec["parse_errors"] == 0 and rec["guess_loop"] is False


def test_quality_never_raises_on_odd_input():
    _, ctx = load("rafiki-quality")
    assert fire(ctx, "post_tool_call", tool_name=None, args=object(), result=object()) == [None]
    assert fire(ctx, "on_session_end") == [None]


def test_fields_adds_header_to_large_json():
    _, ctx = load("rafiki-fields")
    rows = [{"server": f"pa-{i}", "port": i, "rate": 1.5} for i in range(200)]
    out = fire(ctx, "transform_tool_result", tool_name="terminal",
               result=json.dumps({"output": json.dumps(rows), "exit_code": 0}))[0]
    head = out.splitlines()[0]
    assert head.startswith("[rafiki-fields]") and "200 objects" in head and "server, port, rate" in head
    assert out.split("\n", 1)[1].startswith('{"output"')


def test_fields_leaves_small_and_non_json_alone():
    _, ctx = load("rafiki-fields")
    assert fire(ctx, "transform_tool_result", tool_name="t", result='{"a": 1}') == [None]
    assert fire(ctx, "transform_tool_result", tool_name="t", result="plain text " * 500) == [None]


def test_long_run_alerts_and_cancels(home, monkeypatch):
    monkeypatch.setenv("RAFIKI_LONGRUN_TOOL_MIN", str(0.3 / 60))
    monkeypatch.setenv("RAFIKI_LONGRUN_REPEAT_MIN", "0")
    _, ctx = load("rafiki-long-run")
    fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": "check --token=abc123"}, session_id="a")
    fire(ctx, "pre_tool_call", tool_name="read_file", args={"path": "x"}, session_id="b")
    fire(ctx, "post_tool_call", tool_name="read_file", session_id="b")
    time.sleep(0.8)
    alerts = [json.loads(l) for l in (home / "rafiki-long-run" / "alerts.jsonl").read_text().splitlines()]
    assert [a["session"] for a in alerts] == ["a"]
    assert "abc123" not in alerts[0]["command"]
    fire(ctx, "on_session_end", session_id="a")


def test_context_line(monkeypatch):
    _, ctx = load("rafiki-context")
    out = fire(ctx, "pre_llm_call", platform="api_server", session_id="x")[0]
    assert out["context"].startswith("[context] source: Claude Code | local time: ")


@pytest.mark.parametrize("cmd", [
    "oc -n prod delete pod pa-1", "kubectl scale deploy x --replicas=0", "oc rollout restart deploy/x",
    "psql -c 'DROP TABLE rules'", "kafka-topics.sh --bootstrap-server b:9092 --delete --topic t",
    "curl -XDELETE http://es:9200/index", "helm upgrade x chart"])
def test_safety_blocks_destructive(cmd):
    _, ctx = load("rafiki-safety-net")
    out = fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": cmd})[0]
    assert out and out["action"] == "block"


@pytest.mark.parametrize("cmd", [
    "oc get pods -l label=x", "kubectl logs deploy/apply-svc", "kubectl get deploy -o yaml",
    "python3 -c 'import json'", "curl -s http://prom/api/v1/query?query=up | jq .",
    "psql -c 'select * from rules where deleted=false'", "kafka-topics.sh --describe --topic t"])
def test_safety_allows_reads(cmd):
    _, ctx = load("rafiki-safety-net")
    assert fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": cmd}) == [None]


def test_safety_log_mode(monkeypatch, home):
    monkeypatch.setenv("RAFIKI_SAFETY_MODE", "log")
    _, ctx = load("rafiki-safety-net")
    assert fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": "oc delete pod x"}) == [None]
    assert "oc delete pod x" in (home / "rafiki-safety-net" / "blocked.jsonl").read_text()


# ---------------- rafiki-ack: reactions through a fake Mattermost API ----------------
@pytest.fixture
def mattermost(monkeypatch):
    import http.server
    import threading
    calls = []

    class H(http.server.BaseHTTPRequestHandler):
        def _reply(self, body):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            calls.append(("GET", self.path, None, self.headers.get("Authorization")))
            self._reply({"id": "bot1"})

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            calls.append(("POST", self.path, json.loads(self.rfile.read(n) or b"{}"), None))
            self._reply({"id": f"m{len(calls)}"} if self.path == "/api/v4/posts" else {})

        def do_PUT(self):
            n = int(self.headers.get("Content-Length") or 0)
            calls.append(("PUT", self.path, json.loads(self.rfile.read(n) or b"{}"), None))
            self._reply({})

        def do_DELETE(self):
            calls.append(("DELETE", self.path, None, None))
            self._reply({})

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("MATTERMOST_URL", f"http://127.0.0.1:{srv.server_port}/")
    monkeypatch.setenv("MATTERMOST_TOKEN", "tok")
    yield calls
    srv.shutdown()


def _ack():
    mod, ctx = load("rafiki-ack")
    mod.SYNC = True
    return mod, ctx


BIDI = dict.fromkeys(map(ord, "\u2066\u2067\u2069"))


def _posts(calls, method, prefix):
    """Calls to Mattermost, with the bidi isolates taken out of messages so tests read the plain text."""
    out = []
    for c in calls:
        if c[0] == method and c[1].startswith(prefix):
            body = dict(c[2], message=c[2]["message"].translate(BIDI)) if isinstance(c[2], dict) and "message" in c[2] else c[2]
            out.append((c[0], c[1], body, *c[3:]))
    return out


def test_ack_eyes_status_then_check(mattermost):
    mod, ctx = _ack()
    assert fire(ctx, "post_gateway_admission", session_key="s", platform="mattermost",
                source={"chat_id": "c1"}, message_id="p1", text="hi") == [None]
    assert mattermost[0][3] == "Bearer tok"
    assert ("POST", "/api/v4/reactions", {"user_id": "bot1", "post_id": "p1", "emoji_name": "eyes"}, None) in mattermost
    status = _posts(mattermost, "POST", "/api/v4/posts")
    assert status[0][2] == {"channel_id": "c1", "message": mod.TEXT["start"]}
    fire(ctx, "on_session_end", platform="mattermost", completed=True, failed=False, interrupted=False,
         chat_id="c1", message_id="p1")
    assert ("DELETE", "/api/v4/users/bot1/posts/p1/reactions/eyes", None, None) in mattermost
    assert {"user_id": "bot1", "post_id": "p1", "emoji_name": "white_check_mark"} in [c[2] for c in mattermost]
    assert _posts(mattermost, "DELETE", "/api/v4/posts/")      # answer arrived: status line deleted
    assert mod._pending == {} and mod._status == {}


def test_ack_queue_failed_and_stopped(mattermost):
    mod, ctx = _ack()
    for p in ("p1", "p2", "p3"):
        fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c1"}, message_id=p)
        time.sleep(0.01)
    texts = [c[2]["message"] for c in _posts(mattermost, "POST", "/api/v4/posts")]
    assert texts == [mod.TEXT["start"], mod.TEXT["queued"], mod.TEXT["queued"]]
    fire(ctx, "pre_llm_call", platform="mattermost", message_id="p2")      # p2's turn starts
    assert _posts(mattermost, "PUT", "/api/v4/posts/")[-1][2] == {"message": mod.TEXT["running"]}
    fire(ctx, "on_session_end", platform="mattermost", failed=True, chat_id="c1", message_id="p2")
    marks = [c[2]["post_id"] for c in mattermost if c[0] == "POST" and c[1] == "/api/v4/reactions"
             and c[2]["emoji_name"] == "x"]
    assert marks == ["p1", "p2"]                       # waited before p2 and p2 itself; p3 keeps 👀
    assert _posts(mattermost, "PUT", "/api/v4/posts/")[-1][2] == {"message": mod.TEXT["failed"]}
    assert [p for p, _ in mod._pending["c1"]] == ["p3"]
    n = len(mattermost)
    fire(ctx, "on_session_end", platform="mattermost", interrupted=True, chat_id="c1", message_id="p3")
    assert [c[0] for c in mattermost[n:]] == ["DELETE", "PUT"]             # /stop: 👀 off, no mark, "stopped"
    assert mattermost[-1][2] == {"message": mod._rtl(mod.TEXT["stopped"])}


def test_ack_reactions_only_and_thread(mattermost, monkeypatch):
    mod, ctx = _ack()
    monkeypatch.setenv("RAFIKI_ACK_MESSAGES", "0")
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c"}, message_id="p")
    assert not _posts(mattermost, "POST", "/api/v4/posts")
    monkeypatch.setenv("RAFIKI_ACK_MESSAGES", "1")
    monkeypatch.setenv("MATTERMOST_REPLY_MODE", "thread")
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c", "thread_id": "root9"},
         message_id="q")
    assert _posts(mattermost, "POST", "/api/v4/posts")[-1][2]["root_id"] == "root9"


def test_ack_ignores_other_platforms_and_never_raises(mattermost, monkeypatch):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="slack", source={"chat_id": "c"}, message_id="p")
    fire(ctx, "on_session_end", platform="api_server", chat_id="c", message_id="p")
    fire(ctx, "pre_llm_call", platform="mattermost", message_id="unknown")
    assert mattermost == []
    monkeypatch.setenv("MATTERMOST_URL", "http://127.0.0.1:9/")   # nothing listens
    mod._bot_id[0] = None
    assert fire(ctx, "post_gateway_admission", platform="mattermost", source=None, message_id="p") == [None]
    assert fire(ctx, "on_session_end", platform="mattermost", chat_id="", message_id="") == [None]


def test_ack_current_step_line(mattermost, tmp_path, monkeypatch):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c1"}, message_id="p1")
    fire(ctx, "pre_llm_call", platform="mattermost", message_id="p1", session_id="s1")
    cmd = "cd /x && python3 /opt/data/skills/noc-tools/scripts/noc.py metrics 'sum(rate(drops{host=\"srv7\"}[5m]))'"
    assert fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": cmd}, session_id="s1",
                tool_call_id="t1") == [None]
    line = _posts(mattermost, "PUT", "/api/v4/posts/")[-1][2]["message"]
    assert line.startswith("⏳ מריץ noc.py metrics · פעולה 1 · ")
    assert "srv7" not in line and "/opt" not in line                    # no arguments, no paths
    fire(ctx, "post_tool_call", tool_name="terminal", session_id="s1", status="error", duration_ms=30000)
    fire(ctx, "pre_tool_call", tool_name="skill_view", args={"name": "measure-hermeticity"}, session_id="s1")
    line = _posts(mattermost, "PUT", "/api/v4/posts/")[-1][2]["message"]
    assert "פותח את המדריך measure-hermeticity · פעולה 2" in line and "1 נכשלו" in line
    n = len(mattermost)
    fire(ctx, "pre_tool_call", tool_name="todo", args={}, session_id="s1")          # bookkeeping: no edit
    fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": "ls"}, session_id="other")  # not ours
    assert len(mattermost) == n
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps({"noc.py metrics": "בודק מטריקות"}), encoding="utf-8")
    monkeypatch.setenv("RAFIKI_ACK_LABELS", str(labels))
    fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": cmd}, session_id="s1")
    assert "⏳ בודק מטריקות · פעולה 3" in _posts(mattermost, "PUT", "/api/v4/posts/")[-1][2]["message"]
    fire(ctx, "on_session_end", platform="mattermost", failed=True, chat_id="c1", message_id="p1")
    last = _posts(mattermost, "PUT", "/api/v4/posts/")[-1][2]["message"]
    assert last.startswith(mod.TEXT["failed"] + " · 3 פעולות · ") and " · 1 נכשלו · צעד אחרון: בודק מטריקות" in last
    assert mod._sessions == {} and mod._status == {}


def test_ack_steps_throttled_and_switch_off(mattermost, monkeypatch):
    mod, ctx = load("rafiki-ack")                      # real background worker and timer
    monkeypatch.setenv("RAFIKI_ACK_STEP_EVERY", "0.3")
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c1"}, message_id="p1")
    fire(ctx, "pre_llm_call", platform="mattermost", message_id="p1", session_id="s1")
    time.sleep(0.3)
    for i in range(5):
        fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": f"noc.py rules show {i}"}, session_id="s1")
    time.sleep(0.8)
    edits = [c[2]["message"] for c in _posts(mattermost, "PUT", "/api/v4/posts/")]
    assert 1 <= len(edits) <= 2 and "פעולה 5" in edits[-1]           # five calls, one or two edits, latest wins
    monkeypatch.setenv("RAFIKI_ACK_STEPS", "0")
    n = len(mattermost)
    fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": "noc.py health"}, session_id="s1")
    time.sleep(0.5)
    assert len(mattermost) == n
    fire(ctx, "on_session_end", platform="mattermost", completed=True, chat_id="c1", message_id="p1")
    time.sleep(0.3)
    assert _posts(mattermost, "PUT", "/api/v4/posts/")[-1][2]["message"].startswith("✅ הסתיים · 5 פעולות · ")
    assert not _posts(mattermost, "DELETE", "/api/v4/posts/")         # tools ran: the total stays, one line


def test_ack_labels_file_beside_plugin(mattermost, tmp_path, monkeypatch):
    mod, ctx = _ack()
    monkeypatch.delenv("RAFIKI_ACK_LABELS", raising=False)
    (tmp_path / "labels.json").write_text(json.dumps({"skill:measure-hermeticity": "בודק הרמטיות"}), encoding="utf-8")
    monkeypatch.setattr(mod, "__file__", str(tmp_path / "__init__.py"))
    assert mod._label("skill_view", {"name": "measure-hermeticity"}) == "בודק הרמטיות"


def test_ack_copy_in_24_12_is_identical():
    copy = ROOT.parents[2] / "2026-12-24" / "rafiki-ack-1.2" / "rafiki-ack"
    for f in ("__init__.py", "plugin.yaml"):
        assert (copy / f).read_bytes() == (ROOT / "rafiki-ack" / f).read_bytes(), f
    json.loads((copy.parent / "labels.example.json").read_text(encoding="utf-8"))


def test_ack_clock_ticks_and_summary_switch(mattermost, monkeypatch):
    mod, ctx = load("rafiki-ack")
    monkeypatch.setenv("RAFIKI_ACK_TICK", "0.5")
    monkeypatch.setenv("RAFIKI_ACK_STEP_EVERY", "0.1")
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c1"}, message_id="p1")
    fire(ctx, "pre_llm_call", platform="mattermost", message_id="p1", session_id="s1")
    time.sleep(0.3)
    fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": "noc.py logs 'x'"}, session_id="s1")
    time.sleep(3.2)                                                    # one long step, no new tool call
    lines = [c[2]["message"] for c in _posts(mattermost, "PUT", "/api/v4/posts/") if "מריץ noc.py logs" in c[2]["message"]]
    assert len(set(lines)) >= 2                                        # the clock moved without a new step
    monkeypatch.setenv("RAFIKI_ACK_SUMMARY", "0")
    fire(ctx, "on_session_end", platform="mattermost", completed=True, chat_id="c1", message_id="p1")
    time.sleep(0.4)
    assert _posts(mattermost, "DELETE", "/api/v4/posts/")              # summary off: deleted as in 1.1


def test_ack_no_tools_no_summary(mattermost):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c1"}, message_id="p1")
    fire(ctx, "on_session_end", platform="mattermost", completed=True, chat_id="c1", message_id="p1")
    assert _posts(mattermost, "DELETE", "/api/v4/posts/")              # a plain answer leaves nothing behind


def test_ack_hebrew_lines_are_rtl_isolated(mattermost):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c1"}, message_id="p1")
    fire(ctx, "pre_llm_call", platform="mattermost", message_id="p1", session_id="s1")
    fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": "python3 /x/noc.py metrics 'q'"}, session_id="s1")
    raw = [c[2]["message"] for c in mattermost if c[0] in ("POST", "PUT") and isinstance(c[2], dict) and "message" in c[2]]
    assert all(m.startswith("\u2067") and m.endswith("\u2069") for m in raw)          # the whole line is RTL
    assert "\u2066noc.py metrics\u2069" in raw[-1]                                     # the English run is LTR
    assert mod._rtl(mod._rtl("קורא hermeticity.md")) == mod._rtl("קורא hermeticity.md")  # never wrapped twice


def test_ack_two_threads_in_one_channel_do_not_mix(mattermost):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="mattermost", session_key="thread-A",
         source={"chat_id": "c1", "thread_id": "rA"}, message_id="pA")
    fire(ctx, "post_gateway_admission", platform="mattermost", session_key="thread-B",
         source={"chat_id": "c1", "thread_id": "rB"}, message_id="pB")
    texts = [c[2]["message"] for c in _posts(mattermost, "POST", "/api/v4/posts")]
    assert texts == [mod.TEXT["start"], mod.TEXT["start"]]          # B is not "queued" behind A
    roots = [c[2].get("root_id") for c in _posts(mattermost, "POST", "/api/v4/posts")]
    assert roots == ["rA", "rB"]                                     # each line in its own thread, any reply mode
    fire(ctx, "pre_llm_call", platform="mattermost", session_id="sB", turn_id="tB", message_id="pB")
    fire(ctx, "on_session_end", platform="mattermost", completed=True, session_id="sB", turn_id="tB")
    done = [c[2]["post_id"] for c in mattermost if c[1] == "/api/v4/reactions"
            and c[2]["emoji_name"] == "white_check_mark"]
    assert done == ["pB"] and "pA" in mod._status                   # A keeps running


def test_ack_ignores_tool_calls_of_other_runs(mattermost):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="mattermost", session_key="k", source={"chat_id": "c"}, message_id="p")
    fire(ctx, "pre_llm_call", platform="mattermost", session_id="s1", turn_id="t1", message_id="p")
    fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": "noc.py health"}, session_id="s1", turn_id="t1")
    n = len(mattermost)
    # the background review fork reuses the session id with its own turn id
    fire(ctx, "pre_tool_call", tool_name="skill_manage", args={}, session_id="s1", turn_id="review-9")
    fire(ctx, "post_tool_call", tool_name="skill_manage", session_id="s1", turn_id="review-9", status="error")
    assert len(mattermost) == n and mod._status["p"]["n"] == 1 and mod._status["p"]["failed"] == 0


def test_ack_failures_counted_and_hidden_ignored(mattermost):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c"}, message_id="p")
    fire(ctx, "pre_llm_call", platform="mattermost", session_id="s", turn_id="t", message_id="p")
    for status, tool in (("timeout", "terminal"), ("cancelled", "terminal"), ("error", "memory"), ("ok", "terminal")):
        fire(ctx, "post_tool_call", tool_name=tool, session_id="s", turn_id="t", status=status)
    assert mod._status["p"]["failed"] == 2


def test_ack_stop_marks_running_and_queued(mattermost):
    mod, ctx = _ack()
    for p in ("p1", "p2"):
        fire(ctx, "post_gateway_admission", platform="mattermost", session_key="k", source={"chat_id": "c"},
             message_id=p)
    assert fire(ctx, "agent_loop_stopped", session_key="k", platform="mattermost", reason="stop") == [None]
    assert mod._pending == {} and mod._status == {}
    stopped = [c[2]["message"] for c in _posts(mattermost, "PUT", "/api/v4/posts/")]
    assert stopped == [mod.TEXT["stopped"]] * 2
    assert not [c for c in mattermost if c[1] == "/api/v4/reactions" and c[0] == "POST"
                and c[2]["emoji_name"] != "eyes"]                    # no ✅ / ❌ on a stopped question


def test_ack_old_question_does_not_queue_new_one(mattermost):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="mattermost", session_key="k", source={"chat_id": "c"}, message_id="old")
    mod._pending["k"] = [("old", time.time() - mod._QUEUE_WINDOW - 1)]   # its end never came
    fire(ctx, "post_gateway_admission", platform="mattermost", session_key="k", source={"chat_id": "c"}, message_id="new")
    assert _posts(mattermost, "POST", "/api/v4/posts")[-1][2]["message"] == mod.TEXT["start"]


def test_ack_unload_stops_threads(mattermost, monkeypatch):
    mod, ctx = load("rafiki-ack")                      # real worker and ticker
    monkeypatch.setenv("RAFIKI_ACK_TICK", "1")
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c"}, message_id="p")
    fire(ctx, "pre_llm_call", platform="mattermost", session_id="s", turn_id="t", message_id="p")
    fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": "noc.py health"}, session_id="s", turn_id="t")
    time.sleep(0.5)
    for cb in ctx.unloads:
        cb()
    time.sleep(1.5)
    assert mod._status == {} and not mod._ticker[0].is_alive() and not mod._worker[0].is_alive()
    n = len(mattermost)
    time.sleep(1.5)
    assert len(mattermost) == n                        # nothing edits the line after unload


def test_ack_ticker_queues_one_edit_per_post(mattermost, monkeypatch):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c"}, message_id="p")
    with mod._lock:
        mod._status["p"].update(label="x", flush_queued=True)
    queued = []
    monkeypatch.setattr(mod, "_run", lambda fn, *a: queued.append(a))
    # the ticker's selection: a post whose earlier edit is still queued is skipped
    due = [p for p, st in mod._status.items() if st.get("msg") and st.get("label") and not st.get("timer")
           and not st.get("flush_queued")]
    assert due == []
    mod._flush("p")                                    # the queued edit runs and clears the flag
    assert mod._status["p"]["flush_queued"] is False


def test_ack_real_hook_path_without_message_id(mattermost, monkeypatch):
    """Hermes sends no message_id to pre_llm_call / on_session_end: the post comes from the session env and turn_id."""
    mod, ctx = _ack()
    env = {"HERMES_SESSION_MESSAGE_ID": "p1", "HERMES_SESSION_PLATFORM": "mattermost", "HERMES_SESSION_KEY": "k"}
    monkeypatch.setattr(mod, "_session_env", lambda name: env.get(name, ""))
    fire(ctx, "post_gateway_admission", platform="mattermost", session_key="k", source={"chat_id": "c"},
         message_id="p1", text="q")
    fire(ctx, "pre_llm_call", session_id="s1", turn_id="t1", platform="mattermost")
    fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": "noc.py health"}, session_id="s1", turn_id="t1",
         tool_call_id="c1")
    fire(ctx, "post_tool_call", tool_name="terminal", session_id="s1", turn_id="t1", status="blocked")
    env["HERMES_SESSION_MESSAGE_ID"] = ""                      # by the end the env may be gone: turn_id still finds it
    fire(ctx, "on_session_end", session_id="s1", turn_id="t1", completed=False, failed=False, interrupted=False,
         platform="mattermost")
    assert {"user_id": "bot1", "post_id": "p1", "emoji_name": "white_check_mark"} in [c[2] for c in mattermost]
    last = _posts(mattermost, "PUT", "/api/v4/posts/")[-1][2]["message"]
    assert last.startswith("✅ הסתיים · 1 פעולות") and "1 נכשלו" in last     # blocked counts; budget end is not ❌


def test_ack_earlier_open_question_gets_failed_not_the_later_outcome(mattermost):
    mod, ctx = _ack()
    for p in ("A", "B"):
        fire(ctx, "post_gateway_admission", platform="mattermost", session_key="k", source={"chat_id": "c"}, message_id=p)
        time.sleep(0.01)
    fire(ctx, "pre_llm_call", platform="mattermost", session_id="s", turn_id="tB", message_id="B")
    fire(ctx, "on_session_end", platform="mattermost", session_id="s", turn_id="tB", completed=True)
    marks = {c[2]["post_id"]: c[2]["emoji_name"] for c in mattermost if c[0] == "POST" and c[1] == "/api/v4/reactions"
             and c[2]["emoji_name"] != "eyes"}
    assert marks == {"A": "x", "B": "white_check_mark"}


def test_ack_watchdog_fails_dead_sessions(mattermost):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="mattermost", session_key="k", source={"chat_id": "c"}, message_id="p")
    fire(ctx, "pre_llm_call", platform="mattermost", session_id="s", turn_id="t", message_id="p")
    fire(ctx, "pre_tool_call", tool_name="terminal", args={"command": "noc.py health"}, session_id="s", turn_id="t")
    mod._tick_once(time.time() + 60)
    assert "p" in mod._status                                  # still alive inside the window
    mod._tick_once(time.time() + 1300)
    assert mod._status == {} and mod._pending == {}
    assert {"user_id": "bot1", "post_id": "p", "emoji_name": "x"} in [c[2] for c in mattermost]


def test_ack_ticker_queues_one_edit_per_post_for_real(mattermost, monkeypatch):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c"}, message_id="p")
    with mod._lock:
        mod._status["p"].update(label="x", last_edit=0)
    queued = []
    monkeypatch.setattr(mod, "_run", lambda fn, *a: queued.append((fn.__name__, a)))
    mod._tick_once(time.time())
    mod._tick_once(time.time())                                # Mattermost is slow: the first edit has not run yet
    assert queued == [("_flush", ("p",))]


def test_ack_labels_never_show_hosts_or_users():
    mod, _ = _ack()
    assert mod._label("terminal", {"command": "ssh prod-db-01 uptime"}) == "מריץ ssh"
    assert mod._label("terminal", {"command": "ping edge-router7"}) == "מריץ ping"
    assert mod._label("terminal", {"command": "sudo -u postgres psql -c 'select 1'"}) == "מריץ psql"
    assert mod._label("terminal", {"command": "oc get pods -n noc"}) == "מריץ oc get"
    assert mod._label("terminal", {"command": "python3 /x/noc.py metrics q"}) == "מריץ noc.py metrics"


def test_ack_unload_marks_open_lines_stopped(mattermost):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c"}, message_id="p")
    for cb in ctx.unloads:
        cb()
    _loaded.remove(ctx)
    assert _posts(mattermost, "PUT", "/api/v4/posts/")[-1][2]["message"] == mod.TEXT["stopped"]

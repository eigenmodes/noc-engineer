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

    def register_hook(self, name, fn):
        self.hooks.setdefault(name, []).append(fn)


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / name / "__init__.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    ctx = Ctx()
    mod.register(ctx)
    return mod, ctx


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


def test_ack_eyes_then_check(mattermost):
    mod, ctx = _ack()
    assert fire(ctx, "post_gateway_admission", session_key="s", platform="mattermost",
                source={"chat_id": "c1"}, message_id="p1", text="hi") == [None]
    assert mattermost[0][3] == "Bearer tok"
    assert ("POST", "/api/v4/reactions", {"user_id": "bot1", "post_id": "p1", "emoji_name": "eyes"}, None) in mattermost
    fire(ctx, "on_session_end", platform="mattermost", completed=True, failed=False, interrupted=False,
         chat_id="c1", message_id="p1")
    assert ("DELETE", "/api/v4/users/bot1/posts/p1/reactions/eyes", None, None) in mattermost
    assert mattermost[-1][2] == {"user_id": "bot1", "post_id": "p1", "emoji_name": "white_check_mark"}
    assert mod._pending == {}


def test_ack_failed_interrupted_and_queue(mattermost):
    mod, ctx = _ack()
    for p in ("p1", "p2", "p3"):
        fire(ctx, "post_gateway_admission", platform="mattermost", source={"chat_id": "c1"}, message_id=p)
        time.sleep(0.01)
    fire(ctx, "on_session_end", platform="mattermost", failed=True, chat_id="c1", message_id="p2")
    marks = [c[2]["post_id"] for c in mattermost if c[0] == "POST" and c[2]["emoji_name"] == "x"]
    assert marks == ["p1", "p2"]                       # waited before p2 and p2 itself; p3 keeps 👀
    assert [p for p, _ in mod._pending["c1"]] == ["p3"]
    n = len(mattermost)
    fire(ctx, "on_session_end", platform="mattermost", interrupted=True, chat_id="c1", message_id="p3")
    assert [c[0] for c in mattermost[n:]] == ["DELETE"]  # /stop: 👀 off, no mark


def test_ack_ignores_other_platforms_and_never_raises(mattermost, monkeypatch):
    mod, ctx = _ack()
    fire(ctx, "post_gateway_admission", platform="slack", source={"chat_id": "c"}, message_id="p")
    fire(ctx, "on_session_end", platform="api_server", chat_id="c", message_id="p")
    assert mattermost == []
    monkeypatch.setenv("MATTERMOST_URL", "http://127.0.0.1:9/")   # nothing listens
    mod._bot_id[0] = None
    assert fire(ctx, "post_gateway_admission", platform="mattermost", source=None, message_id="p") == [None]
    assert fire(ctx, "on_session_end", platform="mattermost", chat_id="", message_id="") == [None]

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

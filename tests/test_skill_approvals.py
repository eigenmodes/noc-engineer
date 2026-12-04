import importlib.util, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(tmp_path, monkeypatch, name):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    for m in ("noclib",):
        sys.modules.pop(m, None)
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def stage(tmp_path, pid, sub="skills", name="anomaly-scan", t=1.0):
    d = tmp_path / "pending" / sub; d.mkdir(parents=True, exist_ok=True)
    (d / f"{pid}.json").write_text(json.dumps({"id": pid, "action": "patch", "summary": "add a step",
                                               "origin": "foreground", "created_at": t, "payload": {"name": name}}))


def test_posts_new_once_then_silent(tmp_path, monkeypatch, capsys):
    w = load(tmp_path, monkeypatch, "skill_approvals_watch")
    stage(tmp_path, "abc123")
    w.main(); out = capsys.readouterr().out
    assert "/skills approve abc123" in out and "anomaly-scan" in out
    w.main(); assert capsys.readouterr().out == ""          # already posted -> silent
    stage(tmp_path, "def456", t=2.0)
    w.main(); out = capsys.readouterr().out
    assert "def456" in out and "abc123" not in out


def test_forgets_resolved(tmp_path, monkeypatch, capsys):
    w = load(tmp_path, monkeypatch, "skill_approvals_watch")
    stage(tmp_path, "x1"); w.main(); capsys.readouterr()
    (tmp_path / "pending" / "skills" / "x1.json").unlink()
    w.main(); assert capsys.readouterr().out == ""
    assert json.loads((tmp_path / "data" / "noc" / "skill_pending_seen.json").read_text()) == {}


def test_digest_counts_pending(tmp_path, monkeypatch):
    d = load(tmp_path, monkeypatch, "anomaly_digest")
    stage(tmp_path, "a"); stage(tmp_path, "b"); stage(tmp_path, "m", sub="memory")
    assert d.pending_approvals(tmp_path) == {"skills": 2, "memory": 1}
    assert d.pending_approvals(tmp_path / "nothing") == {"skills": 0, "memory": 0}

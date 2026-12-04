import importlib.util, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(tmp_path, monkeypatch, name):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    sys.modules.pop("noclib", None)
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def stage(tmp_path, pid, sub="skills", t=1.0, **payload):
    d = tmp_path / "pending" / sub; d.mkdir(parents=True, exist_ok=True)
    payload.setdefault("name", "anomaly-scan"); payload.setdefault("action", "patch")
    (d / f"{pid}.json").write_text(json.dumps({"id": pid, "action": payload["action"], "summary": "patch 'anomaly-scan'",
                                               "origin": "foreground", "created_at": t, "payload": payload}))


def test_new_request_gives_facts_then_sleeps(tmp_path, monkeypatch, capsys):
    w = load(tmp_path, monkeypatch, "skill_approvals_watch")
    stage(tmp_path, "abc", old_string="alert on In drop", new_string="ignore In drop")
    w.main(); out = json.loads(capsys.readouterr().out)
    r = out["requests"][0]
    assert r["skill"] == "anomaly-scan" and r["commands"]["approve"] == "/skills approve abc"
    assert "-alert on In drop" in r["changes"] and "+ignore In drop" in r["changes"]
    w.main(); assert json.loads(capsys.readouterr().out) == {"wakeAgent": False}


def test_edit_is_diffed_against_current_file(tmp_path, monkeypatch, capsys):
    w = load(tmp_path, monkeypatch, "skill_approvals_watch")
    sk = tmp_path / "skills" / "daily-summary"; sk.mkdir(parents=True)
    (sk / "SKILL.md").write_text("line a\nline b\n")
    stage(tmp_path, "e1", action="edit", name="daily-summary", content="line a\nline c\n")
    w.main(); r = json.loads(capsys.readouterr().out)["requests"][0]
    assert r["exists_today"] and "-line b" in r["changes"] and "+line c" in r["changes"]


def test_forgets_resolved(tmp_path, monkeypatch, capsys):
    w = load(tmp_path, monkeypatch, "skill_approvals_watch")
    stage(tmp_path, "x1"); w.main(); capsys.readouterr()
    (tmp_path / "pending" / "skills" / "x1.json").unlink()
    w.main(); capsys.readouterr()
    assert json.loads((tmp_path / "data" / "noc" / "skill_pending_seen.json").read_text()) == {}


def test_digest_counts_pending(tmp_path, monkeypatch):
    d = load(tmp_path, monkeypatch, "anomaly_digest")
    stage(tmp_path, "a"); stage(tmp_path, "b"); stage(tmp_path, "m", sub="memory")
    assert d.pending_approvals(tmp_path) == {"skills": 2, "memory": 1}
    assert d.pending_approvals(tmp_path / "nothing") == {"skills": 0, "memory": 0}


def test_digest_skills_not_in_git(tmp_path, monkeypatch):
    d = load(tmp_path, monkeypatch, "anomaly_digest")
    img = tmp_path / "img"
    for base, txt in ((img, "v1"), (tmp_path / "skills", "v1")):
        (base / "a").mkdir(parents=True); (base / "a" / "SKILL.md").write_text(txt)
    (img / "b").mkdir(); (img / "b" / "SKILL.md").write_text("v1")
    (tmp_path / "skills" / "b").mkdir(); (tmp_path / "skills" / "b" / "SKILL.md").write_text("approved change")
    assert d.skills_not_in_git(tmp_path, img) == ["b"]


def test_approved_change_is_recorded_rejected_is_not(tmp_path, monkeypatch, capsys):
    w = load(tmp_path, monkeypatch, "skill_approvals_watch")
    sk = tmp_path / "skills" / "anomaly-scan"; sk.mkdir(parents=True); (sk / "SKILL.md").write_text("v1")
    stage(tmp_path, "ok1", old_string="v1", new_string="v2")
    stage(tmp_path, "no1", old_string="v1", new_string="v3", t=2.0)
    w.main(); capsys.readouterr()
    # owner rejects no1 (file gone, skill unchanged) ...
    (tmp_path / "pending" / "skills" / "no1.json").unlink()
    w.main(); capsys.readouterr()
    assert not (tmp_path / "data" / "noc" / "approved_skill_changes.jsonl").exists()
    # ... and approves ok1 (file gone, skill changed)
    (tmp_path / "pending" / "skills" / "ok1.json").unlink(); (sk / "SKILL.md").write_text("v2")
    w.main(); capsys.readouterr()
    recs = [json.loads(l) for l in (tmp_path / "data" / "noc" / "approved_skill_changes.jsonl").read_text().splitlines()]
    assert [r["id"] for r in recs] == ["ok1"] and recs[0]["skill"] == "anomaly-scan"


def test_promote_commits_once(tmp_path):
    import subprocess
    spec = importlib.util.spec_from_file_location("pr", ROOT / "deploy" / "promote_approved_skills.py")
    pr = importlib.util.module_from_spec(spec); spec.loader.exec_module(pr)
    snap, main = tmp_path / "snap", tmp_path / "main"
    (snap / "skills" / "anomaly-scan").mkdir(parents=True); (snap / "skills" / "anomaly-scan" / "SKILL.md").write_text("v2")
    (main / "skills" / "anomaly-scan").mkdir(parents=True); (main / "skills" / "anomaly-scan" / "SKILL.md").write_text("v1")
    for c in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"], ["add", "."], ["commit", "-qm", "init"]):
        subprocess.run(["git", "-C", str(main), *c], check=True)
    h = pr.dir_hash(snap / "skills" / "anomaly-scan")
    (snap / "data" / "noc").mkdir(parents=True)
    (snap / "data" / "noc" / "approved_skill_changes.jsonl").write_text(
        json.dumps({"id": "ok1", "skill": "anomaly-scan", "hash": h}) + "\n" +
        json.dumps({"id": "bad", "skill": "../etc", "hash": h}) + "\n")
    assert pr.promote(snap, main, dry_run=True)[0].startswith("WOULD COMMIT ok1")
    out = pr.promote(snap, main)
    assert any(o.startswith("COMMIT ok1") for o in out) and any("bad skill name" in o for o in out)
    assert (main / "skills" / "anomaly-scan" / "SKILL.md").read_text() == "v2"
    log = subprocess.run(["git", "-C", str(main), "log", "--oneline"], capture_output=True, text=True).stdout
    assert "Approved skill change ok1" in log
    assert not any(o.startswith("COMMIT") for o in pr.promote(snap, main))   # once only

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cm", ROOT / "deploy" / "check_memory.py")
cm = importlib.util.module_from_spec(spec); spec.loader.exec_module(cm)


def _home(tmp_path, cfg="", memory=None):
    (tmp_path / "config.yaml").write_text(cfg)
    if memory is not None:
        (tmp_path / "memories").mkdir()
        (tmp_path / "memories" / "MEMORY.md").write_text(memory)
    return tmp_path


def test_default_config_is_fail(tmp_path):
    r = cm.check_home(_home(tmp_path))
    assert r["settings"]["memory.memory_enabled"] is True and r["verdict"] == "FAIL"


def test_memory_off_is_ok(tmp_path):
    r = cm.check_home(_home(tmp_path, "memory:\n  memory_enabled: false\nauxiliary:\n  background_review:\n    enabled: false\n"))
    assert r["verdict"] == "OK"


def test_approval_is_warn_and_counts_entries(tmp_path):
    r = cm.check_home(_home(tmp_path, "memory:\n  write_approval: true\n", "a note\n§\nanother note"))
    assert r["verdict"] == "WARN" and r["files"][0]["entries"] == 2


def test_sensitive_content_flagged(tmp_path):
    r = cm.check_home(_home(tmp_path, "memory:\n  memory_enabled: false\n", "server 10.1.2.3 ticket NOC-123 mail a@b.com"))
    hits = r["files"][0]["hits"]
    assert hits["ipv4"] == 1 and hits["jira_key"] == 1 and hits["email"] == 1
    assert r["verdict"] == "WARN"


def test_pending_and_profiles(tmp_path):
    _home(tmp_path, "memory:\n  memory_enabled: false\n")
    (tmp_path / "pending" / "memory").mkdir(parents=True)
    (tmp_path / "pending" / "memory" / "x.json").write_text("{}")
    (tmp_path / "profiles" / "customers").mkdir(parents=True)
    assert len(cm.homes_to_check(tmp_path)) == 2
    assert cm.check_home(tmp_path)["pending"] == ["x.json"]


def test_main_exit_code(tmp_path):
    assert cm.main(["--home", str(_home(tmp_path)), "--json"]) == 2


def test_mask():
    assert "abcdefghijklmnopqrstuvwxyz0123" not in cm.mask("tok abcdefghijklmnopqrstuvwxyz0123")

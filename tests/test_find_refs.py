"""guides/2026-12-29/find_refs.py: finds what Rafiki uses, whatever the folder names."""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("find_refs", Path(__file__).parents[1] / "guides/2026-12-29/find_refs.py")
fr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fr)


def w(root: Path, rel: str, text: str = ""):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def test_finds_used_files_unused_folders_and_broken_paths(tmp_path, capsys):
    w(tmp_path, "SOUL.md", "You are Rafiki.")
    w(tmp_path, "skills/noc/fault/SKILL.md",
      "Read /opt/noc-engineer/kb-team/hermeticity.md first.\nRun python3 ${HERMES_SKILL_DIR}/scripts/check.py\n"
      "Also see /opt/noc-engineer/kb-team/missing.md\n")
    w(tmp_path, "skills/noc/fault/scripts/check.py", "import helpers\nopen('data/maps/path.yaml')\nimport json\n")
    w(tmp_path, "skills/noc/fault/scripts/helpers.py", "")
    w(tmp_path, "kb-team/hermeticity.md", "## H")
    w(tmp_path, "data/maps/path.yaml", "a: 1")
    w(tmp_path, "cron/scan.json", json.dumps({"name": "scan", "script": "scan.py"}))
    w(tmp_path, "tools/scan.py", "print(1)")            # a cron script in an unusual folder, found by its name
    w(tmp_path, "docs/notes.md", "kb-team/other.md")    # docs are not entry points
    res = fr.analyse(tmp_path)
    assert {"kb-team/hermeticity.md", "data/maps/path.yaml", "skills/noc/fault/scripts/helpers.py",
            "tools/scan.py"} <= set(res["needed"])
    assert "docs" in res["not_referenced"]
    assert "/opt/noc-engineer/kb-team/missing.md" in res["unresolved"]
    assert not any("json" in k for k in res["unresolved"])          # a library import is not a missing file
    fr.main(["--repo", str(tmp_path), "--pod-check"])
    out = capsys.readouterr().out
    assert 'MISSING /opt/noc-engineer/kb-team/missing.md' in out

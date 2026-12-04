import importlib.util, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cs", ROOT / "deploy" / "check_skills.py")
cs = importlib.util.module_from_spec(spec); spec.loader.exec_module(cs)


def mk(root: Path, name: str, body="x"):
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(f"---\nname: {Path(name).name}\n---\n{body}")
    return d


def setup(tmp_path):
    home, git, img = tmp_path / "home", tmp_path / "git", tmp_path / "img"
    sk = home / "skills"
    mk(git, "ours-a"); mk(git, "ours-b"); mk(git, "ours-c")
    mk(sk, "ours-a"); mk(sk, "ours-b", body="changed in pod")
    mk(sk, "devops/kubernetes"); (sk / ".bundled_manifest").write_text("kubernetes:abc\n")
    mk(sk, "learned"); (sk / ".usage.json").write_text(json.dumps({"learned": {"created_by": "agent"}}))
    mk(sk, "mystery")
    mk(sk, ".archive/old")
    img.mkdir(); (img / "start.sh").write_text('for p in skills; do rm -rf "$H/$p"; done')
    return home, git, img


def test_classifies_every_origin(tmp_path):
    home, git, img = setup(tmp_path)
    r = cs.check(home, git, img)
    o = {x["name"]: x["origin"] for x in r["skills"]}
    assert o == {"ours-a": "git", "ours-b": "MODIFIED", "kubernetes": "bundled", "learned": "agent", "mystery": "unknown"}
    assert r["missing_from_pod"] == ["ours-c"]
    assert r["verdict"] == "FAIL"


def test_clean_pod_is_ok(tmp_path):
    home, git, img = tmp_path / "h", tmp_path / "g", tmp_path / "i"
    mk(git, "a"); mk(home / "skills", "a"); img.mkdir(); (img / "start.sh").write_text("rm -rf skills")
    assert cs.check(home, git, img)["verdict"] == "OK"


def test_no_start_sh_warns(tmp_path):
    home, git = tmp_path / "h", tmp_path / "g"
    mk(git, "a"); mk(home / "skills", "a")
    r = cs.check(home, git, tmp_path / "noimg")
    assert r["verdict"] == "WARN"


def test_main_exit_code(tmp_path):
    home, git, img = setup(tmp_path)
    assert cs.main(["--home", str(home), "--git", str(git), "--image-root", str(img), "--json"]) == 2

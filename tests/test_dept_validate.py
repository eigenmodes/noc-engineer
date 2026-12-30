"""guides/2026-12-30/template/tools/validate.py: the department repo's gate (PR check and Rafiki's build)."""
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

GUIDE = Path(__file__).parents[1] / "guides/2026-12-30"
SCRIPT = GUIDE / "template/tools/validate.py"
spec = importlib.util.spec_from_file_location("dept_validate", SCRIPT)
dv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dv)


def w(root: Path, rel: str, text: str = ""):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def skill(name: str, desc: str = "Short description", body: str = "") -> str:
    return f"---\nname: {name}\ndescription: \"{desc}\"\n---\n\n# {name}\n{body}\n"


def repo(tmp_path: Path) -> Path:
    r = tmp_path / "dept"
    shutil.copytree(GUIDE / "template", r)
    return r


def test_template_passes_and_does_not_clash_with_rafiki(tmp_path):
    assert dv.validate(repo(tmp_path), dv.reserved_names([Path(__file__).parents[1] / "skills"])) == []


def test_logo_folder_and_large_files_outside_skills_pass(tmp_path):
    """NEW-DEPT-REPO.md step 1 copies logo/; the README points at a file in it; the size limit is for skills/ only."""
    r = repo(tmp_path)
    shutil.copytree(GUIDE / "logo", r / "logo")
    shutil.copy(GUIDE / "netclass-logo.png", r / "netclass-logo.png")
    assert (r / "netclass-logo.png").stat().st_size > dv.MAX_BYTES
    readme_logo = (r / "README.md").read_text(encoding="utf-8").split("](", 1)[1].split(")", 1)[0]
    assert (r / readme_logo).is_file()
    assert dv.validate(r) == []


def test_layout_team_and_names(tmp_path):
    r = repo(tmp_path)
    w(r, "skills/noc/rules-check/SKILL.md", skill("rules-check"))            # no team prefix
    w(r, "skills/noc/noc-a/SKILL.md", skill("noc-b"))                       # name differs from folder
    w(r, "skills/noc/noc-c/SKILL.md", skill("noc-c", "x" * 61))             # cut in the index
    w(r, "skills/noc/deep/noc-d/SKILL.md", skill("noc-d"))                  # not skills/<team>/<skill>
    w(r, "skills/infra/infra-knowledge/SKILL.md", skill("infra-knowledge"))  # team without DESCRIPTION.md
    w(r, "skills/Bad_Team/DESCRIPTION.md", "---\ndescription: x\n---\n")
    out = "\n".join(dv.validate(r))
    assert "rules-check/SKILL.md: name must start with 'noc-'" in out
    assert "differs from its folder 'noc-a'" in out
    assert "description is 61 characters" in out
    assert "a skill must be skills/<team>/<skill>/SKILL.md" in out
    assert "skills/infra: no DESCRIPTION.md" in out
    assert "skills/Bad_Team: team folder must be lowercase" in out


def test_duplicate_and_reserved_names(tmp_path):
    r = repo(tmp_path)
    w(r, "skills/infra/DESCRIPTION.md", "---\ndescription: Infra\n---\n")
    w(r, "skills/infra/noc-knowledge/SKILL.md", skill("noc-knowledge"))
    rafiki = tmp_path / "rafiki-skills"
    w(rafiki, "noc-knowledge/SKILL.md", skill("noc-knowledge"))
    out = "\n".join(dv.validate(r, dv.reserved_names([rafiki])))
    assert "name 'noc-knowledge' is also used by" in out
    assert "Rafiki already has a skill 'noc-knowledge'" in out


def test_links_support_dirs_paths_secrets_and_size(tmp_path):
    r = repo(tmp_path)
    w(r, "skills/noc/noc-x/SKILL.md", skill("noc-x", body="Read references/missing.md. Run scripts/ok.py.\n"
                                                         "Then cat $HERMES_HOME/skills/noc-x/a and /home/nir/x"))
    w(r, "skills/noc/noc-x/scripts/ok.py", "import os\nTOKEN = os.environ['NOC_TOKEN']\npassword: ${NOC_PASS}\n")
    w(r, "skills/noc/noc-x/references/SKILL.md", "not a skill: support folders are not scanned")
    w(r, "skills/noc/noc-y/SKILL.md", skill("noc-y", body="api_key = abcdefghijklmnop1234"))
    w(r, "skills/noc/noc-y/references/AGENTS.md", "x")
    w(r, "skills/noc/noc-y/references/big.md", "x" * (1024 * 1024 + 1))
    out = "\n".join(dv.validate(r))
    assert "names references/missing.md, which does not exist" in out
    assert "scripts/ok.py" not in out                                      # exists; env vars are fine
    assert "references/SKILL.md" not in out
    assert "noc-x/SKILL.md: path '$HERMES_HOME/skills/'" in out
    assert "noc-y/SKILL.md: looks like a secret" in out
    assert "AGENTS.md: secrets, keys and context files" in out
    assert "big.md: over 1 MiB" in out


def test_cli_exit_codes(tmp_path):
    r = repo(tmp_path)
    ok = subprocess.run([sys.executable, str(SCRIPT), str(r)], capture_output=True, text=True)
    assert ok.returncode == 0 and "PASS" in ok.stdout
    w(r, ".env", "X=1")
    bad = subprocess.run([sys.executable, str(SCRIPT), str(r)], capture_output=True, text=True)
    assert bad.returncode == 1 and "FAIL .env" in bad.stdout

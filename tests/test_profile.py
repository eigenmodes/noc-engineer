import pytest
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILLS = sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md"))


def frontmatter(path: Path) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", path.read_text(), re.S)
    assert m, f"{path} has no frontmatter"
    return yaml.safe_load(m.group(1))


def test_distribution_manifest():
    d = yaml.safe_load((ROOT / "distribution.yaml").read_text())
    assert d["name"] == "noc-engineer"
    assert all({"name", "description", "required"} <= set(e) for e in d["env_requires"])
    for p in d["distribution_owned"]:
        assert (ROOT / p.rstrip("/")).exists(), p


def test_skills_have_valid_frontmatter():
    assert len(SKILLS) == 7
    for name in SKILLS:
        fm = frontmatter(ROOT / "skills" / name / "SKILL.md")
        assert fm["name"] == name and len(fm["description"]) > 20


def test_soul_routes_to_every_skill():
    soul = (ROOT / "SOUL.md").read_text()
    assert all(f"`{s}`" in soul for s in SKILLS)


def test_cron_jobs_reference_real_skills_and_scripts():
    jobs = [json.loads(p.read_text()) for p in sorted((ROOT / "cron").glob("*.json"))]
    assert len(jobs) == 5
    for job in jobs:
        assert set(job.get("skills", [])) <= set(SKILLS), job["name"]
        assert (ROOT / "scripts" / job["script"]).exists()
        assert job["name"] in (ROOT / "README.md").read_text()
        if job.get("no_agent"):
            assert not job.get("skills"), "no_agent jobs never reach a model"
            continue
        assert "[SILENT]" in job["prompt"] or job["name"] == "daily-summary"


def test_config_files_parse():
    yaml.safe_load((ROOT / "config.yaml").read_text())
    yaml.safe_load((ROOT / "skills" / "noc-tools" / "assets" / "noc.yaml").read_text())
    assert len(list(yaml.safe_load_all((ROOT / "deploy" / "k8s.yaml").read_text()))) == 2


def test_monitoring():
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())["monitoring"]
    assert cfg["gateway_health_export"]["enabled"] and cfg["export"]["otlp"]["enabled"]
    rules = yaml.safe_load((ROOT / "deploy" / "monitoring.yaml").read_text())["spec"]["groups"][0]["rules"]
    assert {r["alert"] for r in rules} >= {"HermesNocDown", "HermesNocChatDisconnected", "HermesNocCronStalled"}
    start = (ROOT / "deploy" / "start.sh").read_text()
    assert "config.yaml distribution.yaml" in start and "HERMES_LANGFUSE_PUBLIC_KEY" in start


def test_prompt_files_have_no_dev_notes():
    for f in [ROOT / "SOUL.md", *(ROOT / "skills").glob("*/SKILL.md")]:
        assert "TODO" not in f.read_text() and "mcp" not in f.read_text().lower(), f


def test_mattermost_and_own_messages():
    for f in (ROOT / "cron").glob("*.json"):
        j = json.loads(f.read_text())
        # the approvals watcher posts to its own channel; every other job goes to the home channel
        expected = "mattermost:${MATTERMOST_APPROVALS_CHANNEL}" if j["name"] == "skill-approvals" else "mattermost"
        assert j["deliver"] == expected, f.name
    assert yaml.safe_load((ROOT / "config.yaml").read_text())["group_sessions_per_user"] is False
    skill = (ROOT / "skills" / "customer-question" / "SKILL.md").read_text()
    assert "## Your own messages" in skill and "cron/output" in skill


def test_cron_settings():
    start = (ROOT / "deploy" / "start.sh").read_text()
    assert "skills scripts; do" in start, "start.sh must not replace HERMES_HOME/cron (jobs.json + output)"
    assert "cron_settings.py" in start and "cron_settings.py" in (ROOT / "deploy" / "Dockerfile").read_text()
    for f in (ROOT / "cron").glob("*.json"):
        j = json.loads(f.read_text())
        assert j.get("attach_to_session", True) is True, f.name
    assert json.loads((ROOT / "cron" / "daily-summary.json").read_text())["attach_to_session"] is True


def test_versions_and_mirror():
    dist = yaml.safe_load((ROOT / "distribution.yaml").read_text())
    assert dist["hermes_requires"] == ">=0.22.5"
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    assert cfg["cron"]["mirror_delivery"] is True
    assert "session_reset" not in cfg                       # does not exist in v0.22.5 (ignored by core)


def _hermes_metric_names():
    src = ROOT / "guides" / "hermes-agent" / "agent" / "monitoring" / "gateway_health_export.py"
    if not src.exists():
        pytest.skip("submodule not checked out: git submodule update --init --depth 1")
    import ast
    tree = ast.parse(src.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "_OBSERVABLE_METRIC_NAMES" for t in node.targets):
            return {c.value.replace(".", "_") for c in node.value.elts}
    raise AssertionError("_OBSERVABLE_METRIC_NAMES not found")


def test_dashboard_and_alerts_use_real_hermes_metrics():
    import re
    known = _hermes_metric_names()
    dash = json.loads((ROOT / "deploy" / "grafana" / "hermes-noc-dashboard.json").read_text())
    exprs = [t["expr"] for p in dash["panels"] for t in p.get("targets", [])]
    rules = yaml.safe_load((ROOT / "deploy" / "monitoring.yaml").read_text())["spec"]["groups"][0]["rules"]
    exprs += [r["expr"] for r in rules]
    used = {m for e in exprs for m in re.findall(r"\bhermes_[a-z_]+", e)}
    labels = {"hermes_platform", "hermes_gateway_state", "hermes_error_code"}
    assert used - labels <= known, used - labels - known
    assert dash["uid"] == "hermes-noc" and dash["__inputs"][0]["name"] == "DS_PROMETHEUS"


def test_approvals_block_writes():
    import fnmatch
    deny = yaml.safe_load((ROOT / "config.yaml").read_text())["approvals"]["deny"]
    blocked = lambda cmd: any(fnmatch.fnmatch(cmd.lower(), p.lower()) for p in deny)  # noqa: E731
    for cmd in ("kubectl delete pod x", "helm upgrade a b", "curl -X POST http://x", "psql -c 'drop table'", "git push origin"):
        assert blocked(cmd), cmd
    for cmd in ("kubectl get pods -A", "python3 noc.py metrics 'up'", "curl -s http://prom/api/v1/query"):
        assert not blocked(cmd), cmd

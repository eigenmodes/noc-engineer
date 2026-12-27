"""guides/2026-12-24/structure-suite/suite.py on a small fake repo: each kind of finding, and that it changes nothing."""
import importlib.util
import json
import pytest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "suite", Path(__file__).resolve().parents[1] / "guides" / "2026-12-24" / "structure-suite" / "suite.py")
cs = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cs)


def skill(root, name, desc, body="", related=(), files=()):
    d = root / "skills" / "noc" / name
    d.mkdir(parents=True)
    rel = f"\nmetadata:\n  hermes:\n    related_skills: [{', '.join(related)}]" if related else ""
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: \"{desc}\"{rel}\n---\n# {name}\n{body}\n")
    for f, text in files:
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_text(text)


def run(tmp_path, capsys, *extra):
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    code = cs.main(["--root", str(tmp_path), "--json", *extra])
    after = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert before == after                      # read-only
    return code, json.loads(capsys.readouterr().out)


def test_findings(tmp_path, capsys):
    skill(tmp_path, "server-investigation", "Investigate server alerts and coupling faults on a server.",
          "## When to Use\n- server faults\n", related=["ghost-skill"],
          files=[("references/terms.md", "## Coupling\nx\n"), ("references/path.md", "## Path\n")])
    skill(tmp_path, "server-alerts", "Investigate server alerts and coupling problems on servers.", "no when section")
    skill(tmp_path, "long-one", "Answer questions from the team about servers, rules, packet loss, load and alerts in Mattermost.",
          "## When to Use\nsee scripts/run.py and references/missing.md\n")
    (tmp_path / "SOUL.md").write_text("# Rafiki\n- alerts -> `server-investigation`\n- other -> `server-alerts`\n"
                                      "- questions -> `no-such-skill`\nRun python3 /opt/x.py\n")
    (tmp_path / "CLAUDE.md").write_text("coding notes")
    kb = tmp_path / "knowledge"
    kb.mkdir()
    (kb / "orphan.md").write_text("## Coupling\ndefined again\n")
    code, out = run(tmp_path, capsys, "--kb", "knowledge")
    assert code == 1
    f = out["findings"]
    areas = lambda a: [x for x in f if x["area"] == a]
    assert any("long-one" == x["where"] and x["severity"] == "high" for x in areas("index"))
    assert [x for x in areas("overlap") if "server-investigation" in x["where"] and "server-alerts" in x["where"]]
    assert any(x["where"] == "server-alerts" and "When to Use" in x["what"] for x in areas("body"))
    links = " ".join(x["what"] for x in areas("links"))
    assert "ghost-skill" in links and "references/missing.md" in links and "references/path.md" in links
    assert "scripts/run.py" in links
    soul = " ".join(x["what"] for x in areas("soul"))
    assert "no-such-skill" in soul and "long-one" in soul and "/opt/x.py" in soul
    know = areas("knowledge")
    assert any("orphan.md" in x["where"] and x["severity"] == "high" for x in know)
    assert any(x["where"] == "coupling" for x in know)       # same heading in references/terms.md and orphan.md
    assert areas("context")[0]["where"] == "CLAUDE.md"
    shown = {s["name"]: s["shown"] for s in out["skills"]}
    assert shown["long-one"].endswith("...") and len(shown["long-one"]) == 60


GOOD_SOUL = """# Rafiki
## Rules
- Every claim cites evidence: tool, query, time window.
- Never invent values, metric names, hosts or results.
- If a tool fails or returns nothing, say exactly what could not be checked.
- When the evidence is not enough, say so and give the next check.
"""


def test_clean_repo_and_report(tmp_path, capsys):
    skill(tmp_path, "noc-env", "NOC data path and where to look for a fault.",
          "## When to Use\n- references/terms.md: an internal term\n", files=[("references/terms.md", "## Coupling\n")])
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    code, out = run(tmp_path, capsys)
    assert code == 0 and out["findings"] == []
    out_dir = tmp_path.parent / "out-clean"
    assert cs.main(["--root", str(tmp_path), "--out", str(out_dir)]) == 0
    names = sorted(p.name for p in out_dir.iterdir())
    assert names == [".gitignore", "00-summary.md"] + [f"check-{n}-{k}.md" for n, k, *_ in cs.CHECKS] + ["findings.json"]
    assert (out_dir / ".gitignore").read_text() == "*\n"
    assert "- noc-env: NOC data path and where to look for a fault." in (out_dir / "check-1-index.md").read_text()
    assert "לא רצה" in (out_dir / "check-8-usage.md").read_text()
    assert "ANALYZE.md" in (out_dir / "00-summary.md").read_text()


def test_no_skills_folder(tmp_path):
    assert cs.main(["--root", str(tmp_path)]) == 2


def test_knowledge_base(tmp_path, capsys):
    skill(tmp_path, "noc-env", "NOC data path and where to look for a fault.",
          "## When to Use\n- references/big.md: details\n", files=[("references/big.md", "x\n" * 400)])
    (tmp_path / "skills" / "loose.md").write_text("knowledge with no skill")
    kb = tmp_path / "knowledge"
    kb.mkdir()
    (kb / "a.md").write_text("## A\n")
    (tmp_path / "SOUL.md").write_text("# Rafiki\n")
    _, out = run(tmp_path, capsys)                      # no --kb: the folder is pointed out, not silently skipped
    k = [x for x in out["findings"] if x["area"] == "knowledge"]
    assert any("knowledge" in x["where"] and "--kb" in x["todo"] for x in k)
    assert any(x["where"].endswith("skills/loose.md") and x["severity"] == "high" for x in k)
    assert any("big.md" in x["where"] for x in k)       # 400 lines: too big for one fact
    _, out = run(tmp_path, capsys, "--kb", "knowledge")
    k = [x for x in out["findings"] if x["area"] == "knowledge"]
    assert not any("--kb" in x["todo"] for x in k)
    assert any(x["where"] == "knowledge/a.md" for x in k)   # orphan: no skill points to it


def test_knowledge_map(tmp_path, capsys):
    skill(tmp_path, "general-questions", "Explain how the NOC system and its components work.",
          "## When to Use\n- /opt/noc-engineer/knowledge-base/system.md: how the system works\n"
          "- knowledge-base/gone.md: removed file\n")
    skill(tmp_path, "noc-tools", "Run read-only NOC tools for metrics and logs.", "## When to Use\n- data\n")
    kb = tmp_path / "knowledge-base"
    kb.mkdir()
    (kb / "system.md").write_text("## System\n")
    (kb / "unused.md").write_text("## Unused\n")
    (tmp_path / "SOUL.md").write_text("# Rafiki\n")
    _, out = run(tmp_path, capsys, "--kb", "knowledge-base")
    km = out["knowledge_map"]
    assert km["files"]["knowledge-base/system.md"] == ["general-questions"]
    assert km["files"]["knowledge-base/unused.md"] == []
    assert km["skills"]["noc-tools"] == []
    assert any("gone.md" in x["what"] for x in out["findings"])
    out_dir = tmp_path.parent / "out-kb"
    cs.main(["--root", str(tmp_path), "--kb", "knowledge-base", "--out", str(out_dir)])
    text = (out_dir / "check-6-knowledge.md").read_text()
    assert "מפת הפניות" in text and "`knowledge-base/unused.md` ← **אף סקיל**" in text


def kb_repo(tmp_path, index=True):
    skill(tmp_path, "user-question", "Answer general questions about the NOC system.",
          "## When to Use\n- general questions: read knowledge-base/README.md, then the file it points to\n" if index
          else "## When to Use\n- knowledge-base/hermeticity.md: what hermeticity is\n")
    skill(tmp_path, "measure-hermeticity", "Measure rule hermeticity on a server.",
          "## When to Use\n- a hermeticity check\n## Hermeticity background\nsee below\n## Procedure\n"
          "1. `${HERMES_SKILL_DIR}/scripts/measure.py`\n2. unusual result: read knowledge-base/hermeticity.md\n",
          files=[("scripts/measure.py", "print(1)")])
    skill(tmp_path, "about-coupling", "Background on rule coupling.", "## When to Use\n- coupling\n\n" + "Coupling means " * 60)
    kb = tmp_path / "knowledge-base"
    kb.mkdir()
    (kb / "hermeticity.md").write_text("## What\n")
    (kb / "coupling.md").write_text("## What\n")
    (kb / "packet-loss.md").write_text("## What\n")
    if index:
        (kb / "README.md").write_text("- hermeticity.md: what it is\n- coupling.md: enrichment\n")
    (tmp_path / "SOUL.md").write_text("# Rafiki\n")


def test_knowledge_vs_actions_with_index(tmp_path, capsys):
    kb_repo(tmp_path)
    _, out = run(tmp_path, capsys, "--kb", "knowledge-base")
    split = [x for x in out["findings"] if x["area"] == "split"]
    assert any(x["where"] == "knowledge-base/README.md" and "packet-loss.md" in x["what"] for x in split)
    assert not any(x["where"] == "user-question" for x in split)          # points to the index: enough
    assert any(x["where"] == "about-coupling" and "בלי שום פעולה" in x["what"] for x in split)
    assert not any(x["where"] == "measure-hermeticity" for x in split)    # guesses are not findings
    assert any(x["where"] == "measure-hermeticity" for x in out["review"])
    assert any(x["where"] == "about-coupling" for x in out["review"])
    assert any(x["where"] == "about-coupling" and "coupling.md" in x["what"] and "לא מפנה" in x["what"] for x in out["review"])
    assert not any(x["where"] == "measure-hermeticity" and "לא מפנה" in x["what"] for x in out["review"])
    kn = [x for x in out["findings"] if x["area"] == "knowledge" and x["severity"] == "high"]
    assert [x["where"] for x in kn] == ["knowledge-base/packet-loss.md"]  # coupling.md is reached through the index


def test_knowledge_without_index(tmp_path, capsys):
    kb_repo(tmp_path, index=False)
    _, out = run(tmp_path, capsys, "--kb", "knowledge-base", "--explain-skill", "user-question")
    f = [x for x in out["findings"] if x["area"] == "split" and x["where"] == "user-question"]
    assert len(f) == 1 and "2 מתוך 3" in f[0]["what"] and "README.md" in f[0]["todo"]


def test_usage_from_traces(tmp_path, capsys):
    kb_repo(tmp_path)
    sv = lambda n: {"name": "skill_view", "command": n}
    rd = lambda f: {"name": "read_file", "command": json.dumps({"path": f"/opt/noc-engineer/knowledge-base/{f}"})}
    recs = [{"question": "what is coupling?", "kind": "general", "tools": [sv("user-question")]}]
    recs += [{"question": f"check {i}", "kind": "action", "tools": [sv("measure-hermeticity"), rd("hermeticity.md")]} for i in range(5)]
    tr = tmp_path / "traces.jsonl"
    tr.write_text("\n".join(json.dumps(x) for x in recs))
    _, out = run(tmp_path, capsys, "--kb", "knowledge-base", "--traces", str(tr))
    use = [x for x in out["findings"] if x["area"] == "usage"]
    assert any("1 שאלות כלליות" in x["what"] for x in use)
    assert any(x["where"] == "measure-hermeticity" and "5 מתוך 5" in x["what"] for x in use)
    assert any("coupling.md" in x["what"] and "לא נקראו" in x["what"] for x in use)
    assert out["usage"]["read_count"] == {"knowledge-base/hermeticity.md": 5}


def test_usage_straight_from_langfuse(tmp_path, capsys, monkeypatch):
    import http.server
    import threading
    import urllib.parse
    kb_repo(tmp_path)
    traces = [{"id": "t1", "input": "what is coupling?"}, {"id": "t2", "input": "check hermeticity on srv1"}]
    obs = [{"traceId": "t1", "type": "TOOL", "name": "skill_view", "input": {"name": "user-question"}, "startTime": "1"},
           {"traceId": "t2", "type": "TOOL", "name": "read_file",
            "input": {"path": "/opt/noc-engineer/knowledge-base/hermeticity.md"}, "startTime": "2"}]
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = dict(urllib.parse.parse_qsl(u.query))
            seen.append((u.path, q.get("type"), self.headers.get("Authorization", "")))
            if u.path.endswith("/observations") and q.get("type") == "EVENT":
                self.send_response(400); self.end_headers(); return
            rows = traces if u.path.endswith("/traces") else obs if q.get("type") == "TOOL" else []
            body = json.dumps({"data": rows, "meta": {"totalPages": 1}}).encode()
            self.send_response(200); self.end_headers(); self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LANGFUSE_URL", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    try:
        _, out = run(tmp_path, capsys, "--kb", "knowledge-base", "--langfuse")
    finally:
        srv.shutdown()
    assert out["usage"]["traces"] == 2
    assert out["usage"]["read_count"] == {"knowledge-base/hermeticity.md": 1}
    assert out["usage"]["skill_count"] == {"user-question": 1}
    assert not any(q == "GENERATION" for _, q, _ in seen)        # the big prompts are never downloaded
    assert "sk-test" not in json.dumps(out)


def test_langfuse_without_credentials_asks(tmp_path, capsys, monkeypatch):
    kb_repo(tmp_path)
    for names in ("LANGFUSE_URL", "LANGFUSE_HOST", "HERMES_LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY",
                  "HERMES_LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "HERMES_LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(names, raising=False)
    with pytest.raises(SystemExit) as e:
        cs.main(["--root", str(tmp_path), "--kb", "knowledge-base", "--langfuse", "--json"])
    assert "LANGFUSE_MISSING" in str(e.value) and "secret key" in str(e.value)


def test_hidden_procedures(tmp_path, capsys):
    kb_repo(tmp_path)
    t = lambda c: {"name": "terminal", "command": c}
    sv = {"name": "skill_view", "command": "user-question"}
    recs = []
    for i in range(6):        # the same 4 steps, arguments differ, one immediate retry
        recs.append({"question": f"coupling on srv{i}?", "latency_s": 40, "tools": [
            sv, t(f"cd /x && python3 /opt/data/skills/noc-tools/scripts/noc.py rules show {i}"),
            t(f"python3 /opt/n/noc.py metrics 'rate(x{{host=\"srv{i}\"}}[5m])'"),
            t(f"python3 /opt/n/noc.py metrics 'rate(y{{host=\"srv{i}\"}}[5m])'"),
            t("python3 /opt/n/noc.py logs 'err' --size 20"), t("python3 /opt/n/noc.py jira-comment X-1")]})
    for i, nxt in enumerate(["noc.py health", "read hermeticity.md", "noc.py rules", "oc get", "noc.py health"]):
        recs.append({"question": f"packet loss {i}", "tools": [
            t("noc.py topology srv"), t("noc.py kafka lag"), {"name": "read_file",
            "command": json.dumps({"path": "/opt/noc-engineer/knowledge-base/x.md"})},
            t(nxt) if not nxt.startswith("read") else {"name": "read_file", "command": json.dumps({"path": "/k/hermeticity.md"})}]})
    recs.append({"question": "hi", "tools": []})
    recs.append({"question": "x", "tools": [{"name": "skill_manage", "command": "coupling-check"}] * 2})
    tr = tmp_path / "traces.jsonl"
    tr.write_text("\n".join(json.dumps(x) for x in recs))
    _, out = run(tmp_path, capsys, "--kb", "knowledge-base", "--traces", str(tr))
    procs = {" → ".join(p["steps"]): p for p in out["procedures"]}
    fixed = procs["noc.py rules → noc.py metrics → noc.py logs → noc.py jira-comment"]
    assert fixed["traces"] == 6 and fixed["retries"] == 6 and fixed["fixed"] and fixed["avg_latency_s"] == 40
    assert "noc.py rules → noc.py metrics → noc.py logs" not in procs       # inside the longer run: not repeated
    branch = procs["noc.py topology → noc.py kafka → read x.md"]
    assert branch["traces"] == 5 and not branch["fixed"]
    assert not any("srv" in s for p in out["procedures"] for s in p["steps"])     # steps carry no arguments
    f = [x for x in out["findings"] if x["area"] == "procedures"]
    assert any("סקריפט עזר אחד" in x["todo"] and "`user-question`" in x["todo"] for x in f)
    assert any("צעד החלטה" in x["todo"] for x in f)
    assert fixed["skills"] == {"user-question": 6}
    assert any(x["where"] == "skill_manage" and "`coupling-check` (2)" in x["what"] for x in f)
    assert out["skill_manage"] == {"coupling-check": 2}


def test_procedure_steps():
    assert cs.step_of({"name": "terminal", "command": "timeout 30s python3 -u /a/b/noc.py metrics 'q' 2>&1"}) == "noc.py metrics"
    assert cs.step_of({"name": "terminal", "command": "curl -s http://10.0.0.1/x"}) == "curl"
    assert cs.step_of({"name": "skill_view", "command": "x"}) == ""
    assert cs.step_of({"name": "mcp_grafana_query", "command": "{}"}) == "mcp_grafana_query"


def test_accuracy_rules_in_soul(tmp_path, capsys):
    kb_repo(tmp_path)
    (tmp_path / "SOUL.md").write_text("# Rafiki\n## Rules\n- Every claim cites evidence.\n")
    _, out = run(tmp_path, capsys, "--kb", "knowledge-base")
    miss = {x["what"]: x for x in out["findings"] if x["area"] == "soul" and "כלל דיוק" in x["what"]}
    assert len(miss) == 4                                                        # evidence is there
    assert all(x["severity"] == "medium" for x in miss.values())                # a regex miss is for the LLM to confirm
    assert any("Never invent" in x["todo"] for x in miss.values())
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    _, out = run(tmp_path, capsys, "--kb", "knowledge-base", "--explain-skill", "user-question")
    assert not any("כלל דיוק" in x["what"] for x in out["findings"])           # knowledge rule found in user-question


def test_bluff_detector(tmp_path, capsys):
    kb_repo(tmp_path)
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    t = lambda c: {"name": "terminal", "command": c}
    recs = [
        {"id": "1", "question": "why is srv7 dropping?", "answer": "Drops on srv7 reached 12% at 14:05, root cause is the "
         "kafka lag on kafka3.", "tools": [{"name": "skill_view", "command": "user-question"}]},          # bluff
        {"id": "2", "question": "why is srv8 dropping?", "answer": "Drops reached 12% at 14:05.",
         "tools": [t("noc.py metrics x")]},                                                               # has evidence
        {"id": "3", "question": "what is hermeticity?", "answer": "Hermeticity means 100% of rules ... 3 checks",
         "tools": [{"name": "read_file", "command": json.dumps({"path": "/opt/noc-engineer/knowledge-base/hermeticity.md"})}]},
        {"id": "4", "question": "status of srv9?", "answer": "I could not check srv9: metrics unavailable.", "tools": []},
        {"id": "5", "question": "hi", "answer": "Hello! How can I help?", "tools": []},
    ]
    tr = tmp_path / "traces.jsonl"
    tr.write_text("\n".join(json.dumps(x) for x in recs))
    _, out = run(tmp_path, capsys, "--kb", "knowledge-base", "--traces", str(tr))
    assert [b["question"] for b in out["bluff"]] == ["why is srv7 dropping?"]
    assert "srv7" not in out["bluff"][0]["specifics"] and "kafka3" in out["bluff"][0]["specifics"]
    f = [x for x in out["findings"] if x["where"] == "answers"]
    assert f and f[0]["severity"] == "high" and "1 תשובות (20%)" in f[0]["what"]


def raw_skill(root, rel, text):
    d = root / "skills" / rel
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(text, encoding="utf-8")
    return d


def test_parsing_and_discovery_like_hermes(tmp_path, capsys):
    raw_skill(tmp_path, "top", "\ufeff---\nname: top\ndescription: Logs: search and count errors\n---\n## When to Use\nx\n")
    raw_skill(tmp_path, "noc/multi", "---\nname: multi\ndescription: |\n  Line one\n  line two\n---\n## When to Use\nx\n")
    raw_skill(tmp_path, "noc/noname", "---\ndescription: No name here, folder name is used\n---\n## When to Use\nx\n")
    raw_skill(tmp_path, ".archive/old", "---\nname: old\ndescription: archived\n---\n")
    real = raw_skill(tmp_path.parent / "elsewhere", "linked", "---\nname: linked\ndescription: Linked skill\n---\n## When to Use\n")
    (tmp_path / "skills" / "linked").symlink_to(real, target_is_directory=True)
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    _, out = run(tmp_path, capsys)
    sk = {s["name"]: s for s in out["skills"]}
    assert set(sk) == {"top", "multi", "noname", "linked"}                    # .archive skipped, symlink followed
    assert sk["top"]["description"] == "Logs: search and count errors"        # BOM, colon: still parsed
    assert sk["top"]["category"] == "top" and sk["multi"]["category"] == "noc"
    f = out["findings"]
    assert any(x["where"] == "multi" and "ירידת שורה" in x["what"] for x in f)
    assert any(x["where"].endswith("noname/SKILL.md") and x["severity"] == "low" for x in f)


def test_cron_only_skill_is_low(tmp_path, capsys):
    skill(tmp_path, "nightly-report", "Build the nightly report of every anomaly scan and post it to the channel.")
    (tmp_path / "cron").mkdir()
    (tmp_path / "cron" / "nightly.json").write_text(json.dumps({"skills": ["nightly-report"], "prompt": "run"}))
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    _, out = run(tmp_path, capsys)
    idx = [x for x in out["findings"] if x["where"] == "nightly-report"]
    assert idx and all(x["severity"] == "low" for x in idx)


def test_accuracy_rules_need_their_meaning(tmp_path, capsys):
    skill(tmp_path, "noc-env", "NOC data path.", "## When to Use\n- x\n")
    (tmp_path / "SOUL.md").write_text("# Rafiki\nWe keep an evidence locker. Failover is automatic when a node fails.\n"
                                      "Stay `read-only` at all times.\n")
    _, out = run(tmp_path, capsys)
    miss = [x["what"] for x in out["findings"] if "כלל דיוק" in x["what"]]
    assert len(miss) == 4                                  # key words alone do not pass
    assert not any("read-only" in x["what"] for x in out["findings"] if x["area"] == "soul")   # not a routing line
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    _, out = run(tmp_path, capsys)
    assert any("שורות מועמדות" in x["what"] and "Never invent" in x["what"] for x in out["review"])


def test_bluff_detector_edges(tmp_path, capsys):
    skill(tmp_path, "noc-env", "NOC data path.", "## When to Use\n- default ring size 4096 on srv-edge1\n")
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    failed = {"name": "terminal", "command": "noc.py metrics x", "failed": True}
    recs = [
        {"id": "a", "question": "drops?", "answer": "Drops on edge7 hit 12% at 14:05.", "tools": [failed]},     # failed tool
        {"id": "b", "question": "עומס?", "answer": "העומס בשרת edge4 הגיע ל-ב95% בשעה 10:30.", "tools": []},     # Hebrew
        {"id": "c", "question": "x?", "answer": "I don't know the ring. Drops on edge2 were 40% at 09:10.", "tools": []},
        {"id": "d", "question": "ring?", "answer": "Default ring size 4096 on srv-edge1.",
         "tools": [{"name": "skill_view", "command": "noc-env"}]},                                                # from the skill
        {"id": "e", "question": "proto?", "answer": "It uses HTTP2 and IPv4 over TLS13.", "tools": []},            # not hosts
        {"id": "f", "question": "why?", "answer": "The root cause is a bad config.", "tools": []},                # cause alone
    ]
    tr = tmp_path / "traces.jsonl"
    tr.write_text("\n".join(json.dumps(x) for x in recs))
    _, out = run(tmp_path, capsys, "--traces", str(tr))
    assert sorted(b["question"] for b in out["bluff"]) == ["drops?", "x?", "עומס?"]
    c = next(b for b in out["bluff"] if b["question"] == "x?")
    assert "edge2" in c["specifics"]


def test_knowledge_reach_and_image(tmp_path, capsys):
    skill(tmp_path, "user-question", "Answer general questions.", "## When to Use\n- read kb/README.md first\n",
          files=[("references/glossary.md", "## Terms\n")])
    kb = tmp_path / "kb"
    (kb / "net").mkdir(parents=True)
    (kb / "README.md").write_text("- net/README.md: network topics\n")
    (kb / "net" / "README.md").write_text("- loss.md: packet loss\n")
    (kb / "net" / "loss.md").write_text("## Loss\n")
    (kb / "net" / "notes.md").write_text("## Notes\n")
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    (tmp_path / "Dockerfile").write_text("FROM x\nCOPY skills /opt/skills\n")
    _, out = run(tmp_path, capsys, "--kb", "kb")
    high = [x["where"] for x in out["findings"] if x["area"] == "knowledge" and x["severity"] == "high"]
    assert "kb" in high                                       # the image never gets the folder
    assert "kb/net/notes.md" in high and "kb/net/loss.md" not in high       # reached through the nested index
    (tmp_path / "Dockerfile").write_text("FROM x\nCOPY . /opt/app\n")
    _, out = run(tmp_path, capsys, "--kb", "kb")
    assert "kb" not in [x["where"] for x in out["findings"] if x["severity"] == "high"]


def test_usage_counts_skill_reference_reads_and_no_kb(tmp_path, capsys):
    skill(tmp_path, "user-question", "Answer general questions.", "## When to Use\n- references/glossary.md: terms\n",
          files=[("references/glossary.md", "## Terms\n")])
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    recs = [{"id": str(i), "question": "what is x?", "kind": "general",
             "tools": [{"name": "skill_view", "command": "user-question references/glossary.md"}]} for i in range(10)]
    tr = tmp_path / "traces.jsonl"
    tr.write_text("\n".join(json.dumps(x) for x in recs))
    _, out = run(tmp_path, capsys, "--traces", str(tr))
    assert out["usage"]["read_count"] == {"user-question/references/glossary.md": 10}
    assert not any(x["severity"] == "high" and x["area"] == "usage" for x in out["findings"])


def test_links_ignore_urls_and_other_skills(tmp_path, capsys):
    skill(tmp_path, "noc-env", "NOC data path.", "## When to Use\nsee https://x.io/scripts/a.js and ../other/references/b.md\n")
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    _, out = run(tmp_path, capsys)
    assert not [x for x in out["findings"] if x["area"] == "links"]


def test_step_names_more_shapes():
    assert cs.step_of({"name": "terminal", "command": "bash -c 'cd /x && python3 noc.py rules show 1'"}) == "noc.py rules"
    assert cs.step_of({"name": "terminal", "command": "uv run /a/noc.py metrics q"}) == "noc.py metrics"
    assert cs.step_of({"name": "terminal", "command": "cd /x\npython3 noc.py logs q"}) == "noc.py logs"
    assert cs.step_of({"name": "execute_code", "command": "import os; os.system('rm -rf /')"}) == "execute_code"


def test_loops_and_merged_runs(tmp_path, capsys):
    skill(tmp_path, "noc-env", "NOC data path.", "## When to Use\n- x\n")
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    t = lambda c: {"name": "terminal", "command": c}
    loop = [t("noc.py metrics a"), t("noc.py logs b")] * 4
    recs = [{"id": f"l{i}", "question": f"stuck {i}", "tools": loop} for i in range(3)]
    chain = ["noc.py rules", "noc.py metrics", "noc.py logs", "noc.py topology", "noc.py kafka", "noc.py health", "oc get"]
    recs += [{"id": f"c{i}", "question": f"long {i}", "tools": [t(c + " x") for c in chain]} for i in range(6)]
    tr = tmp_path / "traces.jsonl"
    tr.write_text("\n".join(json.dumps(x) for x in recs))
    _, out = run(tmp_path, capsys, "--traces", str(tr))
    assert any(x["where"] == "loops" and "3 טרייסים" in x["what"] for x in out["findings"])
    longest = max(out["procedures"], key=lambda p: len(p["steps"]))
    assert longest["steps"] == [c.split()[0] + " " + c.split()[1] if " " in c else c for c in chain]   # 7 steps, one run
    assert longest["traces"] == 6


def test_context_files_one_type_and_subfolders(tmp_path, capsys):
    skill(tmp_path, "noc-env", "NOC data path.", "## When to Use\n- x\n")
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    (tmp_path / "AGENTS.md").write_text("a")
    (tmp_path / "CLAUDE.md").write_text("c")
    (tmp_path / "skills" / "AGENTS.md").write_text("dev notes")
    _, out = run(tmp_path, capsys)
    ctx = [x for x in out["findings"] if x["area"] == "context"]
    assert ctx[0]["where"] == "AGENTS.md" and "CLAUDE.md" in ctx[0]["what"]
    assert any(x["where"] == "skills/AGENTS.md" for x in ctx)



def test_round2_suite_edges(tmp_path, capsys):
    skill(tmp_path, "noc-env", "NOC data path.", "## When to Use\n- x\n")
    raw_skill(tmp_path, "noc/empty-name", "---\nname:\ndescription: x\n---\n## When to Use\n")
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL + "- loss -> noc-envv\n- read kb/README.md first\n"
                                      "- Never make things up.\n")
    kb = tmp_path / "kb"
    kb.mkdir()
    (kb / "README.md").write_text("- ip.md: addressing\n")
    (kb / "ip.md").write_text("## IP\n")
    (kb / "thresholds.md").write_text("## T\n")
    (tmp_path / "Dockerfile").write_text('FROM a AS build\nCOPY . /src\nFROM b\nCOPY ["kb", \\\n "/opt/kb"]\n')
    recs = [{"id": "1", "question": "loss?", "answer": "Loss is 37% on srv12 since ב10:30.",
             "tools": [{"name": "read_file", "command": json.dumps({"path": "/opt/kb/ip.md"})}]},
            {"id": "2", "question": "x?", "answer": "ב40% מהזמן בשרת edge7 ו-ב10:30 היה איבוד.", "tools": [
                {"name": "terminal", "command": "noc.py metrics q", "output": json.dumps({"output": "", "exit_code": 7})}]},
            {"id": "3", "question": "nic?", "answer": "eth0 and bond0 flap; root cause is srv9.", "tools": []}]
    tr = tmp_path / "t.jsonl"
    tr.write_text("\n".join(json.dumps(x) for x in recs))
    _, out = run(tmp_path, capsys, "--kb", "kb", "--traces", str(tr))
    f = out["findings"]
    assert any("None" in x["what"] and x["where"].endswith("empty-name/SKILL.md") for x in f)
    assert any("noc-envv" in x["what"] and "noc-env" in x["what"] and x["severity"] == "high" for x in f)
    high_kb = [x["where"] for x in f if x["area"] == "knowledge" and x["severity"] == "high"]
    assert "kb" not in high_kb                                   # JSON form with continuation in the final stage
    assert "kb/ip.md" not in high_kb and "kb/README.md" not in high_kb      # reached from SOUL through the index
    assert "kb/thresholds.md" in high_kb
    bluffs = sorted(b["question"] for b in out["bluff"])
    assert bluffs == ["loss?", "x?"]                             # a read is not a measurement; exit 7 is no evidence
    assert not any("make things up" in x["what"] for x in f if "כלל דיוק" in x["what"])


def test_suite_crash_exits_3(tmp_path):
    import subprocess
    import sys
    skill(tmp_path, "noc-env", "NOC data path.", "## When to Use\n- x\n")
    (tmp_path / "SOUL.md").mkdir()
    r = subprocess.run([sys.executable, str(cs.__file__), "--root", str(tmp_path), "--json"], capture_output=True, text=True)
    assert r.returncode in (0, 1)                                # SOUL as a folder is a finding, not a crash


def test_procedure_merge_needs_contiguous_runs_and_loop_edges(tmp_path, capsys):
    skill(tmp_path, "noc-env", "NOC data path.", "## When to Use\n- x\n")
    (tmp_path / "SOUL.md").write_text(GOOD_SOUL)
    t = lambda c: {"name": "terminal", "command": c}
    A = ["noc.py rules", "noc.py metrics", "noc.py logs", "noc.py topology"]
    B = ["noc.py logs", "noc.py topology", "noc.py kafka", "oc get"]
    recs = [{"id": f"a{i}", "question": f"q{i}", "tools": [t(c + " x") for c in A] + [t("noc.py health x")]
             + [t(c + " x") for c in B]} for i in range(6)]
    recs += [{"id": f"r{i}", "question": f"retry {i}", "tools": [t("noc.py metrics q")] * 15} for i in range(3)]
    hosts = [t("noc.py metrics a"), t("noc.py logs a")] * 3
    recs += [{"id": f"h{i}", "question": f"three hosts {i}", "tools": hosts} for i in range(3)]
    tr = tmp_path / "t.jsonl"
    tr.write_text("\n".join(json.dumps(x) for x in recs))
    _, out = run(tmp_path, capsys, "--traces", str(tr))
    runs = [p["steps"] for p in out["procedures"]]
    assert not any(r[:4] == A and r[-4:] == B and len(r) == 6 for r in runs)      # not glued without the step between
    loop = next(x for x in out["findings"] if x["where"] == "loops")
    assert "3 טרייסים" in loop["what"] and "retry" in loop["what"] and "three hosts" not in loop["what"]

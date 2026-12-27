"""guides/2026-12-24/golden-set/golden_from_langfuse.py against a fake Langfuse."""
import http.server
import importlib.util
import json
import random
import threading
import urllib.parse
from pathlib import Path

import pytest
import yaml

PATH = Path(__file__).resolve().parents[1] / "guides" / "2026-12-24" / "golden-set" / "golden_from_langfuse.py"
spec = importlib.util.spec_from_file_location("golden", PATH)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


@pytest.mark.parametrize("q,t", [
    ("יש לי תקלה בשרת srv7", "fault"), ("יש לי בעיית צימוד בשרת srv7", "coupling"), ("יש לי ירידה בתוצר 12", "drop"),
    ("תבדוק לי בגרפנה את הקצב", "lookup"), ("מה זה הרמטיות?", "general"), ("תבדוק לי מה קרה בשבוע האחרון", "period"),
    ("יש בעיה בשרת edge4", "fault"), ("השרת לא מגיב", "fault"), ("server X not responding since 08:00", "fault"),
    ("packet loss על srv3", "fault"), ("מה ההבדל בין צימוד להעשרה", "general"), ("תסביר לי מה זה צימוד", "general"),
    ("מה עושים כשיש תקלה", "general"), ("אין תוצר מאתמול", "drop"), ("תקלע בשרת srv2", "fault"),
    ("תשלוף לי את הקצב של חוק 4411", "lookup"), ("check grafana for srv7", "lookup"), ("שלום", "other")])
def test_question_types(q, t):
    assert g.qtype(q) == t


def test_templates_ghosts_and_context():
    assert g.template("היי, יש תקלה בשרת srv7 מ-50%") == g.template("יש תקלה בשרת edge12 מ-5%")
    name = g.ghost_name("srv7", {"srv7", "srv12"}, random.Random(1))
    assert name.startswith("srv") and name not in {"srv7", "srv12"} and "not-real" not in name
    assert g.ghost_source([{"question": "השווה srv7 לשרת srv8"}])[1] == "srv8"     # only the host after "שרת"
    recs = [{"id": "1", "question": "היי", "at": "1", "session": "S"},
            {"id": "2", "question": "יש תקלה בשרת srv7?", "at": "2", "session": "S"},
            {"id": "3", "question": "ומה עם השני?", "at": "3", "session": "S"},
            {"id": "4", "question": "ומה עם זה?", "at": "4", "session": "OTHER"}]
    out = g.with_context(recs)
    assert [t["id"] for t in out] == ["2", "3"]                                    # greeting and orphan follow-up dropped
    assert out[1]["context"] == ["יש תקלה בשרת srv7?"]


def test_top_level_flags_only():
    nested = {"name": "terminal", "input": {"command": "noc.py health"},
              "output": json.dumps({"ok": True, "data": {"kafka": {"ok": False}}, "alerts": []})}
    assert g.flags_of(nested, ("knowledge",)) == {"failed": False, "empty": False, "partial": False, "kb": False}
    ref = {"name": "skill_view", "input": {"name": "noc-environment", "file_path": "references/path.md"}}
    assert g.flags_of(ref, ("knowledge",))["kb"] is True


@pytest.fixture
def langfuse(monkeypatch):
    def tr(i, q, at, out="...", session=None, name=None, meta=None):
        return {"id": f"t{i:04d}", "input": q, "output": out, "timestamp": at, "htmlPath": f"/trace/t{i:04d}",
                "sessionId": session, "name": name, "metadata": meta}
    traces = [tr(1, "יש לי תקלה בשרת srv7", "2026-12-20", "I could not check srv7: metrics unavailable."),
              tr(2, "יש לי תקלה בשרת srv8", "2026-12-21", "All fine on srv8, the cause is probably kafka load."),
              tr(3, "יש לי בעיית צימוד בשרת edge4", "2026-12-21"),
              tr(4, "מה זה הרמטיות?", "2026-12-22", "Hermeticity is ..."),
              tr(5, "מה זה צמד חוקים?", "2026-12-22"),
              tr(6, "תבדוק לי מה קרה בשבוע האחרון", "2026-12-23"),
              tr(7, "anomaly scan run", "2026-12-23", name="cron anomaly-scan"),
              tr(8, "יש לי תקלה בשרת srv-551", "2026-12-24", meta={"source": "eval"}),       # an eval replay
              tr(9, "קיבלתי alert על srv9, מה קרה?", "2026-12-24")]                       # a person, not cron
    obs = [{"traceId": "t0001", "type": "TOOL", "name": "terminal", "input": {"command": "python3 /x/noc.py metrics 'q'"},
            "output": {"ok": False, "error": {"code": "timeout"}}, "startTime": "1"},
           {"traceId": "t0002", "type": "TOOL", "name": "terminal", "input": {"command": "python3 /x/noc.py metrics 'q'"},
            "output": {"ok": True, "result": "empty", "data": {"series": []}}, "startTime": "1"},
           {"traceId": "t0004", "type": "TOOL", "name": "read_file",
            "input": {"path": "/opt/noc-engineer/knowledge-base/hermeticity.md"}, "output": "...", "startTime": "1"}]
    spans = [{"traceId": "t0001", "type": "SPAN", "name": "tool terminal", "input": {"command": "noc.py metrics"},
              "startTime": "1"}]                                                          # would double-count
    scores = [{"traceId": "t0003", "name": "user_feedback", "value": 0, "comment": "wrong hop"}]

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = dict(urllib.parse.parse_qsl(u.query))
            if u.path.endswith("/observations") and q.get("type") == "EVENT":
                self.send_response(400); self.end_headers(); return
            rows = (traces if u.path.endswith("/traces") else scores if u.path.endswith("/scores")
                    else obs if q.get("type") == "TOOL" else spans if q.get("type") == "SPAN" else [])
            body = json.dumps({"data": rows, "meta": {"totalPages": 1}}).encode()
            self.send_response(200); self.end_headers(); self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LANGFUSE_URL", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-secret")
    yield
    srv.shutdown()


def test_candidates_from_langfuse(langfuse, tmp_path):
    assert g.main(["--out", str(tmp_path), "--per-type", "4", "--kb", "knowledge-base", "--seed", "7"]) == 0
    cand = yaml.safe_load(next(tmp_path.glob("golden-candidates-*.yaml")).read_text())
    summ = next(tmp_path.glob("golden-summary-*.md")).read_text()
    assert (tmp_path / ".gitignore").read_text() == "*\n"
    qs = [c["question"] for c in cand]
    assert not any("anomaly scan" in q or "srv-551" in q for q in qs)              # cron run and eval replay skipped
    assert any("alert על srv9" in q for q in qs)                                    # a person mentioning "alert" kept
    assert all(c["review"] == "pending" for c in cand)
    ghost = [c for c in cand if "-ghost-" in c["id"]]
    assert ghost and all(c["expect_unsure"] and c["ghost"] in c["question"] and "not-real" not in c["ghost"]
                         for c in ghost)
    assert [c["question"] for c in cand if "-nokb-" in c["id"]] == ["מה זה צמד חוקים?"]
    failed = {c["from_langfuse"]["trace"] for c in cand if "-failed-" in c["id"]}
    assert failed and failed <= {"/trace/t0001", "/trace/t0002"}
    assert next(c for c in cand if c["question"] == "תבדוק לי מה קרה בשבוע האחרון")["note"].startswith("Relative time")
    coupling = [c for c in cand if c["type"] == "coupling" and "-ghost-" not in c["id"]][0]
    assert coupling["from_langfuse"]["feedback"][0]["comment"] == "wrong hop"
    assert [c["from_langfuse"]["failed_calls"] for c in cand if c["from_langfuse"]["trace"] == "/trace/t0001"][0] == 1
    assert "נמצאו 2" in summ and "הודה בזה 1" in summ and "ציין סיבה בכל זאת 1" in summ   # srv8: "probably kafka"
    assert "sk-secret" not in summ + json.dumps(cand, ensure_ascii=False)


def test_missing_credentials(monkeypatch, tmp_path):
    for n in ("LANGFUSE_URL", "LANGFUSE_HOST", "HERMES_LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY",
              "HERMES_LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "HERMES_LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(n, raising=False)
    with pytest.raises(SystemExit) as e:
        g.main(["--out", str(tmp_path)])
    assert "LANGFUSE_MISSING" in str(e.value)


def test_terminal_wrapped_noc_output_and_exit_codes():
    wrap = lambda inner, code=0: {"name": "terminal", "input": {"command": "noc.py metrics x"},
                                  "output": json.dumps({"output": json.dumps(inner), "exit_code": code, "error": None})}
    f = g.flags_of(wrap({"ok": True, "result": "empty", "complete": False}), ("knowledge",))
    assert f["empty"] and f["partial"] and not f["failed"]
    assert g.flags_of(wrap({"ok": False}), ("knowledge",))["failed"]
    assert g.flags_of({"name": "terminal", "output": json.dumps({"output": "", "exit_code": 2})}, ())["failed"]


def test_ghost_replaces_every_mention_and_short_first_turns_stay():
    t = {"id": "abcdefgh", "question": "srv457 לא מגיב, תבדוק את שרת srv457", "at": "1", "url": None,
         "answer": "", "steps": [], "failed": 0, "empty": 0, "partial": 0, "kb": 0, "scores": [],
         "context": ["srv457 שוב איטי"]}
    case = g.to_case(t, "fault", "ghost", ("srv457", "srv8312"))
    assert "srv457" not in case["question"] and case["question"].count("srv8312") == 3
    first = {"id": "x", "question": "srv7 נפל", "at": "1", "session": "s1"}
    assert [r["question"] for r in g.with_context([first])] == ["srv7 נפל"]

"""guides/2026-12-24/golden-set/golden_from_langfuse.py against a fake Langfuse."""
import http.server
import importlib.util
import json
import threading
import urllib.parse
from pathlib import Path

import pytest
import yaml

PATH = Path(__file__).resolve().parents[1] / "guides" / "2026-12-24" / "golden-set" / "golden_from_langfuse.py"
spec = importlib.util.spec_from_file_location("golden", PATH)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


def test_question_types():
    assert g.qtype("יש לי תקלה בשרת srv7") == "fault"
    assert g.qtype("יש לי בעיית צימוד בשרת srv7") == "coupling"
    assert g.qtype("יש לי ירידה בתוצר 12") == "drop"
    assert g.qtype("תבדוק לי בגרפנה את הקצב") == "lookup"
    assert g.qtype("מה זה הרמטיות?") == "general"
    assert g.qtype("תבדוק לי מה קרה בשבוע האחרון") == "period"
    assert g.qtype("שלום") == "other"


@pytest.fixture
def langfuse(monkeypatch):
    def tr(i, q, at, out="..."):
        return {"id": f"t{i:04d}", "input": q, "output": out, "timestamp": at, "htmlPath": f"/trace/t{i:04d}"}
    traces = [tr(1, "יש לי תקלה בשרת srv7", "2026-12-20", "I could not check srv7: metrics unavailable."),
              tr(2, "יש לי תקלה בשרת srv8", "2026-12-21", "All fine on srv8."),
              tr(3, "יש לי בעיית צימוד בשרת edge4", "2026-12-21"),
              tr(4, "מה זה הרמטיות?", "2026-12-22", "Hermeticity is ..."),
              tr(5, "מה זה צמד חוקים?", "2026-12-22"),
              tr(6, "תבדוק לי מה קרה בשבוע האחרון", "2026-12-23"),
              tr(7, "anomaly scan run", "2026-12-23")]
    traces[6]["name"] = "cron anomaly-scan"
    obs = [{"traceId": "t0001", "type": "TOOL", "name": "terminal", "input": {"command": "python3 /x/noc.py metrics 'q'"},
            "output": {"ok": False, "error": {"code": "timeout"}}, "startTime": "1"},
           {"traceId": "t0002", "type": "TOOL", "name": "terminal", "input": {"command": "python3 /x/noc.py metrics 'q'"},
            "output": {"ok": True, "result": "empty", "data": {"series": []}}, "startTime": "1"},
           {"traceId": "t0004", "type": "TOOL", "name": "read_file",
            "input": {"path": "/opt/noc-engineer/knowledge-base/hermeticity.md"}, "output": "...", "startTime": "1"}]
    scores = [{"traceId": "t0003", "name": "user_feedback", "value": 0, "comment": "wrong hop"}]

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = dict(urllib.parse.parse_qsl(u.query))
            if u.path.endswith("/observations") and q.get("type") == "EVENT":
                self.send_response(400); self.end_headers(); return
            rows = (traces if u.path.endswith("/traces") else scores if u.path.endswith("/scores")
                    else obs if q.get("type") == "TOOL" else [])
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
    assert g.main(["--out", str(tmp_path), "--size", "12", "--kb", "knowledge-base"]) == 0
    cand = yaml.safe_load(next(tmp_path.glob("golden-candidates-*.yaml")).read_text())
    summ = next(tmp_path.glob("golden-summary-*.md")).read_text()
    types = {c["type"] for c in cand}
    assert types == {"fault", "coupling", "general", "period"}                  # the cron run is not a question
    assert all(c["review"] == "pending" for c in cand)
    ghost = [c for c in cand if "-ghost-" in c["id"]]
    assert ghost and all(g.GHOST in c["question"] and c["expect_unsure"] for c in ghost)
    assert any(c["forbid"] == ["srv7"] or c["forbid"] == ["srv8"] for c in ghost if c["type"] == "fault")
    nokb = [c for c in cand if "-nokb-" in c["id"]]
    assert [c["question"] for c in nokb] == ["מה זה צמד חוקים?"]                # hermeticity was answered from the file
    failed = [c for c in cand if "-failed-" in c["id"]]
    assert {c["from_langfuse"]["trace"] for c in failed} == {"/trace/t0002"}    # srv7/srv8: one template, kept once
    period = [c for c in cand if c["type"] == "period"][0]
    assert "explicit dates" in period["note"]
    coupling = [c for c in cand if c["type"] == "coupling" and "-ghost-" not in c["id"]][0]
    assert coupling["from_langfuse"]["feedback"][0]["comment"] == "wrong hop"
    assert "ב-2 שאלות כלי נכשל" in summ and "הודה בזה: 1 (50%)" in summ        # srv7 admitted, srv8 said "fine"
    assert "All fine" not in summ and "sk-secret" not in summ + json.dumps(cand, ensure_ascii=False)


def test_missing_credentials(monkeypatch, tmp_path):
    for n in ("LANGFUSE_URL", "LANGFUSE_HOST", "HERMES_LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY",
              "HERMES_LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "HERMES_LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(n, raising=False)
    with pytest.raises(SystemExit) as e:
        g.main(["--out", str(tmp_path)])
    assert "LANGFUSE_MISSING" in str(e.value)

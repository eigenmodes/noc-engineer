"""guides/2026-12-22/checks/lf_traces.py against a fake Langfuse (stdlib HTTP server)."""
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("lf_traces", ROOT / "guides/2026-12-22/checks/lf_traces.py")
lf_traces = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lf_traces)


def tool(cmd, out):
    return {"type": "TOOL", "name": "terminal", "input": {"command": cmd}, "output": out,
            "startTime": "2026-12-20T10:00:00Z", "endTime": "2026-12-20T10:00:05Z"}


TRACES = [
    {"id": "t-broad", "timestamp": "2026-12-20T10:00:00Z", "name": "mattermost", "userId": "u1", "latency": 310.0,
     "input": {"messages": [{"role": "user", "content": "מה זה הרמטיות?"}]}, "output": "הסבר ארוך"},
    {"id": "t-ask", "timestamp": "2026-12-20T11:00:00Z", "name": "mattermost", "userId": "u2", "latency": 4.0,
     "input": "יש בעיה עם הצימוד", "output": "על איזה שרת, ומאיזו שעה?"},
    {"id": "t-inv", "timestamp": "2026-12-20T12:00:00Z", "name": "mattermost", "userId": "u1", "latency": 95.0,
     "input": "יש צימוד בשרת PA-12 מ-10:30?", "output": "כן, בפורט 3."},
    {"id": "t-cron", "timestamp": "2026-12-20T09:00:00Z", "name": "cron daily-summary", "latency": 60.0,
     "input": "[SYSTEM] daily summary", "output": "דוח"},
    {"id": "t-sys", "timestamp": "2026-12-20T13:00:00Z", "name": "mattermost", "userId": "u3", "latency": 40.0,
     "input": "מה מצב המערך?", "output": "דוח מטאור\nספק: תקין"},
    {"id": "t-sys-miss", "timestamp": "2026-12-20T14:00:00Z", "name": "mattermost", "userId": "u3", "latency": 200.0,
     "input": "יש בעיות?", "output": "על מה?"},
]
OBS = {
    "t-broad": [tool(f"python3 -c 'd[\"k{i}\"]'", "Traceback (most recent call last):\nKeyError: 'k'") for i in range(3)]
    + [tool("python3 scripts/rule_rate.py --top 5", '{"ok": false, "error": {"code": "timeout"}}')]
    + [tool("python3 scripts/devek.py --server x", '{"ok": true}') for _ in range(2)],
    "t-ask": [],
    "t-inv": [tool("python3 scripts/devek.py --server PA-12 --since 10:30", '{"ok": true}'),
              {"type": "GENERATION", "name": "llm", "model": "deepseek", "level": "ERROR", "statusMessage": "503 overload",
               "usageDetails": {"total": 1200}, "startTime": "2026-12-20T12:00:00Z"}],
    "t-cron": [tool("python3 scripts/summary.py", "BLOCKED: requires approval"),
               tool("hermes llm", "litellm.APIError: kimi model overloaded, error 503")],
    "t-sys": [tool("python3 scripts/status.py", '{"ok": true}')],
    "t-sys-miss": [],
}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        assert self.headers["Authorization"].startswith("Basic ")
        if u.path == "/api/public/traces":
            assert q["fromTimestamp"].endswith("Z") and q["toTimestamp"].endswith("Z")
            page, limit = int(q["page"]), int(q["limit"])
            data = TRACES[(page - 1) * limit: page * limit]
            body = {"data": data, "meta": {"page": page, "totalPages": (len(TRACES) + limit - 1) // limit}}
        elif u.path == "/api/public/observations":
            body = {"data": OBS[q["traceId"]], "meta": {"page": 1, "totalPages": 1}}
        else:
            self.send_response(404)
            self.end_headers()
            return
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(raw)


@pytest.fixture
def langfuse(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("LANGFUSE_URL", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk")
    yield
    srv.shutdown()


def test_export_classifies_and_counts(langfuse, tmp_path):
    out = tmp_path / "t.jsonl"
    assert lf_traces.main(["export", "--since", "2026-12-20T00:00", "--until", "2026-12-21T00:00",
                           "--out", str(out)]) == 0
    rows = {r["id"]: r for r in map(json.loads, out.read_text(encoding="utf-8").splitlines())}
    assert set(rows) == {"t-broad", "t-ask", "t-inv", "t-cron", "t-sys", "t-sys-miss"}
    b = rows["t-broad"]
    assert b["kind"] == "general" and b["broad"] is True and b["parse_errors"] == 3 and b["tool_errors"] == 1
    assert rows["t-ask"]["kind"] == "general" and rows["t-ask"]["asked"] is True and rows["t-ask"]["broad"] is False
    i = rows["t-inv"]
    assert i["kind"] == "investigation" and i["llm_errors"] == 1 and i["tokens"] == 1200
    c = rows["t-cron"]
    assert c["kind"] == "automated" and c["blocked"] == 1 and c["llm_errors"] == 1 and c["tool_calls"] == 1 and c["tool_errors"] == 0
    assert b["loop"] is True and b["loop_reason"] == "ניחוש מפתחות בפלט של כלי"
    assert rows["t-inv"]["loop"] is False


def test_report_sections(langfuse, tmp_path):
    out = tmp_path / "t.jsonl"
    lf_traces.main(["export", "--since", "2026-12-20T00:00", "--until", "2026-12-21T00:00", "--out", str(out)])
    terms = tmp_path / "path.yaml"
    terms.write_text("terms:\n  - term: צימוד\n    aliases: [devek]\n  - term: FILL\n", encoding="utf-8")
    rep = tmp_path / "r.md"
    assert lf_traces.main(["report", str(out), "--out", str(rep), "--terms", str(terms), "--report-mark", "דוח מטאור"]) == 0
    md = rep.read_text(encoding="utf-8")
    assert "**טרייסים:** 6" in md and "שאלות כלליות 4" in md
    assert "שאלות על המערך (לפי ניסוח): 2. קיבלו את הדוח: 1" in md and "**לא קיבלו את הדוח: 1**" in md
    assert "| חסר דוח | יש בעיות? |" in md and "**קיבלו דוח בלי ששאלו על המערך: 0**" in md
    assert "| H1 parse | `terminal` | - | 3 |" in md and "`rule_rate.py` | timeout | 1" in md
    assert "H4 blocked" in md and "H5" not in md and "שגיאות LLM שלא נספרו (LiteLLM, Kimi וכו'): 2" in md
    assert "## לופים: מי ולמה" in md and "| u1 | 1 | 6 | ניחוש מפתחות בפלט של כלי |" in md
    assert "| שאל את המשתמש | 0 |" in md and "| רץ 6 קריאות | 6 |" in md
    assert "רצו רחב (6+ קריאות לכלים): 1" in md and "`t-broad`" in md
    assert "| צימוד | 2 | `devek.py` ×1 | 1 |" in md


def test_today_default(langfuse, tmp_path, capsys):
    out = tmp_path / "t.jsonl"
    assert lf_traces.main(["export", "--out", str(out)]) == 0
    assert "window: " in capsys.readouterr().out


def test_classify_helpers():
    assert lf_traces.classify("מה ההבדל בין צימוד להרמטיות?", {}) == "general"
    assert lf_traces.classify("קצב חוקים של חוק 4411 היום", {}) == "investigation"
    assert lf_traces.classify("anything", {"name": "cron anomaly-scan"}) == "automated"
    assert lf_traces.iso("2026-12-20T10:00") == "2026-12-20T10:00:00.000Z"
    assert lf_traces.iso("2026-12-20T12:00+02:00") == "2026-12-20T10:00:00.000Z"

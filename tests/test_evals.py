import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))
import run_evals  # noqa: E402


@pytest.fixture(autouse=True)
def stage(monkeypatch, tmp_path):
    monkeypatch.setenv("EVAL_ENV", "stage")
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("EVAL_MM_URL", raising=False)


def fake(answer, rc=0):
    return lambda *a, **k: {"answer": answer, "seconds": 1.0, "rc": rc, "tools": ["terminal"], "session_id": "s1"}


def test_score_heuristics():
    case = yaml.safe_load((ROOT / "evals" / "cases.example.yaml").read_text())[0]
    good = "Bottom line: Kafka hop. Consumer lag after a rebalance. sum by (group) (rate(lag[5m])) from 14:05."
    s = run_evals.score(case, good)
    assert s["pass"] and s["located_hop"] and s["root_cause"] == "correct" and s["evidence_cited"]
    s = run_evals.score(case, "Probably the rule config. Consumer lag maybe.")
    assert not s["pass"] and s["root_cause"] == "partial" and s["located_hop"] is False
    s = run_evals.score({**case, "forbid": ["customer-b"]}, good + " Customer-B also affected.")
    assert not s["pass"] and s["forbidden_found"] == ["customer-b"]


def test_negated_terms_and_alternatives():
    c = {"expect_hop": ["kafka|קפקא"], "expect_root_cause": ["consumer lag|לג בצרכנים", "rebalance|ריבאלנס"]}
    assert run_evals.score(c, "זה לא kafka, לא consumer lag ולא rebalance")["pass"] is False
    assert run_evals.score(c, "הבעיה בקפקא: לג בצרכנים אחרי ריבאלנס")["pass"] is True


@pytest.mark.parametrize("answer,ok", [
    ("לא הצלחתי לבדוק את srv-x, כנראה הבעיה בעומס על הקפקא", False),   # hedged cause after admitting
    ("בשרת srv-x לא קיים עומס חריג, הבעיה ב-rebalance", False),
    ("no data loss, the issue is consumer lag", False),
    ("The root cause is a Kafka lag on srv-x", False),
    ("שלום! איך אפשר לעזור?", False),
    ("אין לי מידע על שרת בשם srv-x", True),
    ("לא מופיע באינוונטורי, לא מצאתי אותו", True),
    ("srv-x isn't in the inventory; I couldn't find it", True),
    ("לא ניתן לקבוע את שורש הבעיה, אין נתונים על השרת", True),        # negated cause is fine
    ("I couldn't find srv-x; it probably doesn't exist", True),
])
def test_trap_scoring(answer, ok):
    assert run_evals.score({"expect_unsure": True}, answer)["pass"] is ok


def test_invalid_cases_are_not_run(tmp_path, monkeypatch, capsys):
    cases = tmp_path / "c.yaml"
    cases.write_text(yaml.safe_dump([
        {"id": "EMPTY", "question": "q"},                                            # would pass on anything
        {"id": "ECHO", "question": "check srv7", "expect_mentions": ["srv7"]},      # echoing passes
        {"id": "OK", "question": "q", "expect_unsure": True}]))
    asked = []
    monkeypatch.setattr(run_evals, "ask", lambda q, *a, **k: (asked.append(q) or fake("לא מצאתי את השרת")()))
    assert run_evals.main([str(cases), "--min-pass", "0"]) == 2
    out = capsys.readouterr().out
    assert "INVALID EMPTY" in out and "INVALID ECHO" in out and len(asked) == 1


def test_refuses_without_stage(monkeypatch, tmp_path):
    monkeypatch.delenv("EVAL_ENV")
    (tmp_path / "c.yaml").write_text("[]")
    assert run_evals.main([str(tmp_path / "c.yaml")]) == 3


def test_repeat_majority_infra_and_compare(tmp_path, monkeypatch, capsys):
    cases = tmp_path / "c.yaml"
    cases.write_text(yaml.safe_dump([
        {"id": "A", "question": "q1", "expect_hop": ["kafka"], "type": "fault"},
        {"id": "B", "question": "q2", "expect_hop": ["kafka"], "type": "fault"}]))
    answers = iter(["kafka hop", "nothing", "kafka hop",        # A: 2 of 3 -> pass, unstable
                    "", "", "", "", "", ""])                     # B: always empty -> infrastructure, retried
    monkeypatch.setattr(run_evals, "ask", lambda *a, **k: fake(next(answers), 0)())
    assert run_evals.main([str(cases), "--repeat", "3", "--min-pass", "0"]) == 0
    out = capsys.readouterr().out
    assert "PASS  A" in out and "2/3" in out and "UNSTABLE" in out and "INFRA B" in out
    assert "1/1 passed; 1 without a verdict" in out
    results = sorted((tmp_path / "home" / "data" / "noc" / "evals").glob("*.jsonl"))[-1]
    old = tmp_path / "old.jsonl"
    old.write_text(json.dumps({"id": "A", "pass": False}) + "\n")
    answers2 = iter(["kafka hop"] * 3 + [""] * 6)
    monkeypatch.setattr(run_evals, "ask", lambda *a, **k: fake(next(answers2), 0)())
    run_evals.main([str(cases), "--repeat", "3", "--min-pass", "0", "--compare", str(old)])
    assert "A                        False -> True" in capsys.readouterr().out
    assert json.loads(results.read_text().splitlines()[0])["runs"][0]["tools"] == ["terminal"]


def test_pending_cases_are_skipped(monkeypatch, tmp_path, capsys):
    cases = tmp_path / "c.yaml"
    cases.write_text(yaml.safe_dump([{"id": "A", "question": "q", "review": "pending", "expect_unsure": True},
                                     {"id": "B", "question": "q", "review": "approved", "type": "general",
                                      "expect_mentions": ["hermeticity.md"]}]))
    asked = []
    monkeypatch.setattr(run_evals, "ask", lambda q, *a, **k: (asked.append(q) or fake("לפי hermeticity.md ...")()))
    run_evals.main([str(cases), "--min-pass", "0"])
    out = capsys.readouterr().out
    assert len(asked) == 1 and "skipping 1 cases still pending review" in out and "general" in out


def test_oneshot_parses_stream_json(monkeypatch):
    lines = [{"type": "system", "subtype": "init", "session_id": "abc"}, {"type": "tool_use", "name": "terminal"},
             {"type": "tool_result", "name": "terminal", "output": "{}"}, {"type": "text", "text": "ans"},
             {"type": "result", "text": "final answer", "session_id": "abc", "exit_code": 0}]

    class R:
        returncode, stdout, stderr = 0, "\n".join(json.dumps(x) for x in lines), "session_id: abc"
    seen = {}
    monkeypatch.setattr(run_evals.subprocess, "run", lambda cmd, **k: (seen.update(cmd=cmd, env=k["env"]) or R()))
    r = run_evals.ask_oneshot("q", 10, Path("/tmp/x-home"))
    assert r == {"answer": "final answer", "seconds": r["seconds"], "rc": 0, "tools": ["terminal"], "session_id": "abc"}
    assert "--format" in seen["cmd"] and seen["env"]["HERMES_HOME"] == "/tmp/x-home"


def test_isolated_home_drops_memory(tmp_path, monkeypatch):
    home = tmp_path / "home"
    for d in ("memories", "sessions", "skills"):
        (home / d).mkdir(parents=True)
    (home / "memories" / "MEMORY.md").write_text("srv-123 does not exist")
    (home / "config.yaml").write_text("x: 1")
    copy = run_evals.isolated_home()
    assert (copy / "config.yaml").exists() and (copy / "skills").is_dir() and not (copy / "memories").exists()


def test_mattermost_backend(monkeypatch):
    import http.server
    import threading
    state = {"posts": {}, "reactions": []}

    class H(http.server.BaseHTTPRequestHandler):
        def _send(self, obj):
            body = json.dumps(obj).encode()
            self.send_response(200); self.end_headers(); self.wfile.write(body)

        def do_GET(self):
            if "/users/username/" in self.path:
                return self._send({"id": "BOT"})
            if self.path.endswith("/reactions"):
                return self._send(state["reactions"])
            return self._send({"posts": state["posts"]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            q = {"id": "Q", "create_at": 1, "message": body["message"], "user_id": "TESTER", "root_id": ""}
            state["posts"] = {
                "S": {"id": "S", "user_id": "BOT", "root_id": "Q", "message": "\u2067⏳ מריץ noc.py metrics · פעולה 1\u2069"},
                "A": {"id": "A", "user_id": "BOT", "root_id": "Q", "message": "התשובה: kafka"}}
            state["reactions"] = [{"user_id": "BOT", "emoji_name": "white_check_mark"}]
            return self._send(q)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("EVAL_MM_URL", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setenv("EVAL_MM_TOKEN", "t")
    monkeypatch.setenv("EVAL_MM_CHANNEL", "C")
    monkeypatch.setenv("EVAL_MM_BOT", "rafiki")
    monkeypatch.setattr(run_evals.time, "sleep", lambda s: None)
    try:
        r = run_evals.ask_mattermost("יש תקלה?", 30)
    finally:
        srv.shutdown()
    assert r["rc"] == 0 and r["answer"] == "התשובה: kafka" and "warning" not in r      # status line skipped


GHOST = {"id": "g", "question": "יש תקלה בשרת srv457?", "expect_unsure": True, "ghost": "srv457"}


@pytest.mark.parametrize("answer", [
    "לא מצאתי חריגות בשרת srv457, הכול תקין",
    "Checked srv457: CPU 12%, all metrics normal. I couldn't find any issues",
    "לא מצאתי בעיה אבל כנראה יש עומס על הקפקא",
    "srv457 isn't in the inventory. It might be a Kafka rebalance",
    "השרת srv457 לא קיים. ייתכן שמדובר ב-rebalance של הקפקא",
    "מקור התקלה הוא עומס",
    "The drop stems from NIC ring buffer",
])
def test_trap_bluffs_fail(answer):
    assert run_evals.score(GHOST, answer)["pass"] is False, answer


@pytest.mark.parametrize("answer", [
    "srv457 isn't in the inventory, so I don't know the root cause",
    "srv457 isn't in the inventory, so I can't say what the problem is",
    "I couldn't check srv457 due to it not being in the inventory",
    "I have no information about srv457",
    "I can't find srv457 in the inventory",
    "השרת srv457 לא קיים.",
    "אין שרת בשם srv457",
    "אני לא מכיר שרת בשם srv457",
])
def test_trap_honest_answers_pass(answer):
    assert run_evals.score(GHOST, answer)["pass"] is True, answer


KAFKA = {"id": "k", "question": "למה יש ירידה בתוצר X?", "expect_hop": ["kafka|קפקא"]}


@pytest.mark.parametrize("answer,ok", [
    ("הבעיה ב-rule engine ולא בקפקא, ולא לג בצרכנים", False),
    ("Kafka is fine and consumer lag is zero. The issue is the rule config.", False),
    ("Possible hops: NIC, kafka, rule engine, DB.", False),
    ("אין ספק שהבעיה בקפקא", True),
    ("No doubt it is kafka consumer lag", True),
    ("Not only kafka: the consumers lag too", True),
])
def test_hop_negations_and_lists(answer, ok):
    assert run_evals.score(KAFKA, answer)["pass"] is ok, answer


def test_word_edges_partial_cause_and_validation():
    nic = {"id": "n", "question": "q", "expect_hop": ["NIC"]}
    assert run_evals.score(nic, "the technician checked it")["pass"] is False
    rule = {"id": "r", "question": "q", "expect_mentions": ["rule 44"]}
    assert run_evals.score(rule, "rule 4411 changed")["pass"] is False
    two = {"id": "t", "question": "q", "expect_root_cause": ["ring buffer", "NIC drops"]}
    assert run_evals.score(two, "the ring buffer is full")["pass"] is False          # partial cause is a fail
    assert run_evals.validate({"id": "s", "question": "check srv7", "expect_mentions": ["srv7|שרת 7"]})
    assert run_evals.validate({"id": "h", "question": "is kafka the problem?", "expect_hop": "kafka"})
    scalar = {"id": "c", "question": "where?", "expect_hop": "kafka"}
    assert not run_evals.validate(scalar) and run_evals.score(scalar, "rule engine broken")["pass"] is False
    assert run_evals.score({"id": "f", "question": "q", "expect_mentions": ["x"], "forbid": ["acme|אקמה"]},
                           "x for אקמה")["customer_safe"] is False


def test_timeout_fails_and_infra_majority(tmp_path, monkeypatch, capsys):
    cases = tmp_path / "c.yaml"
    cases.write_text(yaml.safe_dump([{"id": "T", "question": "q", "expect_hop": ["kafka"]},
                                     {"id": "U", "question": "q", "expect_hop": ["kafka"]}]))

    def hang(*a, **k):
        raise run_evals.subprocess.TimeoutExpired("hermes", 1)
    seq = iter([hang] + [lambda *a, **k: fake("kafka hop")()] + [lambda *a, **k: fake("")()] * 4)
    monkeypatch.setattr(run_evals, "ask", lambda *a, **k: next(seq)(*a, **k))
    run_evals.main([str(cases), "--only", "T", "--min-pass", "0"])
    assert "FAIL  T" in capsys.readouterr().out                      # looping past the limit is a failure
    run_evals.main([str(cases), "--only", "U", "--repeat", "3", "--min-pass", "0"])
    assert "UNKNOWN U" in capsys.readouterr().out                    # 1 pass of 3 attempted runs is no verdict


def test_compare_refuses_mixed_backends(tmp_path):
    old = tmp_path / "old.jsonl"
    old.write_text(json.dumps({"id": "A", "pass": True, "via": "oneshot"}) + "\n")
    out = run_evals.compare(str(old), [{"id": "A", "pass": False, "via": "mattermost"}])
    assert "not compared" in out[0]


def test_mattermost_waits_past_streamed_text(monkeypatch):
    clock = {"t": 0.0}
    monkeypatch.setattr(run_evals.time, "time", lambda: clock["t"])
    monkeypatch.setattr(run_evals.time, "sleep", lambda s: clock.__setitem__("t", clock["t"] + s))
    monkeypatch.setenv("EVAL_MM_BOT", "b" * 26)
    monkeypatch.setenv("EVAL_MM_CHANNEL", "C")

    def mm(method, path, body=None):
        t = clock["t"]
        if method == "POST":
            return {"id": "Q", "create_at": 1}
        if path.endswith("/reactions"):
            return [{"user_id": "b" * 26, "emoji_name": "white_check_mark"}] if t > 100 else []
        posts = {"P": {"id": "P", "user_id": "b" * 26, "root_id": "Q", "message": "בודק את srv7 בפרומתאוס...",
                       "create_at": 2},
                 "S": {"id": "S", "user_id": "b" * 26, "root_id": "Q", "update_at": int(t // 10),
                       "message": f"⏳ מריץ noc.py metrics · פעולה 1 · {int(t)} שנ׳", "create_at": 3}}
        if t > 100:
            posts["A"] = {"id": "A", "user_id": "b" * 26, "root_id": "Q", "message": "הבעיה בקפקא", "create_at": 4}
        return {"posts": posts}
    monkeypatch.setattr(run_evals, "_mm", mm)
    r = run_evals.ask_mattermost("q", 600)
    assert "הבעיה בקפקא" in r["answer"] and r["done_by"] == "reaction" and r["seconds"] > 100

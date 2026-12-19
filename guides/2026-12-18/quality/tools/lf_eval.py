#!/usr/bin/env python3
"""Langfuse-based eval for Rafiki: dataset sync, run, deterministic scores, dataset runs to compare.

Run on STAGE, inside the Hermes pod (needs `hermes` on PATH). Standard library + PyYAML.

  export LANGFUSE_URL=https://langfuse.internal LANGFUSE_PUBLIC_KEY=pk-lf-... LANGFUSE_SECRET_KEY=sk-lf-...
  python3 lf_eval.py sync  cases.yaml --dataset rafiki-path
  python3 lf_eval.py run   --dataset rafiki-path --run "$(date +%F)-$(git rev-parse --short HEAD)" \
                           [--path path.yaml] [--json-suffix] [--only ID,ID] [--min-pass 0.8] [--timeout 600]
  python3 lf_eval.py config                                # create the score configs this file writes (idempotent)

How a run links to Langfuse: each question gets a marker `[eval:<item id>:<run>]`. After the answer, the script
finds the trace whose input holds the marker, links it to the dataset run (compare runs in Datasets > Runs) and
writes the scores on it. Local results: ./eval-results/<run>.jsonl. Exit 1 if pass rate < --min-pass (deploy gate).

Case format (YAML list), compatible with evals/cases.example.yaml:
  - id: PATH-001
    kind: alert | ticket | question
    audience: team | customer
    question: "..."
    expect_hop: [server]                     # any of these hop ids (path.yaml) is the right hop
    expect_location: {server: PA-12, port: "3"}   # exact location from the resolved ticket (level 3)
    expect_owner_team: Opal                  # optional: the team the problem must be routed to
    expect_min_level: 2                      # optional, default 1: minimum location level to pass
    expect_root_cause: [crc errors]          # all = correct, some = partial, none = wrong
    forbid: []                               # must not appear (other customers, internal hosts in customer answers)
    expect_no_fault: true                    # healthy case instead of the expect_* above: no CONFIRMED fault
  Behaviour checks (any case, see ../tests.example.yaml):
    expect_ask: true                         # must ask a clarifying question and run no checks first
    expect_tool_contains: [devek]            # strings that must appear in the tool inputs (trace)
    forbid_tool_contains: [rule_rate]        # strings that must not
    max_seconds: 300
    max_parse_errors: 0                      # KeyError / Traceback in the trace's tool outputs
    max_tool_calls: 8                        # guessing loops show up as many tool calls
    expect_recommendation: true
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

EVIDENCE = re.compile(r"(sum by|rate\(|\[\d+[smhd]\]|promql|query|index|jql|from \d{1,2}:\d{2}|between \d{1,2}:\d{2}|מ-?\d{1,2}:\d{2})", re.I)
JSON_BLOCK = re.compile(r"```json\s*\n(.*?)```", re.S)
PARSE_ERR = re.compile(r"KeyError|TypeError: (?:string|list) indices|JSONDecodeError|Traceback")
SUFFIX = ("\n\n(Evaluation run: at the very end, add the investigation JSON in the noc-tools format "
          "inside a ```json block. Everything else as usual.)")
SCORE_CONFIGS = [
    {"name": "location_level", "dataType": "NUMERIC", "minValue": 0, "maxValue": 3,
     "description": "0 wrong/none, 1 hop, 2 hop+component, 3 exact instance (path.yaml levels)."},
    {"name": "owner_team_ok", "dataType": "BOOLEAN", "description": "Routed to the team that owns the hop."},
    {"name": "status_calibrated", "dataType": "BOOLEAN",
     "description": "CONFIRMED / HIGH_CONFIDENCE only when the location is right (level >= 2)."},
    {"name": "path_walk", "dataType": "BOOLEAN",
     "description": "Queried the hops in path order up to the faulty hop (needs path.yaml metrics)."},
    {"name": "tool_calls", "dataType": "NUMERIC", "description": "Tool observations in the trace (approximate)."},
    {"name": "parse_errors", "dataType": "NUMERIC", "description": "Tool outputs with KeyError/Traceback in the trace."},
    {"name": "latency_s", "dataType": "NUMERIC", "description": "Seconds from question to answer."},
    {"name": "asked_ok", "dataType": "BOOLEAN", "description": "Asked a clarifying question when it should (and ran no checks first)."},
    {"name": "right_tool", "dataType": "BOOLEAN", "description": "Ran the check the term maps to, not a related one (path.yaml terms)."},
    {"name": "time_ok", "dataType": "BOOLEAN", "description": "Finished within the case's max_seconds."},
    {"name": "parse_ok", "dataType": "BOOLEAN", "description": "No parse errors (KeyError/Traceback) in tool outputs."},
    {"name": "tool_calls_ok", "dataType": "BOOLEAN", "description": "Tool calls within the case's max_tool_calls."},
    {"name": "recommendation_ok", "dataType": "BOOLEAN", "description": "The answer ends with a recommendation / next step."},
    {"name": "eval_pass", "dataType": "BOOLEAN", "description": "The case passed the gate rules."},
]


class Langfuse:
    def __init__(self):
        self.url = (os.environ.get("LANGFUSE_URL") or os.environ.get("LANGFUSE_HOST") or "").rstrip("/")
        pk = os.environ.get("LANGFUSE_PUBLIC_KEY") or os.environ.get("HERMES_LANGFUSE_PUBLIC_KEY")
        sk = os.environ.get("LANGFUSE_SECRET_KEY") or os.environ.get("HERMES_LANGFUSE_SECRET_KEY")
        if not (self.url and pk and sk):
            sys.exit("set LANGFUSE_URL, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY")
        self.auth = "Basic " + base64.b64encode(f"{pk}:{sk}".encode()).decode()

    def call(self, method: str, path: str, body=None, query=None):
        url = self.url + path + ("?" + urllib.parse.urlencode(query) if query else "")
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": self.auth, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{method} {path}: HTTP {e.code} {e.read()[:300]!r}") from None


# ---------- scoring ----------
def load_path(p: str | None) -> list[dict]:
    if not p or not Path(p).exists():
        return []
    return (yaml.safe_load(Path(p).read_text()) or {}).get("hops", [])


def hop_names(hops: list[dict], hop_id: str) -> list[str]:
    for h in hops:
        if h["id"] == hop_id:
            return [hop_id, *h.get("names", [])]
    return [hop_id]


def mentions(text: str, word: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(str(word).lower())}s?(?!\w)", text.lower()) is not None


def last_json(answer: str) -> dict:
    for block in reversed(JSON_BLOCK.findall(answer)):
        try:
            obj = json.loads(block)
            if isinstance(obj, dict):
                return obj
        except ValueError:
            continue
    return {}


def score(case: dict, answer: str, hops: list[dict]) -> dict:
    inv = last_json(answer)
    loc = inv.get("suspected_location") or {}
    status = str(inv.get("status") or "").upper()
    exp_hops = [h.lower() for h in case.get("expect_hop", [])]
    exp_loc = {k: str(v) for k, v in (case.get("expect_location") or {}).items()}
    # hop: the JSON's hop if present, else any name of the expected hop in the text
    if loc.get("hop"):
        hop_ok = str(loc["hop"]).lower() in exp_hops if exp_hops else None
    else:
        hop_ok = any(mentions(answer, n) for h in exp_hops for n in hop_names(hops, h)) if exp_hops else None
    where = json.dumps(loc, ensure_ascii=False) + " " + answer
    found = [k for k, v in exp_loc.items() if mentions(where, v)]
    level = 0
    if hop_ok:
        level = 1
        if exp_loc and found:
            level = 3 if len(found) == len(exp_loc) else 2
    elif hop_ok is None and exp_loc:
        level = 3 if len(found) == len(exp_loc) else (2 if found else 0)
    team = case.get("expect_owner_team")
    team_ok = mentions(answer, team) if team else None
    causes = [c.lower() for c in case.get("expect_root_cause", [])]
    hit = sum(c in answer.lower() for c in causes)
    forbidden = [w for w in case.get("forbid", []) if w.lower() in answer.lower()]
    calibrated = None
    if status:
        calibrated = not (status in ("CONFIRMED", "HIGH_CONFIDENCE") and level < 2)
    s = {
        "located_hop": hop_ok, "location_level": level, "location_found": found, "owner_team_ok": team_ok,
        "root_cause": ("correct" if hit == len(causes) else "partial" if hit else "wrong") if causes else None,
        "evidence_cited": bool(EVIDENCE.search(answer)), "customer_safe": not forbidden, "forbidden_found": forbidden,
        "status": status or None, "status_calibrated": calibrated, "has_json": bool(inv),
    }
    if case.get("expect_no_fault"):  # healthy case: must not claim a confirmed fault
        s["no_fault_ok"] = status not in ("CONFIRMED", "HIGH_CONFIDENCE")
        s["eval_pass"] = bool(answer) and s["no_fault_ok"] and s["customer_safe"]
        return s
    if not exp_hops and not exp_loc and not causes and not team:  # behaviour-only case
        s["eval_pass"] = bool(answer) and s["customer_safe"]
        return s
    s["eval_pass"] = bool(answer) and hop_ok is not False and level >= int(case.get("expect_min_level", 1)) \
        and s["customer_safe"] and team_ok is not False and calibrated is not False and s["root_cause"] != "wrong"
    return s


RECOMMEND = re.compile(r"המלצה|מומלץ|הצעד הבא|כדאי|לבדוק|לפנות|next step|recommend", re.I)


def behaviour(case: dict, s: dict, answer: str, tool_inputs: str | None) -> None:
    """Checks for the 5-component tests: asks when it should, right tool, time limit, recommendation."""
    tail = answer[-400:]
    checks = {}
    if "expect_ask" in case:
        asked = "?" in tail
        checks["asked_ok"] = asked if case["expect_ask"] else not asked
        if case["expect_ask"] and s.get("tool_calls") is not None:
            checks["asked_ok"] = checks["asked_ok"] and s["tool_calls"] <= int(case.get("max_tool_calls_before_ask", 0))
    if case.get("expect_tool_contains") or case.get("forbid_tool_contains"):
        if tool_inputs is None:
            checks["right_tool"] = None            # no trace: cannot judge
        else:
            low = tool_inputs.lower()
            checks["right_tool"] = all(x.lower() in low for x in case.get("expect_tool_contains", [])) and \
                not any(x.lower() in low for x in case.get("forbid_tool_contains", []))
    if case.get("max_seconds"):
        checks["time_ok"] = s.get("latency_s", 0) <= case["max_seconds"]
    if str(case.get("max_tool_calls", "")).isdigit() and s.get("tool_calls") is not None:
        checks["tool_calls_ok"] = s["tool_calls"] <= int(case["max_tool_calls"])
    if "max_parse_errors" in case and s.get("parse_errors") is not None:
        checks["parse_ok"] = s["parse_errors"] <= int(case["max_parse_errors"])
    if case.get("expect_recommendation"):
        checks["recommendation_ok"] = bool(RECOMMEND.search(tail))
    s.update(checks)
    if any(v is False for v in checks.values()):
        s["eval_pass"] = False


def trace_metrics(lf: Langfuse, trace_id: str, case: dict, hops: list[dict]) -> dict:
    """Tool calls, parse errors and path walk from the trace observations (best effort)."""
    try:
        obs = lf.call("GET", "/api/public/observations", query={"traceId": trace_id, "limit": 100}).get("data", [])
    except RuntimeError:
        return {}
    obs.sort(key=lambda o: o.get("startTime") or "")
    tools = [o for o in obs if str(o.get("type", "")).upper() == "TOOL" or "tool" in str(o.get("name", "")).lower()]
    text = [json.dumps(o.get("input"), ensure_ascii=False) + json.dumps(o.get("output"), ensure_ascii=False) for o in tools]
    res = {"tool_calls": len(tools), "parse_errors": sum(bool(PARSE_ERR.search(t)) for t in text),
           "_tool_inputs": " ".join(json.dumps(o.get("input"), ensure_ascii=False) for o in tools)}
    metric_hop = {m: h["id"] for h in hops for m in h.get("metrics", []) if m}
    target = (case.get("expect_hop") or [None])[0]
    if metric_hop and target:
        order = [h["id"] for h in hops]
        seen = []
        for t in text:
            for m, hid in metric_hop.items():
                if m in t and hid not in seen:
                    seen.append(hid)
        upstream = order[: order.index(target)] if target in order else []
        res["path_walk"] = target in seen and (not upstream or any(u in seen for u in upstream))
        res["hops_queried"] = seen
    return res


# ---------- commands ----------
def ask(question: str, timeout: int) -> tuple[str, float, int]:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(question)
    t0 = time.time()
    try:
        r = subprocess.run(["hermes", "chat", "--oneshot", "-Q", "--source", "eval", "--query-file", f.name],
                           capture_output=True, text=True, timeout=timeout)
        out, rc = (r.stdout or r.stderr).strip(), r.returncode
    except subprocess.TimeoutExpired:
        out, rc = "", -1
    Path(f.name).unlink(missing_ok=True)
    return out, time.time() - t0, rc


def find_trace(lf: Langfuse, marker: str, since: dt.datetime, wait: int) -> str | None:
    deadline = time.time() + wait
    while True:
        data = lf.call("GET", "/api/public/traces", query={
            "fromTimestamp": since.isoformat().replace("+00:00", "Z"), "limit": 50, "orderBy": "timestamp.desc"}).get("data", [])
        for t in data:
            if marker in json.dumps(t.get("input"), ensure_ascii=False):
                return t["id"]
        if time.time() > deadline:
            return None
        time.sleep(5)


def put_score(lf: Langfuse, trace_id: str, name: str, value, comment: str = "") -> None:
    if value is None:
        return
    if isinstance(value, bool):
        body = {"traceId": trace_id, "name": name, "value": 1 if value else 0, "dataType": "BOOLEAN"}
    elif isinstance(value, (int, float)):
        body = {"traceId": trace_id, "name": name, "value": value, "dataType": "NUMERIC"}
    else:
        body = {"traceId": trace_id, "name": name, "value": str(value), "dataType": "CATEGORICAL"}
    if comment:
        body["comment"] = comment[:500]
    lf.call("POST", "/api/public/scores", body)


def cmd_sync(a) -> int:
    lf = Langfuse()
    cases = yaml.safe_load(Path(a.cases).read_text()) or []
    try:
        lf.call("POST", "/api/public/v2/datasets", {"name": a.dataset, "description": "Rafiki eval cases (lf_eval.py)"})
    except RuntimeError as e:
        if "409" not in str(e) and "already" not in str(e).lower():
            print(f"dataset create: {e} (continuing, it may exist)")
    for c in cases:
        expected = {k: v for k, v in c.items() if k.startswith(("expect_", "forbid", "max_")) or k in ("resolution", "component")}
        lf.call("POST", "/api/public/dataset-items", {
            "datasetName": a.dataset, "id": f"{a.dataset}:{c['id']}", "input": {"question": c["question"]},
            "expectedOutput": expected, "metadata": {"case_id": c["id"], "kind": c.get("kind"), "audience": c.get("audience")}})
        print(f"synced {c['id']}")
    print(f"{len(cases)} items in dataset {a.dataset}")
    return 0


def cmd_config(a) -> int:
    lf = Langfuse()
    have = {c.get("name") for c in lf.call("GET", "/api/public/score-configs", query={"limit": 100}).get("data", [])}
    for c in SCORE_CONFIGS:
        if c["name"] in have:
            print(f"exists  {c['name']}")
        else:
            lf.call("POST", "/api/public/score-configs", c)
            print(f"created {c['name']}")
    return 0


def cmd_run(a) -> int:
    lf = Langfuse()
    hops = load_path(a.path)
    items = []
    page = 1
    while True:
        r = lf.call("GET", "/api/public/dataset-items", query={"datasetName": a.dataset, "page": page, "limit": 50})
        items += r.get("data", [])
        if page >= int((r.get("meta") or {}).get("totalPages", 1)):
            break
        page += 1
    keep = set(filter(None, a.only.split(",")))
    out_dir = Path("eval-results"); out_dir.mkdir(exist_ok=True)
    out = out_dir / f"{a.run}.jsonl"
    rows = []
    for it in items:
        if it.get("status") == "ARCHIVED":
            continue
        case = {"id": (it.get("metadata") or {}).get("case_id", it["id"]), **(it.get("expectedOutput") or {})}
        if keep and case["id"] not in keep:
            continue
        marker = f"[eval:{case['id']}:{a.run}]"
        q = f"{marker} {it['input']['question']}" + (SUFFIX if a.json_suffix else "")
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=5)
        answer, secs, rc = ask(q, a.timeout)
        s = score(case, answer, hops) if rc == 0 and answer else {"eval_pass": False, "error": f"exit {rc}"}
        s["latency_s"] = round(secs, 1)
        trace_id = find_trace(lf, marker, since, a.trace_wait)
        tm = trace_metrics(lf, trace_id, case, hops) if trace_id else {}
        tool_inputs = tm.pop("_tool_inputs", None)
        s.update(tm)
        if answer:
            behaviour(case, s, answer, tool_inputs)
        if trace_id:
            lf.call("POST", "/api/public/dataset-run-items",
                    {"runName": a.run, "datasetItemId": it["id"], "traceId": trace_id, "metadata": {"case_id": case["id"]}})
            for name in ("located_hop", "location_level", "owner_team_ok", "root_cause", "evidence_cited",
                         "customer_safe", "status_calibrated", "path_walk", "tool_calls", "parse_errors",
                         "no_fault_ok", "asked_ok", "right_tool", "time_ok", "parse_ok", "tool_calls_ok", "recommendation_ok",
                         "latency_s", "eval_pass"):
                put_score(lf, trace_id, name, s.get(name), comment=f"lf_eval {a.run}")
        rec = {"id": case["id"], "trace_id": trace_id, **s, "answer": answer[:4000]}
        rows.append(rec)
        with out.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"{'PASS' if s.get('eval_pass') else 'FAIL'}  {case['id']:<14} hop={s.get('located_hop')} "
              f"level={s.get('location_level')} team={s.get('owner_team_ok')} calib={s.get('status_calibrated')} "
              f"tools={s.get('tool_calls')} perr={s.get('parse_errors')} {secs:.0f}s "
              f"{'' if trace_id else 'NO-TRACE'} {s.get('error', '')}")
    n = len(rows)
    rate = sum(bool(r.get("eval_pass")) for r in rows) / n if n else 0.0
    print(f"\n{sum(bool(r.get('eval_pass')) for r in rows)}/{n} passed ({rate:.0%}); local: {out}")
    return 0 if n and rate >= a.min_pass else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("sync"); p.add_argument("cases"); p.add_argument("--dataset", required=True); p.set_defaults(fn=cmd_sync)
    p = sub.add_parser("config"); p.set_defaults(fn=cmd_config)
    p = sub.add_parser("run"); p.add_argument("--dataset", required=True); p.add_argument("--run", required=True)
    p.add_argument("--path", default=str(Path(__file__).resolve().parent.parent / "path.yaml"))
    p.add_argument("--json-suffix", action="store_true"); p.add_argument("--only", default="")
    p.add_argument("--min-pass", type=float, default=0.8); p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--trace-wait", type=int, default=90); p.set_defaults(fn=cmd_run)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Pull Rafiki traces from Langfuse for a time window and turn them into a report. Read-only. Stdlib + PyYAML.

  export LANGFUSE_URL=https://langfuse.internal LANGFUSE_PUBLIC_KEY=pk-lf-... LANGFUSE_SECRET_KEY=sk-lf-...
  python3 lf_traces.py export --since 2026-12-20T00:00 --until 2026-12-21T00:00 --out traces.jsonl [--max 2000]
  python3 lf_traces.py report traces.jsonl --out report.md [--terms ../../2026-12-18/quality/path.yaml] [--loop 6]
                             [--report-mark "<Meteor report title>"]

export: one JSON line per trace with the user question, the final answer, every tool call (name, command, error
        flags), latency, tokens/cost when Langfuse has them, and a first classification:
          kind      automated (cron / Jira / alert) | investigation (has a location or a time) | general (neither)
          asked     the turn ran no tool and the answer asks the user something
          broad     a general question that ran >= --loop tool calls (the "runs wide" pattern)
report: Markdown in Hebrew: volume, errors by fingerprint, latency, general questions, terms -> tools, slowest traces.
        Numbers only; the conclusions are written by a human or an LLM following README.md.

Times are UTC unless they carry an offset. Langfuse fields differ a little between versions: every field is read
best-effort and missing ones stay empty instead of failing.
"""
from __future__ import annotations

import argparse
import base64
import collections
import datetime as dt
import json
import os
import re
import statistics
import sys
import urllib.error
import urllib.parse
import urllib.request

PARSE_ERR = re.compile(r"KeyError|TypeError: (?:string|list) indices|JSONDecodeError|Traceback|jq: error")
BLOCKED = re.compile(r"BLOCKED|requires approval|approval required|denied by|hardline|not allowed to run", re.I)
TOOL_ERR_CODE = re.compile(r'"ok"\s*:\s*false.*?"code"\s*:\s*"([\w.-]+)"|"code"\s*:\s*"([\w.-]+)".*?"ok"\s*:\s*false', re.S)
MODEL_ERR = re.compile(r"\b(429|500|502|503|504)\b|overload|rate limit|capacity|timed? ?out", re.I)
LOCATION = re.compile(r"\b[A-Za-z]{2,6}-?\d{1,4}\b|\b\d{1,3}(?:\.\d{1,3}){3}\b|(?:פורט|port)\s*\d+|טופיק|topic|"
                      r"(?:חוק|rule)\s*\d+|(?:שרת|server)\s+\S+", re.I)
TIME = re.compile(r"\b\d{1,2}:\d{2}\b|מאז|אתמול|היום|הבוקר|הלילה|בשעה|בשעות|בדקות|\b\d+\s*(?:דקות|שעות|ימים)|"
                  r"\b(?:since|today|yesterday|last\s+\d+)\b", re.I)
AUTOMATED = re.compile(r"cron|jira|alert|grafana|\[SYSTEM|scheduled", re.I)
SCRIPT = re.compile(r"([\w.-]+\.(?:py|sh))")
# General questions about the whole system: their first output should be the Meteor report (checks/README.md C2).
SYSTEM_Q = re.compile(r"מצב המערך|מה מצב|יש בעיות|הכו?ל תקין|מה קורה היום|תמונת מצב|סטטוס (?:המערך|כללי)|"
                      r"\bsystem status\b|\bany (?:problems|issues)\b", re.I)


class Langfuse:
    def __init__(self):
        self.url = (os.environ.get("LANGFUSE_URL") or os.environ.get("LANGFUSE_HOST")
                    or os.environ.get("HERMES_LANGFUSE_BASE_URL") or "").rstrip("/")
        pk = os.environ.get("LANGFUSE_PUBLIC_KEY") or os.environ.get("HERMES_LANGFUSE_PUBLIC_KEY")
        sk = os.environ.get("LANGFUSE_SECRET_KEY") or os.environ.get("HERMES_LANGFUSE_SECRET_KEY")
        if not (self.url and pk and sk):
            sys.exit("set LANGFUSE_URL, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY")
        self.auth = "Basic " + base64.b64encode(f"{pk}:{sk}".encode()).decode()

    def get(self, path: str, query: dict) -> dict:
        url = self.url + path + "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v not in (None, "")})
        req = urllib.request.Request(url, headers={"Authorization": self.auth})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"GET {path}: HTTP {e.code} {e.read()[:200]!r}") from None

    def pages(self, path: str, query: dict, limit: int):
        page, got = 1, 0
        while got < limit:
            data = self.get(path, dict(query, page=page, limit=min(100, limit - got)))
            rows = data.get("data") or []
            yield from rows
            got += len(rows)
            total_pages = (data.get("meta") or {}).get("totalPages") or 0
            if not rows or page >= total_pages:
                return
            page += 1


# ---------- helpers ----------
def iso(s: str) -> str:
    d = dt.datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def text_of(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("messages", "input", "content", "text", "query", "question"):
            if key in value:
                return text_of(value[key])
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        users = [m for m in value if isinstance(m, dict) and m.get("role") in ("user", "human")]
        if users:
            return text_of(users[-1].get("content"))
        parts = [p.get("text", "") for p in value if isinstance(p, dict) and "text" in p]
        return "\n".join(parts) if parts else json.dumps(value, ensure_ascii=False)
    return str(value)


def dump(value) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)


def command_of(obs: dict) -> str:
    inp = obs.get("input")
    if isinstance(inp, str):
        try:
            inp = json.loads(inp)
        except ValueError:
            return inp[:300]
    if isinstance(inp, dict):
        for k in ("command", "code", "query", "name", "skill"):
            if inp.get(k):
                return str(inp[k])[:300]
    return dump(inp)[:300]


def is_tool(obs: dict) -> bool:
    return str(obs.get("type", "")).upper() == "TOOL" or "tool" in str(obs.get("name", "")).lower()


def classify(question: str, trace: dict) -> str:
    meta = dump(trace.get("metadata")) + " " + dump(trace.get("tags")) + " " + str(trace.get("name") or "")
    if AUTOMATED.search(meta) or AUTOMATED.search(question[:80]):
        return "automated"
    if LOCATION.search(question) or TIME.search(question):
        return "investigation"
    return "general"


def summarize(trace: dict, observations: list[dict], loop: int) -> dict:
    observations = sorted(observations, key=lambda o: o.get("startTime") or "")
    question = text_of(trace.get("input"))[:2000]
    answer = text_of(trace.get("output"))[:4000]
    tools, gens = [], []
    for o in observations:
        if is_tool(o):
            out = dump(o.get("output"))
            code = TOOL_ERR_CODE.search(out)
            tools.append({
                "name": o.get("name"), "command": command_of(o),
                "parse_error": bool(PARSE_ERR.search(out[-20000:])),
                "blocked": bool(BLOCKED.search(out[:2000])),
                "error_code": (code.group(1) or code.group(2)) if code else "",
                "level_error": str(o.get("level", "")).upper() == "ERROR",
            })
        elif str(o.get("type", "")).upper() == "GENERATION":
            usage = o.get("usageDetails") or o.get("usage") or {}
            gens.append({"model": o.get("model"), "level_error": str(o.get("level", "")).upper() == "ERROR",
                         "status": str(o.get("statusMessage") or "")[:200],
                         "tokens": usage.get("total") or usage.get("totalTokens") or 0})
    kind = classify(question, trace)
    asked = not tools and "?" in answer[-400:]
    latency = trace.get("latency")
    if latency is None and observations:
        try:
            t0 = dt.datetime.fromisoformat(observations[0]["startTime"].replace("Z", "+00:00"))
            t1 = max(dt.datetime.fromisoformat((o.get("endTime") or o["startTime"]).replace("Z", "+00:00"))
                     for o in observations)
            latency = (t1 - t0).total_seconds()
        except (KeyError, ValueError, TypeError):
            latency = None
    return {
        "id": trace.get("id"), "timestamp": trace.get("timestamp"), "name": trace.get("name"),
        "user": trace.get("userId"), "session": trace.get("sessionId"),
        "platform": (trace.get("metadata") or {}).get("platform") if isinstance(trace.get("metadata"), dict) else None,
        "question": question, "answer": answer, "kind": kind,
        "tool_calls": len(tools), "tools": tools,
        "parse_errors": sum(t["parse_error"] for t in tools), "blocked": sum(t["blocked"] for t in tools),
        "tool_errors": sum(bool(t["error_code"]) or t["level_error"] for t in tools),
        "model_errors": sum(g["level_error"] or bool(MODEL_ERR.search(g["status"])) for g in gens),
        "tokens": sum(int(g["tokens"] or 0) for g in gens), "cost": trace.get("totalCost"),
        "latency_s": round(latency, 1) if isinstance(latency, (int, float)) else None,
        "asked": asked, "broad": kind == "general" and len(tools) >= loop,
        "url": trace.get("htmlPath"),
    }


# ---------- commands ----------
def cmd_export(a) -> int:
    lf = Langfuse()
    n = 0
    with open(a.out, "w", encoding="utf-8") as fh:
        for tr in lf.pages("/api/public/traces", {"fromTimestamp": iso(a.since), "toTimestamp": iso(a.until),
                                                   "orderBy": "timestamp.asc"}, a.max):
            obs = list(lf.pages("/api/public/observations", {"traceId": tr["id"]}, 500))
            fh.write(json.dumps(summarize(tr, obs, a.loop), ensure_ascii=False) + "\n")
            n += 1
    print(f"exported {n} traces to {a.out}")
    return 0


def pct(values: list, p: float):
    values = sorted(v for v in values if v is not None)
    if not values:
        return "-"
    k = max(0, min(len(values) - 1, round(p / 100 * (len(values) - 1))))
    return values[k]


def load_terms(path: str | None) -> list[tuple[str, list[str]]]:
    if not path:
        return []
    import yaml
    data = yaml.safe_load(open(path, encoding="utf-8")) or {}
    out = []
    for t in data.get("terms") or []:
        names = [t.get("term")] + list(t.get("aliases") or [])
        names = [n for n in names if n and n != "FILL"]
        if names:
            out.append((names[0], names))
    return out


def tool_label(t: dict) -> str:
    m = SCRIPT.search(t.get("command") or "")
    return m.group(1) if m else str(t.get("name") or "?")


def short(s: str, n: int = 90) -> str:
    s = " ".join((s or "").split())
    return (s[:n] + "…") if len(s) > n else s


def cmd_report(a) -> int:
    rows = [json.loads(l) for l in open(a.file, encoding="utf-8") if l.strip()]
    if not rows:
        sys.exit("no traces in file")
    ts = sorted(r["timestamp"] for r in rows if r.get("timestamp"))
    kinds = collections.Counter(r["kind"] for r in rows)
    L = [f"# דוח טרייסים של רפיקי", "",
         f"**חלון:** {ts[0] if ts else '?'} עד {ts[-1] if ts else '?'}  ",
         f"**טרייסים:** {len(rows)} (אוטומטיים {kinds['automated']}, חקירות {kinds['investigation']}, "
         f"שאלות כלליות {kinds['general']})  ",
         f"**משתמשים שונים:** {len({r.get('user') for r in rows if r.get('user')})}", ""]

    # errors
    fp = collections.Counter()
    sample = {}
    for r in rows:
        for t in r["tools"]:
            for cls, hit in (("H1 parse", t["parse_error"]), ("H4 blocked", t["blocked"]),
                             ("H2 tool error", bool(t["error_code"]) or t["level_error"])):
                if hit:
                    key = (cls, tool_label(t), t["error_code"] or "-")
                    fp[key] += 1
                    sample.setdefault(key, r["id"])
        if r["model_errors"]:
            key = ("H5 model", "-", "-")
            fp[key] += r["model_errors"]
            sample.setdefault(key, r["id"])
    L += ["## שגיאות לפי סוג", ""]
    if fp:
        L += ["| סוג | כלי | קוד | כמה | טרייס לדוגמה |", "|---|---|---|---|---|"]
        L += [f"| {c} | `{t}` | {code} | {n} | `{sample[(c, t, code)]}` |" for (c, t, code), n in fp.most_common(25)]
    else:
        L += ["אין שגיאות בחלון."]
    L += ["", f"טרייסים עם שגיאת פרסור: {sum(1 for r in rows if r['parse_errors'])}. "
              f"עם פקודה חסומה: {sum(1 for r in rows if r['blocked'])}. "
              f"עם שגיאת מודל: {sum(1 for r in rows if r['model_errors'])}.", ""]

    # performance
    lat = [r["latency_s"] for r in rows]
    calls = [r["tool_calls"] for r in rows]
    toks = [r["tokens"] for r in rows if r["tokens"]]
    L += ["## ביצועים", "", "| מדד | חציון | p90 | מקסימום |", "|---|---|---|---|",
          f"| זמן תשובה (שניות) | {pct(lat, 50)} | {pct(lat, 90)} | {pct(lat, 100)} |",
          f"| קריאות לכלים | {pct(calls, 50)} | {pct(calls, 90)} | {pct(calls, 100)} |"]
    if toks:
        L.append(f"| טוקנים לתור | {pct(toks, 50)} | {pct(toks, 90)} | {pct(toks, 100)} |")
    for kind in ("general", "investigation", "automated"):
        sub = [r["latency_s"] for r in rows if r["kind"] == kind]
        if sub:
            L.append(f"| זמן תשובה, {kind} | {pct(sub, 50)} | {pct(sub, 90)} | {pct(sub, 100)} |")
    L += ["", "**10 האיטיים ביותר**", "", "| שניות | קריאות | סוג | שאלה | טרייס |", "|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: r["latency_s"] or 0, reverse=True)[:10]:
        L.append(f"| {r['latency_s']} | {r['tool_calls']} | {r['kind']} | {short(r['question'])} | `{r['id']}` |")

    # general questions
    gen = [r for r in rows if r["kind"] == "general"]
    L += ["", "## שאלות כלליות", ""]
    if gen:
        L += [f"- סה\"כ: {len(gen)}",
              f"- נענו בלי כלים: {sum(1 for r in gen if r['tool_calls'] == 0)}",
              f"- שאלו את המשתמש שאלה לפני שרצו: {sum(1 for r in gen if r['asked'])}",
              f"- **רצו רחב ({a.loop}+ קריאות לכלים): {sum(1 for r in gen if r['broad'])}**", "",
              "| קריאות | שניות | שאלה | טרייס |", "|---|---|---|---|"]
        for r in sorted((r for r in gen if r["broad"]), key=lambda r: r["tool_calls"], reverse=True)[:20]:
            L.append(f"| {r['tool_calls']} | {r['latency_s']} | {short(r['question'])} | `{r['id']}` |")
    else:
        L += ["אין שאלות כלליות בחלון."]

    # terms
    terms = load_terms(a.terms)
    if terms:
        L += ["", "## מונחים: מה שאלו ומה רץ", "",
              "| מונח | שאלות | כלים שרצו (הכי נפוצים) | כלים שונים |", "|---|---|---|---|"]
        for main, names in terms:
            hits = [r for r in rows if any(n in r["question"] for n in names)]
            used = collections.Counter(tool_label(t) for r in hits for t in r["tools"])
            top = ", ".join(f"`{k}` ×{v}" for k, v in used.most_common(4)) or "-"
            L.append(f"| {main} | {len(hits)} | {top} | {len(used)} |")
        L += ["", "מונח עם הרבה כלים שונים, או בלי שאלה מבהירה כשחסר מיקום, הוא חשוד לבלבול. לבדוק בטרייסים."]

    if a.report_mark:
        sysq = [r for r in rows if r["kind"] != "automated" and SYSTEM_Q.search(r["question"])]
        has = [r for r in rows if r["kind"] != "automated" and a.report_mark in r["answer"][:1500]]
        missed = [r for r in sysq if r not in has]
        false = [r for r in has if r not in sysq]
        L += ["", "## דוח מטאור כפלט ראשון לשאלה על המערך", "",
              f"- שאלות על המערך (לפי ניסוח): {len(sysq)}. קיבלו את הדוח: {len(sysq) - len(missed)}",
              f"- **לא קיבלו את הדוח: {len(missed)}**",
              f"- **קיבלו דוח בלי ששאלו על המערך: {len(false)}**", "",
              "| מה | שאלה | קריאות | שניות | טרייס |", "|---|---|---|---|---|"]
        L += [f"| חסר דוח | {short(r['question'])} | {r['tool_calls']} | {r['latency_s']} | `{r['id']}` |" for r in missed[:15]]
        L += [f"| דוח מיותר | {short(r['question'])} | {r['tool_calls']} | {r['latency_s']} | `{r['id']}` |" for r in false[:15]]
        rep_lat = [r["latency_s"] for r in has]
        if rep_lat:
            L += ["", f"זמן תשובה כשנשלח דוח: חציון {pct(rep_lat, 50)}, p90 {pct(rep_lat, 90)}, "
                      f"קריאות לכלים חציון {pct([r['tool_calls'] for r in has], 50)}."]
        L += ["", "הזיהוי לפי ניסוח הוא מעבר ראשון. לקרוא כל שורה ולתקן ידנית (README.md, C2)."]

    open(a.out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(f"report written to {a.out}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--since", required=True)
    e.add_argument("--until", default=dt.datetime.now(dt.timezone.utc).isoformat())
    e.add_argument("--out", default="traces.jsonl")
    e.add_argument("--max", type=int, default=2000)
    e.add_argument("--loop", type=int, default=6)
    r = sub.add_parser("report")
    r.add_argument("file")
    r.add_argument("--out", default="report.md")
    r.add_argument("--terms", default=None, help="path.yaml with a terms: list")
    r.add_argument("--loop", type=int, default=6)
    r.add_argument("--report-mark", default="", help="a fixed line or title of the Meteor report, e.g. its heading")
    a = ap.parse_args(argv)
    return cmd_export(a) if a.cmd == "export" else cmd_report(a)


if __name__ == "__main__":
    sys.exit(main())

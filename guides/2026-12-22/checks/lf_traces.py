#!/usr/bin/env python3
"""Pull Rafiki traces from Langfuse for a time window and turn them into a report. Read-only. Stdlib + PyYAML.

  export LANGFUSE_URL=https://langfuse.internal LANGFUSE_PUBLIC_KEY=pk-lf-... LANGFUSE_SECRET_KEY=sk-lf-...
  python3 lf_traces.py export                                    # default: today, 00:00 Israel time until now -> out/<today>/traces.jsonl
  python3 lf_traces.py export --since 2026-12-21T08:00+02:00 [--until ...] --out traces.jsonl [--max 2000]
  python3 lf_traces.py report traces.jsonl --out report.md [--terms ../../2026-12-18/quality/path.yaml] [--loop 6]
                             [--report-mark "<Meteor report title>"]

export: one JSON line per trace with the user question, the final answer, every tool call (name, command, error
        flags), latency, tokens/cost when Langfuse has them, and a first classification:
          kind      automated (cron / Jira / alert) | investigation (has a location or a time) | general (neither)
          asked     the turn ran no tool and the answer asks the user something
          broad     a general question that ran >= --loop tool calls (the "runs wide" pattern)
          loop      >= --loop tool calls, or the same call 3+ times; with a reason and a fix direction
        LLM/provider errors (LiteLLM, Kimi, overload, rate limit: --ignore-llm) are not counted as errors.
report: Markdown in Hebrew: what happened to each general question, errors (without LLM errors), who looped most and
        why with a fix direction, latency, terms -> tools, Meteor report trigger (--report-mark).
        A first pass: read the traces before concluding (README.md).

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
from pathlib import Path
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
AUTOMATED = re.compile(r"cron|jira|alert|grafana|\[SYSTEM|scheduled|\beval\b|\"source\":\s*\"eval\"", re.I)
# Only the START of a question marks it automated (cron prompts, eval replays). A person writing
# "קיבלתי alert על srv7" or "check grafana for srv7" is a real question.
AUTOMATED_START = re.compile(r"^\s*(?:\[SYSTEM|\[CRON|\[EVAL|Grafana alert\b|Jira ticket\b|Scheduled task\b)", re.I)
SCRIPT = re.compile(r"([\w.-]+\.(?:py|sh))")
LLM_IGNORE_DEFAULT = r"litellm|kimi|APIError|RateLimitError|ServiceUnavailable|overloaded|APIConnectionError"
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
        except urllib.error.URLError as e:
            raise RuntimeError(f"GET {path}: cannot reach {self.url} ({e.reason})") from None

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
        if inp.get("name") and inp.get("file_path"):      # skill_view(name, file_path): a reference file read
            return f"{inp['name']} {inp['file_path']}"[:300]
        for k in ("command", "code", "query", "name", "skill", "path"):
            if inp.get(k):
                return str(inp[k])[:300]
    return dump(inp)[:300]


def is_tool(obs: dict) -> bool:
    return str(obs.get("type", "")).upper() == "TOOL" or "tool" in str(obs.get("name", "")).lower()


def classify(question: str, trace: dict) -> str:
    meta = dump(trace.get("metadata")) + " " + dump(trace.get("tags")) + " " + str(trace.get("name") or "")
    if AUTOMATED.search(meta) or AUTOMATED_START.search(question):
        return "automated"
    if LOCATION.search(question) or TIME.search(question):
        return "investigation"
    return "general"


def loop_reason(r: dict) -> tuple[str, str]:
    """Why a trace looped, and where the fix usually is. A first guess from counts; confirm in the trace."""
    if r["parse_errors"] >= 2:
        return ("ניחוש מפתחות בפלט של כלי", "לתעד את הפלט ב-SKILL.md ולהוסיף לסקריפט דגל שמחזיר את מה שצריך")
    if r["max_repeat"] >= 3:
        return ("אותה קריאה חוזרת", "לבדוק מה חסר בפלט של הכלי, והנחיה לעצור ולדווח אחרי ניסיון שני")
    if r["tool_errors"] >= 2:
        return ("ניסיונות חוזרים אחרי שגיאת כלי", "לתקן את הכלי או השאילתה, והנחיה לדווח על שגיאה במקום לנסות שוב")
    if r["kind"] == "general":
        return ("שאלה כללית בלי פרטים, סריקה רחבה", "הנחיה לשאול את המשתמש מה, איפה ומתי לפני שרצים")
    return ("חקירה ארוכה", "לבדוק שהסקיל מכוון לשכבה הנכונה במסלול ולא בודק הכול")


def summarize(trace: dict, observations: list[dict], loop: int, ignore_llm: str = LLM_IGNORE_DEFAULT) -> dict:
    llm_re = re.compile(ignore_llm, re.I) if ignore_llm else None
    observations = sorted(observations, key=lambda o: o.get("startTime") or "")
    question = text_of(trace.get("input"))[:2000]
    answer = text_of(trace.get("output"))[:4000]
    tools, gens = [], []
    for o in observations:
        if is_tool(o):
            out = dump(o.get("output"))
            if llm_re and llm_re.search(out[:4000]) and (PARSE_ERR.search(out) or "error" in out[:4000].lower()):
                tools.append({"name": o.get("name"), "command": command_of(o), "llm_error": True,
                              "parse_error": False, "blocked": False, "error_code": "", "level_error": False})
                continue
            code = TOOL_ERR_CODE.search(out)
            tools.append({"llm_error": False,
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
    out = {
        "id": trace.get("id"), "timestamp": trace.get("timestamp"), "name": trace.get("name"),
        "user": trace.get("userId"), "session": trace.get("sessionId"),
        "platform": (trace.get("metadata") or {}).get("platform") if isinstance(trace.get("metadata"), dict) else None,
        "question": question, "answer": answer, "kind": kind,
        "tool_calls": len(tools), "tools": tools,
        "parse_errors": sum(t["parse_error"] for t in tools), "blocked": sum(t["blocked"] for t in tools),
        "tool_errors": sum(bool(t["error_code"]) or t["level_error"] for t in tools),
        "tokens": sum(int(g["tokens"] or 0) for g in gens), "cost": trace.get("totalCost"),
        "latency_s": round(latency, 1) if isinstance(latency, (int, float)) else None,
        "asked": asked, "broad": kind == "general" and len(tools) >= loop,
        "llm_errors": sum(t["llm_error"] for t in tools) + sum(g["level_error"] or bool(MODEL_ERR.search(g["status"])) for g in gens),
        "max_repeat": max(collections.Counter(f"{t['name']}|{t['command']}" for t in tools).values(), default=0),
        "url": trace.get("htmlPath"),
    }
    real = [t for t in tools if not t["llm_error"]]
    out["tool_calls"] = len(real)
    out["loop"] = len(real) >= loop or out["max_repeat"] >= 3
    out["broad"] = kind == "general" and len(real) >= loop
    out["loop_reason"], out["loop_fix"] = loop_reason(out) if out["loop"] else ("", "")
    return out


# ---------- commands ----------
def cmd_export(a) -> int:
    lf = Langfuse()
    n = 0
    since = a.since or today_start(a.tz)
    until = a.until or dt.datetime.now(dt.timezone.utc).isoformat()
    print(f"window: {iso(since)} .. {iso(until)} (UTC)")
    with open(a.out, "w", encoding="utf-8") as fh:
        for tr in lf.pages("/api/public/traces", {"fromTimestamp": iso(since), "toTimestamp": iso(until),
                                                   "orderBy": "timestamp.asc"}, a.max):
            obs = list(lf.pages("/api/public/observations", {"traceId": tr["id"]}, 500))
            fh.write(json.dumps(summarize(tr, obs, a.loop, a.ignore_llm), ensure_ascii=False) + "\n")
            n += 1
    print(f"exported {n} traces to {a.out}")
    return 0


def today_start(tz: str) -> str:
    from zoneinfo import ZoneInfo
    now = dt.datetime.now(ZoneInfo(tz))
    return now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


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
    L += ["## שגיאות לפי סוג (בלי שגיאות LLM)", ""]
    if fp:
        L += ["| סוג | כלי | קוד | כמה | טרייס לדוגמה |", "|---|---|---|---|---|"]
        L += [f"| {c} | `{t}` | {code} | {n} | `{sample[(c, t, code)]}` |" for (c, t, code), n in fp.most_common(25)]
    else:
        L += ["אין שגיאות בחלון."]
    L += ["", f"טרייסים עם שגיאת פרסור: {sum(1 for r in rows if r['parse_errors'])}. "
              f"עם פקודה חסומה: {sum(1 for r in rows if r['blocked'])}. "
              f"שגיאות LLM שלא נספרו (LiteLLM, Kimi וכו'): {sum(r.get('llm_errors', 0) for r in rows)}.", ""]

    # loops: who and why
    loops = [r for r in rows if r.get("loop")]
    L += ["## לופים: מי ולמה", ""]
    if loops:
        by_user = collections.defaultdict(list)
        for r in loops:
            by_user[r.get("user") or r.get("name") or "?"].append(r)
        L += ["| משתמש | טרייסים עם לופ | קריאות לכלים (סה\"כ) | הסיבה הנפוצה |", "|---|---|---|---|"]
        for u, rs in sorted(by_user.items(), key=lambda kv: (-len(kv[1]), -sum(r["tool_calls"] for r in kv[1]))):
            top = collections.Counter(r["loop_reason"] for r in rs).most_common(1)[0][0]
            L.append(f"| {u} | {len(rs)} | {sum(r['tool_calls'] for r in rs)} | {top} |")
        L += ["", "| משתמש | סוג | קריאות | חזרה הכי גדולה | סיבה | כיוון לתיקון | שאלה | טרייס |",
              "|---|---|---|---|---|---|---|---|"]
        for r in sorted(loops, key=lambda r: r["tool_calls"], reverse=True)[:25]:
            L.append(f"| {r.get('user') or '?'} | {r['kind']} | {r['tool_calls']} | {r['max_repeat']} | {r['loop_reason']} | "
                     f"{r['loop_fix']} | {short(r['question'], 60)} | `{r['id']}` |")
        L += ["", "הסיבה היא ניחוש ראשוני מתוך הספירות. לפתוח את הטרייס ולאשר לפני שממליצים."]
    else:
        L += ["אין לופים בחלון."]
    L.append("")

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
              "**מה קרה בכל שאלה כללית** (לבדוק מול ההנחיות: האם רפיקי דייק וביקש מידע מהמשתמש)", "",
              "| מה קרה | קריאות | שניות | שאלה | טרייס |", "|---|---|---|---|---|"]
        for r in sorted(gen, key=lambda r: r["tool_calls"], reverse=True)[:60]:
            what = "שאל את המשתמש" if r["asked"] else ("ענה בלי כלים" if r["tool_calls"] == 0
                                                     else f"רץ {r['tool_calls']} קריאות")
            L.append(f"| {what} | {r['tool_calls']} | {r['latency_s']} | {short(r['question'])} | `{r['id']}` |")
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


DEFAULT_OUT = Path(__file__).resolve().parent / "out" / dt.date.today().isoformat()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--since", default="", help="default: today 00:00 in --tz")
    e.add_argument("--until", default="", help="default: now")
    e.add_argument("--tz", default="Asia/Jerusalem")
    e.add_argument("--ignore-llm", default=LLM_IGNORE_DEFAULT, help="regex of LLM/provider errors not counted as errors")
    e.add_argument("--out", default=str(DEFAULT_OUT / "traces.jsonl"), help="default: checks/out/<today>/ (git-ignored)")
    e.add_argument("--max", type=int, default=2000)
    e.add_argument("--loop", type=int, default=6)
    r = sub.add_parser("report")
    r.add_argument("file")
    r.add_argument("--out", default=str(DEFAULT_OUT / "traces-report.md"), help="default: checks/out/<today>/ (git-ignored)")
    r.add_argument("--terms", default=None, help="path.yaml with a terms: list")
    r.add_argument("--loop", type=int, default=6)
    r.add_argument("--report-mark", default="", help="a fixed line or title of the Meteor report, e.g. its heading")
    a = ap.parse_args(argv)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    try:
        return cmd_export(a) if a.cmd == "export" else cmd_report(a)
    except RuntimeError as err:
        sys.exit(f"error: {err}")


if __name__ == "__main__":
    sys.exit(main())

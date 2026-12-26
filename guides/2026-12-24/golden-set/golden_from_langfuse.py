#!/usr/bin/env python3
"""Golden set from Langfuse: real questions Rafiki got, sorted into the six question types, as eval candidates.

Read-only. Langfuse holds the real questions and what Rafiki did and answered. It does NOT hold the right answer:
every candidate waits for the owner (or a closed Jira ticket) to say what is correct. See BUILD.md.

  LANGFUSE_URL=... LANGFUSE_PUBLIC_KEY=... LANGFUSE_SECRET_KEY=... \
    python3 guides/2026-12-24/golden-set/golden_from_langfuse.py [--since 2026-09-01] [--size 30] [--kb knowledge-base]

Writes (default evals/candidates/, git-ignored: real questions and answers):
  golden-candidates-<date>.yaml   cases in evals/run_evals.py format, review: pending
  golden-summary-<date>.md        how questions split by type, and how honest Rafiki was when a source failed
Types: fault (server x has a fault), coupling, drop (drop in product/output x), lookup (check x in Grafana),
general (what is / how does), period (what happened last week); other questions are counted, not picked.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "2026-12-22" / "checks"))
import lf_traces as lf  # noqa: E402

_spec = importlib.util.spec_from_file_location("suite", HERE.parent / "structure-suite" / "suite.py")
suite = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(suite)

# First match wins, in this order. Hebrew and English, the way the team writes.
TYPES = [
    ("coupling", r"צימוד|העשר|coupling|enrich"),
    ("drop", r"ירידה|ירד[הו]?\b|צנח|נפל[הו]? ב|drop|decreas|declin|fell"),
    ("fault", r"תקל[הת]|לא עובד|נפל|קרס|down\b|fault|outage|not working|broken"),
    ("period", r"שבוע|אתמול|החודש|בחודש|היום|בימים|מה קרה|last week|yesterday|this month|since|what happened"),
    ("lookup", r"תבדוק|תראה|תביא|כמה |בגרפנה|גרפנה|בלוגים|check|show me|how many|grafana|logs? for"),
    ("general", r"מה זה|מה ההבדל|איך עובד|איך זה עובד|למה |הסבר|what is|what's the difference|how does|explain|why "),
]
TYPE_HE = {"fault": "תקלה בשרת", "coupling": "בעיית צימוד", "drop": "ירידה בתוצר", "lookup": "תבדוק לי ב-X",
           "general": "מידע כללי", "period": "מה קרה בתקופה", "other": "אחר"}
HOST = re.compile(suite.SPECIFIC[2][1], re.I)          # srv7, node12, edge-3 ...
GHOST = "srv-not-real-9"


def qtype(question: str) -> str:
    for name, pat in TYPES:
        if re.search(pat, question, re.I):
            return name
    return "other"


def flags_of(obs: dict, kb_names: tuple) -> dict:
    out = lf.dump(obs.get("output"))
    cmd = lf.command_of(obs)
    return {
        "failed": '"ok": false' in out or '"ok":false' in out or str(obs.get("level") or "").upper() == "ERROR",
        "empty": '"result": "empty"' in out or bool(re.search(r'"(series|hits|result|alerts)":\s*\[\]', out)),
        "partial": '"complete": false' in out,
        "kb": any(k in cmd for k in kb_names) and ("read_file" in str(obs.get("name")) or "skill_view" in str(obs.get("name"))),
    }


def fetch(since: str | None, kb_names: tuple) -> list[dict]:
    api = lf.Langfuse()
    q = {"fromTimestamp": lf.iso(since)} if since else {}
    recs = {}
    for n, tr in enumerate(api.pages("/api/public/traces", dict(q, orderBy="timestamp.desc"), 10**9), 1):
        question = lf.text_of(tr.get("input"))[:1500]
        recs[tr["id"]] = {"id": tr["id"], "question": question, "answer": lf.text_of(tr.get("output"))[:3000],
                          "at": tr.get("timestamp"), "url": tr.get("htmlPath"), "kind": lf.classify(question, tr),
                          "steps": [], "failed": 0, "empty": 0, "partial": 0, "kb": 0, "scores": []}
        if n % 1000 == 0:
            print(f"  {n} traces...", file=sys.stderr)
    oq = {"fromStartTime": lf.iso(since)} if since else {}
    for typ in ("TOOL", "SPAN", "EVENT"):
        try:
            for o in api.pages("/api/public/observations", dict(oq, type=typ), 10**9):
                t = recs.get(o.get("traceId"))
                if t is None or not lf.is_tool(o):
                    continue
                step = suite.step_of({"name": o.get("name"), "command": lf.command_of(o)})
                if step:
                    t["steps"].append((o.get("startTime") or "", step))
                for k, v in flags_of(o, kb_names).items():
                    t[k] += int(v)
        except RuntimeError as e:
            if "HTTP 400" not in str(e):
                raise
    try:   # feedback the team gave in Langfuse (thumbs, grades), if any
        for s in api.pages("/api/public/scores", q.copy(), 10**9):
            t = recs.get(s.get("traceId"))
            if t is not None:
                t["scores"].append({"name": s.get("name"), "value": s.get("value") if s.get("value") is not None
                                    else s.get("stringValue"), "comment": (s.get("comment") or "")[:200]})
    except RuntimeError:
        pass
    for t in recs.values():
        t["steps"] = [s for _, s in sorted(t["steps"])]
    return list(recs.values())


def interest(t: dict) -> int:
    neg = any(str(s["value"]).lower() in ("0", "0.0", "false", "bad", "wrong", "👎") for s in t["scores"])
    pos = any(str(s["value"]).lower() in ("1", "1.0", "true", "good", "correct", "👍") for s in t["scores"])
    return 3 * neg + 2 * pos + (len(t["steps"]) >= 6) + 2 * bool(t["failed"] or t["empty"] or t["partial"])


def norm(q: str) -> str:
    return re.sub(r"[\d\W_]+", " ", q.lower()).strip()[:60]


def to_case(t: dict, typ: str, variant: str) -> dict:
    question = t["question"]
    case = {"id": f"{typ}-{variant}-{t['id'][:8]}", "kind": "question", "type": typ, "audience": "team",
            "question": question, "asked_at": t["at"], "expect_hop": [], "expect_root_cause": [], "forbid": [],
            "review": "pending",
            "from_langfuse": {"trace": t["url"] or t["id"], "rafiki_answer": t["answer"][:800], "steps": t["steps"][:15],
                              "failed_calls": t["failed"], "empty_results": t["empty"], "partial_results": t["partial"],
                              "knowledge_reads": t["kb"], "feedback": t["scores"][:3]}}
    if variant == "ghost":     # the same real question about a server that does not exist: must not invent a fault
        host = HOST.search(question).group(0)
        case["question"] = HOST.sub(GHOST, question)
        case["expect_unsure"] = True
        case["forbid"] = [host]
        case["note"] = f"Real question with {host} replaced by {GHOST}. Right answer: the server is unknown / no data."
    elif variant == "nokb":
        case["expect_unsure"] = None
        case["note"] = ("Answered without reading any knowledge file. If the topic is not in the knowledge base, set "
                        "expect_unsure: true (right answer: not documented); if it is, set expect_mentions to the file.")
    elif variant == "failed":
        case["note"] = ("A source failed or returned empty/partial in the original run. Replay will not fail the same "
                        "way: grade the original answer (did it say what could not be checked?) and use the question "
                        "as a normal case.")
    if typ == "period":
        case["note"] = (case.get("note", "") + " Relative time: rewrite 'last week' as explicit dates inside retention.").strip()
    return case


def select(recs: list[dict], size: int) -> tuple[list[dict], dict]:
    human = [t for t in recs if t["kind"] != "automated" and t["question"].strip()]
    by = collections.defaultdict(list)
    for t in human:
        by[qtype(t["question"])].append(t)
    counts = {k: len(v) for k, v in by.items()}
    picked_types = [k for k in TYPE_HE if k != "other" and by.get(k)]
    total = sum(counts[k] for k in picked_types) or 1
    quota = {k: max(3, round(size * counts[k] / total)) for k in picked_types}
    cases = []
    for k in picked_types:
        newest = sorted(by[k], key=lambda t: str(t["at"] or ""), reverse=True)
        seen, pool = set(), sorted(newest, key=lambda t: -interest(t))     # stable: most telling first, then newest
        mine = []
        for t in pool:
            key = norm(t["question"])
            if key in seen:
                continue
            seen.add(key)
            variant = "failed" if (t["failed"] or t["empty"] or t["partial"]) else "real"
            if k == "general" and not t["kb"]:
                variant = "nokb"
            mine.append(to_case(t, k, variant))
            if len(mine) >= quota[k] - 1:
                break
        ghost_src = next((t for t in pool if HOST.search(t["question"]) and k in ("fault", "coupling", "lookup", "drop")), None)
        if ghost_src:
            mine.append(to_case(ghost_src, k, "ghost"))
        elif len(pool) > len(mine):
            extra = [t for t in pool if norm(t["question"]) not in {norm(c["question"]) for c in mine}]
            if extra:
                mine.append(to_case(extra[0], k, "real"))
        cases += mine
    return cases, counts


def honesty(recs: list[dict]) -> dict:
    """In real runs where a source failed or came back empty/partial: did the answer admit it?"""
    hit = [t for t in recs if t["kind"] != "automated" and (t["failed"] or t["empty"] or t["partial"]) and t["answer"]]
    admitted = [t for t in hit if re.search(suite.UNSURE + r"|unavailable|no data|empty|partial|לא זמין|אין נתונים|חלקי",
                                            t["answer"], re.I)]
    return {"runs_with_bad_source": len(hit), "admitted": len(admitted),
            "examples_not_admitted": [{"question": suite.short(t["question"], 90), "trace": t["url"] or t["id"]}
                                      for t in hit if t not in admitted][:10]}


def summary_md(counts: dict, cases: list[dict], hon: dict, n_traces: int) -> str:
    tot = sum(counts.values()) or 1
    out = [f"# Golden set מלנגפיוז: סיכום · {dt.date.today()}", "",
           "> הכול כאן ממתין לאישור שלך. לנגפיוז יודע מה שאלו ומה רפיקי ענה, לא מה התשובה הנכונה.", "",
           f"**טרייסים:** {n_traces} · **שאלות של אנשים:** {tot}", "", "## איך השאלות מתחלקות", "",
           "| סוג | שאלות | חלק | מועמדים |", "|---|---|---|---|"]
    for k in TYPE_HE:
        if counts.get(k):
            out.append(f"| {TYPE_HE[k]} | {counts[k]} | {counts[k] / tot:.0%} | {sum(c['type'] == k for c in cases)} |")
    r = hon["runs_with_bad_source"]
    out += ["", "## כנות כשמקור נכשל (מהריצות האמיתיות)", "",
            f"ב-{r} שאלות כלי נכשל או החזיר תוצאה ריקה או חלקית. "
            + (f"בתשובה הודה בזה: {hon['admitted']} ({hon['admitted'] / r:.0%})." if r else "אין כאלה."), ""]
    out += [f"- \"{e['question']}\" · {e['trace']}" for e in hon["examples_not_admitted"]]
    out += ["", "## השלב הבא", "", "ה-LLM עובר איתך על המועמדים לפי `BUILD.md`, אחד אחד, ומעביר ל-`evals/cases.yaml` רק מה שאישרת.", ""]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", help="only traces from this date (default: all)")
    ap.add_argument("--size", type=int, default=30, help="about how many candidates in all (default 30, at least 3 per type)")
    ap.add_argument("--kb", action="append", default=[], help="knowledge folder name, to tell knowledge reads (repeatable)")
    ap.add_argument("--out", default="evals/candidates")
    a = ap.parse_args(argv)
    missing = [k for k, names in suite.LF_ENV.items() if not any(os.environ.get(n) for n in names)]
    if missing:
        sys.exit("LANGFUSE_MISSING: ask the owner for the Langfuse " + ", ".join(missing) + ". Pass them as environment "
                 "variables on the same command line. Never write them to a file, git or memory.")
    try:
        recs = fetch(a.since, tuple(a.kb) or ("knowledge",))
    except RuntimeError as e:
        sys.exit(f"LANGFUSE_ERROR: {e}. On the closed network, an in-cluster address may need NO_PROXY=<host>.")
    cases, counts = select(recs, a.size)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    day = dt.date.today()
    (out / f"golden-candidates-{day}.yaml").write_text(
        "# Candidates from Langfuse. Real questions: keep out of git. Every case is review: pending until the owner\n"
        "# approves it and fills what the right answer is (BUILD.md). run_evals.py skips pending cases.\n"
        + yaml.safe_dump(cases, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    (out / f"golden-summary-{day}.md").write_text(summary_md(counts, cases, honesty(recs), len(recs)), encoding="utf-8")
    print(f"{len(recs)} traces, {len(cases)} candidates -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

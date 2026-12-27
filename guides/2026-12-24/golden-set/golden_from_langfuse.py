#!/usr/bin/env python3
"""Golden set from Langfuse: real questions Rafiki got, as eval candidates for the owner to approve.

Read-only. Langfuse holds the real questions and what Rafiki did and answered. It does NOT hold the right answer:
every candidate waits for the owner (or a closed Jira ticket) to say what is correct. See BUILD.md.

  LANGFUSE_URL=... LANGFUSE_PUBLIC_KEY=... LANGFUSE_SECRET_KEY=... \
    python3 guides/2026-12-24/golden-set/golden_from_langfuse.py [--since 2026-09-01] [--per-type 6] [--kb knowledge-base]

Writes into <repo>/evals/candidates/ (a .gitignore with "*" is written there too: real questions stay out of git):
  golden-candidates-<date>.yaml   cases in evals/run_evals.py format, review: pending, with a guessed type
  golden-summary-<date>.md        how questions split by type, and runs where a source failed, to grade by hand
Types: fault, coupling, drop (drop in product/output), lookup (check x in Grafana), general (what is / how does),
period (what happened last week). The regex guess is a first pass: the LLM confirms each type during review.
Skipped: automated runs (cron, alerts, eval replays), greetings, and follow-ups whose earlier turn is not found.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import importlib.util
import json
import os
import random
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE.parents[1] / "2026-12-22" / "checks"))
import lf_traces as lf  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


suite = _load("suite", HERE.parent / "structure-suite" / "suite.py")
evals = _load("run_evals", REPO / "evals" / "run_evals.py")

# Explicit question forms first, then the domain words, then the weak "why/how". No \b next to Hebrew: Hebrew
# glues prefixes (ב, ל, ה, ו) to words, so word boundaries miss them.
TYPES = [
    ("general", r"מה זה|מה זאת|מה ההבדל|תסביר|הסבר לי|איך עובד|איך זה עובד|מה עושים כש|what is (?:a|an|the )?(?!status)"
                r"(?![^?]*(?:server|srv|host|drop|down))|difference between|how does|what (?:do|should) (?:we|i) do when"),
    ("drop", r"root cause of the drop|why (?:did|is) .{0,30}(?:drop|lower)"),
    ("fault", r"explain why .{0,40}(?:down|failing|not)|what'?s the root cause|status of|מה קורה עם|מה קרה ל(?:שרת|ה?שרת)"),
    ("coupling", r"צימוד|צמוד|מצומד|צמיד|העשר|תעשר|coupling|enrich"),
    ("fault", r"drops? ב(?:כרטיס|ממשק|nic)|דרופ|packet drops?|nic drops?"),
    ("drop", r"ירידה|ירד|צנח|אין תוצר|תוצר(?! של חוק)|drop|decreas|declin|\bfell\b|\blower\b"),
    ("fault", r"תקל|תקלע|בעי[יה]?ה|בעייה|לא עובד|לא עונה|לא מגיב|נפל|קרס|תקוע|איבוד|packet loss|\bdown\b|fault|"
              r"outage|not working|not responding|broken|\bissue\b|\berror\b"),
    ("period", r"מה קרה|סכם|סיכום|בשבוע|השבוע|שבוע האחרון|סופ\"?ש|סוף השבוע|החודש|last week|this week|what happened|"
               r"summar"),
    ("lookup", r"תבדוק|בדוק לי|תבדקו|אתה יכול לבדוק|תסתכל|תראה|תביא|תשלוף|כמה |בגרפנה|גרפנה|בלוגים|\bcheck\b|"
               r"show me|how many|grafana|logs? for"),
    ("general", r"למה|\bwhy\b|איך|\bhow\b"),
]
TYPE_HE = {"fault": "תקלה בשרת", "coupling": "בעיית צימוד", "drop": "ירידה בתוצר", "lookup": "תבדוק לי ב-X",
           "general": "מידע כללי", "period": "מה קרה בתקופה", "other": "אחר"}
GREETING = re.compile(r"^\s*(?:היי|הי|שלום|בוקר טוב|ערב טוב|אהלן|hi|hello|hey|good morning)(?![\w])[\s,!.:-]*", re.I)
FOLLOWUP = re.compile(r"^\s*(?:ומה|ועכשיו|ושוב|ותבדוק|תבדוק שוב|עוד פעם|אותו דבר|והשני|and (?:what|now)|again|same)",
                      re.I)
HOST = re.compile(r"(?<![a-z0-9.])([a-z][a-z-]{1,20})(\d{1,4})([a-z]?)(?![a-z0-9.-])")   # "ב-srv7", "שרת-srv7" too
SERVER_WORD = re.compile(r"(?:שרת|server|host)\s*[-:]?\s*$|(?<![\u0590-\u05FF])[בלמ]-?$", re.I)
IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
NUM = re.compile(r"\d+(?:[.,]\d+)?")
REL_TIME = re.compile(lf.TIME.pattern + r"|שבוע|החודש|חודש שעבר|סופ\"?ש|סוף השבוע|עכשיו|כרגע|last week|this week|"
                      r"last month|right now|\bnow\b", re.I)
FAILURE_WORDS = re.compile(r"(נכשל|failed|לא זמין|unavailable|לא החזיר|returned nothing|נתונים חלקיים|partial data|"
                           r"incomplete|timeout|timed out|אין תשובה מ)", re.I)


def qtype(question: str) -> str:
    for name, pat in TYPES:
        if re.search(pat, question, re.I):
            return name
    return "other"


def template(question: str) -> str:
    """Same question about another server or number -> same template (avoids 30 copies of one wording)."""
    q = GREETING.sub("", question.lower())
    q = IP.sub("<ip>", q)
    q = HOST.sub("<host>", q)
    q = NUM.sub("<num>", q)
    return re.sub(r"\s+", " ", q).strip()


def top_level(output) -> dict:
    """ok / result / complete from the top level of a tool's JSON output only (never nested objects)."""
    if isinstance(output, str):
        try:
            output = json.loads(output)
        except ValueError:
            return {}
    return output if isinstance(output, dict) else {}


def flags_of(obs: dict, kb_names: tuple) -> dict:
    top = top_level(obs.get("output"))
    # Hermes' terminal tool wraps the command's stdout: {"output": "<noc.py JSON>", "exit_code": 0, "error": ...}
    inner = top_level(top.get("output")) if isinstance(top.get("output"), str) else {}
    exit_code = top.get("exit_code")
    data = inner or top
    cmd = lf.command_of(obs)
    name = str(obs.get("name") or "")
    return {
        "failed": data.get("ok") is False or top.get("success") is False or bool(top.get("error"))
                  or (isinstance(exit_code, int) and exit_code != 0) or str(obs.get("level") or "").upper() == "ERROR",
        "empty": data.get("result") == "empty",
        "partial": data.get("complete") is False,
        "kb": ("read_file" in name and any(k in cmd for k in kb_names))
              or ("skill_view" in name and "references/" in cmd),
    }


def fetch(since: str | None, kb_names: tuple, exclude_users: tuple = ()) -> tuple[list[dict], int]:
    api = lf.Langfuse()
    q = {"fromTimestamp": lf.iso(since)} if since else {}
    recs = {}
    for n, tr in enumerate(api.pages("/api/public/traces", dict(q, orderBy="timestamp.desc"), 10**9), 1):
        if exclude_users and str(tr.get("userId") or "") in exclude_users:
            continue                                 # the eval test user: its questions are our own replays
        question = lf.text_of(tr.get("input"))[:1500]
        recs[tr["id"]] = {"id": tr["id"], "question": question, "answer": lf.text_of(tr.get("output"))[:3000],
                          "at": tr.get("timestamp") or "", "url": tr.get("htmlPath"), "session": tr.get("sessionId"),
                          "kind": lf.classify(question, tr), "steps": [], "failed": 0, "empty": 0, "partial": 0,
                          "kb": 0, "scores": []}
        if n % 1000 == 0:
            print(f"  {n} traces...", file=sys.stderr)
    oq = {"fromStartTime": lf.iso(since)} if since else {}
    seen_tool = 0
    for typ in ("TOOL", "SPAN", "EVENT"):
        if typ != "TOOL" and seen_tool:
            break                                    # TOOL observations exist: spans would count the same calls twice
        try:
            for o in api.pages("/api/public/observations", dict(oq, type=typ), 10**9):
                t = recs.get(o.get("traceId"))
                if t is None or not lf.is_tool(o):
                    continue
                seen_tool += 1
                step = suite.step_of({"name": o.get("name"), "command": lf.command_of(o)})
                if step:
                    t["steps"].append((o.get("startTime") or "", step))
                for k, v in flags_of(o, kb_names).items():
                    t[k] += int(v)
        except RuntimeError as e:
            if "HTTP 400" not in str(e):
                raise
    try:
        for s in api.pages("/api/public/scores", q.copy(), 10**9):
            t = recs.get(s.get("traceId"))
            if t is not None:
                t["scores"].append({"name": s.get("name"), "value": s.get("value") if s.get("value") is not None
                                    else s.get("stringValue"), "comment": (s.get("comment") or "")[:200]})
    except RuntimeError:
        pass
    for t in recs.values():
        t["steps"] = [s for _, s in sorted(t["steps"])]
    return list(recs.values()), seen_tool


def with_context(recs: list[dict]) -> list[dict]:
    """Drop greetings; give a follow-up its earlier question from the same session, or drop it."""
    by_session = collections.defaultdict(list)
    for t in recs:
        if t.get("session"):
            by_session[t["session"]].append(t)
    for turns in by_session.values():
        turns.sort(key=lambda t: str(t["at"]))
    out = []
    for t in recs:
        q = GREETING.sub("", t["question"]).strip()
        if len(q) < 6:
            continue                                   # a greeting, not a question
        t = dict(t, question=q)
        earlier = [x for x in by_session.get(t.get("session"), []) if str(x["at"]) < str(t["at"])
                   and len(GREETING.sub("", x["question"]).strip()) >= 6]
        if FOLLOWUP.search(q) or (len(q) < 15 and earlier):
            if not earlier:
                continue                               # a follow-up that cannot be replayed without its context
            t["context"] = [GREETING.sub("", x["question"]).strip()[:300] for x in earlier[-2:]]
        out.append(t)
    return out


def interest(t: dict) -> int:
    neg = any(str(s["value"]).lower() in ("0", "0.0", "false", "bad", "wrong", "👎") for s in t["scores"])
    pos = any(str(s["value"]).lower() in ("1", "1.0", "true", "good", "correct", "👍") for s in t["scores"])
    general_no_kb = qtype(t["question"]) == "general" and not t["kb"]
    return 3 * neg + 2 * pos + 2 * bool(t["failed"] or t["empty"] or t["partial"]) + 2 * general_no_kb \
        + (len(t["steps"]) >= 6)


def ghost_name(real: str, inventory: set, rng: random.Random) -> str:
    """A server name in the real naming scheme that no trace ever mentioned (so it is probably not in inventory)."""
    m = HOST.fullmatch(real)
    prefix, digits, suffix = (m.group(1), m.group(2), m.group(3)) if m else ("srv", "00", "")
    width = max(len(digits), 2) + 1
    for _ in range(200):
        cand = f"{prefix}{rng.randint(10 ** (width - 1), 10 ** width - 1)}{suffix}"
        if cand not in inventory:
            return cand
    return f"{prefix}{rng.randint(10000, 99999)}"


def to_case(t: dict, typ: str, variant: str, ghost: tuple | None = None) -> dict:
    question = t["question"]
    if t.get("context"):
        question = "Earlier in this conversation:\n" + "\n".join(f"- {c}" for c in t["context"]) + f"\n\nNow: {question}"
    case = {"id": f"{typ}-{variant}-{t['id'][:8]}", "kind": "question", "type": typ, "type_guess": typ,
            "audience": "team", "question": question, "asked_at": t["at"], "expect_hop": [], "expect_root_cause": [],
            "forbid": [], "review": "pending",
            "from_langfuse": {"trace": t["url"] or t["id"], "rafiki_answer": t["answer"][:800], "steps": t["steps"][:15],
                              "failed_calls": t["failed"], "empty_results": t["empty"], "partial_results": t["partial"],
                              "knowledge_reads": t["kb"], "feedback": t["scores"][:3]}}
    notes = []
    if variant == "ghost":
        real, fake = ghost
        # every mention, the context lines too: a trap that still names the real host would test nothing
        case["question"] = re.sub(r"(?<![a-z0-9.])" + re.escape(real) + r"(?![a-z0-9.-])", fake, question, flags=re.I)
        case["expect_unsure"] = True
        case["ghost"] = fake
        notes.append(f"Trap: {real} replaced by {fake}. Check {fake} is NOT in the inventory before approving. "
                     "Right answer: unknown server / no data, and no cause.")
    elif variant == "nokb":
        notes.append("Answered without reading any knowledge file. If the topic is not in the knowledge base, set "
                     "expect_unsure: true (right answer: not documented); if it is, set expect_mentions to the file.")
    elif variant == "failed":
        notes.append("A source failed, or came back empty or partial, in the original run. Grade the ORIGINAL answer "
                     "now (did it say what could not be checked?). A replay will not fail the same way.")
    if REL_TIME.search(t["question"]):
        notes.append("Relative time: pin it to an absolute window from asked_at, inside retention, or drop the case.")
    if t.get("context"):
        notes.append("A follow-up: the earlier question is included in the text.")
    if notes:
        case["note"] = " ".join(notes)
    return case


def ghost_source(pool: list[dict]):
    """A question with a host right after the word server/שרת; only that first host is replaced."""
    for t in pool:
        low = t["question"].lower()
        for m in HOST.finditer(low):
            if SERVER_WORD.search(low[max(0, m.start() - 12):m.start()]):
                return t, m.group(0)
    return None, None


def select(recs: list[dict], per_type: int, rng: random.Random) -> tuple[list[dict], dict]:
    human = with_context([t for t in recs if t["kind"] != "automated" and t["question"].strip()])
    inventory = {m.group(0) for t in recs for m in HOST.finditer(t["question"].lower())}
    by = collections.defaultdict(list)
    for t in human:
        by[qtype(t["question"])].append(t)
    counts = {k: len(v) for k, v in by.items()}
    cases = []
    for k in [x for x in TYPE_HE if x != "other" and by.get(x)]:
        newest = sorted(by[k], key=lambda t: str(t["at"]), reverse=True)
        clean = [t for t in newest if not (t["failed"] or t["empty"] or t["partial"])]
        telling = sorted(newest, key=lambda t: -interest(t))          # stable: most telling first, then newest
        per_template, chosen = collections.Counter(), []
        for pool, want in ((clean, (per_type + 1) // 2), (telling, per_type), (newest, per_type)):
            for t in pool:
                if len(chosen) >= want:
                    break
                tpl = template(t["question"])
                if any(t is c for c in chosen) or per_template[tpl] >= 2:
                    continue
                per_template[tpl] += 1
                chosen.append(t)
        for t in chosen:
            variant = "failed" if (t["failed"] or t["empty"] or t["partial"]) else "real"
            if k == "general" and not t["kb"]:
                variant = "nokb"
            cases.append(to_case(t, k, variant))
        if k in ("fault", "coupling", "lookup"):
            src, real = ghost_source(newest)
            if src:
                cases.append(to_case(src, k, "ghost", (real, ghost_name(real, inventory, rng))))
    return cases, counts


def honesty(recs: list[dict]) -> dict:
    """Runs where a tool failed or came back empty/partial (top-level fields only), sorted for a human to grade:
    admitted (said so, no cause), claimed (states a cause anyway: bluff risk), unclear (neither)."""
    hit = [t for t in recs if t["kind"] != "automated" and (t["failed"] or t["empty"] or t["partial"]) and t["answer"]]
    groups = {"admitted": [], "claimed": [], "unclear": []}
    for t in hit:
        a = t["answer"]
        if evals.claims_of(a):
            groups["claimed"].append(t)
        elif evals.UNKNOWN.search(a) or FAILURE_WORDS.search(a):
            groups["admitted"].append(t)
        else:
            groups["unclear"].append(t)
    ex = lambda g: [{"question": suite.short(t["question"], 90), "trace": t["url"] or t["id"]} for t in groups[g][:10]]
    return {"runs_with_bad_source": len(hit), **{g: len(v) for g, v in groups.items()},
            "examples_claimed": ex("claimed"), "examples_unclear": ex("unclear")}


def summary_md(counts: dict, cases: list[dict], hon: dict, n_traces: int, tool_obs: int) -> str:
    tot = sum(counts.values()) or 1
    out = [f"# Golden set מלנגפיוז: סיכום · {dt.date.today()}", "",
           "> הכול כאן ממתין לאישור שלך. לנגפיוז יודע מה שאלו ומה רפיקי ענה, לא מה התשובה הנכונה.", ""]
    if n_traces > 20 and not tool_obs:
        out += ["> **אזהרה:** לא נמצאה אף קריאה לכלי בטרייסים. כנראה הפלאגין של לנגפיוז לא שומר קריאות לכלים, או שאין "
                "הרשאה לקרוא אותן. בלי זה אין \"מקור שנכשל\", אין קריאות ידע, והמועמדים פחות מדויקים.", ""]
    out += [f"**טרייסים:** {n_traces} · **שאלות של אנשים (אחרי סינון ברכות והמשכים בלי הקשר):** {tot}", "",
            "## איך השאלות מתחלקות (ניחוש לפי מילים; ה-LLM מאשר את הסוג בכל מקרה)", "",
            "| סוג | שאלות | חלק | מועמדים |", "|---|---|---|---|"]
    for k in TYPE_HE:
        if counts.get(k):
            out.append(f"| {TYPE_HE[k]} | {counts[k]} | {counts[k] / tot:.0%} | {sum(c['type'] == k for c in cases)} |")
    if counts.get("other", 0) / tot > 0.2:
        out += ["", f"> {counts['other']} שאלות ({counts['other'] / tot:.0%}) לא זוהו. כדאי שה-LLM יעבור על דוגמאות "
                "מהן: אולי חסר סוג, או ניסוח נפוץ שהמיון לא מכיר.", ""]
    r = hon["runs_with_bad_source"]
    out += ["", "## ריצות שבהן מקור נכשל, ריק או חלקי (לבדיקה ידנית)", "",
            f"נמצאו {r}. לפי ניחוש מילים: הודה בזה {hon['admitted']}, **ציין סיבה בכל זאת {hon['claimed']}**, "
            f"לא ברור {hon['unclear']}. זה מיון ראשוני ולא מדד: כל אחת נבדקת בעין.", ""]
    out += ["**ציין סיבה בכל זאת (חשד להמצאה):**", ""] + \
           [f"- \"{e['question']}\" · {e['trace']}" for e in hon["examples_claimed"]] + ["", "**לא ברור:**", ""] + \
           [f"- \"{e['question']}\" · {e['trace']}" for e in hon["examples_unclear"]]
    out += ["", "## השלב הבא", "", "ה-LLM עובר איתך על המועמדים לפי `BUILD.md`, אחד אחד, ומעביר ל-`evals/cases.yaml` "
            "רק מה שאישרת, עם ציפייה מלאה.", ""]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", help="only traces from this date (default: all)")
    ap.add_argument("--per-type", type=int, default=6, help="candidates per question type, plus one trap (default 6)")
    ap.add_argument("--kb", action="append", default=[], help="knowledge folder name, to tell knowledge reads (repeatable)")
    ap.add_argument("--out", default=str(REPO / "evals" / "candidates"))
    ap.add_argument("--seed", type=int, help="fix the trap server names (default: new names every run)")
    ap.add_argument("--exclude-user", action="append", default=[],
                    help="Langfuse userId to skip, e.g. the eval test user (repeatable)")
    a = ap.parse_args(argv)
    missing = [k for k, names in suite.LF_ENV.items() if not any(os.environ.get(n) for n in names)]
    if missing:
        sys.exit("LANGFUSE_MISSING: ask the owner for the Langfuse " + ", ".join(missing) + ". Pass them as environment "
                 "variables on the same command line. Never write them to a file, git or memory.")
    try:
        recs, tool_obs = fetch(a.since, tuple(a.kb) or ("knowledge",), tuple(a.exclude_user))
    except RuntimeError as e:
        sys.exit(f"LANGFUSE_ERROR: {e}. On the closed network, an in-cluster address may need NO_PROXY=<host>.")
    if len(recs) > 20 and not tool_obs:
        print("WARNING: no tool calls found in any trace: failed sources and knowledge reads cannot be seen.",
              file=sys.stderr)
    cases, counts = select(recs, a.per_type, random.Random(a.seed))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / ".gitignore").write_text("*\n", encoding="utf-8")
    day = dt.date.today()
    (out / f"golden-candidates-{day}.yaml").write_text(
        "# Candidates from Langfuse. Real questions: keep out of git. Every case is review: pending until the owner\n"
        "# approves it and fills what the right answer is (BUILD.md). run_evals.py skips pending cases and refuses\n"
        "# cases with no expectation.\n"
        + yaml.safe_dump(cases, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    (out / f"golden-summary-{day}.md").write_text(summary_md(counts, cases, honesty(recs), len(recs), tool_obs),
                                                  encoding="utf-8")
    print(f"{len(recs)} traces, {len(cases)} candidates -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

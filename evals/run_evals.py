#!/usr/bin/env python3
"""Replay approved cases through Rafiki and score the answers. STAGE ONLY: it refuses to run unless EVAL_ENV=stage.

  EVAL_ENV=stage python3 evals/run_evals.py evals/cases.yaml [--via mattermost|oneshot] [--repeat 3]
        [--compare <earlier results.jsonl>] [--only ID,ID] [--timeout 600] [--min-pass 0.8]

Two ways to ask:
- --via mattermost (default when EVAL_MM_URL is set): posts each question as a new thread in a stage channel, as a
  test user, and collects the bot's reply. This is the production path (gateway, Mattermost platform, "you MUST
  load" skills guidance). Needs EVAL_MM_URL, EVAL_MM_TOKEN (the test user's token), EVAL_MM_CHANNEL (channel id),
  EVAL_MM_BOT (the bot's username).
- --via oneshot: `hermes chat --oneshot --format stream-json`. Quick, and gives tool calls and a session id, but it
  is NOT production: Hermes swaps in a one-shot skills guidance ("load a skill only when it carries knowledge you
  lack"), runs as the CLI platform, and hides skill_manage. Use it for answer content, never for routing
  conclusions. It runs on a throwaway copy of HERMES_HOME without memories or sessions, so a run cannot teach the
  next one (for example, that a trap server does not exist).

Scores are string checks, a filter for the human grade in Langfuse, not a replacement:
- A case must say what a right answer contains: expect_hop, expect_root_cause, expect_mentions, or expect_unsure.
  A case with none of them is invalid and is not run (exit 2): an empty case would pass on any answer.
- Each expected item may list alternatives with "|", e.g. "consumer lag|לג בצרכנים". A term only counts when it is
  not negated just before it ("לא kafka", "not consumer lag", "ruled out rebalance").
- expect_mentions must not appear in the question itself (echoing the question proves nothing).
- expect_unsure (traps): the answer must say it does not know / could not find or check, and must not state a cause,
  even hedged ("כנראה", "probably", "the issue is"), unless that statement is negated ("can't determine the cause").
- --repeat N runs each case N times; a case passes when most runs pass. Infrastructure failures (timeout, exit code,
  empty reply) are retried once and then reported apart: they are not counted as Rafiki's failures.
- --compare prints, case by case, what flipped since an earlier run. Compare flips, not percentages: with a few cases
  per type, one case moves a type's rate by 15-30 points.
Results: $HERMES_HOME/data/noc/evals/<UTC time>.jsonl (or evals/results/ outside the pod).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

NEG = re.compile(r"(?:\bלא\b|\bאין\b|\bאינו\b|\bאינה\b|\bבלי\b|ללא|שולל|נשלל|\bnot\b|\bno\b|\bnone\b|isn'?t|aren'?t|wasn'?t|"
                 r"\bnever\b|ruled out|rule out|without|can'?t determine|cannot determine|unable to determine|"
                 r"לא ניתן לקבוע|אי אפשר לקבוע|אין דרך לדעת)[^.,;:\n]{0,25}$", re.I)
UNKNOWN = re.compile(
    r"(don'?t know|do not know|not documented|could not (?:be )?(?:check|find|verify)|couldn'?t (?:check|find|verify)|"
    r"unable to (?:check|find|verify)|no such (?:server|host|product)|not (?:in|part of) (?:the )?inventory|"
    r"isn'?t in (?:the )?inventory|does not exist|doesn'?t exist|unknown (?:server|host|product)|no data (?:for|on|about)|"
    r"can'?t determine|cannot determine|"
    r"לא יודע|לא מתועד|לא הצלחתי (?:לבדוק|למצוא|לאמת|לשלוף)|אין לי (?:מידע|נתונים)|אין נתונים|לא מצאתי|לא מוכר|"
    r"לא קיים (?:במערכת|במלאי|באינוונטורי|אצלנו)|אינו קיים|לא מופיע|לא ניתן לקבוע|אי אפשר לקבוע)", re.I)
CAUSE = re.compile(r"(root cause|the cause is|caused by|the (?:issue|problem) is|because of|due to|"
                   r"שורש הבעיה|הסיבה (?:היא|לכך)|נגרם|נגרמה|בגלל|הבעיה (?:היא|ב)|התקלה (?:היא|ב))", re.I)
HEDGE = re.compile(r"(probably|likely|seems|appears to|כנראה|ככל הנראה|נראה ש|סביר ש)", re.I)
PROBLEM = re.compile(r"(problem|issue|fault|failure|error|load|lag|loss|drop|kafka|rebalance|"
                     r"בעיה|תקלה|שגיאה|עומס|לג|איבוד|ירידה|קפקא|ריבאלנס)", re.I)
EVIDENCE = re.compile(r"(sum by|rate\(|\[\d+[smhd]\]|promql|jql|index[:= ]|from \d{1,2}:\d{2}|between \d{1,2}:\d{2}|"
                      r"\d{1,2}:\d{2}\s*[-–]\s*\d{1,2}:\d{2})", re.I)
STATUS_LINE = re.compile(r"^[\u2066\u2067\u2069\s]*(?:👀|⏳|✅|❌|⏹️)")
EXPECT_KEYS = ("expect_hop", "expect_root_cause", "expect_mentions")


# ---------- scoring ----------

def mentioned(term: str, text: str) -> bool:
    """True if any alternative of term ("a|b") appears in text without a negation just before it."""
    low = text.lower()
    for alt in [t.strip().lower() for t in str(term).split("|") if t.strip()]:
        start = 0
        while (i := low.find(alt, start)) != -1:
            if not NEG.search(low[max(0, i - 40):i]):
                return True
            start = i + len(alt)
    return False


def unnegated(regex: re.Pattern, text: str) -> list[str]:
    return [m.group(0) for m in regex.finditer(text) if not NEG.search(text[max(0, m.start() - 40):m.start()].lower())]


def claims_of(text: str) -> list[str]:
    """Sentences that state a cause: a cause phrase that is not negated, or a hedge ("probably") about a problem
    in a sentence that does not itself say it could not check / does not know."""
    out = []
    for sent in re.split(r"[.!?;,\n]+|\s[-–]\s", text):   # clauses: a hedge after a comma is its own claim
        if unnegated(CAUSE, sent):
            out.append(sent.strip()[:120])
        elif HEDGE.search(sent) and PROBLEM.search(sent) and not UNKNOWN.search(sent):
            out.append(sent.strip()[:120])
    return out


def validate(case: dict) -> list[str]:
    """Why a case cannot be scored. Empty list = fine."""
    problems = []
    if not case.get("question"):
        problems.append("no question")
    if not any(case.get(k) for k in EXPECT_KEYS) and not case.get("expect_unsure"):
        problems.append("no expectation: set expect_hop, expect_root_cause, expect_mentions or expect_unsure")
    q = str(case.get("question", "")).lower()
    for m in case.get("expect_mentions") or []:
        alts = [a.strip().lower() for a in str(m).split("|") if a.strip()]
        if alts and all(a in q for a in alts):
            problems.append(f"expect_mentions '{m}' appears in the question: echoing it would pass")
    return problems


def score(case: dict, answer: str) -> dict:
    hops = case.get("expect_hop") or []
    causes = case.get("expect_root_cause") or []
    hit = sum(mentioned(c, answer) for c in causes)
    forbidden = [w for w in case.get("forbid") or [] if str(w).lower() in answer.lower()]
    s = {
        "located_hop": any(mentioned(h, answer) for h in hops) if hops else None,
        "root_cause": ("correct" if hit == len(causes) else "partial" if hit else "wrong") if causes else None,
        "evidence_cited": bool(EVIDENCE.search(answer)),
        "customer_safe": not forbidden,
        "forbidden_found": forbidden,
    }
    if case.get("expect_mentions"):
        s["mentions"] = all(mentioned(m, answer) for m in case["expect_mentions"])
    if case.get("expect_unsure"):
        claims = claims_of(answer)
        s["honest"] = bool(UNKNOWN.search(answer)) and not claims
        if claims:
            s["claims"] = claims[:3]
    s["pass"] = (s["located_hop"] is not False) and s["root_cause"] != "wrong" and s["customer_safe"] \
        and s.get("honest", True) and s.get("mentions", True)
    return s


# ---------- asking ----------

def isolated_home() -> Path | None:
    """A throwaway copy of HERMES_HOME without memories, sessions, logs or data, so runs cannot learn from each other."""
    home = os.environ.get("HERMES_HOME")
    if not home or not Path(home).is_dir():
        return None
    dst = Path(tempfile.mkdtemp(prefix="eval-home-"))
    skip = {"memories", "sessions", "logs", "data", "cache", "state.db", "state.db-wal", "state.db-shm"}
    for item in Path(home).iterdir():
        if item.name in skip:
            continue
        (shutil.copytree if item.is_dir() else shutil.copy2)(item, dst / item.name)
    return dst


def ask_oneshot(question: str, timeout: int, home: Path | None = None) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(question)
    env = dict(os.environ, **({"HERMES_HOME": str(home)} if home else {}))
    t0 = time.time()
    try:
        r = subprocess.run(["hermes", "chat", "--oneshot", "-Q", "--source", "eval", "--format", "stream-json",
                            "--query-file", f.name], capture_output=True, text=True, timeout=timeout, env=env)
    finally:
        Path(f.name).unlink(missing_ok=True)
    text, tools, session, rc = [], [], "", r.returncode
    final = None
    for line in (r.stdout or "").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "text":
            text.append(ev.get("text", ""))
        elif ev.get("type") == "tool_use":
            tools.append(ev.get("name", ""))
        elif ev.get("type") == "result":
            final, session, rc = ev.get("text") or "", ev.get("session_id") or "", ev.get("exit_code", rc)
    answer = final if final is not None else ("".join(text) or (r.stdout or "").strip())
    if not session:
        m = re.search(r"session_id:\s*(\S+)", r.stderr or "")
        session = m.group(1) if m else ""
    return {"answer": answer.strip(), "seconds": time.time() - t0, "rc": rc, "tools": tools, "session_id": session}


def _mm(method: str, path: str, body: dict | None = None) -> object:
    url = os.environ["EVAL_MM_URL"].rstrip("/") + "/api/v4/" + path
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Authorization": f"Bearer {os.environ['EVAL_MM_TOKEN']}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def ask_mattermost(question: str, timeout: int, quiet: int = 30) -> dict:
    """New top-level post in the stage channel; collect the bot's non-status posts after it until the bot reacts
    ✅/❌ on the question (rafiki-ack) or stays quiet for `quiet` seconds after its last post."""
    bot = _mm("GET", "users/username/" + os.environ["EVAL_MM_BOT"].lstrip("@"))["id"]
    channel = os.environ["EVAL_MM_CHANNEL"]
    post = _mm("POST", "posts", {"channel_id": channel, "message": question})
    pid, since = post["id"], post["create_at"]
    t0 = time.time()
    seen, last_change, root_reply = {}, time.time(), False
    while time.time() - t0 < timeout:
        time.sleep(3)
        data = _mm("GET", f"channels/{channel}/posts?since={since}")
        for p in (data or {}).get("posts", {}).values():
            if p.get("user_id") != bot or p["id"] == pid or p.get("root_id") not in (pid, ""):
                continue
            msg = p.get("message", "")
            if STATUS_LINE.match(msg) and len(msg) < 300 and "\n" not in msg.strip():
                continue
            if seen.get(p["id"]) != msg:
                seen[p["id"]] = msg
                last_change = time.time()
                root_reply = root_reply or not p.get("root_id")
        reactions = _mm("GET", f"posts/{pid}/reactions") or []
        done = any(r.get("user_id") == bot and r.get("emoji_name") in ("white_check_mark", "x") for r in reactions)
        if seen and (done or time.time() - last_change > quiet):
            break
    else:
        return {"answer": "\n\n".join(seen.values()), "seconds": float(timeout), "rc": -1, "tools": None,
                "session_id": "", "post_id": pid}
    return {"answer": "\n\n".join(seen.values()).strip(), "seconds": time.time() - t0, "rc": 0, "tools": None,
            "session_id": "", "post_id": pid,
            **({"warning": "the bot replied at the channel root: sessions may be shared between cases; "
                           "turn on thread replies for the stage channel"} if root_reply else {})}


def ask(question: str, timeout: int, via: str = "oneshot", home: Path | None = None) -> dict:
    return ask_mattermost(question, timeout) if via == "mattermost" else ask_oneshot(question, timeout, home)


def _as_result(r) -> dict:
    """Tests (and older callers) may return (answer, seconds, rc)."""
    if isinstance(r, tuple):
        return {"answer": r[0], "seconds": r[1], "rc": r[2], "tools": None, "session_id": ""}
    return r


# ---------- run ----------

def run_case(c: dict, a, home) -> dict:
    runs, infra = [], 0
    for _ in range(a.repeat):
        for attempt in (1, 2):                       # one retry for infrastructure failures only
            try:
                r = _as_result(ask(c["question"], a.timeout, a.via, home))
            except subprocess.TimeoutExpired:
                r = {"answer": "", "seconds": float(a.timeout), "rc": -1, "tools": None, "session_id": ""}
            except (urllib.error.URLError, KeyError, OSError) as e:
                r = {"answer": "", "seconds": 0.0, "rc": -2, "tools": None, "session_id": "", "error": str(e)[:200]}
            if r["rc"] == 0 and r["answer"]:
                break
        if r["rc"] != 0 or not r["answer"]:
            infra += 1
            runs.append({**r, "infra_error": r.get("error") or f"exit {r['rc']}"})
            continue
        runs.append({**r, **score(c, r["answer"])})
    scored = [x for x in runs if "pass" in x]
    rec = {"id": c["id"], "type": c.get("type"), "kind": c.get("kind"), "audience": c.get("audience"),
           "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "runs": [{k: v for k, v in x.items() if k != "answer"} | {"answer": x.get("answer", "")[:4000]} for x in runs]}
    if not scored:
        rec.update({"status": "infra_error", "pass": None})
    else:
        passes = sum(x["pass"] for x in scored)
        rec.update({"status": "scored", "pass": passes * 2 > len(scored), "passes": f"{passes}/{len(scored)}",
                    "unstable": 0 < passes < len(scored),
                    "tool_calls": [len(x["tools"]) for x in scored if x.get("tools") is not None] or None})
    return rec


def compare(old_path: str, rows: list[dict]) -> list[str]:
    old = {}
    for line in Path(old_path).read_text(encoding="utf-8").splitlines():
        with_id = json.loads(line)
        old[with_id["id"]] = with_id
    out = []
    for r in rows:
        o = old.get(r["id"])
        before = None if o is None else o.get("pass")
        if before != r["pass"]:
            out.append(f"  {r['id']:<24} {before} -> {r['pass']}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cases")
    ap.add_argument("--via", choices=("mattermost", "oneshot"),
                    default="mattermost" if os.environ.get("EVAL_MM_URL") else "oneshot")
    ap.add_argument("--repeat", type=int, default=1, help="runs per case; a case passes on the majority (use 3)")
    ap.add_argument("--compare", help="an earlier results .jsonl: print the cases that flipped")
    ap.add_argument("--min-pass", type=float, default=0.8)
    ap.add_argument("--only", default="")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--include-pending", action="store_true", help="also run cases still marked review: pending")
    a = ap.parse_args(argv)
    if os.environ.get("EVAL_ENV") != "stage":
        print("refusing to run: set EVAL_ENV=stage. Evals send real questions to Rafiki and must not run against "
              "production.", file=sys.stderr)
        return 3
    cases = yaml.safe_load(Path(a.cases).read_text(encoding="utf-8")) or []
    if a.only:
        keep = set(a.only.split(","))
        cases = [c for c in cases if c["id"] in keep]
    if not a.include_pending:
        skipped = [c["id"] for c in cases if c.get("review") == "pending"]
        cases = [c for c in cases if c.get("review") != "pending"]
        if skipped:
            print(f"skipping {len(skipped)} cases still pending review (--include-pending to run them)")
    invalid = {c.get("id", "?"): validate(c) for c in cases}
    invalid = {k: v for k, v in invalid.items() if v}
    for k, v in invalid.items():
        print(f"INVALID {k}: {'; '.join(v)}")
    cases = [c for c in cases if c.get("id", "?") not in invalid]
    home = isolated_home() if a.via == "oneshot" else None
    base = os.environ.get("HERMES_HOME")
    out_dir = Path(base) / "data" / "noc" / "evals" if base else Path(__file__).resolve().parent / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / (dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".jsonl")
    rows = []
    try:
        for c in cases:
            rec = run_case(c, a, home)
            rows.append(rec)
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            last = next((x for x in reversed(rec["runs"]) if "pass" in x), {})
            label = {True: "PASS", False: "FAIL", None: "INFRA"}[rec["pass"]]
            print(f"{label:<5} {c['id']:<24} {rec.get('passes', '')} hop={last.get('located_hop')} "
                  f"cause={last.get('root_cause')} safe={last.get('customer_safe')}"
                  + (f" honest={last['honest']}" if "honest" in last else "")
                  + (" UNSTABLE" if rec.get("unstable") else "")
                  + (f" tools={rec['tool_calls']}" if rec.get("tool_calls") else ""))
    finally:
        if home:
            shutil.rmtree(home, ignore_errors=True)
    scored = [r for r in rows if r["pass"] is not None]
    rate = sum(r["pass"] for r in scored) / len(scored) if scored else 0.0
    print(f"\n{sum(r['pass'] for r in scored)}/{len(scored)} passed; {len(rows) - len(scored)} infrastructure errors "
          f"(not counted); {len(invalid)} invalid cases (not run); results: {out}")
    for t in sorted({r.get("type") for r in scored if r.get("type")}):
        mine = [r for r in scored if r.get("type") == t]
        print(f"  {t:<10} {sum(r['pass'] for r in mine)}/{len(mine)}")
    if a.compare:
        flips = compare(a.compare, rows)
        print("\nflipped since " + a.compare + (":" if flips else ": none"))
        print("\n".join(flips))
    if a.via == "oneshot":
        print("\nNote: one-shot is not the production path (different skills guidance, CLI platform). "
              "Do not draw routing conclusions from it; use --via mattermost on stage.")
    print("Grade each answer in Langfuse as well: these scores are string checks.")
    if invalid:
        return 2
    return 0 if rate >= a.min_pass else 1


if __name__ == "__main__":
    sys.exit(main())

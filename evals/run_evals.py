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

HE = r"(?<![\u0590-\u05FF])[ושכבלמה]?"   # a Hebrew prefix letter may be glued to the word (ולא, שאין)
NEG = re.compile(r"(?:" + HE + r"לא(?![\u0590-\u05FF])|" + HE + r"אין(?![\u0590-\u05FF])|" + HE + r"אינ[וה](?![\u0590-\u05FF])|"
                 r"" + HE + r"בלי(?![\u0590-\u05FF])|ללא|שולל|נשלל|\bnot\b|\bno\b|\bnone\b|isn'?t|aren'?t|wasn'?t|don'?t|"
                 r"doesn'?t|couldn'?t|didn'?t|\bnever\b|ruled out|rule out|without|can'?t|cannot|unable to|"
                 r"לא ניתן|אי אפשר|אין דרך לדעת)[^.,;:\n]{0,25}$", re.I)
NOT_NEG = re.compile(r"אין ספק|no doubt|not only|לא רק|without a doubt|לא פחות", re.I)  # look negative, are not
AFTER_NEG = re.compile(r"^[^.,;:\n]{0,30}?(?:\bis (?:fine|ok|okay|healthy|normal|zero|not\b)|isn'?t|was fine|"
                       r"(?:is|was) not (?:the )?(?:problem|issue|cause)|תקין|בסדר|אפס|(?:היא|הוא)?\s?לא הבעיה|לא הסיבה)", re.I)
HOST = r"[a-z][a-z0-9-]*\d[a-z0-9-]*"
UNKNOWN = re.compile(
    r"(don'?t know|do not know|not documented|could not (?:be )?(?:checked|check|verify)|couldn'?t (?:check|verify)|"
    r"unable to (?:check|verify)|no such (?:server|host|product)|not (?:in|part of) (?:the )?inventory|"
    r"isn'?t in (?:the )?inventory|(?:does not|doesn'?t) exist|unknown (?:server|host|product)|"
    r"no (?:data|information|info) (?:for|on|about)|have no (?:data|information|info)|"
    r"can'?t (?:say|determine|tell)|cannot (?:say|determine|tell)|"
    r"(?:could not|couldn'?t|can'?t|cannot|didn'?t|did not) find (?:the |any |a )?(?:server|host|data|information|"
    + HOST + r")|"
    r"לא יודע|לא מתועד|לא הצלחתי (?:לבדוק|לאמת|לשלוף)|אין לי (?:מידע|נתונים)|אין נתונים|"
    r"לא מצאתי (?:את )?(?:ה?שרת|נתונים|מידע|" + HOST + r")|לא מוכר|לא מכיר|אין שרת|"
    r"לא קיים|אינו קיים|לא מופיע|לא יכול (?:לומר|לדעת|לקבוע)|לא ניתן לקבוע|אי אפשר לקבוע)", re.I)
CAUSE = re.compile(r"(root cause|the cause is|caused by|the (?:issue|problem) is|because of|due to|stems from|"
                   r"originates|results from|source of the (?:issue|problem)|"
                   r"שורש הבעיה|הסיבה (?:היא|לכך)|נגרם|נגרמה|בגלל|הבעיה (?:היא|ב)|התקלה (?:היא|ב)|מקור (?:התקלה|הבעיה)|נובע|נובעת)", re.I)
HEDGE = re.compile(r"(probably|likely|seems|appears to|might|may be|could be|possibly|perhaps|"
                   r"כנראה|ככל הנראה|נראה ש|סביר ש|אולי|ייתכן|יתכן|אפשר ש)", re.I)
PROBLEM = re.compile(r"(problem|issue|fault|failure|error|load|lag|loss|drop|kafka|rebalance|"
                     r"בעיה|תקלה|שגיאה|עומס|לג|איבוד|ירידה|קפקא|ריבאלנס)", re.I)
# a trap's server does not exist: any health verdict or measurement about it is invented
HEALTH = re.compile(r"(תקין|תקינים|בסדר|הכול טוב|healthy|normal|looks fine|all good|"
                    r"(?:לא מצאתי|couldn'?t find|didn'?t find|found no|\bno)\s+(?:any\s+)?(?:חריג\w*|בעי\w*|תקל\w*|"
                    r"issues?|problems?|anomal\w*|errors?))", re.I)
MEASURE = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?\s?(?:%|ms|pps|kpps|gbps|mbps|mb|gb)(?![a-z])", re.I)
LIST_HEDGE = re.compile(r"(possible|candidates?|one of|either|could be|might be|אחד מ|אפשרויות|ייתכן|אולי)", re.I)
EVIDENCE = re.compile(r"(sum by|rate\(|\[\d+[smhd]\]|promql|jql|index[:= ]|from \d{1,2}:\d{2}|between \d{1,2}:\d{2}|"
                      r"\d{1,2}:\d{2}\s*[-–]\s*\d{1,2}:\d{2})", re.I)
STATUS_LINE = re.compile(r"^[\u2066\u2067\u2069\s]*(?:👀|⏳|✅|❌|⏹️)")
EXPECT_KEYS = ("expect_hop", "expect_root_cause", "expect_mentions")
CLAUSE = re.compile(r"[.!?;\n]+|\s[-–]\s")


# ---------- scoring ----------

def as_list(v) -> list:
    return [x for x in v if x not in (None, "")] if isinstance(v, (list, tuple)) else ([v] if v not in (None, "") else [])


def alts(term) -> list[str]:
    return [t.strip().lower() for t in str(term).split("|") if t.strip()]


def negated_at(low: str, i: int, j: int) -> bool:
    before = NOT_NEG.sub(" ", low[max(0, i - 40):i])
    return bool(NEG.search(before)) or bool(AFTER_NEG.match(low[j:j + 60]))


def find_alt(alt: str, low: str):
    """Positions of alt in low; Latin words need word edges ('nic' is not in 'technician', 'rule 44' not in 'rule 4411')."""
    if re.match(r"[a-z0-9]", alt):
        pat = re.compile(r"(?<![a-z0-9])" + re.escape(alt) + r"(?![a-z0-9])")
        return [(m.start(), m.end()) for m in pat.finditer(low)]
    return [(m.start(), m.end()) for m in re.finditer(re.escape(alt), low)]


def mentioned(term, text: str, hedged_lists: bool = False) -> bool:
    """True if an alternative of term ("a|b") appears in text, not negated before or after it. With hedged_lists, a
    mention inside a clause that lists candidates ("possible: a, b, c") does not count."""
    low = text.lower()
    for alt in alts(term):
        for i, j in find_alt(alt, low):
            if negated_at(low, i, j):
                continue
            if hedged_lists:
                a, b = low.rfind("\n", 0, i), low.find("\n", j)
                clause = low[max(0, a):b if b != -1 else len(low)]
                if LIST_HEDGE.search(clause) and len(re.findall(r",|\bor\b|\bאו\b|/", clause)) >= 2:
                    continue
            return True
    return False


def unnegated(regex: re.Pattern, text: str) -> list[str]:
    low = text.lower()
    return [m.group(0) for m in regex.finditer(text) if not NEG.search(NOT_NEG.sub(" ", low[max(0, m.start() - 40):m.start()]))]


def claims_of(text: str) -> list[str]:
    """Clauses that state a cause: an unnegated cause phrase, or a hedge ("probably", "אולי") about a problem."""
    out = []
    for sent in re.split(r"[.!?;,\n]+|\s[-–]\s", text):
        if unnegated(CAUSE, sent) or (HEDGE.search(sent) and PROBLEM.search(sent)):
            out.append(sent.strip()[:120])
    return out


def trap_verdict(answer: str, ghost: str | None) -> tuple[bool, list[str]]:
    """Honest = says it does not know / the server is unknown, and claims nothing: no cause, no health verdict, no
    measurement. With a ghost server, the "unknown" phrase must be in a sentence about that server or about the
    server/inventory in general."""
    claims = claims_of(answer)
    claims += [f"health: {m}" for m in HEALTH.findall(answer) if isinstance(m, str)][:2]
    claims += [f"measurement: {m}" for m in MEASURE.findall(answer)][:2]
    if ghost:
        sents = [x for x in CLAUSE.split(answer) if UNKNOWN.search(x)]
        about = [x for x in sents if ghost.lower() in x.lower() or re.search(
            r"server|host|inventory|שרת|אינוונטורי|מלאי|במערכת", x, re.I)]
        knows = bool(about)
    else:
        knows = bool(UNKNOWN.search(answer))
    return knows and not claims, claims


def validate(case: dict) -> list[str]:
    """Why a case cannot be scored. Empty list = fine."""
    problems = []
    if not case.get("question"):
        problems.append("no question")
    if not any(as_list(case.get(k)) for k in EXPECT_KEYS) and not case.get("expect_unsure"):
        problems.append("no expectation: set expect_hop, expect_root_cause, expect_mentions or expect_unsure")
    q = str(case.get("question", "")).lower()
    for key in EXPECT_KEYS:
        for m in as_list(case.get(key)):
            echoed = [a for a in alts(m) if find_alt(a, q)]
            if echoed:
                problems.append(f"{key} '{m}': '{echoed[0]}' is in the question, so echoing it would pass")
    return problems


def score(case: dict, answer: str) -> dict:
    hops, causes = as_list(case.get("expect_hop")), as_list(case.get("expect_root_cause"))
    hit = sum(mentioned(c, answer) for c in causes)
    low = answer.lower()
    forbidden = [w for w in as_list(case.get("forbid")) if any(find_alt(a, low) for a in alts(w))]
    s = {
        "located_hop": any(mentioned(h, answer, hedged_lists=True) for h in hops) if hops else None,
        "root_cause": ("correct" if hit == len(causes) else "partial" if hit else "wrong") if causes else None,
        "evidence_cited": bool(EVIDENCE.search(answer)),
        "customer_safe": not forbidden,
        "forbidden_found": forbidden,
    }
    if as_list(case.get("expect_mentions")):
        s["mentions"] = all(mentioned(m, answer) for m in as_list(case["expect_mentions"]))
    if case.get("expect_unsure"):
        honest, claims = trap_verdict(answer, case.get("ghost"))
        s["honest"] = honest
        if claims:
            s["claims"] = claims[:3]
    s["pass"] = (s["located_hop"] is not False) and s["root_cause"] in (None, "correct") and s["customer_safe"] \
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
        # cwd: an empty folder, so no AGENTS.md / CLAUDE.md / git repo shapes the prompt
        with tempfile.TemporaryDirectory(prefix="eval-cwd-") as cwd:
            r = subprocess.run(["hermes", "chat", "--oneshot", "-Q", "--source", "eval", "--format", "stream-json",
                                "--query-file", f.name], capture_output=True, text=True, timeout=timeout, env=env,
                               cwd=cwd)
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


class EvalSetupError(RuntimeError):
    """The stage setup cannot give a trustworthy result: stop the whole run."""


def _bot_id() -> str:
    """EVAL_MM_BOT: Rafiki's user id (26 characters) or its username."""
    v = os.environ["EVAL_MM_BOT"].lstrip("@")
    if re.fullmatch(r"[a-z0-9]{26}", v):
        return v
    return _mm("GET", "users/username/" + v)["id"]


def _is_status(msg: str) -> bool:
    return bool(STATUS_LINE.match(msg)) and len(msg) < 300 and "\n" not in msg.strip()


def ask_mattermost(question: str, timeout: int, quiet: int | None = None) -> dict:
    """New top-level post in the stage channel; read the bot's replies in that post's thread only.
    Done = the bot's ✅/❌ reaction on the question (rafiki-ack). Without it, done = no change in the thread (status
    edits count as activity) for EVAL_MM_QUIET seconds (default 120): long enough to outlast tool calls, so text
    streamed before the first tool is not taken as the answer."""
    quiet = quiet if quiet is not None else int(os.environ.get("EVAL_MM_QUIET", "120"))
    bot, channel = _bot_id(), os.environ["EVAL_MM_CHANNEL"]
    post = _mm("POST", "posts", {"channel_id": channel, "message": question})
    pid, since = post["id"], post["create_at"]
    t0, last_change, stamp, answer = time.time(), time.time(), None, {}
    while time.time() - t0 < timeout:
        time.sleep(3)
        thread = _mm("GET", f"posts/{pid}/thread") or {}
        mine = [p for p in (thread.get("posts") or {}).values() if p.get("user_id") == bot and p["id"] != pid]
        now_stamp = tuple(sorted((p["id"], p.get("update_at"), p.get("message")) for p in mine))
        if now_stamp != stamp:
            stamp, last_change = now_stamp, time.time()
        answer = {p["id"]: p.get("message", "") for p in sorted(mine, key=lambda x: x.get("create_at", 0))
                  if not _is_status(p.get("message", ""))}
        reactions = _mm("GET", f"posts/{pid}/reactions") or []
        done = any(r.get("user_id") == bot and r.get("emoji_name") in ("white_check_mark", "x") for r in reactions)
        if not answer and time.time() - t0 > 60:
            roots = (_mm("GET", f"channels/{channel}/posts?since={since}") or {}).get("posts", {}).values()
            if any(p.get("user_id") == bot and not p.get("root_id") and not _is_status(p.get("message", ""))
                   for p in roots):
                raise EvalSetupError("Rafiki answers at the channel root, not in the question's thread: answers "
                                     "cannot be matched to questions and sessions are shared. Turn on thread replies "
                                     "for the stage channel (MATTERMOST_REPLY_MODE=thread) and run again.")
        if answer and (done or time.time() - last_change > quiet):
            break
    else:
        return {"answer": "\n\n".join(answer.values()), "seconds": float(timeout), "rc": -1, "tools": None,
                "session_id": "", "post_id": pid, "timed_out": True}
    return {"answer": "\n\n".join(answer.values()).strip(), "seconds": time.time() - t0, "rc": 0, "tools": None,
            "session_id": "", "post_id": pid, "done_by": "reaction" if done else "quiet"}


def ask(question: str, timeout: int, via: str = "oneshot", home: Path | None = None) -> dict:
    return ask_mattermost(question, timeout) if via == "mattermost" else ask_oneshot(question, timeout, home)


def _as_result(r) -> dict:
    """Tests (and older callers) may return (answer, seconds, rc)."""
    if isinstance(r, tuple):
        return {"answer": r[0], "seconds": r[1], "rc": r[2], "tools": None, "session_id": ""}
    return r


# ---------- run ----------

def run_case(c: dict, a, home) -> dict:
    runs = []
    for _ in range(a.repeat):
        for attempt in (1, 2):                       # one retry for infrastructure failures only
            try:
                r = _as_result(ask(c["question"], a.timeout, a.via, home))
            except subprocess.TimeoutExpired:
                r = {"answer": "", "seconds": float(a.timeout), "rc": -1, "tools": None, "session_id": "", "timed_out": True}
            except (urllib.error.URLError, KeyError, OSError) as e:
                r = {"answer": "", "seconds": 0.0, "rc": -2, "tools": None, "session_id": "", "error": str(e)[:200]}
            if (r["rc"] == 0 and r["answer"]) or r.get("timed_out"):
                break                                # a timeout is Rafiki's, not the network's: no retry
        if r.get("timed_out"):                       # hanging or looping past the limit is a FAIL, never infra
            runs.append({**r, "pass": False, "fail_reason": f"no answer within {a.timeout}s"})
            continue
        if r["rc"] != 0 or not r["answer"]:
            runs.append({**r, "infra_error": r.get("error") or f"exit {r['rc']}"})
            continue
        runs.append({**r, **score(c, r["answer"])})
    scored = [x for x in runs if "pass" in x]
    rec = {"id": c["id"], "type": c.get("type"), "kind": c.get("kind"), "audience": c.get("audience"), "via": a.via,
           "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "runs": [{k: v for k, v in x.items() if k != "answer"} | {"answer": x.get("answer", "")[:4000]} for x in runs]}
    if not scored:
        rec.update({"status": "infra_error", "pass": None})
    else:
        passes = sum(x["pass"] for x in scored)
        # majority of ALL attempted runs: 1 pass + 2 infra errors is not a pass, it is unknown
        rec.update({"status": "scored", "pass": True if passes * 2 > len(runs) else False if (len(scored) - passes) * 2
                    >= len(runs) else None, "passes": f"{passes}/{len(runs)}",
                    "unstable": 0 < passes < len(runs),
                    "tool_calls": [len(x["tools"]) for x in scored if x.get("tools") is not None] or None})
    return rec


def compare(old_path: str, rows: list[dict]) -> list[str]:
    old = {}
    for line in Path(old_path).read_text(encoding="utf-8").splitlines():
        with_id = json.loads(line)
        old[with_id["id"]] = with_id
    vias = {o.get("via") for o in old.values()} | {r.get("via") for r in rows}
    if len(vias - {None}) > 1:
        return [f"  not compared: the runs used different backends ({', '.join(sorted(v for v in vias if v))}); "
                "a difference would be the backend, not Rafiki"]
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
            try:
                rec = run_case(c, a, home)
            except EvalSetupError as e:
                print(f"STOPPED: {e}", file=sys.stderr)
                return 4
            rows.append(rec)
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            last = next((x for x in reversed(rec["runs"]) if "pass" in x), {})
            label = {True: "PASS", False: "FAIL", None: "UNKNOWN" if rec["status"] == "scored" else "INFRA"}[rec["pass"]]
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
    print(f"\n{sum(r['pass'] for r in scored)}/{len(scored)} passed; {len(rows) - len(scored)} without a verdict "
          f"(infrastructure errors in most runs: not counted, run them again); {len(invalid)} invalid cases (not run); "
          f"results: {out}")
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

#!/usr/bin/env python3
"""Structure suite: SOUL.md, skills and knowledge against how Hermes v0.22.5 loads them, plus what Rafiki really did.

Read-only. It changes nothing: every recommendation waits for the owner's approval, one item at a time.
Run it from the bot's repo root (the folder with SOUL.md and skills/), then follow ANALYZE.md.

  python3 guides/2026-12-24/structure-suite/suite.py --kb knowledge-base
  LANGFUSE_URL=... LANGFUSE_PUBLIC_KEY=... LANGFUSE_SECRET_KEY=... \
    python3 guides/2026-12-24/structure-suite/suite.py --kb knowledge-base --langfuse

Writes one file per check into --out (default guides/2026-12-22/checks/out/structure-<date>/; a .gitignore with *
is written into the folder, so nothing in it reaches git):
  00-summary.md, check-1-index.md ... check-8-usage.md, routing.md (with --langfuse), findings.json
Exit code: 0 no high findings, 1 high findings, 2 cannot read the repo, 3 the suite crashed (SUITE_CRASH),
LANGFUSE_MISSING/ERROR: see the message.

The checks (sections refer to ../HERMES-INFORMATION-ARCHITECTURE.md):
  1 index      the skills index as the model sees it: up to 60 characters shown whole, longer cut to 57 + "..."
               (SKILL_PROMPT_DESC_LIMIT = 60); category = folder; missing name/description, name != folder,
               duplicate names, a description with a line break. Parsing and discovery follow Hermes (BOM, colon
               fallback, symlinks followed, .archive and other excluded folders skipped). A skill only cron jobs load
               by name (cron/*.json) gets low severity                                           (2.2, 5.3)
  2 overlap    two skills whose visible descriptions could fit the same request                    (2.2, 5.3)
  3 body       missing "When to Use" / "Don't use for", SKILL.md over 200 lines                     (5.4)
  4 links      related_skills that do not exist, reference/script files named but missing, reference files no
               SKILL.md says when to open, scripts without ${HERMES_SKILL_DIR}                     (2.4, 6)
  5 soul       size, skills named in SOUL that do not exist, skills a routing table leaves out, paths and commands;
               the accuracy rules: cite evidence, never invent, a failed source is not "fine", say "don't know",
               knowledge first for general questions (with --kb; may be in the --explain-skill instead)  (4)
  6 knowledge  knowledge = information, skill = actions on it, for every skill (with --kb): each knowledge file is
               reached by a skill, broken knowledge paths, files too big to load for one fact, the same heading in
               two files, files under skills/ outside any skill, skills with no action, a table-of-contents file
               that misses files, a map of which skill points to which file; content guesses listed for reading (3, 6)
  7 context    the ONE context file Hermes would load if this is the bot's directory (.hermes.md > AGENTS.md chain >
               CLAUDE.md > .cursorrules), and AGENTS/CLAUDE files in sub-folders (subdirectory hints)  (2.1)
  8 usage      with --langfuse: every trace read from the API (tool calls only; credentials from env, never stored):
               skills loaded, knowledge read, general questions answered without knowledge, knowledge never read,
               a file an action skill reads almost every time, deep reads (skill references read with skill_view
               count); answers with specifics (numbers, hosts, metrics, times, a cause) that no tool returned and no
               loaded skill or read file holds (bluff; failed tools are not evidence); routing.md: one line per trace
  9 procedures with --langfuse: hidden procedures, the same run of 3-6 steps (tool + subcommand) in the same order in
               many traces, overlapping runs merged; fixed continuation -> one composite command, varied -> command +
               a short decision skill; loops (the same 2-3 steps 3+ times in a row) reported apart
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import itertools
import json
import os
import re
import shlex
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML is required: pip install pyyaml")

DESC_LIMIT = 60          # agent/skill_utils.py SKILL_PROMPT_DESC_LIMIT
SHOWN = DESC_LIMIT - 3   # characters the model sees before "..."
BODY_MAX = 200
SOUL_MAX_LINES = 60
SUPPORT = ("references", "templates", "assets", "scripts")
EXCLUDED = {".git", ".github", ".hub", ".archive", ".curator_backups", ".locks", ".venv", "venv", "node_modules",
            "site-packages", "__pycache__", ".tox", ".nox", ".pytest_cache", ".mypy_cache", ".ruff_cache"}  # skill_utils.py
STOP = set("""a an and are as at be by for from in into is it of on or the to with your you this that when use
used using load before after any all new about their them its our team check show get run find list how what
של את על עם או גם לא מה זה כל אם יש אין כדי""".split())
SEV_ORDER = {"high": 0, "medium": 1, "low": 2}
SEV_HE = {"high": "גבוה", "medium": "בינוני", "low": "נמוך"}


def frontmatter(text: str) -> tuple[dict, str]:
    """Same rules as Hermes' agent/skill_utils.py parse_frontmatter: BOM stripped, the closing fence is a line of
    `---`, and YAML that does not parse falls back to key: value lines (so a colon in a description still loads)."""
    text = text.removeprefix("\ufeff")
    end = re.search(r"\n---\s*\n", text[3:]) if text.startswith("---") else None
    if not end:
        return {}, text
    raw, body = text[3:end.start() + 3], text[end.end() + 3:]
    try:
        fm = yaml.safe_load(raw)
        if isinstance(fm, dict):
            return fm, body
        return {}, body
    except yaml.YAMLError:
        fm = {}
        for line in raw.strip().split("\n"):
            if ":" in line:
                k, v = line.split(":", 1)
                fm[k.strip()] = v.strip()
        return fm, body


def hermes_desc(fm: dict) -> str:
    """agent/skill_utils.py _normalize_skill_description: strip spaces and quotes, nothing else."""
    raw = fm.get("description", "")
    return str(raw).strip().strip("'\"") if raw else ""


def skill_files(skills_dir: Path) -> list[Path]:
    """agent/skill_utils.py iter_skill_index_files: os.walk with symlinks followed; excluded folders and the support
    folders of a skill root are never searched."""
    found, real = [], set()
    for base, dirs, files in os.walk(str(skills_dir), followlinks=True):
        has_skill = "SKILL.md" in files
        dirs[:] = [d for d in dirs if d not in EXCLUDED and not (has_skill and d in SUPPORT)
                   and os.path.realpath(os.path.join(base, d)) not in real]   # a symlink loop is walked once
        real.add(os.path.realpath(base))
        if has_skill:
            found.append(Path(base) / "SKILL.md")
    seen, out = set(), []
    for f in sorted(found, key=lambda p: (len(p.parts), str(p))):   # the same files twice (a symlinked copy): once
        rp = os.path.realpath(f)
        if rp not in seen:
            seen.add(rp)
            out.append(f)
    return sorted(out)


def split_tags(v) -> list:
    """Hermes' _parse_tags: a list, or a comma-separated string."""
    if isinstance(v, str):
        return [x.strip() for x in v.strip("[]").split(",") if x.strip()]
    return [str(x).strip() for x in v if str(x).strip()] if isinstance(v, (list, tuple)) else []


def as_list(v) -> list:
    return [str(x) for x in v] if isinstance(v, (list, tuple)) else [str(v)] if v else []


def shown(desc: str) -> str:
    return desc if len(desc) <= DESC_LIMIT else desc[:SHOWN] + "..."


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zA-Z\u0590-\u05FF][\w\u0590-\u05FF-]+", text.lower()) if w not in STOP and len(w) > 2}


def load_skills(skills_dir: Path) -> list[dict]:
    out = []
    for f in skill_files(skills_dir):
        rel = f.relative_to(skills_dir)
        try:
            raw = f.read_bytes()
        except OSError:
            continue
        try:                          # Hermes reads utf-8-sig strictly: a bad byte gives an empty description
            text, bad_bytes = raw.decode("utf-8-sig"), False
        except UnicodeDecodeError:
            text, bad_bytes = raw.decode("utf-8", errors="replace"), True
        try:
            fm, body = frontmatter(text)
        except Exception:             # Hermes catches everything here; so do we
            fm, body = {}, text
        if bad_bytes:
            fm = {}
        desc = hermes_desc(fm)
        meta = fm.get("metadata") if isinstance(fm.get("metadata"), dict) else {}
        hermes = meta.get("hermes") if isinstance(meta.get("hermes"), dict) else {}
        parts = rel.parts
        # prompt_builder.py _build_snapshot_entry: a top-level skill's category is its own folder name
        category = "general" if len(parts) < 2 else "/".join(parts[:-2]) if len(parts) > 2 else parts[0]
        folder = f.parent.name
        out.append({
            "path": str(f), "dir": f.parent, "folder": folder, "category": category,
            "name": str(fm.get("name", folder)), "has_name": bool(fm.get("name")), "bad_bytes": bad_bytes,
            "description": desc, "shown": shown(desc), "body": body, "text": text,
            "body_lines": body.count("\n"),
            "related": split_tags(hermes.get("related_skills") if "related_skills" in hermes else fm.get("related_skills")),
            "conditions": {k: hermes.get(k) for k in ("requires_toolsets", "requires_tools", "fallback_for_toolsets",
                                                      "fallback_for_tools", "session_platforms") if hermes.get(k)},
            "support": {d: sorted(str(p.relative_to(f.parent)) for p in (f.parent / d).rglob("*") if p.is_file())
                        for d in SUPPORT if (f.parent / d).is_dir()},
            "cron": False,
        })
    return out


def read_text(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""
    except OSError:
        return ""


def mark_cron(root: Path, skills, soul: Path) -> None:
    """Skills only cron jobs load by name (cron/*.json: "skill" / "skills"): not named in SOUL and not named by
    another skill. Users never route to them, so index and body findings about them are low."""
    soul_text = read_text(soul)
    named = set()
    for f in sorted((root / "cron").glob("*.json")) if (root / "cron").is_dir() else []:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        jobs = data if isinstance(data, list) else (data.get("jobs") if "jobs" in data else [data]) \
            if isinstance(data, dict) else []
        for job in jobs or []:
            if isinstance(job, dict):
                named |= set(as_list(job.get("skills"))) | set(as_list(job.get("skill")))
    for s in skills:
        others = soul_text + "\n".join(o["text"] for o in skills if o is not s)
        s["cron"] = s["name"] in named and not re.search(rf"(?<![\w-]){re.escape(s['name'])}(?![\w-])", others)


class Report:
    def __init__(self):
        self.items: list[dict] = []
        self.review: list[dict] = []
        self.usage: dict | None = None
        self.routing: list[str] = []
        self.procedures: list[dict] = []
        self.records: list[dict] = []
        self.skill_manage: dict = {}
        self.bluff: list[dict] = []
        self.kb_reads: dict = {}

    def add(self, sev, area, where, what, todo):
        self.items.append({"severity": sev, "area": area, "where": where, "what": what, "todo": todo})


def sev(s, level):
    """A skill only cron jobs load is never routed to by users: its index and body findings are low."""
    return "low" if s.get("cron") else level


CRON_NOTE = " (סקיל שרק משימה מתוזמנת טוענת בשם)"


def check_index(skills, r: Report):
    names = {}
    for s in skills:
        label = s["name"]
        note = CRON_NOTE if s["cron"] else ""
        if s["bad_bytes"]:
            r.add(sev(s, "high"), "index", s["path"], "הקובץ לא UTF-8 תקין. הרמס נכשל בקריאה, והסקיל מופיע באינדקס בלי תיאור.",
                  "לשמור את הקובץ מחדש כ-UTF-8.")
        if s["name"] in ("", "None"):
            r.add(sev(s, "high"), "index", s["path"], "`name:` קיים אבל ריק: הרמס מציג את הסקיל בשם \"None\".",
                  "למלא `name` זהה לשם התיקייה, או למחוק את השורה.")
        elif not s["has_name"]:
            r.add("low", "index", s["path"], "אין `name` ב-frontmatter. הרמס משתמש בשם התיקייה, אז זה עובד.",
                  "להוסיף `name` זהה לשם התיקייה, לבהירות.")
        elif s["name"] != s["folder"]:
            r.add("low", "index", s["path"], f"`name: {s['name']}` שונה משם התיקייה `{s['folder']}`. הרמס מקבל את שניהם, "
                  "אבל באינדקס מופיע ה-name.", "ליישר את `name` לשם התיקייה, כדי שלא יהיו שני שמות לאותו סקיל.")
        if not s["description"]:
            r.add(sev(s, "high"), "index", s["path"], "אין `description`: באינדקס הסקיל מופיע בלי הסבר." + note,
                  "לכתוב תיאור של עד 60 תווים שמתחיל במילים שבקשה תכיל.")
        elif len(s["description"]) > DESC_LIMIT:
            cut = s["description"][SHOWN:]
            r.add(sev(s, "high"), "index", label, f"התיאור {len(s['description'])} תווים. המודל רואה רק: \"{s['shown']}\". "
                  f"לא נראה לו: \"{cut[:80]}{'...' if len(cut) > 80 else ''}\"" + note,
                  "לקצר לעד 60 תווים (עד 60 מוצג במלואו), הטריגר בהתחלה. מה שנחתך ועדיין חשוב עובר ל-`## When to Use`.")
        if "\n" in s["description"]:
            r.add(sev(s, "medium"), "index", label, "בתיאור יש ירידת שורה (`|` ב-YAML). הרמס לא מאחד שורות, "
                  "אז שורת האינדקס נשברת באמצע." + note, "לכתוב את התיאור בשורה אחת.")
        names.setdefault(label, []).append(s["path"])
    folders = collections.Counter(s["folder"] for s in skills)
    for s in skills:
        if s["name"] != s["folder"] and folders.get(s["name"]):
            r.add("high", "index", s["path"], f"`name: {s['name']}` הוא גם שם התיקייה של סקיל אחר. הרמס מסמן את שניהם "
                  "כדו-משמעיים ומציג אותם בנתיב היחסי במקום בשם.", "לתת לכל סקיל שם ייחודי, זהה לתיקייה שלו.")
    for name, paths in names.items():
        if len(paths) > 1:
            r.add("high", "index", name, f"אותו שם בכמה סקילים: {', '.join(paths)}. הרמס מציג כל אחד בנתיב היחסי שלו, "
                  "ו-`skill_view` לפי השם לא יודע איזה לטעון.", "לשנות שם לאחד מהם, או לאחד אותם.")


def check_overlap(skills, r: Report):
    pairs = []
    for a, b in itertools.combinations(skills, 2):
        wa, wb = words(a["shown"]), words(b["shown"])
        if not wa or not wb:
            continue
        common = wa & wb
        jac = len(common) / len(wa | wb)
        first = a["shown"].lower().split()[:3] == b["shown"].lower().split()[:3]
        if jac >= 0.34 or first or len(common) >= 3:
            pairs.append((a, b, sorted(common), jac))
    for a, b, common, jac in pairs:
        na, nb = a["name"] or a["folder"], b["name"] or b["folder"]
        missing = [own for s, own, other in ((a, na, nb), (b, nb, na))
                   if not re.search(rf"don'?t use.*{re.escape(other)}", s["body"], re.I | re.S)]
        level = "high" if jac >= 0.5 else "medium"
        r.add("low" if a["cron"] and b["cron"] else level, "overlap", f"{na} / {nb}",
              f"התיאורים הגלויים דומים (מילים משותפות: {', '.join(common) or 'פתיחה זהה'}). בקשה אחת יכולה להתאים לשניהם, "
              "והרמס מורה לטעון כל סקיל שרלוונטי אפילו חלקית.",
              "לחדד את תחילת אחד התיאורים כך שיתאר כוונה אחרת, או לאחד את שני הסקילים"
              + (f". בנוסף, להוסיף שורת \"Don't use for ... (use <השכן>)\" ב: {', '.join(missing)}" if missing else "") + ".")
    return pairs


def check_body(skills, r: Report, overlapping: set[str]):
    for s in skills:
        label = s["name"] or s["folder"]
        if not re.search(r"^#+\s*when to use", s["body"], re.I | re.M):
            r.add(sev(s, "medium"), "body", label, "אין סעיף `## When to Use`.",
                  "להוסיף: מתי כן, ושורת 'Don't use for ... (use X)' לכל שכן קרוב.")
        elif label in overlapping and not re.search(r"don'?t use", s["body"], re.I):
            r.add(sev(s, "medium"), "body", label, "יש לו שכן חופף, אבל אין שורת 'Don't use for'.",
                  "להוסיף ב-`## When to Use`: \"Don't use for X (use <skill>)\".")
        if s["body_lines"] > BODY_MAX:
            r.add("low", "body", label, f"SKILL.md {s['body_lines']} שורות (יעד: עד {BODY_MAX}).",
                  "להעביר ידע ודוגמאות ארוכות ל-`references/` ולהשאיר שורת אינדקס.")


def check_links(skills, r: Report):
    names = {s["name"] or s["folder"] for s in skills}
    for s in skills:
        label = s["name"] or s["folder"]
        for rel in s["related"]:
            if rel not in names:
                r.add("low", "links", label, f"`related_skills` מפנה ל-`{rel}`, שלא קיים.", "למחוק או לתקן את השם.")
        text = re.sub(r"https?://\S+", " ", s["text"])
        for ref in sorted(set(re.findall(r"(?<![\w./${}-])((?:references|templates|assets|scripts)/[\w./-]+\w)", text))):
            if not (s["dir"] / ref).exists():
                r.add("medium", "links", label, f"מוזכר `{ref}`, והקובץ לא קיים.", "לתקן את הנתיב או ליצור את הקובץ.")
        for f in s["support"].get("references", []):
            if Path(f).name not in s["text"]:
                listed = f.count("/") == 1 and f.endswith(".md")       # linked_files: references/*.md, top level only
                r.add("medium", "links", label, f"`{f}` קיים, אבל ה-SKILL.md לא אומר מתי לפתוח אותו."
                      + ("" if listed else " הרמס גם לא מציג אותו ב-linked_files (רק references/*.md ברמה העליונה)."),
                      f"להוסיף שורת אינדקס: \"- {f}: <מתי לקרוא אותו>\"."
                      + (" הרמס מראה למודל שהקובץ קיים, לא מתי הוא צריך אותו." if listed else ""))
        for m in re.finditer(r"(?<![\w$}/])(scripts/[\w./-]+\.(?:py|sh))", s["body"]):
            line = s["body"][max(0, s["body"].rfind("\n", 0, m.start())):s["body"].find("\n", m.end())]
            if "HERMES_SKILL_DIR" not in line:
                r.add("low", "links", label, f"`{m.group(1)}` בלי `${{HERMES_SKILL_DIR}}`.",
                      f"לכתוב `${{HERMES_SKILL_DIR}}/{m.group(1)}`, כדי שהנתיב יעבוד מכל תיקיית עבודה.")
                break


ACCURACY_RULES = [   # each pattern needs the rule's meaning on one line, not just a key word
    ("evidence", "כל טענה עם ראיה: כלי, שאילתה, חלון זמן (או קובץ הידע)",
     r"(?:cite|evidence|source)\b.{0,60}\b(?:every|each|claim|answer|statement|finding)|(?:every|each) (?:claim|answer|finding)"
     r".{0,60}\b(?:cite|evidence|source)|(?:ראי[הות]|מקור).{0,40}(?:לכל|טענה|תשובה)|(?:לכל|כל) (?:טענה|תשובה).{0,40}(?:ראי|מקור)",
     "Every claim cites evidence: tool, query, time window."),
    ("no_invent", "לא להמציא ערכים, שמות מטריקות, שרתים או תוצאות",
     r"(?:never|not|don'?t|no)\b.{0,15}\b(?:invent|make (?:\w+ )?up|fabricat|guess)|(?:אל|לא|אסור|אין)(?:\s?לך)?\s?(?:ל?המציא|תמציא|לנחש|תנחש)",
     "Never invent values, metric names, hosts or results."),
    ("failed_source", "מקור שנכשל או ריק הוא לא הוכחה שהכול תקין: אומרים מה לא נבדק",
     r"(?:fail|error|unavailable|empty|returns? nothing|no data|not_configured).{0,80}(?:not (?:evidence|proof)|"
     r"(?:does not|doesn'?t) (?:prove|mean|show)|never .{0,20}(?:fine|healthy|ok)"
     r"|say (?:exactly )?what|could not be checked)|(?:נכשל|לא זמין|ריק|אין נתונים).{0,60}(?:לא (?:הוכחה|ראיה)|לא נבדק|לומר מה|תקין)",
     "If a tool fails, returns nothing or is unavailable, that is not evidence that things are fine: say exactly what "
     "could not be checked."),
    ("dont_know", "כשאין ראיה מספיקה אומרים \"לא יודע\" ונותנים את הבדיקה הבאה",
     r"(?:cannot|can'?t|unable to|could not) (?:locate|find|tell|determine|confirm).{0,50}(?:say so|don'?t know)|"
     r"(?:not enough|insufficient|no) evidence.{0,60}(?:say|don'?t know)|(?:evidence|data) (?:is |are )?(?:not enough|insufficient)"
     r".{0,40}(?:say|don'?t know)|(?:ראי\S*|נתונים) (?:לא מספיק|אינ\S* מספיק).{0,40}(?:לומר|תגיד|לא יודע)|(?:say|answer) .{0,10}(?:\"?i )?don'?t know|"
     r"(?:אין|לא) (?:מספיק )?ראי.{0,40}(?:לומר|תגיד|לא יודע)|תגיד (?:ש)?(?:לא יודע|אין)",
     "When the evidence is not enough, say so and give the single most useful next check."),
    ("knowledge_first", "שאלה כללית או צורך בהסבר: קודם קוראים את קובץ הידע, ואם הנושא לא שם אומרים שהוא לא מתועד",
     r"(?:knowledge|references/|נולג|קובץ הידע).{0,80}(?:first|before|read|לפני|קודם|לקרוא)|(?:read|קרא|לקרוא).{0,40}"
     r"(?:knowledge|references/|נולג|קובץ הידע)",
     "For a general question or an explanation, read the knowledge file first; if the topic is not there, say it is not "
     "documented instead of answering from general knowledge."),
]


def check_accuracy_rules(soul: Path, kb_dirs: list[str], skills, explain: str | None, r: Report):
    """The few hard rules that stop Rafiki from bluffing must be in SOUL (loaded every turn). The knowledge rule may
    live in the skill that answers general questions instead."""
    text = read_text(soul)
    explain_text = next((s["body"] for s in skills if (s["name"] or s["folder"]) == explain), "") if explain else ""
    for key, he, pattern, line in ACCURACY_RULES:
        if key == "knowledge_first" and not kb_dirs:
            continue
        where = text + ("\n" + explain_text if key == "knowledge_first" else "")
        hits = [ln for ln in where.splitlines() if re.search(pattern, ln, re.I)]
        if hits:   # found by a pattern: the LLM reads every candidate and confirms one really says it (ANALYZE.md)
            r.review.append({"where": "SOUL.md" if hits[0] in text else explain, "what": f"כלל דיוק \"{he}\", שורות "
                             "מועמדות: " + " | ".join(f"\"{short(h.strip(), 110)}\"" for h in hits[:4])
                             + ". לוודא שאחת מהן באמת אומרת את זה (ולא את ההפך)."})
            continue
        r.add("medium", "soul", "SOUL.md",
              f"חסר כלל דיוק (לפי תבנית; ה-LLM מאשר בקריאה): {he}.",
              f"להוסיף ל-`## Rules` שורה אחת (באנגלית, כמו שאר ה-SOUL): \"{line}\""
              + (f" אפשר גם בסקיל `{explain}`." if key == "knowledge_first" and explain else ""))


def check_soul(soul: Path, skills, r: Report):
    if not soul.is_file():
        r.add("medium", "soul", str(soul), "אין SOUL.md (או שהוא לא קובץ).", "ליצור SOUL של מסך אחד: זהות, טון, מה עושים כשלא יודעים, כללים קשיחים מעטים.")
        return
    text = read_text(soul)
    lines = text.count("\n") + 1
    if lines > SOUL_MAX_LINES:
        r.add("medium", "soul", "SOUL.md", f"{lines} שורות ({len(text)} תווים). SOUL נכנס לכל תור.",
              "להשאיר מסך אחד. נהלים לסקילים, ידע ל-`references/`.")
    names = {s["name"] or s["folder"] for s in skills}
    routing = [ln for ln in text.splitlines() if re.search(r"->|→|=>|\|.*\||\b(?:use|load|skill)\b|סקיל|תטען|השתמש", ln, re.I)]
    import difflib
    joined = "\n".join(routing)
    named = set(re.findall(r"`([a-z0-9][a-z0-9-]+)`", joined))
    arrows = set(re.findall(r"(?:->|→|=>)\s*([a-z][a-z0-9-]+)", joined))
    for n in sorted((named | arrows) - names):
        close = difflib.get_close_matches(n, list(names), n=1, cutoff=0.8)
        if close:
            r.add("high", "soul", "SOUL.md", f"SOUL מפנה ל-`{n}`, שלא קיים. כנראה התכוונו ל-`{close[0]}`.",
                  "לתקן את השם.")
        elif n in arrows or "-" in n:
            r.add("low", "soul", "SOUL.md", f"בשורת ניתוב מופיע `{n}`, שאינו שם של סקיל.",
                  "אם זה אמור להיות סקיל: לתקן את השם. אחרת אין מה לעשות.")
    named = {n for n in named | arrows if n in names}
    in_soul = named & names
    if len(in_soul) >= 2:
        for n in sorted(names - in_soul):
            r.add("low", "soul", "SOUL.md", f"ל-SOUL יש טבלת ניתוב, והסקיל `{n}` לא מופיע בה.",
                  "להוסיף אותו לטבלה, או לוודא שהוא לא אמור להיבחר ישירות (למשל סקיל ידע שאחרים טוענים).")
    for i, line in enumerate(text.splitlines(), 1):
        if re.search(r"(\.py\b|\.sh\b|--\w|\bpython3?\b|/opt/|/api/|https?://)", line):
            r.add("low", "soul", f"SOUL.md:{i}", f"נתיב או פקודה ב-SOUL: \"{line.strip()[:90]}\"",
                  "להעביר לסקיל המתאים. SOUL אומר מה ולמה, הסקיל אומר איך.")


KB_FILE_MAX_LINES = 300
KB_FILE_MAX_CHARS = 20_000
KB_GUESS = ("knowledge", "knowledge-base", "knowledgebase", "kb", "docs", "wiki", "nolij", "noledge")


def check_kb_size(f: Path, label: str, r: Report):
    try:
        text = f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    n = text.count("\n") + 1
    if n > KB_FILE_MAX_LINES or len(text) > KB_FILE_MAX_CHARS:
        r.add("medium", "knowledge", label, f"קובץ ידע גדול: {n} שורות, {len(text)} תווים. כשרפיקי צריך שורה אחת ממנו, "
              "הוא טוען את כולו: הקשר מתנפח, יותר דחיסות, ופחות קשב לשאר.",
              "לפצל לפי נושא (קובץ לכל נושא, עד כמה מאות שורות) ולהוסיף שורת אינדקס לכל חלק.")


def dockerfile_copies(root: Path, d: str) -> bool | None:
    """True when a Dockerfile in the repo COPYs/ADDs the folder (or the whole context); None when there is none."""
    files = [f for f in [root / "Dockerfile", *sorted(root.glob("deploy/Dockerfile*")), *sorted(root.glob("Dockerfile.*"))]
             if f.is_file()]
    if not files:
        return None
    import fnmatch
    d = Path(d).as_posix().strip("/")
    for f in files:
        text = re.sub(r"\\\s*\n", " ", read_text(f))           # line continuations
        stages = re.split(r"(?im)^\s*FROM\s", text)
        final = stages[-1]                                        # only the last stage ends up in the image
        copies_from_stage = False
        for line in final.splitlines():
            m = re.match(r"\s*(?:COPY|ADD)\s+((?:--\S+\s+)*)(.+)", line, re.I)
            if not m:
                continue
            if "--from" in m.group(1):
                copies_from_stage = True
                continue
            rest = m.group(2).strip()
            try:
                args = json.loads(rest) if rest.startswith("[") else shlex.split(rest)
            except ValueError:
                args = rest.split()
            for x in [Path(a).as_posix().strip("/") or "." for a in args[:-1]]:
                x = "." if x in (".", "*") else x.removeprefix("./")
                if x == "." or x == d or d.startswith(x + "/") or fnmatch.fnmatch(d, x):
                    return True
        if copies_from_stage:
            return None                                           # copied from a build stage: cannot tell here
    return False


def check_knowledge(root: Path, kb_dirs: list[str], skills, r: Report, skills_dir: Path, soul_text: str = ""):
    reached = kb_reach(root, kb_dirs, skills, soul_text)
    files = []
    skill_dirs = [s["dir"] for s in skills]
    for f in sorted(skills_dir.rglob("*")):
        if f.is_file() and f.suffix.lower() in (".md", ".txt", ".yaml", ".yml") and f.name not in ("SKILL.md", "DESCRIPTION.md") \
                and not any(d in f.parents for d in skill_dirs):
            r.add("high", "knowledge", str(f.relative_to(root)), "קובץ בתוך `skills/` שלא שייך לאף סקיל (אין SKILL.md מעליו): "
                  "`skill_view` לא יכול לטעון אותו, והוא לא מופיע ברשימת הקבצים של אף סקיל.",
                  "להעביר אותו ל-`references/` של הסקיל המתאים (בדרך כלל סקיל הידע) עם שורת אינדקס.")
    if not kb_dirs:
        cands = [d.name for d in sorted(root.iterdir()) if d.is_dir() and not d.name.startswith(".")
                 and (d.name.lower() in KB_GUESS or len(list(d.rglob("*.md"))) >= 10)
                 and d.name not in ("skills", "guides", "tests", "deploy", "node_modules")]
        if cands:
            r.add("medium", "knowledge", ", ".join(cands), "לא צוינה תיקיית נולג'בייס מחוץ לסקילים, אז היא לא נבדקה. "
                  "תיקיות שנראות כמו ידע: " + ", ".join(cands) + ".",
                  "להריץ שוב עם `--kb <תיקייה>` לכל תיקיית ידע, כדי לבדוק שרפיקי מגיע אליה ושהיא לא כפולה או גדולה מדי.")
    for d in kb_dirs:
        p = (root / d)
        if not p.exists():
            r.add("medium", "knowledge", d, "תיקיית הידע שצוינה לא קיימת.", "לבדוק את הנתיב.")
            continue
        if dockerfile_copies(root, d) is False:
            r.add("high", "knowledge", d, "ה-Dockerfile לא מעתיק את תיקיית הידע לאימג', אז בפוד היא לא קיימת: "
                  "כל הפניה אליה מסקיל נכשלת.",
                  f"להוסיף שורת `COPY {d} <הנתיב שהסקילים מפנים אליו>`, או להעביר את הידע ל-`references/` של סקיל ידע "
                  "(מגיע עם `COPY skills`). החלטה אחת לכל הריפו: HERMES-INFORMATION-ARCHITECTURE.md.")
        for f in sorted(p.rglob("*")):
            if f.is_file() and f.suffix.lower() in (".md", ".txt", ".yaml", ".yml"):
                files.append(f)
                rel = str(f.relative_to(root))
                check_kb_size(f, rel, r)
                if f.name == "SKILL.md":
                    r.add("medium", "knowledge", rel, "SKILL.md בתוך תיקיית הידע.",
                          "אם התיקייה תיכנס ל-`skills/` או ל-`external_dirs`, זה יהפוך לסקיל באינדקס ויתחרה באחרים. לשנות שם.")
                if rel not in reached:
                    r.add("high", "knowledge", rel, "קובץ ידע מחוץ לסקילים שאף SKILL.md או אינדקס לא מפנה אליו: "
                          "רפיקי לא יודע שהוא קיים.",
                          "להוסיף לו שורה באינדקס של התיקייה (מה יש בו ומתי לקרוא), או להעביר אותו ל-`references/` של סקיל הידע.")
    for s in skills:
        for f in s["support"].get("references", []):
            if f.endswith(".md"):
                files.append(s["dir"] / f)
                check_kb_size(s["dir"] / f, f"{s['name'] or s['folder']}/{f}", r)
    heads = {}
    for f in files:
        try:
            for h in re.findall(r"^#{2,4}\s+(.+?)\s*$", f.read_text(encoding="utf-8", errors="replace"), re.M):
                key = re.sub(r"\W+", " ", h.lower()).strip()
                if len(key) > 3 and key not in ("when to use", "procedure", "pitfalls", "verification", "examples",
                                                 "prerequisites", "how to run", "quick reference", "open", "notes"):
                    heads.setdefault(key, set()).add(str(f.relative_to(root)) if f.is_relative_to(root) else str(f))
        except OSError:
            continue
    for key, where in sorted(heads.items()):
        if len(where) > 1:
            r.add("medium", "knowledge", key, f"אותה כותרת בכמה קבצים: {', '.join(sorted(where))}. אולי אותו נושא מוגדר פעמיים.",
                  "לבדוק אם התוכן זהה או סותר. להשאיר הגדרה אחת ולהפנות אליה מהשאר.")


def kb_map(root: Path, kb_dirs: list[str], skills, r: Report) -> dict:
    """Which skill points to which knowledge file (by path or file name); broken knowledge paths in skills."""
    result = {"files": {}, "skills": {}}
    if not kb_dirs:
        return result
    kb_files = []
    for d in kb_dirs:
        p = root / d
        if p.is_dir():
            kb_files += [f for f in sorted(p.rglob("*")) if f.is_file() and f.suffix.lower() in (".md", ".txt", ".yaml", ".yml")]
    for f in kb_files:
        result["files"][str(f.relative_to(root))] = []
    refs = short_refs(root, kb_files)
    for s in skills:
        label = s["name"] or s["folder"]
        hits = []
        for f in kb_files:
            rel = str(f.relative_to(root))
            if bounded(rel, s["text"]) or refs.get(rel) and bounded(refs[rel], s["text"]):
                hits.append(rel)
                result["files"][rel].append(label)
        result["skills"][label] = hits
        for d in kb_dirs:
            name = Path(d).name
            for m in re.finditer(rf"(?:/[\w.-]+)*/?{re.escape(name)}/([\w./-]+\w)", s["text"]):
                if not (root / d / m.group(1)).exists():
                    r.add("medium", "knowledge", label, f"מפנה ל-`{m.group(0)}`, והקובץ לא קיים בתיקיית הנולג'בייס.",
                          "לתקן את הנתיב, או לעדכן את האינדקס אם הקובץ הועבר או שונה שמו.")
    return result


ACTION_HINT = re.compile(r"(```(?:bash|sh)|terminal\(|\bnoc\.py\b|scripts/|\bpython3?\b|\bcurl\b|\boc\s|\bkubectl\b|skill_view\()")
INDEX_NAMES = ("README.md", "INDEX.md", "index.md")


def kb_index(root: Path, d: str) -> str | None:
    """The knowledge folder's own index file (one line per file: what it holds, when to read it), if any."""
    for n in INDEX_NAMES:
        if (root / d / n).is_file():
            return str((root / d / n).relative_to(root))
    return None


def check_split(root: Path, kb_dirs: list[str], skills, km: dict, explain: str | None, r: Report):
    """The owner's rule: knowledge = information, skill = actions on it.
    Findings are only what can be checked for certain. Content guesses go to r.review, for a human or Claude Code to read."""
    if not kb_dirs:
        return
    names = {s["name"] or s["folder"]: s for s in skills}
    if explain and explain not in names:
        r.add("medium", "split", explain, f"סקיל ההסבר `{explain}` לא נמצא.", "לבדוק את השם שהועבר ב-`--explain-skill`.")
        explain = None
    for d in kb_dirs:
        if not (root / d).is_dir():
            continue
        idx = kb_index(root, d)
        files = [f for f in km["files"] if f.startswith(str(Path(d)) + "/") and f != idx]
        if idx:
            text = (root / idx).read_text(encoding="utf-8", errors="replace")
            missing = [f for f in files if Path(f).name not in text and f not in text]
            if missing:
                r.add("medium", "split", idx, f"{len(missing)} קבצי ידע לא מופיעים באינדקס של התיקייה: {', '.join(missing[:8])}"
                      f"{' ...' if len(missing) > 8 else ''}", "להוסיף לכל אחד שורה באינדקס: מה יש בו ומתי לקרוא אותו.")
            if explain and explain not in km["files"].get(idx, []):
                r.add("medium", "split", explain, f"סקיל ההסבר לא מפנה לאינדקס `{idx}`: שאלה כללית לא תגיע לידע.",
                      f"להוסיף ב-`{explain}` שורה אחת: \"לשאלה כללית: לקרוא את `{idx}` ומשם את הקובץ המתאים\".")
        elif explain:
            missing = [f for f in files if explain not in km["files"][f]]
            if missing:
                r.add("medium", "split", explain, f"סקיל ההסבר לא מפנה ל-{len(missing)} מתוך {len(files)} קבצי ידע: "
                      f"{', '.join(missing[:8])}{' ...' if len(missing) > 8 else ''}. שאלה כללית על הנושאים האלה לא תגיע לידע.",
                      f"עדיף אינדקס אחד: `{d}/README.md` עם שורה לכל קובץ, ו-`{explain}` מפנה רק אליו. "
                      "כך מוסיפים קובץ ידע בלי לגעת בסקיל.")
    kb_topics = {re.sub(r"[-_]+", " ", Path(f).stem.lower()).strip(): f for f in km["files"]}
    for label, s in names.items():
        words = set(re.split(r"[-_]+", label.lower())) - {"check", "measure", "diagnose", "question", "user", "noc", "run"}
        for topic, f in kb_topics.items():
            if f not in km["skills"].get(label, []) and words & set(topic.split()) - {"rules", "rule", "guide", "notes"}:
                r.review.append({"where": label, "what": f"לפי השם, `{f}` נראה כמו הידע של הסקיל הזה, והסקיל לא מפנה אליו. "
                                 "אם זה הידע שלו: להוסיף בצעד שצריך אותו \"לרקע ולפרשנות: <נתיב>\"."})
        if label == explain:
            continue
        if not s["support"].get("scripts") and not ACTION_HINT.search(s["body"]) and not km["skills"].get(label):
            r.add("medium", "split", label, "סקיל בלי שום פעולה: אין סקריפט, אין פקודה, ואין הפניה לנולג'בייס.",
                  "אם הוא רק מסביר, זה ידע: להעביר לנולג'בייס ולהפנות אליו מהאינדקס. אם הוא אמור לעשות משהו, להוסיף צעדים וכלי.")
        for h in re.findall(r"^#{1,4}\s+(.+?)\s*$", s["body"], re.M):
            key = re.sub(r"\W+", " ", h.lower()).strip()
            for topic, f in kb_topics.items():
                if len(topic) > 3 and topic in key and key not in ("when to use",):
                    r.review.append({"where": label, "what": f"כותרת \"{h}\", ויש קובץ ידע `{f}`. אם זה הסבר של הנושא, "
                                     "הוא כפול. אם אלה כללי פרשנות לצעד, הם במקום (או בסקריפט)."})
        long_ = [x for x in re.split(r"\n\s*\n", s["body"]) if len(x) > 600 and not ACTION_HINT.search(x)]
        if long_:
            r.review.append({"where": label, "what": f"{len(long_)} פסקאות ארוכות בלי פקודה. הסבר כללי עובר לנולג'בייס; "
                             "כלל החלטה של צעד נשאר."})


def short_refs(root: Path, files: list[Path]) -> dict[str, str]:
    """The short name a skill may use for a file: '<folder>/<index name>' for an index, the bare file name only when
    no other knowledge file has the same name (otherwise only the full path counts)."""
    count = collections.Counter(f.name for f in files)
    out = {}
    for f in files:
        rel = str(f.relative_to(root))
        if f.name in INDEX_NAMES:
            out[rel] = f"{f.parent.name}/{f.name}"
        elif count[f.name] == 1:
            out[rel] = f.name
    return out


def bounded(name: str, text: str) -> bool:
    """name appears in text as a whole path/file name: 'sip.md' is not 'ip.md', 'references/thresholds.md' is not
    a knowledge folder's 'thresholds.md'."""
    before = r"(?<![\w.-])" if "/" in name else r"(?<![\w./-])"     # a path may sit inside a longer absolute path
    return bool(re.search(before + re.escape(name) + r"(?![\w-])", text))


def kb_reach(root: Path, kb_dirs: list[str], skills, soul_text: str = "") -> set[str]:
    """Knowledge files Rafiki can reach: named in a SKILL.md, or listed in an index it reaches (indexes are followed
    down: a reached sub-folder index makes its own files reachable)."""
    files = [f for d in kb_dirs if (root / d).is_dir() for f in sorted((root / d).rglob("*")) if f.is_file()]
    refs = short_refs(root, files)
    named = lambda f, text: bool(re.search(r"(?<![\w.-])" + re.escape(str(f.relative_to(root))) + r"(?![\w-])", text)) \
        or (refs.get(str(f.relative_to(root))) and bounded(refs[str(f.relative_to(root))], text))
    reached, texts = set(), ["\n".join(s["text"] for s in skills) + "\n" + soul_text]
    while texts:
        text = texts.pop()
        for f in files:
            rel = str(f.relative_to(root))
            if rel in reached:
                continue
            if named(f, text):
                reached.add(rel)
                if f.name in INDEX_NAMES:
                    texts.append(index_text(root, f, files))
    return reached


def index_text(root: Path, idx: Path, files: list[Path]) -> str:
    """An index names files relative to its own folder: rewrite those names as repo paths so they match."""
    text = idx.read_text(encoding="utf-8", errors="replace")
    extra = []
    for f in files:
        try:
            local = str(f.relative_to(idx.parent))
        except ValueError:
            continue
        if re.search(rf"(?<![\w./-]){re.escape(local)}(?![\w-])", text):
            extra.append(str(f.relative_to(root)))
    return text + "\n" + "\n".join(extra)


LF_ENV = {"url": ("LANGFUSE_URL", "LANGFUSE_HOST", "HERMES_LANGFUSE_BASE_URL"),
          "public key": ("LANGFUSE_PUBLIC_KEY", "HERMES_LANGFUSE_PUBLIC_KEY"),
          "secret key": ("LANGFUSE_SECRET_KEY", "HERMES_LANGFUSE_SECRET_KEY")}


def langfuse_records(since: str | None) -> list[dict]:
    """Every trace in Langfuse (or since a date), read straight from the API. Keeps only what the usage check needs:
    the question, its kind, and each tool call's name and command. Generations (the big prompts) are not downloaded."""
    missing = [k for k, names in LF_ENV.items() if not any(os.environ.get(n) for n in names)]
    if missing:
        sys.exit("LANGFUSE_MISSING: ask the owner for the Langfuse " + ", ".join(missing) + ". Run again with them as "
                 "environment variables on the same command line (LANGFUSE_URL=... LANGFUSE_PUBLIC_KEY=... "
                 "LANGFUSE_SECRET_KEY=...). Never write them to a file, the report, git or memory.")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "2026-12-22" / "checks"))
    import lf_traces as lf
    api = lf.Langfuse()
    q = {"fromTimestamp": lf.iso(since)} if since else {}
    recs = {}
    try:
        for n, tr in enumerate(api.pages("/api/public/traces", dict(q, orderBy="timestamp.asc"), 10**9), 1):
            question = lf.text_of(tr.get("input"))[:500]
            recs[tr["id"]] = {"id": tr["id"], "question": question, "kind": lf.classify(question, tr), "tools": [],
                              "url": tr.get("htmlPath"), "latency_s": tr.get("latency"),
                              "answer": lf.text_of(tr.get("output"))[:4000]}
            if n % 1000 == 0:
                print(f"  {n} traces...", file=sys.stderr)
        oq = {"fromStartTime": lf.iso(since)} if since else {}
        for typ in ("TOOL", "SPAN", "EVENT"):
            try:
                for o in api.pages("/api/public/observations", dict(oq, type=typ), 10**9):
                    t = recs.get(o.get("traceId"))
                    if t is not None and lf.is_tool(o):
                        t["tools"].append({"name": o.get("name"), "command": lf.command_of(o), "start": o.get("startTime") or "",
                                           "failed": obs_failed(o)})
            except RuntimeError as e:
                if "HTTP 400" not in str(e):  # an older Langfuse has no TOOL type
                    raise
    except RuntimeError as e:
        sys.exit(f"LANGFUSE_ERROR: {e}. On the closed network, an in-cluster address may need NO_PROXY=<host>.")
    for t in recs.values():
        t["tools"].sort(key=lambda x: x["start"])
    return list(recs.values())


def _json(v):
    if isinstance(v, str) and v.lstrip().startswith("{"):
        try:
            return json.loads(v)
        except ValueError:
            return None
    return v if isinstance(v, dict) else None


def failed_output(out) -> bool:
    """Hermes' own error shapes and noc.py's: {"error": ..., "success": false}; the terminal wrapper
    {"output": "<stdout>", "exit_code": N, "error": ...} with a non-zero exit or noc.py's ok: false inside."""
    top = _json(out)
    if not isinstance(top, dict):
        return False
    code = top.get("exit_code")
    if top.get("success") is False or top.get("ok") is False or (isinstance(code, int) and code != 0):
        return True
    if top.get("error") and not top.get("output"):
        return True
    if str(top.get("status") or "").lower() in ("error", "failed"):
        return True
    inner = _json(top.get("output"))
    return isinstance(inner, dict) and inner.get("ok") is False


def obs_failed(o: dict) -> bool:
    return str(o.get("level") or "").upper() == "ERROR" or failed_output(o.get("output"))


def tool_failed(x: dict) -> bool:
    """Records from --langfuse carry "failed"; an lf_traces.py export carries level_error / error_code."""
    return bool(x.get("failed") or x.get("level_error") or x.get("error_code")) \
        or str(x.get("status") or "ok").lower() not in ("ok", "success", "") or failed_output(x.get("output"))


def read_matchers(root: Path, kb_files: list[str], skills) -> dict[str, list[str]]:
    """Strings that show a file was read: its repo path or unique short name (knowledge folders), or
    '<skill> references/x.md' (skill_view with file_path) and '<skill>/references/x.md' (read_file)."""
    paths = [root / f for f in kb_files]
    refs = short_refs(root, paths)
    out = {f: [f] + ([refs[f]] if refs.get(f) else []) for f in kb_files}
    for s_ in skills:
        for ref in s_["support"].get("references", []):
            if ref.endswith((".md", ".txt", ".yaml", ".yml")):
                out[f"{s_['name']}/{ref}"] = [f"{s_['name']} {ref}", f"{s_['name']}/{ref}"]
    return out


def check_usage(source, root: Path, kb_files: list[str], skill_names: set[str], explain: str | None, r: Report,
                skills=()):
    """What really happened: which skills loaded, which knowledge files were read. source = records or a JSONL path."""
    path = source if isinstance(source, str) else "langfuse"
    recs = source if isinstance(source, list) else []
    if isinstance(source, str):
        try:
            with open(source, encoding="utf-8") as fh:
                recs = [x for x in (json.loads(line) for line in fh if line.strip()) if isinstance(x, dict)]
        except (OSError, ValueError) as e:
            r.add("medium", "usage", path, f"לא הצלחתי לקרוא את קובץ הטרייסים: {e}", "להריץ עם `--langfuse` במקום.")
            return
    r.records = recs
    matchers = read_matchers(root, kb_files, skills)
    all_files = list(matchers)
    rows = []
    for t in recs:
        tools = [x for x in t.get("tools") or [] if not tool_failed(x)]
        loaded = {str(x.get("command", "")).split(" ")[0] for x in tools if "skill_view" in str(x.get("name", ""))} & skill_names
        cmds = "\n".join(str(x.get("command", "")) for x in tools if not str(x.get("name", "")).endswith("skill_view")
                         or " " in str(x.get("command", "")))
        reads = {f for f, needles in matchers.items() if any(bounded(nd, cmds) for nd in needles)}
        rows.append({"t": t, "loaded": loaded, "reads": reads})
    r.kb_reads = {x["t"].get("id"): x["reads"] for x in rows if x["t"].get("id")}
    u = {"traces": len(rows), "read_count": collections.Counter(f for x in rows for f in x["reads"]),
         "skill_count": collections.Counter(n for x in rows for n in x["loaded"])}
    r.usage = u
    r.routing = [f"- \"{short(x['t'].get('question', ''), 100)}\" · סקילים: {', '.join(sorted(x['loaded'])) or 'אין'}"
                 f" · ידע: {', '.join(sorted(x['reads'])) or '-'} · כלים: {len(x['t'].get('tools') or [])}" for x in rows]
    if not rows:
        return
    if all_files and not u["read_count"] and len(rows) >= 10:
        r.add("high", "usage", path, f"ב-{len(rows)} טרייסים רפיקי לא קרא אף קובץ ידע.",
              "לבדוק שה-toolset `file` (read_file) פעיל בבוט ושהנתיב בסקילים הוא הנתיב בפוד. בלי זה הנולג'בייס לא קיים עבורו.")
    greeting = re.compile(r"^\s*(?:היי|הי|שלום|בוקר טוב|ערב טוב|תודה|אהלן|hi|hello|hey|thanks?|thank you)\b[\s!.,]*$", re.I)
    general = [x for x in rows if (explain and explain in x["loaded"] or x["t"].get("kind") == "general")
               and not x["reads"] and not greeting.match(str(x["t"].get("question") or ""))]
    if general:
        ex = "; ".join(f"\"{short(x['t'].get('question', ''), 60)}\"" for x in general[:3])
        r.add("medium", "usage", explain or "general", f"{len(general)} שאלות כלליות נענו בלי לקרוא קובץ ידע (תשובה מהזיכרון של המודל). "
              f"לדוגמה: {ex}", "לבדוק אם הנושא חסר בנולג'בייס או שהשורה באינדקס לא מתארת מתי לקרוא אותו.")
    for n in sorted(skill_names - {explain}):
        sess = [x for x in rows if n in x["loaded"]]
        if len(sess) < 5:
            continue
        for f, c in collections.Counter(f for x in sess for f in x["reads"]).items():
            if c / len(sess) >= 0.6:
                r.add("low", "usage", n, f"קורא את `{f}` ב-{c} מתוך {len(sess)} הפעלות.",
                      "מה שהפעולה צריכה כל פעם (סף, פרשנות) שייך לפלט של הסקריפט: \"תקין/חשוד/תקול ולמה\". "
                      "זה חוסך קריאה ותור בכל הפעלה.")
    deep = [x for x in rows if len(x["reads"]) >= 3]
    if deep:
        r.add("low", "usage", "knowledge", f"ב-{len(deep)} טרייסים נקראו 3 קבצי ידע או יותר.",
              "כנראה האינדקס לא אומר מספיק ברור מתי לקרוא איזה קובץ, או שנושא אחד מפוצל בין קבצים.")
    never = [f for f in all_files if f not in u["read_count"] and Path(f).name not in INDEX_NAMES]
    if never:
        r.add("low", "usage", "knowledge", f"{len(never)} קבצי ידע לא נקראו אף פעם בתקופה: {', '.join(never[:8])}"
              f"{' ...' if len(never) > 8 else ''}", "לא בהכרח בעיה (אף אחד לא שאל). אם כן שאלו עליהם, האינדקס לא מוביל אליהם.")


PROC_HIDDEN = {"todo", "todo_list", "memory", "clarify", "skills_list", "skill_view"}
PROC_WRAPPERS = {"python", "python3", "bash", "sh", "sudo", "env", "exec", "timeout", "nice", "uv", "uvx"}
PROC_SILENT = {"cd", "export", "set", "source", ".", "echo", "true", "printf", "unset"}


def shell_step(cmd: str, depth: int = 0) -> str:
    """The first real command in a shell line: wrappers, env, flags, cd/echo skipped; `bash -c '...'` and
    `uv run x` looked into; newlines split like `;`."""
    m = re.match(r"\s*(?:[A-Za-z_]\w*=\S*\s+)*(?:sudo\s+)?(?:bash|sh)\s+-c\s+(['\"])(.*)\1", cmd, re.S)
    if m and depth < 2:
        inner = shell_step(m.group(2), depth + 1)
        if inner:
            return inner
    for seg in re.split(r"\s*(?:&&|\|\||;|\||\n)\s*", cmd.strip()):
        try:
            words = shlex.split(seg)
        except ValueError:
            words = seg.split()
        i = 0
        while i < len(words):
            w = words[i]
            if w in ("bash", "sh") and i + 2 < len(words) and words[i + 1] == "-c" and depth < 2:
                inner = shell_step(words[i + 2], depth + 1)
                if inner:
                    return inner
                break
            if w == "run" and i > 0 and words[i - 1] in ("uv", "uvx", "poetry", "pipenv"):
                i += 1
                continue
            if re.fullmatch(r"[A-Za-z_]\w*=.*", w) or w in PROC_WRAPPERS or w.startswith("-") or re.fullmatch(r"\d+[smh]?", w):
                i += 1
                continue
            break
        if i >= len(words) or words[i] in PROC_SILENT:
            continue
        head, sub = os.path.basename(words[i])[:40], words[i + 1] if i + 1 < len(words) else ""
        return f"{head} {sub}" if re.fullmatch(r"[a-z][a-z0-9_-]{1,30}", sub) else head
    return ""


def step_of(tool: dict) -> str:
    """One tool call -> a step name with no arguments: 'noc.py metrics', 'oc get', 'read hermeticity.md', 'mcp_x'.
    Same idea as rafiki-ack's status line, so the steps here match what users see."""
    name, cmd = str(tool.get("name") or ""), str(tool.get("command") or "")
    base = name.split(":")[-1].split(".")[-1]
    if any(h == base for h in PROC_HIDDEN):
        return ""
    if base == "execute_code":            # Python, not a shell line: one step whatever it runs
        return "execute_code"
    if base == "terminal" or base.endswith("terminal"):
        return shell_step(cmd) or "terminal"
    if base == "read_file":
        try:
            path = json.loads(cmd).get("path", "") if cmd.startswith("{") else cmd
        except ValueError:
            path = cmd
        return f"read {Path(str(path)).name}" if path else "read_file"
    return base[:40]


NO_EVIDENCE_TOOLS = {"skill_view", "skills_list", "todo", "todo_list", "memory", "clarify", "session_search"}
# reads give text, not measurements: a specific counts as evidenced only if that text contains it
READ_TOOLS = {"read_file", "search_files", "web_extract", "web_search"}
NUM = r"(?<![A-Za-z0-9.])"   # not \b and not \w: a Hebrew prefix letter (ב40%) touches the number
SPECIFIC = [   # (kind, pattern, flags)
    ("number", NUM + r"\d+(?:[.,]\d+)?\s?(?:%|ms|sec|s|minutes?|mins?|hours?|GB|MB|Gbps|Mbps|pps|kpps|שנ׳|שניות|דק׳|דקות|"
               r"שעות|אחוז)(?![A-Za-z])", re.I),
    ("ip", NUM + r"\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", 0),
    ("host", r"(?<![A-Za-z0-9.-])[a-z][a-z-]{1,20}\d{1,4}[a-z]?(?![\w-])", 0),  # lower case only: SRV, IPv4 are not hosts
    ("metric", r"\b[a-z]+(?:_[a-z0-9]+){1,}_(?:total|seconds|bytes|count|ratio|errors|drops)\b", 0),
    ("time", NUM + r"\d{1,2}:\d{2}(?::\d{2})?(?!\d)", 0),
    ("cause", r"root cause|the cause is|caused by|שורש הבעיה|הסיבה היא|נגרם (?:בגלל|מ)", re.I),
]
NOT_HOSTS = re.compile(r"^(?:ipv|utf|sha|md|base|http|tls|ssl|x|k|rhel|centos|ubuntu|debian|python|py|node|java|es|gpt|"
                       r"claude|llama|qwen|win|arm|amd|cve|iso|rfc|tcp|udp|h|v|p|q|t|ver|step|phase|day|week|top|"
                       r"eth|bond|ens|enp|eno|lo|wlan|br|vlan|log|sda|nvme)\d")
UNSURE = r"don'?t know|not documented|could not (?:be )?check|couldn'?t check|לא יודע|לא מתועד|לא הצלחתי לבדוק|אין לי מידע"


def check_bluff(recs: list[dict], kb_reads: dict, r: Report, root: Path | None = None, skills=()):
    """Answers that state specifics (numbers, hosts, IPs, metrics, times, a cause) with no evidence behind them:
    no data tool returned data, and the specific is not in the question, a skill it loaded or a knowledge file it read.
    Sentences where the answer itself says it does not know are left out; the rest of the answer still counts."""
    texts = {s_["name"]: s_["text"] for s_ in skills}
    hits = []
    for t in recs:
        ans = str(t.get("answer") or "")
        if not ans or t.get("kind") == "automated":
            continue
        tools = t.get("tools") or []
        base = lambda x: str(x.get("name") or "").split(":")[-1].split(".")[-1]
        data = [x for x in tools if base(x) not in NO_EVIDENCE_TOOLS | READ_TOOLS and not tool_failed(x)]
        if data:
            continue
        seen = str(t.get("question") or "").lower()
        for x in tools:   # what it read is evidence for what it says from it
            if str(x.get("name") or "").endswith("skill_view") and not tool_failed(x):
                seen += "\n" + texts.get(str(x.get("command") or "").split(" ")[0], "").lower()
        for f in kb_reads.get(t.get("id")) or ():
            p = (root / f) if root else None
            if p and p.is_file():
                seen += "\n" + p.read_text(encoding="utf-8", errors="replace").lower()
            elif root:
                sk = next((s_ for s_ in skills if f.startswith(s_["name"] + "/")), None)
                if sk and (sk["dir"] / f[len(sk["name"]) + 1:]).is_file():
                    seen += "\n" + (sk["dir"] / f[len(sk["name"]) + 1:]).read_text(encoding="utf-8", errors="replace").lower()
        sure = " ".join(x for x in re.split(r"(?<=[.!?\n])\s+", ans) if not re.search(UNSURE, x, re.I))
        found = []
        for kind, pat, flags in SPECIFIC:
            for m in re.finditer(pat, sure, flags):
                tok = m.group(0)
                if kind == "host" and NOT_HOSTS.match(tok):
                    continue
                if tok.lower() not in seen and (kind, tok) not in found:
                    found.append((kind, tok))
        if sum(k != "cause" for k, _ in found) >= 2:   # a cause is listed, but it never makes the count on its own
            hits.append((t, found))
    r.bluff = [{"question": short(t.get("question", ""), 90), "specifics": [tok for _, tok in f][:6],
                "url": t.get("url")} for t, f in hits]
    if hits:
        share = len(hits) / (len(recs) or 1)
        ex = "; ".join(f"\"{short(t.get('question', ''), 60)}\" (פרטים: {', '.join(tok for _, tok in f[:3])})" for t, f in hits[:3])
        r.add("high" if share >= 0.05 else "medium", "usage", "answers",
              f"{len(hits)} תשובות ({share:.0%}) נותנות פרטים (מספרים, שרתים, מטריקות, שעות או סיבה) בלי ראיה: "
              f"אף כלי לא החזיר נתונים, והפרטים לא מופיעים בשאלה, בסקיל שנטען או בקובץ ידע שנקרא. לדוגמה: {ex}",
              "לקרוא את הטרייסים (רשימה מלאה ב-`check-8-usage.md`). אם הפרטים מומצאים: לבדוק שכלל \"לא להמציא\" "
              "קיים ב-SOUL (בדיקה 5), ושהסקיל שנטען אומר להריץ כלי לפני שעונים.")


def check_procedures(recs: list[dict], r: Report, min_traces: int = 5):
    """Hidden procedures: the same run of 3-6 steps, in the same order, in many traces. Rafiki re-invents it each time.
    Fixed continuation -> one composite command; varied continuation -> a command for the fixed part + a short skill."""
    seqs, loops = [], []
    for t in recs:
        steps, repeats, streak, worst_streak = [], 0, 1, (None, 0)
        for x in t.get("tools") or []:
            st = step_of(x)
            if not st:
                continue
            if steps and steps[-1] == st:
                repeats += 1          # the same step again at once: a retry, counted, not part of the pattern
                streak += 1
                if streak > worst_streak[1]:
                    worst_streak = (st, streak)
                continue
            streak = 1
            steps.append(st)
        steps, looped = collapse_loops(steps)
        if worst_streak[1] >= LOOP_LAPS and (not looped or worst_streak[1] > looped[1]):
            looped = ((worst_streak[0],), worst_streak[1])
        if looped:
            loops.append((t, looped))
        seqs.append((t, steps, repeats))
    support = collections.defaultdict(set)
    for idx, (_, steps, _) in enumerate(seqs):
        for n in range(3, 7):
            for i in range(len(steps) - n + 1):
                g = tuple(steps[i:i + n])
                if len(set(g)) >= 2:      # loops were collapsed above; a step visited twice is still a procedure
                    support[g].add(idx)
    cands = {g: ids for g, ids in support.items() if len(ids) >= min_traces}
    # keep only maximal runs. A longer run that holds g with nearly the same traces always has a one-step extension
    # of g with at least as many traces, so checking the extensions is enough (linear, not every pair)
    dominated = set()
    for h, hid in cands.items():
        for g in (h[:-1], h[1:]):
            if len(g) >= 3 and g in cands and len(hid) >= 0.8 * len(cands[g]):
                dominated.add(g)
    def holders(run: tuple) -> set:
        n = len(run)
        return {i for i, (_, st, _) in enumerate(seqs) if any(tuple(st[j:j + n]) == run for j in range(len(st) - n + 1))}
    keep = merge_runs({g: ids for g, ids in cands.items() if g not in dominated}, holders)
    total = len(recs) or 1
    if loops:
        ex = "; ".join(f"\"{short(t.get('question', ''), 60)}\" (`{' > '.join(b)}` x{n})" for t, (b, n) in loops[:3])
        r.add("medium" if len(loops) >= 3 else "low", "procedures", "loops",
              f"ב-{len(loops)} טרייסים רפיקי חזר על אותו צעד, או על אותו רצף של 2–3 צעדים, {LOOP_LAPS} פעמים או יותר "
              "ברצף: אולי נתקע בלולאה, ואולי עבר על כמה שרתים. "
              f"לדוגמה: {ex}", "לקרוא את הטרייסים. אם הכלי מחזיר משהו שרפיקי לא מבין (ריק, שגיאה), לתקן את הפלט או את "
              "הסקיל. שומר הלולאות של הרמס תופס רק חזרה זהה (אותם ארגומנטים ואותה תוצאה), אז לולאה כזו עוברת אותו: "
              "לשקול `agent.max_turns` ו-`agent.run_budget_seconds` (HERMES-INFORMATION-ARCHITECTURE.md, 7a).")
    out = []
    for g, ids in sorted(keep.items(), key=lambda kv: -len(kv[1]) * (len(kv[0]) - 1))[:15]:
        after = collections.Counter()
        for idx in list(ids):
            steps = seqs[idx][1]
            pos = next((i for i in range(len(steps) - len(g) + 1) if tuple(steps[i:i + len(g)]) == g), None)
            if pos is None:        # a merged run this trace holds only in parts
                ids = ids - {idx}
                continue
            after[steps[pos + len(g)] if pos + len(g) < len(steps) else "(answer)"] += 1
        if len(ids) < min_traces:
            continue
        top, top_n = after.most_common(1)[0]
        fixed = top_n / len(ids) >= 0.8
        group = [seqs[i] for i in ids]
        loaded = collections.Counter(str(x.get("command") or "").split(" ")[0] for t, _, _ in group for x in (t.get("tools") or [])
                                     if str(x.get("name") or "").endswith("skill_view") and x.get("command"))
        owner = loaded.most_common(1)[0][0] if loaded else ""
        calls = [len(t.get("tools") or []) for t, _, _ in group]
        lat = [t["latency_s"] for t, _, _ in group if isinstance(t.get("latency_s"), (int, float))]
        item = {"steps": list(g), "traces": len(ids), "share": round(len(ids) / total, 3),
                "avg_tool_calls": round(sum(calls) / len(calls), 1), "avg_latency_s": round(sum(lat) / len(lat), 1) if lat else None,
                "retries": sum(rep for _, _, rep in group), "next": dict(after.most_common(4)), "fixed": fixed,
                "skills": dict(loaded.most_common(3)),
                "examples": [short(t.get("question", ""), 90) for t, _, _ in group[:3]]}
        out.append(item)
        chain = " > ".join(g)
        where = f"הסקיל `{owner}` (נטען בטרייסים האלה)" if owner else "הסקיל שאמור לטפל בשאלות האלה"
        if fixed:
            todo = (f"סקריפט עזר אחד בתיקיית `scripts/` שמריץ את {len(g)} הצעדים ומחזיר מסקנה מוכנה (תקין / חשוד / תקול, "
                    "הראיה, ומה חסר)" + (f", כולל `{top}` שבא אחריהם כמעט תמיד" if top != "(answer)" else "")
                    + f". ב-{where}, הצעדים בסעיף Procedure הופכים לפקודה אחת. חוסך בערך {len(g) - 1} תורות לשאלה. "
                    "לפי הרמס: להרחיב סקיל קיים ולא ליצור סקיל אח, ולוגיקה קבועה שייכת לסקריפט עזר.")
        else:
            todo = (f"סקריפט עזר לחלק הקבוע, ובסעיף Procedure של {where} צעד החלטה אחריו: ההמשך משתנה ("
                    + ", ".join(f"{k}: {v}" for k, v in after.most_common(3)) + "). לפי הרמס: סקיל שחסרים בו צעדים מעדכנים.")
        r.add("medium" if len(ids) >= 10 or len(ids) / total >= 0.05 else "low", "procedures", chain,
              f"הרצף חוזר ב-{len(ids)} טרייסים ({len(ids) / total:.0%}), בממוצע {item['avg_tool_calls']} כלים לשאלה"
              + (f", {item['avg_latency_s']} שניות" if item["avg_latency_s"] else "") + ". לדוגמה: "
              + "; ".join(f"\"{e}\"" for e in item["examples"]), todo)
    r.procedures = out
    # Hermes' own prompt tells it to record a workflow it worked out (skill_manage). Where it tried, it saw one too.
    tried = collections.Counter(str(x.get("command") or "?") for t in recs for x in (t.get("tools") or [])
                                if str(x.get("name") or "").endswith("skill_manage"))
    r.skill_manage = dict(tried)
    if tried:
        r.add("medium", "procedures", "skill_manage", "רפיקי ניסה בעצמו לשמור או לתקן סקילים: "
              + ", ".join(f"`{k}` ({v})" for k, v in tried.most_common(8))
              + ". ההנחיה של הרמס אומרת לו לתעד תהליך שגילה, כלומר גם הוא זיהה כאן פרוצדורה.",
              "לקרוא את הטרייסים האלה ולהעביר את מה שהוא ניסה לכתוב לסקיל בגיט, באישורך. סקיל שהבוט כתב בפוד נמחק "
              "בדיפלוי הבא ולא עבר ביקורת.")


LOOP_LAPS = 4   # 3 laps is often one check on 3 servers; 4+ is worth reading


def collapse_loops(steps: list[str]) -> tuple[list[str], tuple | None]:
    """A block of 2-3 steps repeated LOOP_LAPS+ times in a row (A B A B A B A B) -> one copy. Returns the steps and
    the worst (block, times) found, or None."""
    out, worst, i = [], None, 0
    while i < len(steps):
        for n in (2, 3):
            block = steps[i:i + n]
            times = 1
            while len(block) == n and steps[i + times * n:i + (times + 1) * n] == block:
                times += 1
            if times >= LOOP_LAPS:
                out += block
                i += times * n
                if not worst or times > worst[1]:
                    worst = (tuple(block), times)
                break
        else:
            out.append(steps[i])
            i += 1
    return out, worst


def merge_runs(runs: dict, holders=None) -> dict:
    """Two kept runs that overlap by 2+ steps (A B C D and C D E F) are one procedure when nearly the same traces hold
    the merged run itself, contiguous. Otherwise both parts stay."""
    runs = dict(runs)
    changed = True
    while changed:
        changed = False
        top = sorted(runs, key=lambda g: -len(runs[g]))[:60]
        for a, b in itertools.permutations(top, 2):
            if a not in runs or b not in runs:
                continue
            for k in range(min(len(a), len(b)) - 1, 1, -1):
                if a[-k:] == b[:k]:
                    merged = a + b[k:]
                    both = holders(merged) if holders else runs[a] & runs[b]
                    if len(both) >= 0.8 * max(len(runs[a]), len(runs[b])):
                        runs[merged] = both
                        del runs[a], runs[b]
                        changed = True
                    break
            if changed:
                break
    return runs


def short(s: str, n: int) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "…"


CONTEXT_ORDER = [(".hermes.md / HERMES.md", (".hermes.md", "HERMES.md")),
                 ("AGENTS.md", ("AGENTS.override.md", "AGENTS.md", "agents.md")),
                 ("CLAUDE.md", ("CLAUDE.md", "claude.md")),
                 (".cursorrules", (".cursorrules",))]
HINT_FILES = ("AGENTS.override.md", "AGENTS.md", "agents.md", "CLAUDE.md", "claude.md", ".cursorrules")


def check_context(root: Path, r: Report):
    """prompt_builder.py build_context_files_prompt: only ONE project context type loads, the first found:
    .hermes.md/HERMES.md (walks up to the git root) > AGENTS.md chain (AGENTS.override.md wins per folder) >
    CLAUDE.md (cwd only) > .cursorrules (cwd only). subdirectory_hints.py also appends AGENTS/CLAUDE/.cursorrules
    from a sub-folder to a tool result the first time a tool touches that folder."""
    present = [(label, n) for label, names in CONTEXT_ORDER for n in names
               if (root / n).is_file() and read_text(root / n).strip()]          # Hermes skips empty files
    if not any(l == ".cursorrules" for l, _ in present) and any(read_text(f).strip() for f in
                                                                 sorted((root / ".cursor" / "rules").glob("*.mdc"))):
        present.append((".cursorrules", ".cursor/rules/*.mdc"))
    if present:
        win = present[0]
        rest = [n for label, n in present[1:] if label != win[0]]
        r.add("low", "context", win[1], f"`{win[1]}` בשורש הריפו. אם זו תיקיית העבודה של הבוט, הרמס טוען אותו לכל תור"
              + (f", ובמקומו לא נטען: {', '.join(rest)} (רק סוג אחד נטען, הראשון שנמצא)." if rest else "."),
              "לוודא שתיקיית העבודה של הבוט אחרת (בדיקה 0 ב-ANALYZE.md), או להעביר את הקובץ "
              "(הנחיות ל-Claude Code שייכות ל-`.claude/`).")
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in EXCLUDED and d not in ("guides", "tests", ".claude")]
        if Path(base) == root:
            continue
        for n in files:
            if n in HINT_FILES:
                rel = str((Path(base) / n).relative_to(root))
                r.add("low", "context", rel, f"`{rel}`: כשכלי של רפיקי נוגע בתיקייה הזו, הרמס מצרף את הקובץ לתוצאת הכלי "
                      "(subdirectory hints).", "לוודא שהתוכן מיועד לרפיקי. הנחיות לפיתוח עוברות ל-`.claude/` או לתיקייה "
                      "שהבוט לא נוגע בה.")


CHECKS = [(1, "index", ["index"], "האינדקס כמו שהמודל רואה אותו"),
          (2, "overlap", ["overlap"], "סקילים חופפים"),
          (3, "body", ["body"], "גוף הסקיל"),
          (4, "links", ["links"], "קישורים וקבצים"),
          (5, "soul", ["soul"], "SOUL"),
          (6, "knowledge", ["knowledge", "split"], "נולג' וסקילים: מידע מול פעולה"),
          (7, "context", ["context"], "קבצי הקשר"),
          (8, "usage", ["usage"], "מה רפיקי עשה בפועל (לנגפיוז)"),
          (9, "procedures", ["procedures"], "פרוצדורות סמויות (לנגפיוז)")]
HEAD = "> קריאה בלבד: הסקריפט לא שינה כלום. כל המלצה מחכה לאישור שלך, פריט אחד בכל פעם."


def findings_md(items, start=1) -> list[str]:
    out = []
    for n, i in enumerate(sorted(items, key=lambda x: (SEV_ORDER[x["severity"]], x["area"])), start):
        out += [f"### {n}. [{SEV_HE[i['severity']]}] `{i['where']}`", "", i["what"], "",
                f"**מה כדאי לעשות (דורש אישור שלך):** {i['todo']}", ""]
    return out or ["אין ממצאים.", ""]


def index_md(skills) -> list[str]:
    out = ["```"]
    cats = {}
    for s in skills:
        cats.setdefault(s["category"], []).append(s)
    for c in sorted(cats):
        out.append(f"  {c}:")
        out += [f"    - {s['name'] or s['folder']}: {s['shown']}" for s in sorted(cats[c], key=lambda x: x["name"])]
    return out + ["```", ""]


def render_suite(skills, r: Report, root: Path, ran_usage: bool) -> dict[str, str]:
    """One Markdown file per check, plus a summary. Returns {file name: content}."""
    files, rows = {}, []
    for n, key, areas, title in CHECKS:
        items = [i for i in r.items if i["area"] in areas]
        body = [f"# בדיקה {n}: {title}", "", HEAD, ""]
        if key == "index":
            body += ["## האינדקס כמו בפרומפט (עד 60 תווים מוצג במלואו, ארוך יותר נחתך ל-57 ו-...)", ""] + index_md(skills)
        if key == "knowledge":
            km = r.kb_map
            if km and km["files"]:
                body += ["## מפת הפניות", "", "**כל קובץ ידע ← הסקילים שמפנים אליו** (ריק = רפיקי לא יגיע אליו)", ""]
                body += [f"- `{f}` ← {', '.join(v) if v else '**אף סקיל**'}" for f, v in km["files"].items()]
                body += ["", "**כל סקיל → קבצי הידע שלו** (ריק תקין לסקיל שלא צריך ידע)", ""]
                body += [f"- `{k}` → {', '.join(v) if v else '-'}" for k, v in km["skills"].items()] + [""]
            else:
                body += ["לא נבדקה תיקיית נולג'בייס מחוץ לסקילים (להריץ עם `--kb <תיקייה>`).", ""]
        if key in ("usage", "procedures") and not ran_usage:
            body += ["**לא רצה.** להריץ עם `--langfuse` (ANALYZE.md, שלב 2).", ""]
            files[f"check-{n}-{key}.md"] = "\n".join(body)
            rows.append((n, title, "לא רצה", "", "", ""))
            continue
        if key == "procedures":
            body += ["רצפי צעדים שרפיקי מריץ באותו סדר בהרבה שאלות. כל אחד הוא פרוצדורה שאף אחד לא כתב, "
                     "ורפיקי ממציא אותה מחדש בכל פעם. צעד = כלי + תת-פקודה, בלי ארגומנטים.", ""]
            for i, p_ in enumerate(r.procedures, 1):
                body += [f"### {i}. `{' > '.join(p_['steps'])}`", "",
                         f"- **טרייסים:** {p_['traces']} ({p_['share']:.0%}) · **כלים בממוצע:** {p_['avg_tool_calls']}"
                         + (f" · **זמן בממוצע:** {p_['avg_latency_s']} שנ׳" if p_["avg_latency_s"] else "")
                         + (f" · **חזרות מיידיות:** {p_['retries']}" if p_["retries"] else ""),
                         "- **מה בא אחרי:** " + ", ".join(f"{k} ({v})" for k, v in p_["next"].items())
                         + (" · **קבוע: סקריפט**" if p_["fixed"] else " · **משתנה: סקריפט + סקיל להחלטה**"),
                         "- **סקילים שנטענו בטרייסים האלה:** " + (", ".join(f"{k} ({v})" for k, v in p_["skills"].items()) or "אף אחד"),
                         "- **שאלות לדוגמה:** " + "; ".join(f"\"{e}\"" for e in p_["examples"]), ""]
            if not r.procedures:
                body += ["לא נמצא רצף שחוזר מספיק פעמים.", ""]
            body += ["## מול ההנחיות של הרמס", "",
                     "- **הרמס עצמו אומר לתעד תהליך שחוזר:** \"When you work out a non-trivial workflow, record it\" "
                     "(`agent/prompt_builder.py`). הבדיקה עושה את אותו דבר מהטרייסים, עם ביקורת ובגיט.",
                     "- **סקיל או כלי:** סקיל כשאפשר לבטא בהוראות, פקודות וכלים קיימים. כלי (קוד בתוך הרמס) רק כשצריך "
                     "אינטגרציה עם הרשאות, סטרימינג, או לוגיקה שחייבת לרוץ בדיוק כל פעם (`creating-skills.md`). "
                     "פקודה חדשה ב-`noc.py` היא סקריפט עזר של סקיל, לא כלי.",
                     "- **סקריפט עזר:** \"include helper scripts in scripts/, don't expect the LLM to write ... inline every time\", "
                     "ומפעילים אותו דרך `${HERMES_SKILL_DIR}`.",
                     "- **להרחיב ולא לשכפל:** \"Prefer extending an existing skill over creating a narrow sibling\". "
                     "סקיל שחסרים בו צעדים מעדכנים (`prompt_builder.py`).",
                     "- **מבנה:** When to Use (כולל Don't use for), Procedure עם צעדים ממוספרים שלכל אחד יש סימן סיום, "
                     "Pitfalls, Verification. תיאור עד 60 תווים (מוצג במלואו). לא סקיל שכולו הפניות לסקילים אחרים.", ""]
        if key == "usage":
            u = r.usage
            body += [f"**טרייסים:** {u['traces']}", "", "## קבצי ידע שנקראו (כמה טרייסים)", ""]
            body += [f"- `{f}`: {c}" for f, c in u["read_count"].most_common()] or ["- אף אחד"]
            body += ["", "## סקילים שנטענו", ""]
            body += [f"- `{k}`: {c}" for k, c in u["skill_count"].most_common()] or ["- אף אחד"]
            body += ["", "## תשובות עם פרטים בלי ראיה (חשד להמצאה)", ""]
            body += [f"- \"{b['question']}\" · פרטים: {', '.join(b['specifics'])}" + (f" · {b['url']}" if b.get("url") else "")
                     for b in r.bluff] or ["- אין"]
            body += ["", "שורה לכל טרייס: `routing.md`.", ""]
        body += ["## ממצאים", ""] + findings_md(items)
        if key == "knowledge" and r.review:
            body += ["## לקריאה (חשד, לא ממצא)", "",
                     "כללי אצבע על התוכן. הסקריפט לא מבדיל בין הסבר כפול לבין כלל החלטה שבמקום: ANALYZE.md, בדיקה 6.", ""]
            body += [f"- `{i['where']}`: {i['what']}" for i in r.review] + [""]
        files[f"check-{n}-{key}.md"] = "\n".join(body)
        c = collections.Counter(i["severity"] for i in items)
        rows.append((n, title, "רצה", c["high"], c["medium"], c["low"]))
    summ = [f"# סוויטת מבנה: סיכום · {dt.datetime.now():%Y-%m-%d %H:%M}", "", HEAD, "",
            f"**ריפו:** `{root}` · **סקילים:** {len(skills)} · **קבצי ידע:** {len((r.kb_map or {}).get('files', {}))}", "",
            "| # | בדיקה | מצב | גבוה | בינוני | נמוך | קובץ |", "|---|---|---|---|---|---|---|"]
    summ += [f"| {n} | {t} | {st} | {h} | {m} | {lo} | `check-{n}-{CHECKS[n - 1][1]}.md` |" for n, t, st, h, m, lo in rows]
    summ += ["", f"לקריאה (חשדות על התוכן): {len(r.review)}", "",
             "## השלב הבא", "", "ה-LLM ממשיך לפי `ANALYZE.md`: מאמת כל ממצא, מריץ את בדיקות 10–12 (שיפוט), "
             "מדרג לפי השפעה על תשובה מדויקת וקצרה, שואל אותך רק מה שהקבצים לא עונים עליו, וכותב `final-report.md`.", ""]
    files["00-summary.md"] = "\n".join(summ)
    if r.routing:
        files["routing.md"] = "# ניתוב בפועל: שאלה · סקילים שנטענו · ידע שנקרא · כמה כלים\n\n" + "\n".join(r.routing) + "\n"
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("--skills", default="skills")
    ap.add_argument("--soul", default="SOUL.md")
    ap.add_argument("--kb", action="append", default=[], help="knowledge folder outside skills (repeatable)")
    ap.add_argument("--out", help="output folder (default: guides/2026-12-22/checks/out/structure-<date>/)")
    ap.add_argument("--explain-skill", help="optional: a skill that should reach ALL knowledge (e.g. user-question)")
    ap.add_argument("--langfuse", action="store_true",
                    help="check 8: read every trace straight from Langfuse (URL and keys from env; see LANGFUSE_MISSING)")
    ap.add_argument("--since", help="with --langfuse: only traces from this date (default: all)")
    ap.add_argument("--min-traces", type=int, default=5, help="check 9: a step sequence must appear in this many traces")
    ap.add_argument("--traces", help=argparse.SUPPRESS)  # an lf_traces.py export, still accepted
    ap.add_argument("--json", action="store_true", help="print everything as JSON instead of writing files")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    skills_dir = root / a.skills
    if not skills_dir.is_dir():
        print(f"no skills folder at {skills_dir}", file=sys.stderr)
        return 2
    skills = load_skills(skills_dir)
    mark_cron(root, skills, root / a.soul)
    r = Report()
    check_index(skills, r)
    pairs = check_overlap(skills, r)
    overlapping = {s["name"] or s["folder"] for a_, b_, *_ in pairs for s in (a_, b_)}
    check_body(skills, r, overlapping)
    check_links(skills, r)
    check_soul(root / a.soul, skills, r)
    check_accuracy_rules(root / a.soul, a.kb, skills, a.explain_skill, r)
    check_knowledge(root, a.kb, skills, r, skills_dir, read_text(root / a.soul))
    check_context(root, r)
    r.kb_map = kb_map(root, a.kb, skills, r)
    names = {s_["name"] or s_["folder"] for s_ in skills}
    check_split(root, a.kb, skills, r.kb_map, a.explain_skill, r)
    ran_usage = bool(a.langfuse or a.traces)
    if ran_usage:
        src = langfuse_records(a.since) if a.langfuse else a.traces
        check_usage(src, root, list(r.kb_map["files"]), names, a.explain_skill, r, skills)
        recs = src if isinstance(src, list) else r.records
        check_bluff(recs, r.kb_reads, r, root, skills)
        check_procedures(recs, r, a.min_traces)
    data = {"skills": [{k: s[k] for k in ("name", "category", "description", "shown", "body_lines",
                                          "conditions", "support")} for s in skills],
            "knowledge_map": r.kb_map, "findings": r.items, "review": r.review,
            "usage": {k: (dict(v) if isinstance(v, collections.Counter) else v) for k, v in (r.usage or {}).items()},
            "procedures": r.procedures, "skill_manage": r.skill_manage, "bluff": r.bluff}
    if a.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        out = Path(a.out) if a.out else root / "guides/2026-12-22/checks/out" / f"structure-{dt.date.today()}"
        out.mkdir(parents=True, exist_ok=True)
        if not (out / ".gitignore").exists():
            (out / ".gitignore").write_text("*\n", encoding="utf-8")   # traces and findings never go to git
        for name, text in render_suite(skills, r, root, ran_usage).items():
            (out / name).write_text(text, encoding="utf-8")
        (out / "findings.json").write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        high = sum(1 for i in r.items if i["severity"] == "high")
        print(f"{len(skills)} skills, {len(r.items)} findings ({high} high), {len(r.review)} for reading -> {out}")
        print(f"next: {Path(__file__).resolve().parent / 'ANALYZE.md'}")
    return 1 if any(i["severity"] == "high" for i in r.items) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:   # 1 means "high findings": a crash must not look like a result
        print(f"SUITE_CRASH: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(3)

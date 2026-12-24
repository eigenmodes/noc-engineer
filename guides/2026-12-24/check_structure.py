#!/usr/bin/env python3
"""Static check of SOUL.md, skills and knowledge files against how Hermes v0.22.5 loads them. Read-only.

Finds what makes Rafiki load the wrong skill or miss information, and says what to do about each finding.
It changes nothing: every recommendation waits for the owner's approval.

  python3 guides/2026-12-24/check_structure.py                        # repo root = current directory
  python3 guides/2026-12-24/check_structure.py --root /path/to/repo --kb knowledge --kb docs/kb
  python3 guides/2026-12-24/check_structure.py --json                 # machine-readable, for Claude Code

Writes a Hebrew report (default: guides/2026-12-22/checks/out/structure-<date>/static-report.md, git-ignored).
Exit code: 0 no high findings, 1 high findings, 2 cannot read the repo.

What it checks (sections refer to HERMES-INFORMATION-ARCHITECTURE.md):
  index      description cut at 57 characters (SKILL_PROMPT_DESC_LIMIT = 60), missing name/description,
             name != folder, duplicate names                                                      (2.2, 5.3)
  overlap    two skills whose visible descriptions could fit the same request                      (2.2, 5.3)
  body       missing "When to Use" / "Don't use for", SKILL.md over 200 lines                       (5.4)
  links      related_skills that do not exist, reference/script files named but missing,
             reference files no SKILL.md says when to open, scripts without ${HERMES_SKILL_DIR}       (2.4, 6)
  soul       size, skills named in SOUL that do not exist, skills a routing table leaves out,
             paths and commands in SOUL                                                             (4)
  knowledge  knowledge files outside skills that no skill points to, files under skills/ outside any skill,
             knowledge files too big to load for one fact, the same heading in two files, a knowledge folder
             that was not passed with --kb, knowledge paths in skills that do not exist, and a map of which
             skill points to which knowledge file                                                    (6)
  split      knowledge = information, skill = actions on it (with --kb), for EVERY skill: each knowledge file is
             reached by at least one skill (the knowledge check, high); a skill named like a knowledge file it does
             not point to (for reading); a table-of-contents file (README.md/INDEX.md), if there is one, lists every
             file; with --explain-skill, that skill reaches all knowledge; skills with no action at all. Content guesses (a skill heading named like a
             knowledge file, long paragraphs without a command) are listed for reading, not as findings (3, 6)
  usage      with --langfuse (every trace, read from the API; credentials from env, never stored): knowledge files never read, general questions answered without
             reading knowledge, a knowledge file an action skill reads almost every time, deep reads  (6a)
  context    CLAUDE.md / AGENTS.md / .hermes.md that Hermes would load if this is the bot's directory (2.1)
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import itertools
import json
import os
import re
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
STOP = set("""a an and are as at be by for from in into is it of on or the to with your you this that when use
used using load before after any all new about their them its our team""".split())
SEV_ORDER = {"high": 0, "medium": 1, "low": 2}
SEV_HE = {"high": "גבוה", "medium": "בינוני", "low": "נמוך"}


def frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    try:
        fm = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError:
        fm = {}
    return (fm if isinstance(fm, dict) else {}), parts[2]


def shown(desc: str) -> str:
    return desc if len(desc) <= DESC_LIMIT else desc[:SHOWN] + "..."


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zA-Z\u0590-\u05FF][\w\u0590-\u05FF-]+", text.lower()) if w not in STOP and len(w) > 2}


def load_skills(skills_dir: Path) -> list[dict]:
    out = []
    for f in sorted(skills_dir.rglob("SKILL.md")):
        rel = f.relative_to(skills_dir)
        if any(p in SUPPORT for p in rel.parts[:-1]):
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        fm, body = frontmatter(text)
        desc = " ".join(str(fm.get("description") or "").split())
        hermes = ((fm.get("metadata") or {}).get("hermes") or {}) if isinstance(fm.get("metadata"), dict) else {}
        parts = rel.parts[:-1]
        out.append({
            "path": str(f), "dir": f.parent, "folder": parts[-1] if parts else "",
            "category": "/".join(parts[:-1]) or "general", "name": str(fm.get("name") or ""),
            "description": desc, "shown": shown(desc), "body": body, "text": text,
            "body_lines": body.count("\n"), "related": list(hermes.get("related_skills") or []),
            "conditions": {k: hermes.get(k) for k in ("requires_toolsets", "requires_tools", "fallback_for_toolsets",
                                                      "fallback_for_tools", "session_platforms") if hermes.get(k)},
            "support": {d: sorted(str(p.relative_to(f.parent)) for p in (f.parent / d).rglob("*") if p.is_file())
                        for d in SUPPORT if (f.parent / d).is_dir()},
        })
    return out


class Report:
    def __init__(self):
        self.items: list[dict] = []
        self.review: list[dict] = []
        self.usage: dict | None = None
        self.routing: list[str] = []

    def add(self, sev, area, where, what, todo):
        self.items.append({"severity": sev, "area": area, "where": where, "what": what, "todo": todo})


def check_index(skills, r: Report):
    names = {}
    for s in skills:
        label = s["name"] or s["folder"]
        if not s["name"]:
            r.add("high", "index", s["path"], "אין `name` ב-frontmatter.", "להוסיף `name` זהה לשם התיקייה.")
        elif s["name"] != s["folder"]:
            r.add("medium", "index", s["path"], f"`name: {s['name']}` שונה משם התיקייה `{s['folder']}`.",
                  "ליישר את `name` לשם התיקייה (הרמס טוען לפי השם).")
        if not s["description"]:
            r.add("high", "index", s["path"], "אין `description`: באינדקס הסקיל מופיע בלי הסבר.",
                  "לכתוב תיאור של עד 57 תווים שמתחיל במילים שבקשה תכיל.")
        elif len(s["description"]) > DESC_LIMIT:
            cut = s["description"][SHOWN:]
            r.add("high", "index", label, f"התיאור {len(s['description'])} תווים. המודל רואה רק: \"{s['shown']}\". "
                  f"לא נראה לו: \"{cut[:80]}{'...' if len(cut) > 80 else ''}\"",
                  "לקצר לעד 57 תווים, הטריגר בהתחלה. מה שנחתך ועדיין חשוב עובר ל-`## When to Use` בגוף הסקיל.")
        names.setdefault(label, []).append(s["path"])
    for name, paths in names.items():
        if len(paths) > 1:
            r.add("high", "index", name, f"אותו שם בכמה סקילים: {', '.join(paths)}. רק אחד ייטען.",
                  "לשנות שם לאחד מהם, או לאחד אותם.")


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
        r.add("high" if jac >= 0.5 else "medium", "overlap", f"{na} / {nb}",
              f"התיאורים הגלויים דומים (מילים משותפות: {', '.join(common) or 'פתיחה זהה'}). בקשה אחת יכולה להתאים לשניהם, "
              "והרמס מורה לטעון כל סקיל שרלוונטי אפילו חלקית.",
              "לחדד את תחילת אחד התיאורים כך שיתאר כוונה אחרת, או לאחד את שני הסקילים"
              + (f". בנוסף, להוסיף שורת \"Don't use for ... (use <השכן>)\" ב: {', '.join(missing)}" if missing else "") + ".")
    return pairs


def check_body(skills, r: Report, overlapping: set[str]):
    for s in skills:
        label = s["name"] or s["folder"]
        if not re.search(r"^#+\s*when to use", s["body"], re.I | re.M):
            r.add("medium", "body", label, "אין סעיף `## When to Use`.",
                  "להוסיף: מתי כן, ושורת 'Don't use for ... (use X)' לכל שכן קרוב.")
        elif label in overlapping and not re.search(r"don'?t use", s["body"], re.I):
            r.add("medium", "body", label, "יש לו שכן חופף, אבל אין שורת 'Don't use for'.",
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
        for ref in sorted(set(re.findall(r"\b((?:references|templates|assets|scripts)/[\w./-]+\w)", s["text"]))):
            if not (s["dir"] / ref).exists():
                r.add("medium", "links", label, f"מוזכר `{ref}`, והקובץ לא קיים.", "לתקן את הנתיב או ליצור את הקובץ.")
        for f in s["support"].get("references", []):
            if Path(f).name not in s["text"]:
                r.add("medium", "links", label, f"`{f}` קיים, אבל ה-SKILL.md לא אומר מתי לפתוח אותו.",
                      f"להוסיף שורת אינדקס: \"- {f}: <מתי לקרוא אותו>\". הרמס מראה למודל שהקובץ קיים, לא מתי הוא צריך אותו.")
        for m in re.finditer(r"(?<![\w$}/])(scripts/[\w./-]+\.(?:py|sh))", s["body"]):
            line = s["body"][max(0, s["body"].rfind("\n", 0, m.start())):s["body"].find("\n", m.end())]
            if "HERMES_SKILL_DIR" not in line:
                r.add("low", "links", label, f"`{m.group(1)}` בלי `${{HERMES_SKILL_DIR}}`.",
                      f"לכתוב `${{HERMES_SKILL_DIR}}/{m.group(1)}`, כדי שהנתיב יעבוד מכל תיקיית עבודה.")
                break


def check_soul(soul: Path, skills, r: Report):
    if not soul.exists():
        r.add("medium", "soul", str(soul), "אין SOUL.md.", "ליצור SOUL של מסך אחד: זהות, טון, מה עושים כשלא יודעים, כללים קשיחים מעטים.")
        return
    text = soul.read_text(encoding="utf-8", errors="replace")
    lines = text.count("\n") + 1
    if lines > SOUL_MAX_LINES:
        r.add("medium", "soul", "SOUL.md", f"{lines} שורות ({len(text)} תווים). SOUL נכנס לכל תור.",
              "להשאיר מסך אחד. נהלים לסקילים, ידע ל-`references/`.")
    names = {s["name"] or s["folder"] for s in skills}
    named = set(re.findall(r"`([a-z0-9][a-z0-9-]+)`", text))
    for n in sorted(x for x in named if "-" in x and x not in names):
        r.add("high", "soul", "SOUL.md", f"SOUL מפנה לסקיל `{n}`, שלא קיים.", "לתקן את השם או למחוק את השורה.")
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


def check_knowledge(root: Path, kb_dirs: list[str], skills, r: Report, skills_dir: Path):
    reached = kb_reach(root, kb_dirs, skills)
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
        for f in sorted(p.rglob("*")):
            if f.is_file() and f.suffix.lower() in (".md", ".txt", ".yaml", ".yml"):
                files.append(f)
                rel = str(f.relative_to(root))
                check_kb_size(f, rel, r)
                if f.name == "SKILL.md":
                    r.add("medium", "knowledge", rel, "SKILL.md בתוך תיקיית הידע.",
                          "אם התיקייה תיכנס ל-`skills/` או ל-`external_dirs`, זה יהפוך לסקיל באינדקס ויתחרה באחרים. לשנות שם.")
                if rel not in reached:
                    r.add("high", "knowledge", rel, "קובץ ידע מחוץ לסקילים שאף SKILL.md לא מפנה אליו: רפיקי לא יודע שהוא קיים. "
                          "`start.sh` גם לא מעתיק אותו לפוד.",
                          "להעביר אותו ל-`references/` של סקיל הידע עם שורת אינדקס, או להפנות אליו מהאינדקס ולוודא שהוא מגיע לפוד.")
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
    for s in skills:
        label = s["name"] or s["folder"]
        hits = []
        for f in kb_files:
            rel = str(f.relative_to(root))
            short_ref = f"{f.parent.name}/{f.name}" if f.name in INDEX_NAMES else f.name
            if rel in s["text"] or short_ref in s["text"]:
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


def kb_reach(root: Path, kb_dirs: list[str], skills) -> set[str]:
    """Knowledge files Rafiki can reach: named in a SKILL.md, or listed in a folder index that a SKILL.md names."""
    text = "\n".join(s["text"] for s in skills)
    reached = set()
    for d in kb_dirs:
        p = root / d
        if not p.is_dir():
            continue
        idx = kb_index(root, d)
        named = idx and (idx in text or f"{Path(d).name}/{Path(idx).name}" in text)
        idx_text = (root / idx).read_text(encoding="utf-8", errors="replace") if named else ""
        for f in p.rglob("*"):
            if f.is_file():
                rel = str(f.relative_to(root))
                if rel in text or f.name in text and f.name not in INDEX_NAMES or (idx_text and (f.name in idx_text or rel in idx_text)):
                    reached.add(rel)
    return reached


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
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "2026-12-22" / "checks"))
    import lf_traces as lf
    api = lf.Langfuse()
    q = {"fromTimestamp": lf.iso(since)} if since else {}
    recs = {}
    try:
        for n, tr in enumerate(api.pages("/api/public/traces", dict(q, orderBy="timestamp.asc"), 10**9), 1):
            question = lf.text_of(tr.get("input"))[:500]
            recs[tr["id"]] = {"id": tr["id"], "question": question, "kind": lf.classify(question, tr), "tools": [],
                              "url": tr.get("htmlPath")}
            if n % 1000 == 0:
                print(f"  {n} traces...", file=sys.stderr)
        oq = {"fromStartTime": lf.iso(since)} if since else {}
        for typ in ("TOOL", "SPAN", "EVENT"):
            try:
                for o in api.pages("/api/public/observations", dict(oq, type=typ), 10**9):
                    t = recs.get(o.get("traceId"))
                    if t is not None and lf.is_tool(o):
                        t["tools"].append({"name": o.get("name"), "command": lf.command_of(o), "start": o.get("startTime") or ""})
            except RuntimeError as e:
                if "HTTP 400" not in str(e):  # an older Langfuse has no TOOL type
                    raise
    except RuntimeError as e:
        sys.exit(f"LANGFUSE_ERROR: {e}. On the closed network, an in-cluster address may need NO_PROXY=<host>.")
    for t in recs.values():
        t["tools"].sort(key=lambda x: x["start"])
    return list(recs.values())


def check_usage(source, root: Path, kb_files: list[str], skill_names: set[str], explain: str | None, r: Report):
    """What really happened: which skills loaded, which knowledge files were read. source = records or a JSONL path."""
    path = source if isinstance(source, str) else "langfuse"
    recs = source if isinstance(source, list) else []
    if isinstance(source, str):
        try:
            with open(source, encoding="utf-8") as fh:
                recs = [json.loads(line) for line in fh if line.strip()]
        except (OSError, ValueError) as e:
            r.add("medium", "usage", path, f"לא הצלחתי לקרוא את קובץ הטרייסים: {e}", "להריץ עם `--langfuse` במקום.")
            return
    names = {f: Path(f).name for f in kb_files}
    unique = {n for n in names.values() if list(names.values()).count(n) == 1 and n not in INDEX_NAMES}
    rows = []
    for t in recs:
        tools = t.get("tools") or []
        loaded = {x.get("command", "") for x in tools if "skill_view" in str(x.get("name", "")) and x.get("command") in skill_names}
        reads = {f for f in kb_files for x in tools
                 if f in str(x.get("command", "")) or names[f] in unique and names[f] in str(x.get("command", ""))}
        rows.append({"t": t, "loaded": loaded, "reads": reads})
    u = {"traces": len(rows), "read_count": collections.Counter(f for x in rows for f in x["reads"]),
         "skill_count": collections.Counter(n for x in rows for n in x["loaded"])}
    r.usage = u
    r.routing = [f"- \"{short(x['t'].get('question', ''), 100)}\" → {', '.join(sorted(x['loaded'])) or 'בלי סקיל'}"
                 f" · ידע: {', '.join(sorted(x['reads'])) or '-'} · כלים: {len(x['t'].get('tools') or [])}" for x in rows]
    if not rows:
        return
    if not u["read_count"] and len(rows) >= 10:
        r.add("high", "usage", path, f"ב-{len(rows)} טרייסים רפיקי לא קרא אף קובץ ידע.",
              "לבדוק שה-toolset `file` (read_file) פעיל בבוט ושהנתיב בסקילים הוא הנתיב בפוד. בלי זה הנולג'בייס לא קיים עבורו.")
    general = [x for x in rows if (explain and explain in x["loaded"] or x["t"].get("kind") == "general") and not x["reads"]]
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
    never = [f for f in kb_files if f not in u["read_count"] and Path(f).name not in INDEX_NAMES]
    if never:
        r.add("low", "usage", "knowledge", f"{len(never)} קבצי ידע לא נקראו אף פעם בתקופה: {', '.join(never[:8])}"
              f"{' ...' if len(never) > 8 else ''}", "לא בהכרח בעיה (אף אחד לא שאל). אם כן שאלו עליהם, האינדקס לא מוביל אליהם.")


def short(s: str, n: int) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def check_context(root: Path, r: Report):
    for n in (".hermes.md", "HERMES.md", "AGENTS.md", "CLAUDE.md", ".cursorrules"):
        if (root / n).exists():
            r.add("low", "context", n, f"`{n}` בשורש הריפו. אם זו תיקיית העבודה של הבוט, הרמס טוען אותו לכל תור.",
                  "לוודא שתיקיית העבודה של הבוט אחרת, או להעביר את הקובץ (הנחיות ל-Claude Code שייכות ל-`.claude/`).")


def render(skills, r: Report, root: Path) -> str:
    by = {"high": 0, "medium": 0, "low": 0}
    for i in r.items:
        by[i["severity"]] += 1
    out = [f"# בדיקת מבנה: SOUL, סקילים, ידע · {dt.datetime.now():%Y-%m-%d %H:%M}", "",
           f"**ריפו:** `{root}` · **סקילים:** {len(skills)} · **ממצאים:** {SEV_HE['high']} {by['high']}, "
           f"{SEV_HE['medium']} {by['medium']}, {SEV_HE['low']} {by['low']}", "",
           "> הסקריפט לא שינה כלום. כל המלצה כאן מחכה לאישור שלך, פריט אחד בכל פעם.", "",
           "## האינדקס כמו שהמודל רואה אותו", "", "```"]
    cats = {}
    for s in skills:
        cats.setdefault(s["category"], []).append(s)
    for c in sorted(cats):
        out.append(f"  {c}:")
        out += [f"    - {s['name'] or s['folder']}: {s['shown']}" for s in sorted(cats[c], key=lambda x: x["name"])]
    out += ["```", ""]
    km = getattr(r, "kb_map", None)
    if km and km["files"]:
        out += ["## מפת הפניות לנולג'בייס", "", "**כל קובץ ידע: איזה סקיל מפנה אליו** (ריק = רפיקי לא יגיע אליו)", ""]
        out += [f"- `{f}` ← {', '.join(v) if v else '**אף סקיל**'}" for f, v in km["files"].items()]
        out += ["", "**כל סקיל: לאילו קבצי ידע הוא מפנה** (ריק זה תקין לסקיל שלא צריך ידע, למשל סקיל כלים)", ""]
        out += [f"- `{k}` → {', '.join(v) if v else 'לא מפנה לנולג׳בייס'}" for k, v in km["skills"].items()]
        out.append("")
    u = r.usage
    if u:
        out += [f"## שימוש בפועל ({u['traces']} טרייסים)", "", "**קבצי ידע שנקראו** (כמה טרייסים)", ""]
        out += [f"- `{f}`: {c}" for f, c in u["read_count"].most_common()] or ["- אף אחד"]
        out += ["", "**סקילים שנטענו**", ""]
        out += [f"- `{n}`: {c}" for n, c in u["skill_count"].most_common()] or ["- אף אחד"]
        out.append("")
    out += ["## ממצאים", ""]
    if not r.items:
        out.append("אין ממצאים.")
    for n, i in enumerate(sorted(r.items, key=lambda x: (SEV_ORDER[x["severity"]], x["area"])), 1):
        out += [f"### {n}. [{SEV_HE[i['severity']]}] {i['area']} · `{i['where']}`", "", i["what"], "",
                f"**מה כדאי לעשות (דורש אישור שלך):** {i['todo']}", ""]
    if r.review:
        out += ["## לקריאה (חשד, לא ממצא)", "",
                "כללי אצבע על התוכן. הסקריפט לא יודע להבדיל בין הסבר כפול לבין כלל החלטה שבמקום. "
                "לעבור עליהם בשלב 3 ב-`STRUCTURE-CHECK.md`, או להתעלם.", ""]
        out += [f"- `{i['where']}`: {i['what']}" for i in r.review]
        out.append("")
    out += ["## מה הסקריפט לא בודק", "",
            "- סתירות בתוכן (שני קבצים שאומרים דברים שונים בניסוח שונה): שלב 3 ב-`STRUCTURE-CHECK.md`.",
            "- האם הסקיל הנכון באמת נטען ומה נקרא בפועל: להריץ עם `--langfuse` (שלב 6).", ""]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("--skills", default="skills")
    ap.add_argument("--soul", default="SOUL.md")
    ap.add_argument("--kb", action="append", default=[], help="knowledge folder outside skills (repeatable)")
    ap.add_argument("--out", help="report path (default: guides/2026-12-22/checks/out/structure-<date>/static-report.md)")
    ap.add_argument("--explain-skill", help="optional: a skill that should reach ALL knowledge (e.g. user-question); off by default")
    ap.add_argument("--langfuse", action="store_true",
                    help="read every trace straight from Langfuse (URL and keys from env; see LANGFUSE_MISSING)")
    ap.add_argument("--since", help="with --langfuse: only traces from this date (default: all)")
    ap.add_argument("--traces", help=argparse.SUPPRESS)  # an old lf_traces.py export, still accepted
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    skills_dir = root / a.skills
    if not skills_dir.is_dir():
        print(f"no skills folder at {skills_dir}", file=sys.stderr)
        return 2
    skills = load_skills(skills_dir)
    r = Report()
    check_index(skills, r)
    pairs = check_overlap(skills, r)
    overlapping = {s["name"] or s["folder"] for a_, b_, *_ in pairs for s in (a_, b_)}
    check_body(skills, r, overlapping)
    check_links(skills, r)
    check_soul(root / a.soul, skills, r)
    check_knowledge(root, a.kb, skills, r, skills_dir)
    check_context(root, r)
    r.kb_map = kb_map(root, a.kb, skills, r)
    names = {s_["name"] or s_["folder"] for s_ in skills}
    explain = a.explain_skill
    check_split(root, a.kb, skills, r.kb_map, explain, r)
    if a.langfuse or a.traces:
        src = langfuse_records(a.since) if a.langfuse else a.traces
        check_usage(src, root, list(r.kb_map["files"]), names, explain, r)
    if a.json:
        print(json.dumps({"skills": [{k: s[k] for k in ("name", "category", "description", "shown", "body_lines",
                                                        "conditions", "support")} for s in skills],
                          "knowledge_map": r.kb_map, "findings": r.items, "review": r.review,
                          "usage": {k: (dict(v) if isinstance(v, collections.Counter) else v) for k, v in (r.usage or {}).items()}}, ensure_ascii=False, indent=2))
    else:
        out = Path(a.out) if a.out else root / "guides/2026-12-22/checks/out" / f"structure-{dt.date.today()}" / "static-report.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render(skills, r, root), encoding="utf-8")
        if r.routing:
            (out.parent / "routing.md").write_text("# ניתוב בפועל: שאלה → סקילים שנטענו · ידע שנקרא · כמה כלים\n\n"
                                                    + "\n".join(r.routing) + "\n", encoding="utf-8")
        high = sum(1 for i in r.items if i["severity"] == "high")
        print(f"{len(skills)} skills, {len(r.items)} findings ({high} high) -> {out}")
    return 1 if any(i["severity"] == "high" for i in r.items) else 0


if __name__ == "__main__":
    sys.exit(main())

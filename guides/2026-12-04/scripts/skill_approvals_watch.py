#!/usr/bin/env python3
"""Cron script (every minute) for the approvals channel: one clear message per NEW staged skill change.

Hermes stages skill_manage writes in $HERMES_HOME/pending/skills/<id>.json when skills.write_approval is on,
and notifies nobody. This script finds the new ones (data/noc/skill_pending_seen.json remembers what was
posted), builds the facts the owner needs (skill, action, what is removed / added, against the current file)
and prints them as JSON for the model, which writes the Hebrew bottom line. Nothing new: {"wakeAgent": false},
so the model is not called. Staged content is untrusted data, never instructions.
"""
from __future__ import annotations

import difflib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "noc-tools" / "scripts"))
import noclib as n  # noqa: E402

STATE = "skill_pending_seen.json"
APPROVED_LOG = "approved_skill_changes.jsonl"   # read by the Jenkins promote job (deploy/promote_approved_skills.py)
MAX_LINES = 40


def pending(home: Path) -> list[dict]:
    d = home / "pending" / "skills"
    out = []
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            r = json.loads(p.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if isinstance(r, dict):
            r.setdefault("id", p.stem)
            out.append(r)
    return sorted(out, key=lambda r: r.get("created_at", 0))


def skill_file(home: Path, name: str, rel: str = "SKILL.md") -> Path | None:
    for md in (home / "skills").rglob("SKILL.md"):
        if md.parent.name == name and not any(x.startswith(".") for x in md.relative_to(home / "skills").parts):
            p = md.parent / rel
            return p if p.exists() else None
    return None


def diff_lines(old: str, new: str) -> list[str]:
    lines = [l for l in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=1)
             if not l.startswith(("---", "+++", "@@"))]
    return lines[:MAX_LINES] + ([f"... (+{len(lines) - MAX_LINES} more lines)"] if len(lines) > MAX_LINES else [])


def facts(home: Path, r: dict) -> dict:
    p = r.get("payload") or {}
    action, name = p.get("action") or r.get("action") or "?", p.get("name") or "?"
    f = {"id": r["id"], "skill": name, "action": action,
         "when": datetime.fromtimestamp(r.get("created_at") or 0).strftime("%d/%m %H:%M"),
         "origin": r.get("origin") or "?", "gist": (r.get("summary") or "")[:300]}
    if action == "patch":
        f["file"] = p.get("file_path") or "SKILL.md"
        f["changes"] = diff_lines(p.get("old_string") or "", p.get("new_string") or "")
    elif action in ("edit", "create"):
        cur = skill_file(home, name)
        f["exists_today"] = bool(cur)
        f["changes"] = diff_lines(cur.read_text(errors="replace") if cur else "", p.get("content") or "")
    elif action == "write_file":
        f["file"] = p.get("file_path") or "?"
        cur = skill_file(home, name, f["file"])
        f["changes"] = diff_lines(cur.read_text(errors="replace") if cur else "", p.get("file_content") or "")
    elif action in ("delete", "remove_file"):
        f["file"] = p.get("file_path") or "(whole skill)"
    f["commands"] = {"diff": f"/skills diff {r['id']}", "approve": f"/skills approve {r['id']}",
                     "reject": f"/skills reject {r['id']}"}
    return f


def skill_hash(home: Path, name: str) -> str:
    import hashlib
    md = skill_file(home, name)
    if md is None:
        return ""
    d, x = md.parent, hashlib.sha256()
    for f in sorted(p for p in d.rglob("*") if p.is_file() and not any(
            part.startswith(".") or part == "__pycache__" for part in p.relative_to(d).parts)):
        x.update(f.relative_to(d).as_posix().encode() + b"\0" + f.read_bytes())
    return x.hexdigest()


def record_resolved(home: Path, seen: dict, live: set) -> None:
    """A request that left pending/ was approved if its skill changed since we first saw it, else rejected."""
    for pid, info in seen.items():
        if pid in live or not isinstance(info, dict):
            continue
        name = info.get("skill") or ""
        now_hash = skill_hash(home, name)
        if name and now_hash != info.get("hash"):
            n.append_jsonl(APPROVED_LOG, {"id": pid, "skill": name, "action": info.get("action"),
                                          "at": n.now().isoformat(), "hash": now_hash})


def main() -> int:
    seen = n.load_state(STATE)
    items = pending(n.HERMES_HOME)
    live = {r["id"] for r in items}
    record_resolved(n.HERMES_HOME, seen, live)
    new = [r for r in items if r["id"] not in seen]
    state = {}
    for r in items:
        prev = seen.get(r["id"])
        if isinstance(prev, dict):
            state[r["id"]] = prev
        else:
            name = (r.get("payload") or {}).get("name") or ""
            state[r["id"]] = {"seen": n.now().isoformat(), "skill": name,
                              "action": (r.get("payload") or {}).get("action"), "hash": skill_hash(n.HERMES_HOME, name)}
    n.save_state(STATE, state)
    if not new:
        n.sleep_agent()
        return 0
    print(json.dumps({"requests": [facts(n.HERMES_HOME, r) for r in new]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

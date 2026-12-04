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


def main() -> int:
    seen = n.load_state(STATE)
    items = pending(n.HERMES_HOME)
    new = [r for r in items if r["id"] not in seen]
    n.save_state(STATE, {r["id"]: seen.get(r["id"]) or n.now().isoformat() for r in items})
    if not new:
        n.sleep_agent()
        return 0
    print(json.dumps({"requests": [facts(n.HERMES_HOME, r) for r in new]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

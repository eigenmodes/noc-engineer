#!/usr/bin/env python3
"""Cron script (every minute, --no-agent): post each NEW staged skill change to the approvals channel.

Hermes stages skill_manage writes in $HERMES_HOME/pending/skills/<id>.json when skills.write_approval is on,
but notifies nobody. This script lists them, remembers which ids were already posted
(data/noc/skill_pending_seen.json), and prints one message per new request. Empty stdout = nothing new =
silent run (no model call, no post). Approve or reject from the channel with /skills approve|reject <id>.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "noc-tools" / "scripts"))
import noclib as n  # noqa: E402

STATE = "skill_pending_seen.json"


def pending(home: Path, subsystem: str = "skills") -> list[dict]:
    d = home / "pending" / subsystem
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


def message(r: dict) -> str:
    payload = r.get("payload") or {}
    name = payload.get("name") or payload.get("skill") or "?"
    when = datetime.fromtimestamp(r.get("created_at") or 0).strftime("%d/%m %H:%M")
    summary = (r.get("summary") or "").strip()[:300] or "(no summary)"
    pid = r["id"]
    return "\n".join([
        "🔔 Hermes מבקש לשנות skill. השינוי לא נכנס לתוקף עד שתאשר",
        f"skill: {name} · פעולה: {r.get('action') or '?'} · מקור: {r.get('origin') or '?'} · {when}",
        f"תקציר: {summary}",
        f"לראות את השינוי: /skills diff {pid}",
        f"לאשר: /skills approve {pid}",
        f"לדחות: /skills reject {pid}",
    ])


def main() -> int:
    seen = n.load_state(STATE)
    items = pending(n.HERMES_HOME)
    live = {r["id"] for r in items}
    new = [r for r in items if r["id"] not in seen]
    if new:
        print("\n\n".join(message(r) for r in new))
    # forget ids that were approved/rejected; remember the ones posted now
    n.save_state(STATE, {pid: seen.get(pid) or n.now().isoformat() for pid in live})
    return 0


if __name__ == "__main__":
    sys.exit(main())

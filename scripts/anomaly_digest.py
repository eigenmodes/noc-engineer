#!/usr/bin/env python3
"""Cron script (daily 09:00) for the daily-summary skill. Prints a JSON digest of the last 24h of anomaly runs."""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "noc-tools" / "scripts"))
import noclib as n  # noqa: E402


def digest(runs: list[dict], findings: list[dict]) -> dict:
    groups: dict = defaultdict(lambda: {"count": 0, "first": None, "last": None, "kinds": set(), "worst_ratio": None})
    for f in findings:
        g = groups[(f["check"], f["series"])]
        g["count"] += 1
        g["first"] = g["first"] or f["at"]
        g["last"] = f["at"]
        g["kinds"].add(f["kind"])
        r = f.get("ratio")
        if r is not None and (g["worst_ratio"] is None or abs(r - 1) > abs(g["worst_ratio"] - 1)):
            g["worst_ratio"] = r
    errors: dict = defaultdict(int)
    for r in runs:
        for e in r.get("errors", []):
            errors[e.split(":")[0]] += 1
    top = sorted(groups.items(), key=lambda kv: -kv[1]["count"])
    return {"period": "last 24h", "runs": len(runs), "runs_with_errors": sum(1 for r in runs if r.get("errors")),
            "findings_total": len(findings), "distinct_series": len(groups),
            "series": [{"check": c, "series": s, **{**g, "kinds": sorted(g["kinds"])}} for (c, s), g in top[:30]],
            "errors": dict(errors)}


def pending_approvals(home: Path) -> dict:
    """Staged Hermes writes waiting for a person (skills.write_approval / memory.write_approval)."""
    return {sub: len(list((home / "pending" / sub).glob("*.json"))) if (home / "pending" / sub).is_dir() else 0
            for sub in ("skills", "memory")}


def skills_not_in_git(home: Path, image_skills: Path = Path("/opt/noc-engineer/skills")) -> list[str]:
    """Our skills whose content in the pod differs from the image (= approved or direct changes not yet in git).
    They are lost at the next restart unless promoted to git through a PR."""
    import hashlib

    def h(d: Path) -> str:
        x = hashlib.sha256()
        for f in sorted(p for p in d.rglob("*") if p.is_file() and not any(
                part.startswith(".") or part == "__pycache__" for part in p.relative_to(d).parts)):
            x.update(f.relative_to(d).as_posix().encode() + b"\0" + f.read_bytes())
        return x.hexdigest()
    if not image_skills.is_dir():
        return []
    return sorted(d.name for d in image_skills.iterdir()
                  if (d / "SKILL.md").exists() and (home / "skills" / d.name).is_dir()
                  and h(d) != h(home / "skills" / d.name))


def main() -> int:
    since = n.now() - timedelta(hours=24)
    out = digest(n.read_jsonl("anomaly_runs.jsonl", since), n.read_jsonl("anomalies.jsonl", since))
    out["pending_approvals"] = pending_approvals(n.HERMES_HOME)
    out["skills_changed_not_in_git"] = skills_not_in_git(n.HERMES_HOME)
    print(json.dumps(out, ensure_ascii=False))
    for f in ("anomaly_runs.jsonl", "anomalies.jsonl"):
        n.prune_jsonl(f, keep_days=7)
    return 0


if __name__ == "__main__":
    sys.exit(main())

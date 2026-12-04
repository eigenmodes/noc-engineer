#!/usr/bin/env python3
"""Where do the running agent's skills come from? Read-only check; changes nothing.

Run inside the Hermes pod (or anywhere with a copy of HERMES_HOME):
  python3 check_skills.py                       # HERMES_HOME from env, git source = /opt/noc-engineer/skills
  python3 check_skills.py --git /path/to/repo/skills
  python3 check_skills.py --json

For every skill in <HERMES_HOME>/skills it reports one origin (verified against Hermes v0.22.5):
  git        same name and same content as the git source          (ours, unchanged)
  MODIFIED   same name as a git skill, different content            (changed inside the pod)
  bundled    listed in skills/.bundled_manifest                     (shipped with Hermes, synced at gateway start)
  agent      skills/.usage.json created_by = agent / learn          (created by Hermes itself)
  hub        skills/.hub/lock.json                                  (installed from the Skills Hub)
  unknown    none of the above                                      (copied in by hand or another tool)
It also reports git skills missing from the pod, the settings that add more skill sources, and whether the
startup sync (start.sh: rm -rf skills + copy from the image) is in the image.
Exit code: 0 OK, 1 WARN, 2 FAIL.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

RANK = {"OK": 0, "INFO": 0, "WARN": 1, "FAIL": 2}


def skill_dirs(root: Path) -> dict[str, Path]:
    """name -> dir for every SKILL.md under root, skipping dot dirs (.archive, .hub, ...)."""
    out: dict[str, Path] = {}
    if not root.is_dir():
        return out
    for md in sorted(root.rglob("SKILL.md")):
        rel = md.parent.relative_to(root)
        if any(part.startswith(".") for part in rel.parts):
            continue
        out[skill_name(md)] = md.parent
    return out


def skill_name(md: Path) -> str:
    try:
        text = md.read_text(encoding="utf-8", errors="replace")
        if text.startswith("---"):
            for line in text.split("---", 2)[1].splitlines():
                if line.strip().startswith("name:"):
                    return line.split(":", 1)[1].strip().strip("'\"") or md.parent.name
    except OSError:
        pass
    return md.parent.name


def dir_hash(d: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in d.rglob("*") if p.is_file()):
        rel = f.relative_to(d)
        if any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
            continue
        h.update(rel.as_posix().encode())
        h.update(b"\0")
        h.update(f.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def read_manifest(skills: Path) -> set[str]:
    p = skills / ".bundled_manifest"
    if not p.exists():
        return set()
    names = set()
    for line in p.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = line.strip()
        if line:
            names.add(line.partition(":")[0].strip())
    return names


def read_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def hub_names(skills: Path) -> set[str]:
    lock = read_json(skills / ".hub" / "lock.json")
    entries = lock.get("installed", lock) if isinstance(lock, dict) else {}
    if isinstance(entries, dict):
        return set(entries)
    if isinstance(entries, list):
        return {e.get("name") for e in entries if isinstance(e, dict) and e.get("name")}
    return set()


def load_config(home: Path) -> dict:
    p = home / "config.yaml"
    if yaml is None or not p.exists():
        return {}
    try:
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def check(home: Path, git_src: Path | None, image_root: Path) -> dict:
    skills = home / "skills"
    pod = skill_dirs(skills)
    git = skill_dirs(git_src) if git_src else {}
    bundled = read_manifest(skills)
    usage = read_json(skills / ".usage.json")
    hub = hub_names(skills)

    rows = []
    for name, d in sorted(pod.items()):
        created_by = (usage.get(name) or {}).get("created_by") if isinstance(usage.get(name), dict) else None
        if name in git:
            origin = "git" if dir_hash(d) == dir_hash(git[name]) else "MODIFIED"
        elif name in bundled:
            origin = "bundled"
        elif created_by in ("agent", "learn"):
            origin = "agent"
        elif name in hub or created_by == "installed":
            origin = "hub"
        else:
            origin = "unknown"
        rows.append({"name": name, "origin": origin, "path": str(d.relative_to(skills)), "created_by": created_by})
    missing = sorted(set(git) - set(pod))

    cfg = load_config(home)
    sk = cfg.get("skills") or {}
    findings: list[tuple[str, str]] = []
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["origin"]] = counts.get(r["origin"], 0) + 1

    if git_src is None:
        findings.append(("WARN", "no git source given and /opt/noc-engineer/skills not found: cannot tell ours from others. "
                                 "Pass --git <repo>/skills"))
    if counts.get("MODIFIED"):
        findings.append(("FAIL", f"{counts['MODIFIED']} of our skills differ from git (changed inside the pod): "
                                 + ", ".join(r["name"] for r in rows if r["origin"] == "MODIFIED")))
    if missing:
        findings.append(("FAIL", "git skills missing from the pod: " + ", ".join(missing)))
    if counts.get("agent"):
        findings.append(("WARN", f"{counts['agent']} skill(s) created by Hermes itself: "
                                 + ", ".join(r["name"] for r in rows if r["origin"] == "agent")))
    if counts.get("unknown"):
        findings.append(("WARN", f"{counts['unknown']} skill(s) of unknown origin: "
                                 + ", ".join(r["name"] for r in rows if r["origin"] == "unknown")))
    if counts.get("bundled"):
        findings.append(("INFO", f"{counts['bundled']} Hermes bundled skills are loaded too "
                                 f"(no .no-bundled-skills marker = {not (home / '.no-bundled-skills').exists()})"))
    if sk.get("external_dirs"):
        findings.append(("WARN", f"skills.external_dirs adds sources: {sk['external_dirs']}"))
    if sk.get("create_dir"):
        findings.append(("INFO", f"skills.create_dir = {sk['create_dir']} (agent-created skills land there)"))
    if sk.get("trusted_project_dirs"):
        findings.append(("WARN", f"skills.trusted_project_dirs loads project skills: {sk['trusted_project_dirs']}"))

    start = image_root / "start.sh"
    if start.exists():
        txt = start.read_text(encoding="utf-8", errors="replace")
        synced = "rm -rf" in txt and "skills" in txt
        findings.append(("OK" if synced else "WARN",
                         f"{start}: startup sync of skills from the image {'found' if synced else 'NOT found'}"))
    else:
        findings.append(("WARN", f"{start} not found: this image may not use our start.sh, so skills are not re-copied on restart"))

    worst = max((RANK[s] for s, _ in findings), default=0)
    return {"home": str(home), "git_source": str(git_src) if git_src else None, "counts": counts,
            "skills": rows, "missing_from_pod": missing, "findings": findings,
            "verdict": ["OK", "WARN", "FAIL"][worst]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", default=os.environ.get("HERMES_HOME", str(Path.home() / ".hermes")))
    ap.add_argument("--git", help="our skills source (default: /opt/noc-engineer/skills if it exists)")
    ap.add_argument("--image-root", default="/opt/noc-engineer", help="where the image keeps start.sh")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    home = Path(a.home).expanduser()
    if not (home / "skills").is_dir():
        print(f"no skills dir under {home}", file=sys.stderr)
        return 2
    git_src = Path(a.git) if a.git else (Path(a.image_root) / "skills")
    if not git_src.is_dir():
        git_src = None
    r = check(home, git_src, Path(a.image_root))
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"HERMES_HOME: {r['home']}\ngit source:  {r['git_source']}\n")
        print(f"{'origin':<10} name")
        for row in sorted(r["skills"], key=lambda x: (x["origin"] != "MODIFIED", x["origin"], x["name"])):
            print(f"{row['origin']:<10} {row['name']}")
        print("\ncounts: " + ", ".join(f"{k}={v}" for k, v in sorted(r["counts"].items())))
        for sev, msg in r["findings"]:
            print(f"[{sev}] {msg}")
        print(f"\nRESULT: {r['verdict']}")
    return RANK[r["verdict"]]


if __name__ == "__main__":
    sys.exit(main())

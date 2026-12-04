#!/usr/bin/env python3
"""Jenkins job: commit skill changes the owner approved in the approvals channel into the main repo.

Runs OUTSIDE the pod (Jenkins already holds the git credentials; the bot never gets push rights).
Inputs are two local checkouts:
  --snapshot  the snapshot repo (the pod's HERMES_HOME as synced: skills/ and data/noc/approved_skill_changes.jsonl)
  --main      the main repo (the source of truth)
For every approved change not yet promoted, it copies the skill directory from the snapshot into the main repo and
makes ONE commit per change ("Approved skill change <id>: <skill>"). Pushing is left to Jenkins (git push), so
the job decides about branches/PRs. Promoted ids are recorded in <main>/deploy/promoted_skill_changes.txt, so a
change is committed once. Dry run with --dry-run.

Safety:
  - only skill names already present in the snapshot under skills/<name>/SKILL.md; names are checked
    ([A-Za-z0-9_.-], no path parts);
  - only the skills/ tree is touched; nothing else in main changes;
  - an approved change whose snapshot content no longer matches the logged hash is skipped (changed again since).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

NAME = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
LEDGER = Path("deploy/promoted_skill_changes.txt")


def dir_hash(d: Path) -> str:
    x = hashlib.sha256()
    for f in sorted(p for p in d.rglob("*") if p.is_file() and not any(
            part.startswith(".") or part == "__pycache__" for part in p.relative_to(d).parts)):
        x.update(f.relative_to(d).as_posix().encode() + b"\0" + f.read_bytes())
    return x.hexdigest()


def find_skill(root: Path, name: str) -> Path | None:
    for md in (root / "skills").rglob("SKILL.md"):
        rel = md.parent.relative_to(root / "skills")
        if md.parent.name == name and not any(p.startswith(".") for p in rel.parts):
            return md.parent
    return None


def approved(snapshot: Path) -> list[dict]:
    log = snapshot / "data" / "noc" / "approved_skill_changes.jsonl"
    out = []
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def git(main: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(main), *args], check=True, capture_output=True, text=True).stdout


def promote(snapshot: Path, main: Path, dry_run: bool = False) -> list[str]:
    done_file = main / LEDGER
    done = set(done_file.read_text().split()) if done_file.exists() else set()
    results = []
    for rec in approved(snapshot):
        pid, name = str(rec.get("id", "")), str(rec.get("skill", ""))
        if not pid or pid in done:
            continue
        if not NAME.match(name):
            results.append(f"SKIP {pid}: bad skill name {name!r}")
            continue
        src = find_skill(snapshot, name)
        if src is None:
            results.append(f"SKIP {pid}: {name} not in snapshot")
            continue
        if rec.get("hash") and dir_hash(src) != rec["hash"]:
            results.append(f"SKIP {pid}: {name} changed again after approval; review by hand")
            continue
        dst = find_skill(main, name) or (main / "skills" / name)
        results.append(f"{'WOULD COMMIT' if dry_run else 'COMMIT'} {pid}: {name} -> {dst.relative_to(main)}")
        if dry_run:
            continue
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".*", "__pycache__"))
        done.add(pid)
        done_file.parent.mkdir(parents=True, exist_ok=True)
        done_file.write_text("\n".join(sorted(done)) + "\n")
        git(main, "add", "--", str(dst.relative_to(main)), str(LEDGER))
        git(main, "commit", "-m", f"Approved skill change {pid}: {name}\n\nApproved by the owner in the approvals channel "
                                  f"at {rec.get('at', '?')}. Promoted from the snapshot repo.")
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--snapshot", required=True, type=Path)
    ap.add_argument("--main", required=True, type=Path)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    for line in promote(a.snapshot, a.main, a.dry_run) or ["nothing to promote"]:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())

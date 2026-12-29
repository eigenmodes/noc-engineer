#!/usr/bin/env python3
"""Which files of the repo does Rafiki need at run time, and does every path it uses exist?

Read-only, standard library only. Run from anywhere:
    python3 find_refs.py --repo <work repo> [--json]
    python3 find_refs.py --repo <work repo> --pod-check > check.sh     # a script to run in the pod (step 5)

How it works:
1. Entry points: the files Hermes itself loads: SOUL.md, config.yaml, distribution.yaml, every file under skills/,
   cron/*.json and the scripts they name, and plugins/ if present.
2. From each text or code file it collects what looks like a path or a file name: absolute paths (/opt/x/y.md,
   $HERMES_HOME/..., ${HERMES_SKILL_DIR}/...), relative paths (knowledge-base/a.md, ../data/map.yaml), bare file names
   with a known extension, and local Python imports.
3. Each one is resolved against the repo: the same relative path, or the end of an absolute path, or a file name
   that exists only once in the repo. A resolved script (.py, .sh) is read in turn, so a script that opens a data
   file or imports a local module pulls that file in. Documents are not followed further: a guide that mentions
   many paths is not a reason to ship them.
4. Output: the files the entry points use, grouped by top-level folder; the top-level folders they never use;
   and every reference that resolves to no repo file (a path inside the pod, a file outside the repo, or a broken
   path). --pod-check turns the absolute ones into a script that tests each path in the pod.

It finds what is written down. A path built at run time (os.path.join with variables) is not seen: read the
scripts it lists and check them by hand.
"""
import argparse
import ast
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

TEXT_EXT = {".md", ".txt", ".yaml", ".yml", ".json", ".py", ".sh", ".j2", ".jinja", ".tmpl", ".toml", ".ini",
            ".cfg", ".csv", ".sql", ".promql", ".jq", ".html", ".xml", ".conf"}
DEV_DIRS = {".git", ".github", ".gitlab", ".claude", ".vscode", ".idea", "node_modules", "__pycache__", ".venv",
            "venv", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
PATHLIKE = re.compile(r"""(?:(?<=[\s"'`(=:\[,])|^)((?:\$\{?[A-Z_]+\}?|~|\.{1,2})?/?(?:[\w.@+-]+/)+[\w.@+-]+)""", re.M)
BARE = re.compile(r"""(?<![\w./-])([\w@+-][\w.@+-]*\.(?:md|txt|ya?ml|json|py|sh|csv|sql|j2|tmpl|toml|ini|conf|promql))(?![\w-])""")


def repo_files(root: Path) -> list[Path]:
    out = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in DEV_DIRS]
        out += [Path(base) / f for f in files]
    return out


def entry_points(root: Path) -> list[Path]:
    eps = [root / n for n in ("SOUL.md", "config.yaml", "distribution.yaml") if (root / n).is_file()]
    for d in ("skills", "plugins"):
        if (root / d).is_dir():
            eps += [p for p in (root / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    for f in sorted((root / "cron").glob("*.json")) if (root / "cron").is_dir() else []:
        eps.append(f)
    return eps


def cron_scripts(root: Path) -> list[str]:
    names = []
    for f in sorted((root / "cron").glob("*.json")) if (root / "cron").is_dir() else []:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for job in data if isinstance(data, list) else data.get("jobs", [data]) if isinstance(data, dict) else []:
            if isinstance(job, dict) and job.get("script"):
                names.append(str(job["script"]))
    return names


def python_imports(text: str) -> list[str]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    mods = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            mods.append(node.module)
        elif isinstance(node, ast.ImportFrom) and node.level:
            mods += [(node.module or "") + "." + a.name if node.module else a.name for a in node.names]
    return [m.replace(".", "/") + ".py" for m in mods]


def references(text: str, path: Path) -> set[str]:
    refs = {m.group(1) for m in PATHLIKE.finditer(text)} | {m.group(1) for m in BARE.finditer(text)}
    if path.suffix == ".py":
        refs |= set(python_imports(text))
    return {r.strip(".,;:)\"'`") for r in refs if not r.startswith(("http://", "https://")) and "://" not in r}


FS_ROOTS = ("/opt/", "/data/", "/etc/", "/var/", "/srv/", "/mnt/", "/home/", "/tmp/", "/usr/")


def looks_like_file(ref: str) -> bool:
    """A filesystem path, not 'Prometheus/Grafana' or an API route like /api/v1/query."""
    last = ref.rstrip("/").split("/")[-1]
    if ref.startswith(("$", "~", "./", "../")) or ref.startswith(FS_ROOTS):
        return True
    return "/" in ref and bool(re.search(r"\.[A-Za-z0-9]{1,5}$", last)) and not ref.startswith("/")


def resolve(ref: str, src: Path, root: Path, by_rel: dict, by_name: dict) -> Path | None:
    r = re.sub(r"^\$\{?[A-Z_]+\}?/", "", ref)            # $HERMES_HOME/x, ${HERMES_SKILL_DIR}/x
    r = re.sub(r"^~/", "", r)
    if r.startswith(("./", "../")):                        # relative to the file that names it
        cand = (src.parent / r).resolve()
        try:
            return by_rel.get(str(cand.relative_to(root.resolve())))
        except ValueError:
            return None
    if "${HERMES_SKILL_DIR}" in ref or "$HERMES_SKILL_DIR" in ref:
        skill = next((p for p in [src.parent, *src.parents] if (p / "SKILL.md").is_file()), None)
        if skill:
            cand = (skill / r)
            try:
                return by_rel.get(str(cand.resolve().relative_to(root.resolve())))
            except ValueError:
                return None
    parts = r.strip("/").split("/")
    for i in range(len(parts)):                            # /opt/noc/knowledge-base/a.md -> knowledge-base/a.md
        hit = by_rel.get("/".join(parts[i:]))
        if hit and ("/" in "/".join(parts[i:]) or len(by_name.get(parts[-1], [])) == 1):
            return hit
    if "/" not in r and len(by_name.get(r, [])) == 1:      # a bare name that exists once in the repo
        return by_name[r][0]
    return None


def analyse(root: Path) -> dict:
    root = root.resolve()
    files = repo_files(root)
    by_rel = {str(f.relative_to(root)): f for f in files}
    by_name = defaultdict(list)
    for f in files:
        by_name[f.name].append(f)
    eps = set(entry_points(root))
    queue = list(eps)
    for s in cron_scripts(root):                           # cron scripts are named relative to $HERMES_HOME/scripts
        hit = by_rel.get(f"scripts/{s}") or (by_name[Path(s).name][0] if len(by_name[Path(s).name]) == 1 else None)
        if hit:
            queue.append(hit)
            eps.add(hit)
    needed, unresolved = {}, defaultdict(set)
    while queue:
        f = queue.pop()
        rel = str(f.relative_to(root))
        if rel in needed:
            continue
        first = f in eps
        needed[rel] = True
        if f.suffix.lower() not in TEXT_EXT or not (first or f.suffix in (".py", ".sh")):
            continue                                       # follow entry points and code only
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        imports = set(python_imports(text)) if f.suffix == ".py" else set()
        for ref in references(text, f):
            hit = resolve(ref, f, root, by_rel, by_name)
            if hit:
                queue.append(hit)
            elif ref not in imports and looks_like_file(ref):   # an unresolved import is a library, not a file
                unresolved[ref].add(rel)
    top = Counter(p.split("/")[0] if "/" in p else "(root files)" for p in needed)
    all_top = {p.split("/")[0] if "/" in p else "(root files)" for p in by_rel}
    return {
        "needed": sorted(needed),
        "by_top": dict(sorted(top.items())),
        "not_referenced": sorted(all_top - set(top)),
        "unresolved": {k: sorted(v) for k, v in sorted(unresolved.items())},
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--pod-check", action="store_true", help="print a shell script that tests every absolute path in the pod")
    a = ap.parse_args(argv)
    res = analyse(Path(a.repo))
    if a.pod_check:
        paths = sorted(r for r in res["unresolved"] if r.startswith(("$HERMES_HOME", "${HERMES_HOME}") + FS_ROOTS))
        print("#!/bin/sh\n# Every absolute path the skills, SOUL, config, cron and scripts use. MISSING = broken in this pod.")
        for p in paths:
            print(f'[ -e "{p}" ] && echo "ok      {p}" || echo "MISSING {p}"')
        return 0
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    print("Files the entry points use (SOUL, config, skills, cron and their scripts), by top-level folder:")
    for k, n in res["by_top"].items():
        print(f"  {k:30} {n} files")
    print("\nTop-level folders they never use (fine if the whole repo ships; check none is needed):")
    for k in res["not_referenced"]:
        print(f"  {k}")
    print("\nReferences that resolve to no file in the repo (a path in the pod, outside the repo, or broken):")
    for ref, srcs in res["unresolved"].items():
        print(f"  {ref}   <- {', '.join(srcs[:3])}{' ...' if len(srcs) > 3 else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Static review of Rafiki's instruction files (SOUL.md, skills/*/SKILL.md, knowledgebase/, cron/*.json).

Read-only, no model, no network. Finds what a human reviewer misses at 2 a.m.: commands the instructions
tell the model to run that do not exist, flags the script does not accept, skills that are referenced but
missing, outputs that are not documented, post-processing the model is told to do, placeholders, and a
traffic path that does not match path.yaml.

  python3 lint_instructions.py --repo /path/to/noc-engineer [--path path.yaml] [--json] [--max-lines 120]

Exit: 0 no FAIL, 1 at least one WARN only, 2 at least one FAIL.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

RANK = {"INFO": 0, "WARN": 1, "FAIL": 2}
SCRIPT_REF = re.compile(r"(?:\$\{?HERMES_SKILL_DIR\}?/)?scripts/([\w.-]+\.py)((?:[ \t]+[^\s`|;&]+)*)")
SKILL_REF = re.compile(r"`([a-z0-9][a-z0-9-]+)`")
POSTPROC = re.compile(r"python3? -[ce]\b|\|\s*(jq|python3?|awk|sed)\b|json\.loads|\bcurl\s", re.I)
PLACEHOLDER = re.compile(r"\b(TBD|TODO|FIXME|XXX|FILL)\b")
FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def finding(out: list, level: str, code: str, file: Path, line: int, msg: str, root: Path) -> None:
    out.append({"level": level, "code": code, "file": str(file.relative_to(root)), "line": line, "msg": msg})


def argparse_surface(script: Path) -> tuple[set[str], set[str]]:
    """Subcommands and --flags a script defines (static read of add_parser / add_argument)."""
    src = script.read_text(errors="replace")
    subs = set(re.findall(r"add_parser\(\s*['\"]([\w-]+)['\"]", src))
    flags = set(re.findall(r"add_argument\(\s*['\"](--[\w-]+)['\"]", src))
    return subs, flags


def lines_of(text: str):
    in_code = False
    for i, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            in_code = not in_code
        yield i, line, in_code


def lint(root: Path, path_file: Path | None, max_lines: int) -> list[dict]:
    out: list[dict] = []
    skills_dir = root / "skills"
    skill_mds = sorted(p for p in skills_dir.glob("*/SKILL.md"))
    names = {p.parent.name for p in skill_mds}
    files = [root / "SOUL.md", *skill_mds, *sorted((root / "knowledgebase").rglob("*.md"))]
    files = [f for f in files if f.exists()]

    # L1 frontmatter
    for md in skill_mds:
        text = md.read_text(errors="replace")
        m = FRONT.match(text)
        if not m:
            finding(out, "FAIL", "L1", md, 1, "no YAML frontmatter", root); continue
        try:
            fm = yaml.safe_load(m.group(1)) or {}
        except yaml.YAMLError as e:
            finding(out, "FAIL", "L1", md, 1, f"frontmatter is not valid YAML: {e}", root); continue
        if fm.get("name") != md.parent.name:
            finding(out, "FAIL", "L1", md, 2, f"name '{fm.get('name')}' != folder '{md.parent.name}'", root)
        d = str(fm.get("description") or "")
        if len(d) < 40:
            finding(out, "WARN", "L1", md, 3, "description under 40 chars: the model picks skills by it", root)
        if len(d) > 1024:
            finding(out, "WARN", "L1", md, 3, f"description {len(d)} chars: cut in the skill index", root)

    for f in files:
        text = f.read_text(errors="replace")
        skill_dir = f.parent if f.name == "SKILL.md" else None
        n_lines = text.count("\n") + 1
        if n_lines > max_lines:
            finding(out, "WARN", "L12", f, 1, f"{n_lines} lines: long instructions cost tokens every turn and dilute rules", root)
        documented_output = bool(re.search(r"^##+\s*Output", text, re.M))
        runs_scripts = False
        for i, line, in_code in lines_of(text):
            # L2/L3 script, subcommand and flags exist
            for m in SCRIPT_REF.finditer(line):
                runs_scripts = True
                script_name, args = m.group(1), (m.group(2) or "").split()
                cands = ([skill_dir / "scripts" / script_name] if skill_dir else []) + \
                        [p / "scripts" / script_name for p in skills_dir.iterdir() if p.is_dir()] + [root / "scripts" / script_name]
                script = next((c for c in cands if c.exists()), None)
                if not script:
                    finding(out, "FAIL", "L2", f, i, f"scripts/{script_name} does not exist", root); continue
                subs, flags = argparse_surface(script)
                words = [a.strip("'\"") for a in args]
                if subs and words and not words[0].startswith("-") and not words[0].startswith("<"):
                    if words[0] not in subs and re.fullmatch(r"[a-z][\w-]*", words[0]):
                        finding(out, "FAIL", "L3", f, i, f"{script_name} has no subcommand '{words[0]}' (has: {', '.join(sorted(subs))})", root)
                for w in words:
                    if w.startswith("--") and w.split("=")[0] not in flags:
                        finding(out, "FAIL", "L3", f, i, f"{script_name} has no flag {w.split('=')[0]}", root)
            # L7 post-processing told to the model (outside fenced code that only shows output)
            if POSTPROC.search(line) and not line.lstrip().startswith(("Never", "- Never", "Do not", "- Do not")):
                finding(out, "INFO", "L7", f, i, f"instructions ask the model to post-process; a script flag may serve better (not a ban): `{line.strip()[:80]}`", root)
            # L8 placeholders
            if PLACEHOLDER.search(line):
                finding(out, "WARN", "L8", f, i, f"placeholder: `{line.strip()[:90]}`", root)
            # L9 skills named in backticks that look like skill names but do not exist
            if not in_code:
                for s in SKILL_REF.findall(line):
                    if "-" in s and s not in names and (f"`{s}` skill" in line or "load" in line.lower() or "->" in line):
                        finding(out, "FAIL", "L9", f, i, f"refers to skill `{s}` which does not exist", root)
        # L6 documented output for skills that run scripts
        if skill_dir and runs_scripts and (skill_dir / "scripts").is_dir() and not documented_output:
            finding(out, "WARN", "L6", f, 1, "runs its own scripts but has no '## Output' section (tool-output-contract C2)", root)

    # L5 cron jobs reference real skills and scripts
    for cj in sorted((root / "cron").glob("*.json")):
        try:
            job = json.loads(cj.read_text())
        except ValueError as e:
            finding(out, "FAIL", "L5", cj, 1, f"invalid JSON: {e}", root); continue
        for s in job.get("skills", []):
            if s not in names:
                finding(out, "FAIL", "L5", cj, 1, f"cron job '{job.get('name')}' loads missing skill '{s}'", root)
        sc = job.get("script")
        if sc and not (root / "scripts" / sc).exists():
            finding(out, "FAIL", "L5", cj, 1, f"cron job '{job.get('name')}' runs missing script '{sc}'", root)

    # L10 traffic path matches path.yaml (every hop named, in order) in the environment skill
    if path_file and path_file.exists():
        hops = [h for h in (yaml.safe_load(path_file.read_text()) or {}).get("hops", [])
                if h.get("id") and h.get("id") != "FILL" and h.get("names") and h.get("status") != "proposed"]
        if not hops:
            finding(out, "INFO", "L10", path_file, 1, "path.yaml has no confirmed hops yet: path not checked (run the audit, then confirm)", root)
        env = skills_dir / "noc-environment" / "SKILL.md"
        target = env if env.exists() else None
        if not hops:
            pass
        elif not target:
            finding(out, "WARN", "L10", path_file, 1, "no skills/noc-environment/SKILL.md to check the path against", root)
        else:
            low = target.read_text(errors="replace").lower()
            pos = []
            for h in hops:
                hits = [m.start() for n in h.get("names", [])
                        for m in [re.search(rf"(?<!\w){re.escape(n.lower())}s?(?!\w)", low)] if m]
                if not hits:
                    finding(out, "FAIL", "L10", target, 1, f"hop '{h['id']}' ({', '.join(h.get('names', [])[:3])}) is not named in the path", root)
                else:
                    pos.append((min(hits), h["id"]))
            order = [hid for _, hid in sorted(pos)]
            expected = [h["id"] for h in hops if h["id"] in order]
            if order != expected:
                finding(out, "FAIL", "L10", target, 1, f"hop order {order} != path.yaml {expected}", root)
            found = {hid for _, hid in pos}
            for h in hops:
                if h["id"] in found and h.get("owner_team") not in (None, "", "FILL", "Meteor") and h["owner_team"].lower() not in low:
                    finding(out, "WARN", "L10", target, 1, f"hop '{h['id']}' belongs to team {h['owner_team']}: routing not stated", root)

    # L13 the same rule copied into several files (drifts apart over time)
    seen: dict[str, tuple[Path, int]] = {}
    for f in files:
        for i, line, in_code in lines_of(f.read_text(errors="replace")):
            key = re.sub(r"\W+", " ", line.lower()).strip()
            if in_code or len(key) < 50:
                continue
            if key in seen and seen[key][0] != f:
                finding(out, "INFO", "L13", f, i, f"same line as {seen[key][0].relative_to(root)}:{seen[key][1]}: keep one owner", root)
            seen.setdefault(key, (f, i))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--path", default=str(Path(__file__).resolve().parent.parent / "path.yaml"))
    ap.add_argument("--max-lines", type=int, default=120)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.repo).resolve()
    res = lint(root, Path(a.path), a.max_lines)
    res.sort(key=lambda r: (-RANK[r["level"]], r["file"], r["line"]))
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        for r in res:
            print(f"{r['level']:<5} {r['code']:<4} {r['file']}:{r['line']}  {r['msg']}")
        c = {k: sum(r["level"] == k for r in res) for k in RANK}
        print(f"\n{c['FAIL']} FAIL, {c['WARN']} WARN, {c['INFO']} INFO")
    worst = max((RANK[r["level"]] for r in res), default=0)
    return worst


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Quality gate for the department skills repo. Standard library only; changes nothing.

  python3 tools/validate.py .                          # in the department repo (PR check)
  python3 tools/validate.py dept --reserved skills     # in Rafiki's build: also no name clash with Rafiki's skills

Rules (Hermes v0.22.5 behaviour in brackets):
  layout     every skill is skills/<team>/<skill>/SKILL.md [the folder under skills/ becomes the skill's
             category, so the skills index groups skills by team]
  team       each team folder has DESCRIPTION.md with a `description:` [the category line in the index]
  name       frontmatter name == folder name, starts with "<team>-", lowercase, at most 64 characters
             [two skills with one name in one folder tier are refused; a local Rafiki skill with the same
             name silently hides the team's skill]
  desc       `description:` present, at most 60 characters [longer ones are cut in the index]
  links      references/, scripts/, assets/, templates/ files named in SKILL.md exist
  paths      no $HERMES_HOME/skills or /opt/.../skills paths [skills here are not copied there]; no /home/
  files      no secrets, keys, .env, kubeconfigs, or context files (CLAUDE.md, AGENTS.md, .cursorrules)
  size       no file over 1 MiB under skills/ (what Rafiki reads; the logos at the root are bigger)
Exit code: 0 pass, 1 fail.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
TEAM_RE = re.compile(r"^[a-z][a-z0-9-]*$")
MAX_NAME, MAX_DESC, MAX_BYTES = 64, 60, 1024 * 1024
SUPPORT = {"references", "scripts", "assets", "templates"}
SKIP = {".git", "__pycache__", ".venv", "venv", "node_modules"}
FORBIDDEN_NAMES = {".env", "CLAUDE.md", "AGENTS.md", "AGENTS.override.md", ".cursorrules", "id_rsa", "id_ed25519"}
FORBIDDEN_SUFFIX = (".pem", ".key", ".p12", ".pfx")
TEXT_SUFFIX = {".md", ".py", ".sh", ".yaml", ".yml", ".json", ".txt", ".sql", ".cfg", ".ini", ".toml"}
LINK_RE = re.compile(r"(?<![\w/.-])((?:references|scripts|assets|templates)/[\w./-]*\w)")
BAD_PATH_RE = re.compile(r"(\$\{?HERMES_HOME\}?/skills/|/opt/[\w.-]+/skills/|(?<![\w.])/home/\w)")
SECRET_RES = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(password|passwd|token|api[_-]?key|secret)\b\s*[:=]\s*[\"']?(?![\"']?(\$\{|<|\$[A-Z_]))[A-Za-z0-9/+_.\-]{12,}"),
]


def frontmatter(text: str) -> dict[str, str]:
    """Top-level `key: value` pairs of the leading --- block (no YAML dependency)."""
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip().strip("\"'")
    return {}


def walk(root: Path):
    """Every file under root, skipping VCS and cache folders."""
    for p in sorted(root.rglob("*")):
        if p.is_file() and not any(part in SKIP for part in p.relative_to(root).parts):
            yield p


def skill_files(skills: Path) -> list[Path]:
    """SKILL.md files the way Hermes finds them: support folders of a skill are not scanned."""
    found: list[Path] = []
    stack = [skills]
    while stack:
        d = stack.pop()
        names = {c.name for c in d.iterdir()}
        is_skill = "SKILL.md" in names
        if is_skill:
            found.append(d / "SKILL.md")
        for c in d.iterdir():
            if c.is_dir() and c.name not in SKIP and not (is_skill and c.name in SUPPORT):
                stack.append(c)
    return sorted(found)


def reserved_names(dirs: list[Path]) -> set[str]:
    out: set[str] = set()
    for d in dirs:
        if d.is_dir():
            for f in skill_files(d):
                out.add(frontmatter(f.read_text(encoding="utf-8", errors="replace")).get("name") or f.parent.name)
    return out


def validate(repo: Path, reserved: set[str] | None = None) -> list[str]:
    fails: list[str] = []
    skills = repo / "skills"
    if not skills.is_dir():
        return [f"FAIL skills/: missing"]

    for team in sorted(p for p in skills.iterdir() if p.is_dir() and p.name not in SKIP):
        rel = team.relative_to(repo)
        if not TEAM_RE.match(team.name):
            fails.append(f"FAIL {rel}: team folder must be lowercase letters, digits, '-'")
        desc_file = team / "DESCRIPTION.md"
        if not desc_file.is_file():
            fails.append(f"FAIL {rel}: no DESCRIPTION.md (the team's line in the skills index)")
        elif not frontmatter(desc_file.read_text(encoding="utf-8", errors="replace")).get("description"):
            fails.append(f"FAIL {rel}/DESCRIPTION.md: no `description:` in the frontmatter")

    seen: dict[str, Path] = {}
    for f in skill_files(skills):
        rel = f.relative_to(repo)
        parts = f.relative_to(skills).parts
        if len(parts) != 3:
            fails.append(f"FAIL {rel}: a skill must be skills/<team>/<skill>/SKILL.md")
            continue
        team, folder = parts[0], parts[1]
        text = f.read_text(encoding="utf-8", errors="replace")
        fm = frontmatter(text)
        name, desc = fm.get("name", ""), fm.get("description", "")
        if not name:
            fails.append(f"FAIL {rel}: no frontmatter `name:`")
        elif name != folder:
            fails.append(f"FAIL {rel}: name '{name}' differs from its folder '{folder}'")
        if name and not (NAME_RE.match(name) and len(name) <= MAX_NAME):
            fails.append(f"FAIL {rel}: name must be lowercase [a-z0-9._-], at most {MAX_NAME} characters")
        if name and not name.startswith(f"{team}-"):
            fails.append(f"FAIL {rel}: name must start with '{team}-'")
        if not desc:
            fails.append(f"FAIL {rel}: no frontmatter `description:`")
        elif len(desc) > MAX_DESC:
            fails.append(f"FAIL {rel}: description is {len(desc)} characters, the index shows {MAX_DESC}")
        if name in seen:
            fails.append(f"FAIL {rel}: name '{name}' is also used by {seen[name].relative_to(repo)}")
        elif name:
            seen[name] = f
        if reserved and name in reserved:
            fails.append(f"FAIL {rel}: Rafiki already has a skill '{name}'; it would hide this one")
        for link in sorted(set(LINK_RE.findall(text))):
            if not (f.parent / link).exists():
                fails.append(f"FAIL {rel}: names {link}, which does not exist")

    for p in walk(repo):
        rel = p.relative_to(repo)
        if p.name in FORBIDDEN_NAMES or p.name.startswith(".env") or p.name.endswith(FORBIDDEN_SUFFIX) \
                or p.name.lower().startswith("kubeconfig"):
            fails.append(f"FAIL {rel}: secrets, keys and context files never go in this repo")
            continue
        if rel.parts[0] == "skills" and p.stat().st_size > MAX_BYTES:
            fails.append(f"FAIL {rel}: over 1 MiB")
        if p.suffix.lower() in TEXT_SUFFIX and rel.parts[:2] != ("tools", "validate.py"):
            text = p.read_text(encoding="utf-8", errors="replace")
            if any(r.search(text) for r in SECRET_RES):
                fails.append(f"FAIL {rel}: looks like a secret (use an environment variable from Rafiki's Secret)")
            m = BAD_PATH_RE.search(text)
            if m:
                fails.append(f"FAIL {rel}: path '{m.group(1)}' (use ${{HERMES_SKILL_DIR}} or a path relative to the script)")
    return fails


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", type=Path, help="root of the department repo")
    ap.add_argument("--reserved", type=Path, action="append", default=[],
                    help="a skills folder whose names may not be reused (Rafiki's skills/)")
    a = ap.parse_args()
    fails = validate(a.repo.resolve(), reserved_names(a.reserved) if a.reserved else None)
    for line in fails:
        print(line)
    teams = [p.name for p in (a.repo / "skills").iterdir() if p.is_dir()] if (a.repo / "skills").is_dir() else []
    print(f"{'FAIL' if fails else 'PASS'}: {len(fails)} problem(s), {len(teams)} team folder(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

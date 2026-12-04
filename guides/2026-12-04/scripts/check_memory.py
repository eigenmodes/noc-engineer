#!/usr/bin/env python3
"""Check Hermes persistent memory in this deployment (read-only; changes nothing).

Hermes memory is two files per profile, shared by EVERY session and user of that profile:
  <HERMES_HOME>/memories/MEMORY.md   agent notes
  <HERMES_HOME>/memories/USER.md     "user profile" (one file, not per user)
Both are injected into the system prompt of each new session. Background writes may be
staged in <HERMES_HOME>/pending/memory/*.json when memory.write_approval is true.
(Verified in Hermes v0.22.5: tools/memory_tool.py, tools/memory_tool_store.py,
tools/write_approval.py, hermes_cli/config_defaults.py.)

Usage (inside the pod):
  python3 check_memory.py                 # report, content not printed
  python3 check_memory.py --show          # also print entries (secrets masked)
  python3 check_memory.py --json          # machine-readable
  python3 check_memory.py --home /path    # another HERMES_HOME
Exit code: 0 OK, 1 WARN, 2 FAIL.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # the Hermes image ships PyYAML; keep the script usable without it
    yaml = None

ENTRY_DELIMITER = "\n§\n"
MEMORY_FILES = ("MEMORY.md", "USER.md")

# Hermes v0.22.5 defaults for the keys we read.
DEFAULTS = {
    "memory.memory_enabled": True,
    "memory.user_profile_enabled": True,
    "memory.write_approval": False,
    "memory.provider": "",
    "memory.nudge_interval": 10,
    "auxiliary.background_review.enabled": True,
}

SENSITIVE = {
    "ipv4": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "phone": re.compile(r"(?<!\d)(?:\+972[-\s]?|0)5\d[-\s]?\d{3}[-\s]?\d{4}(?!\d)"),
    "jira_key": re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b"),
    "secret_word": re.compile(r"(?i)\b(password|passwd|token|secret|api[_-]?key|bearer)\b"),
    "long_token": re.compile(r"\b[A-Za-z0-9_\-]{32,}\b"),
}
_MASK = re.compile(r"[A-Za-z0-9_\-]{24,}")

RANK = {"OK": 0, "INFO": 0, "WARN": 1, "FAIL": 2}


def get(cfg: dict, dotted: str):
    cur = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return DEFAULTS.get(dotted)
        cur = cur[part]
    return cur


def load_config(home: Path) -> tuple[dict, str]:
    p = home / "config.yaml"
    if not p.exists():
        return {}, "config.yaml not found: Hermes defaults assumed"
    if yaml is None:
        return {}, "PyYAML missing: Hermes defaults assumed"
    try:
        return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}), ""
    except Exception as e:  # noqa: BLE001
        return {}, f"config.yaml unreadable ({e}): Hermes defaults assumed"


def toolset_note(cfg: dict) -> tuple[bool, str]:
    """True when the memory tool is removed by toolset config (memory then cannot be written)."""
    disabled = (cfg.get("agent") or {}).get("disabled_toolsets") or []
    if "memory" in disabled:
        return True, "memory toolset in agent.disabled_toolsets"
    pt = (cfg.get("platform_toolsets") or {}).get("mattermost")
    if isinstance(pt, list) and pt and "memory" not in pt and not any(t.startswith("hermes-") for t in pt):
        return True, "memory toolset not in platform_toolsets.mattermost"
    return False, ""


def scan_file(path: Path) -> dict:
    info = {"file": path.name, "exists": path.exists()}
    if not path.exists():
        return info
    text = path.read_text(encoding="utf-8", errors="replace")
    entries = [e.strip() for e in text.split(ENTRY_DELIMITER) if e.strip()]
    info.update(
        bytes=len(text.encode("utf-8")),
        entries=len(entries),
        modified=dt.datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
        hits={k: len(rx.findall(text)) for k, rx in SENSITIVE.items() if rx.findall(text)},
        _entries=entries,
    )
    return info


def check_home(home: Path) -> dict:
    cfg, cfg_note = load_config(home)
    enabled = bool(get(cfg, "memory.memory_enabled"))
    approval = bool(get(cfg, "memory.write_approval"))
    provider = get(cfg, "memory.provider") or ""
    bg_review = bool(get(cfg, "auxiliary.background_review.enabled"))
    tool_off, tool_note = toolset_note(cfg)
    files = [scan_file(home / "memories" / f) for f in MEMORY_FILES]
    pending_dir = home / "pending" / "memory"
    pending = sorted(pending_dir.glob("*.json")) if pending_dir.is_dir() else []
    has_content = any(f.get("entries") for f in files)
    hits = {}
    for f in files:
        for k, n in (f.get("hits") or {}).items():
            hits[k] = hits.get(k, 0) + n

    findings: list[tuple[str, str]] = []
    if cfg_note:
        findings.append(("WARN", cfg_note))
    if enabled and not approval and not tool_off:
        findings.append(("FAIL", "memory ON without write_approval: any chat can write shared memory that every "
                                 "later session and user reads. Fix: memory.memory_enabled: false on customer-facing "
                                 "profiles, or memory.write_approval: true for team-only"))
    elif enabled and approval:
        findings.append(("WARN", "memory ON with write_approval: writes need /memory approve. Shared by all users "
                                 "of this profile; keep it off where customers reach"))
    elif enabled and tool_off:
        findings.append(("WARN", f"memory ON but the agent cannot write it ({tool_note}); existing files are still "
                                 "injected into every session"))
    else:
        findings.append(("OK", "memory OFF: files are not injected into sessions"))
    if enabled and bg_review and not approval:
        findings.append(("WARN", "auxiliary.background_review.enabled is true: a background fork may write memory "
                                 "after turns"))
    if provider:
        findings.append(("WARN", f"external memory provider '{provider}': memory data goes to that provider; "
                                 "confirm it is internal"))
    if has_content and hits:
        sev = "FAIL" if enabled else "WARN"
        findings.append((sev, "memory files contain possibly sensitive data: "
                              + ", ".join(f"{k}={v}" for k, v in sorted(hits.items()))
                              + ". Review with --show; delete entries that hold customer data"))
    elif has_content:
        findings.append(("INFO", "memory files have content; review with --show"))
    if pending:
        findings.append(("WARN", f"{len(pending)} staged memory write(s) waiting: /memory pending"))

    worst = max((RANK[s] for s, _ in findings), default=0)
    return {
        "home": str(home),
        "settings": {
            "memory.memory_enabled": enabled,
            "memory.user_profile_enabled": bool(get(cfg, "memory.user_profile_enabled")),
            "memory.write_approval": approval,
            "memory.provider": provider,
            "memory.nudge_interval": get(cfg, "memory.nudge_interval"),
            "auxiliary.background_review.enabled": bg_review,
            "memory tool removed": tool_off,
        },
        "files": files,
        "pending": [p.name for p in pending],
        "findings": findings,
        "verdict": [k for k, v in RANK.items() if v == worst and k != "INFO"][0],
    }


def homes_to_check(root: Path) -> list[Path]:
    homes = [root]
    prof = root / "profiles"
    if prof.is_dir():
        homes += sorted(p for p in prof.iterdir() if p.is_dir() and not p.name.startswith("."))
    return homes


def mask(text: str) -> str:
    return _MASK.sub(lambda m: m.group(0)[:4] + "…" + m.group(0)[-2:], text)


def print_report(results: list[dict], show: bool) -> None:
    for r in results:
        print(f"\n=== {r['home']}  →  {r['verdict']}")
        for k, v in r["settings"].items():
            print(f"  {k:<40} {v}")
        for f in r["files"]:
            if not f["exists"]:
                print(f"  memories/{f['file']:<10} (none)")
                continue
            hits = ", ".join(f"{k}={v}" for k, v in sorted(f["hits"].items())) or "no sensitive patterns"
            print(f"  memories/{f['file']:<10} {f['entries']} entries, {f['bytes']} B, modified {f['modified']}; {hits}")
            if show:
                for i, e in enumerate(f["_entries"], 1):
                    print(f"      [{i}] " + mask(e).replace("\n", "\n          "))
        if r["pending"]:
            print(f"  pending/memory: {len(r['pending'])} staged")
        for sev, msg in r["findings"]:
            print(f"  [{sev}] {msg}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", default=os.environ.get("HERMES_HOME", str(Path.home() / ".hermes")))
    ap.add_argument("--show", action="store_true", help="print memory entries (long tokens masked)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.home).expanduser()
    if not root.is_dir():
        print(f"HERMES_HOME not found: {root}", file=sys.stderr)
        return 2
    results = [check_home(h) for h in homes_to_check(root)]
    if a.json:
        for r in results:
            for f in r["files"]:
                f.pop("_entries", None)
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print_report(results, a.show)
    worst = max(RANK[r["verdict"]] for r in results)
    print(f"\nRESULT: {['OK', 'WARN', 'FAIL'][worst]}" if not a.json else "", end="\n" if not a.json else "")
    return worst


if __name__ == "__main__":
    sys.exit(main())

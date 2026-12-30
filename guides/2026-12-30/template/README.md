![NetClass](logo/prism/netclass-logo-animated-dark.svg)

# Department knowledge and skills for Rafiki

Each team keeps its knowledge and skills here. Rafiki's build pins one commit of this repo and bakes it into the
image; nothing here reaches production until Rafiki's owner moves that pin.

## Layout

```
skills/
  <team>/
    DESCRIPTION.md            one line: what the team owns (the team's line in Rafiki's skills index)
    <team>-knowledge/
      SKILL.md                index of the team's reference files: which file to read for which question
      references/*.md         the knowledge itself
    <team>-<task>/            a procedure Rafiki follows (optional)
      SKILL.md
      scripts/ references/ assets/
  shared/                     department-wide: glossary, who owns what, escalation (Rafiki's owner reviews)
tools/validate.py             the gate (also run by Rafiki's build)
```

## Rules

- Skill names start with the team folder name: `noc-knowledge`, `noc-rules-check`.
- `description:` at most 60 characters: it is all Rafiki sees before it opens the skill.
- No secrets, tokens, customer data or real IPs. A script that needs a token reads an environment variable that
  Rafiki's owner adds to Rafiki's Secret.
- Scripts are read-only tools: they may read, never change a system. They write files only under
  `$HERMES_HOME/data/<team>/`.
- Before a PR: `python3 tools/validate.py .` must print PASS.

## Add a team

1. `skills/<team>/DESCRIPTION.md` and `skills/<team>/<team>-knowledge/SKILL.md` (copy `skills/noc/`).
2. A line in `CODEOWNERS` for the team's group.
3. A row in `skills/shared/shared-teams/SKILL.md`.

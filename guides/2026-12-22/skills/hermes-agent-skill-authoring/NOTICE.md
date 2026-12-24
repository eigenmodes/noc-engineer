# Source

Copied unchanged from Hermes Agent v0.22.5 (NousResearch/hermes-agent), MIT License:
- `SKILL.md` from `skills/software-development/hermes-agent-skill-authoring/` (that folder holds only `SKILL.md`)
- `references/creating-skills.md` from `website/docs/developer-guide/creating-skills.md` (the official docs page)

Here it is a Claude Code skill (`.claude/skills/`) for writing and reviewing Rafiki's `skills/*/SKILL.md`.
It is not installed into the Hermes profile. When Hermes is upgraded, copy both again from the new version.

## How the two fit (checked 2026-12-22)

No contradiction on what works. `references/creating-skills.md` is the format Hermes loads (what each field does);
`SKILL.md` adds the stricter review rules for skills shipped inside the Hermes repo. For Rafiki's skills:
- Follow the docs page for fields: `platforms` is optional (omitted = all platforms), `metadata.hermes.requires_toolsets`,
  `required_environment_variables`, `${HERMES_SKILL_DIR}` for scripts.
- Take from `SKILL.md`: section order, checkable steps, size targets, no router skills, no machine-local paths.
- Hermes-repo only, skip: bundled vs optional tier, author credit, docs generator, tests path, PR.
- Description length is not a style choice: the skills index in the system prompt cuts every description at
  57 characters + `...` (`SKILL_PROMPT_DESC_LIMIT = 60` in `agent/skill_utils.py`; 1,024 is only what a write
  accepts). Keep the trigger inside the first 57 characters.
- Differs, owner's choice: `SKILL.md` wants commands written as `terminal(command="...")`; the docs page shows
  plain commands in code blocks with `${HERMES_SKILL_DIR}`.

## Two copies

This folder (`guides/2026-12-22/skills/`) is the copy that check 9 reads, so the 22/12 checks are in one place.
`.claude/skills/hermes-agent-skill-authoring/` is the same files, where Claude Code loads skills from.
Keep both identical (`diff -r` shows only this section).

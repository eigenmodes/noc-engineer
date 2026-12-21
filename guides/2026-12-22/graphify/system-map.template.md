# System map

Built with graphify on <date> from <knowledge base folder>. Approved by <name> on <date>.
**How to use:** when a fault looks like a rule hermeticity or coupling problem, find the component, move to the
components that feed it, and check each one with its tool, in order.

## Components

| Component | What it is | Checked with |
|---|---|---|
| <name> | <one sentence> | `noc-tools`: `noc.py metrics '<...>'` / no tool |

## Relations

| From | To | How (feeds, depends on, enriches...) | Source |
|---|---|---|---|
| <component> | <component> | <relation> | documented: `<file>:<line>` / inferred, to approve |

## Investigation path by symptom

| Symptom | Check in this order |
|---|---|
| <for example: coupling problem on a server> | <component 1> → <component 2> → <component 3> |

## Open

- <contradiction between documents, component with no description, inferred relation not approved>

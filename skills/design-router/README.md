# Hermes Design Router

A task-aware design skill for the `noc-engineer` Hermes profile.

## What is included

- `SKILL.md`: the router's operating instructions.
- `references/routing.yaml`: machine-readable routing policy.
- `references/sources.yaml`: curated upstream project catalog.

## How Hermes should use it

Load `design-router` when a user asks to create or redesign a website, application, dashboard, NOC interface, presentation, diagram, or visual explanation. The LLM should select only the relevant source(s), not load the whole catalog into every task.

## Important distinction

The catalog deliberately separates agent/design skills from implementation libraries:
- Skills guide decisions and workflows.
- shadcn/ui provides UI components.
- Recharts and ECharts render charts.
- React Flow renders node-edge interfaces.
- Mermaid defines diagrams.

This commit adds the router and source catalog. It does **not** vendor the upstream repositories or claim that they have been installed into Hermes. Review upstream licenses and compatibility before importing their code.

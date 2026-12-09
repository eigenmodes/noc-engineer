# noc-specialists: Rafiki as orchestrator, specialist Hermes profiles as subagents (v0.22.5)

Core v0.22.5 already runs a delegated child "as a profile" (its SOUL.md, skills, model, secrets, terminal policy).
The only missing part is a delegation backend that returns `{"profile": <name>}`. This plugin is that backend:
~70 lines, no dependencies, no download (closed network).

## Setup (Sandbox first)
1. Create specialists from Rafiki so they inherit config, deny list and secrets:
   `hermes profile create hermeticity --clone` / `hermes profile create data-hypothesis --clone`
   Then edit each profile's SOUL.md and skills. No gateway/bot token needed: they never talk to users.
2. Copy `noc-specialists/` to `$HERMES_HOME/plugins/noc-specialists/` of the Rafiki profile (bake into the image or the PVC).
3. Rafiki config.yaml:
```yaml
plugins:
  enabled: [noc-specialists]
agent:
  disabled_toolsets: [...]          # remove "delegation"
delegation:
  backend: noc-specialists
  max_concurrent_children: 3
  max_spawn_depth: 1
  orchestrator_enabled: false
  child_timeout_seconds: 300
  subagent_auto_approve: false
  backends:
    noc-specialists:
      profiles: [hermeticity, data-hypothesis]   # allow-list
```
4. Restart the gateway; check `hermes plugins list`.

## What it can break
- LLM load: every specialist is a full agent loop. Cap stays 3.
- A specialist profile with a weaker deny list or other secrets is a privilege escalation path. Clone, then diff config.
- Profile routes are refused in managed/safe-mode worker sessions (core rule).

## Rollback
Remove `delegation.backend` (back to `default`), or put `delegation` back in `disabled_toolsets`.

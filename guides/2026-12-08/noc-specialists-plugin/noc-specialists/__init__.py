"""noc-specialists: delegation backend that runs each subagent as a specialist Hermes profile.

Enable (config.yaml of the orchestrator profile):
    plugins:
      enabled: [noc-specialists]
    delegation:
      backend: noc-specialists
      backends:
        noc-specialists:
          profiles: [hermeticity, data-hypothesis]   # allow-list; anything else is refused

A task without `specialist` inherits the orchestrator's own route (default behaviour).
Rollback: remove `delegation.backend` (falls back to `default`).
"""

from __future__ import annotations

from typing import Any, Mapping

from agent.delegation_provider import DelegationProvider, DelegationRouteError


class NocSpecialistsProvider(DelegationProvider):
    @property
    def name(self) -> str:
        return "noc-specialists"

    @property
    def display_name(self) -> str:
        return "NOC specialists"

    @property
    def summary(self) -> str:
        return "Each subagent runs as an allow-listed specialist profile."

    def _profiles(self, config: Mapping[str, Any]) -> list[str]:
        raw = self.settings(config).get("profiles")
        names = raw if isinstance(raw, list) else []
        return sorted({n.strip() for n in names if isinstance(n, str) and n.strip()})

    def is_available(self) -> bool:
        return True

    def task_parameters(self, config: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
        profiles = self._profiles(config)
        if not profiles:
            return {}
        return {
            "specialist": {
                "type": "string",
                "enum": profiles,
                "description": "Specialist profile that runs this task. Omit to run it as yourself.",
            }
        }

    def description(self, config: Mapping[str, Any]) -> str:
        profiles = self._profiles(config)
        if not profiles:
            return ""
        return "Specialists available: " + ", ".join(profiles) + ". Pick one per task via `specialist`."

    def route_task(self, task: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
        specialist = task.get("specialist")
        if not specialist:
            return {k: v for k, v in config.items() if k not in ("service_tier", "backends")}
        if specialist not in self._profiles(config):
            raise DelegationRouteError(
                f"Specialist {specialist!r} is not allowed. Use one of: {', '.join(self._profiles(config))}."
            )
        return {"profile": specialist, "label": specialist}


def register(ctx) -> None:
    ctx.register_delegation_provider(NocSpecialistsProvider())

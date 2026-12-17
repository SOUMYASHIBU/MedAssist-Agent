"""Supervisor: orchestration decisions only. No clinical reasoning lives here."""
from typing import Any, Literal

from app.core.config import Settings
from app.prompts.supervisor import SUPERVISOR_PLAN


class SupervisorAgent:
    def __init__(self, settings: Settings) -> None:
        self.max_regen = settings.max_regenerations

    def plan(self, state: dict[str, Any]) -> list[str]:
        """Which agents run, in order. All are required in the prototype."""
        return list(SUPERVISOR_PLAN)

    def after_failure_check(self, state: dict[str, Any]) -> Literal["continue", "escalate"]:
        return "escalate" if state.get("workflow_status") == "failed" else "continue"

    def after_validation(self, state: dict[str, Any]) -> Literal["communicate", "regenerate", "escalate"]:
        if state.get("workflow_status") == "failed":
            return "escalate"
        validation = state["validation_result"]
        if validation.valid:
            return "communicate"
        return "regenerate" if state.get("attempt", 0) < self.max_regen else "escalate"

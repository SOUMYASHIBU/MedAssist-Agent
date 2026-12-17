"""Conditional-edge functions. Decisions are delegated to the Supervisor / state, keeping them testable."""
from typing import Literal

from app.agents.supervisor_agent import SupervisorAgent
from app.workflows.state import MedAssistState


def make_routers(supervisor: SupervisorAgent):
    def after_input(state: MedAssistState) -> Literal["continue", "reject"]:
        return "continue" if state["input_check"].allowed else "reject"

    def after_agent(state: MedAssistState) -> Literal["continue", "escalate"]:
        return supervisor.after_failure_check(state)

    def after_validation(state: MedAssistState) -> Literal["communicate", "regenerate", "escalate"]:
        return supervisor.after_validation(state)

    def after_output(state: MedAssistState) -> Literal["review", "escalate"]:
        if state.get("workflow_status") == "failed":
            return "escalate"
        return "review" if state["output_check"].passed else "escalate"

    return after_input, after_agent, after_validation, after_output

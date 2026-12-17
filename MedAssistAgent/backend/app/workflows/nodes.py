"""LangGraph node functions. Every node is wrapped with timing, tracing, audit and error capture."""
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

from app.agents.communication_agent import CommunicationAgent
from app.agents.data_agent import DataAgent
from app.agents.domain_agent import DomainAgent
from app.agents.reasoning_agent import ReasoningAgent
from app.agents.research_agent import ResearchAgent
from app.agents.risk_agent import RiskAgent
from app.agents.supervisor_agent import SupervisorAgent
from app.agents.validation_agent import ValidationAgent
from app.core.config import Settings
from app.core.evaluation import EvaluationHook
from app.core.exceptions import MedAssistError, NotFoundError, WorkflowTimeoutError
from app.core.logging import agent_var
from app.core.observability import Tracer
from app.core.security import AIGateway
from app.guardrails.input_guardrail import InputGuardrail
from app.guardrails.output_guardrail import OutputGuardrail
from app.schemas.response import CaseOutcome, EscalationNotice
from app.services.audit_service import AuditService
from app.services.patient_service import PatientService
from app.workflows.state import MedAssistState

logger = logging.getLogger("medassist.workflow")


@dataclass
class WorkflowDeps:
    settings: Settings
    tracer: Tracer
    audit: AuditService
    evaluator: EvaluationHook
    gateway: AIGateway
    input_guardrail: InputGuardrail
    output_guardrail: OutputGuardrail
    supervisor: SupervisorAgent
    data_agent: DataAgent
    research_agent: ResearchAgent
    domain_agent: DomainAgent
    reasoning_agent: ReasoningAgent
    risk_agent: RiskAgent
    validation_agent: ValidationAgent
    communication_agent: CommunicationAgent
    mock_llm: bool
    patients: Optional[PatientService] = None  # used by the gateway's data-egress policy


class WorkflowNodes:
    def __init__(self, deps: WorkflowDeps) -> None:
        self.d = deps

    def _run(self, name: str, state: MedAssistState, fn: Callable[[MedAssistState], dict[str, Any]]) -> dict[str, Any]:
        case_id = state["case"].case_id
        start = time.perf_counter()
        error = None
        agent_token = agent_var.set(name)  # lets the usage service attribute LLM cost to this node
        try:
            if "deadline" in state and time.monotonic() > state["deadline"]:
                raise WorkflowTimeoutError("Workflow time budget exceeded")
            with self.d.tracer.span(name, case_id=str(case_id)):
                update = fn(state)
            status = "success"
        except Exception as exc:  # captured, logged, converted to a failed state -> escalation
            logger.exception("node failed", extra={"agent": name, "status": "failed"})
            error = f"{type(exc).__name__}: {exc.message if isinstance(exc, MedAssistError) else 'unexpected error'}"
            update = {"errors": [f"{name}: {error}"], "workflow_status": "failed"}
            status = "failed"
        finally:
            agent_var.reset(agent_token)
        latency = round((time.perf_counter() - start) * 1000, 2)
        logger.info("node finished", extra={"agent": name, "status": status, "latency_ms": latency})
        self.d.audit.record_agent_run(case_id, name, status, latency, error)
        return update

    # ---- nodes -------------------------------------------------------------------------------
    def input_guardrail(self, state: MedAssistState):
        def fn(s: MedAssistState):
            result = self.d.input_guardrail.check(s["case"])
            upd: dict[str, Any] = {"input_check": result, "warnings": result.warnings, "clinical_question": s["case"].clinical_question}
            if not result.allowed:
                upd.update(errors=result.errors, workflow_status="rejected_input")
            return upd
        return self._run("input_guardrail", state, fn)

    def gateway(self, state: MedAssistState):
        def fn(s: MedAssistState):
            is_synthetic = None
            if self.d.patients is not None:
                try:
                    is_synthetic = self.d.patients.get_patient(s["case"].patient_id).is_synthetic
                except NotFoundError:
                    pass  # the Data Agent reports the missing patient
            self.d.gateway.preflight(s["case"].model_dump_json(), patient_is_synthetic=is_synthetic)
            return {}
        return self._run("gateway", state, fn)

    def supervisor(self, state: MedAssistState):
        def fn(s: MedAssistState):
            return {"plan": self.d.supervisor.plan(s), "workflow_status": "running", "attempt": 0, "validation_feedback": []}
        return self._run("supervisor", state, fn)

    def data(self, state: MedAssistState):
        return self._run("data_agent", state, lambda s: {"patient_context": self.d.data_agent.run(s["case"])})

    def research(self, state: MedAssistState):
        def fn(s: MedAssistState):
            out = self.d.research_agent.run(s["case"], s["patient_context"])
            return {"retrieved_evidence": out.evidence, "search_query": out.query, "warnings": out.warnings}
        return self._run("research_agent", state, fn)

    def domain(self, state: MedAssistState):
        return self._run("domain_agent", state, lambda s: {"domain_context": self.d.domain_agent.run(s["case"], s["patient_context"], s["retrieved_evidence"])})

    def reasoning(self, state: MedAssistState):
        def fn(s: MedAssistState):
            res = self.d.reasoning_agent.run(s["case"], s["patient_context"], s["retrieved_evidence"], s["domain_context"], s.get("validation_feedback"))
            return {"reasoning_result": res}
        return self._run("reasoning_agent", state, fn)

    def risk(self, state: MedAssistState):
        def fn(s: MedAssistState):
            return {"risk_assessment": self.d.risk_agent.run(s["patient_context"], s["reasoning_result"], len(s["retrieved_evidence"]))}
        return self._run("risk_agent", state, fn)

    def validation(self, state: MedAssistState):
        def fn(s: MedAssistState):
            v = self.d.validation_agent.run(s["reasoning_result"], s["risk_assessment"], s["patient_context"], s["retrieved_evidence"])
            self.d.audit.record_validation(s["case"].case_id, s.get("attempt", 0), v.valid, v.issues, v.warnings, v.requires_human_review)
            return {"validation_result": v}
        return self._run("validation_agent", state, fn)

    def regenerate(self, state: MedAssistState):
        def fn(s: MedAssistState):
            return {"attempt": s.get("attempt", 0) + 1, "validation_feedback": list(s["validation_result"].issues),
                    "warnings": [f"Reasoning regenerated after validation failure (attempt {s.get('attempt', 0) + 1})."]}
        return self._run("regenerate", state, fn)

    def communication(self, state: MedAssistState):
        def fn(s: MedAssistState):
            quality = self.d.evaluator.evaluate(s["reasoning_result"], s["retrieved_evidence"], s["validation_result"].valid, self.d.mock_llm)
            draft = self.d.communication_agent.run(s["case"], s["patient_context"], s["retrieved_evidence"], s["reasoning_result"], s["risk_assessment"], s["validation_result"], quality)
            return {"draft_response": draft}
        return self._run("communication_agent", state, fn)

    def output_guardrail(self, state: MedAssistState):
        def fn(s: MedAssistState):
            return {"output_check": self.d.output_guardrail.check(s["draft_response"], known_text=s["case"].model_dump_json())}
        return self._run("output_guardrail", state, fn)

    def human_review_gate(self, state: MedAssistState):
        """Prototype policy: EVERY output awaits clinician review (approve/modify/reject via /reviews)."""
        def fn(s: MedAssistState):
            resp = s["draft_response"].model_copy(update={"requires_human_review": True, "human_review_status": "pending",
                                                          "warnings": list(dict.fromkeys(s["draft_response"].warnings + s["output_check"].warnings + s.get("warnings", [])))})
            outcome = CaseOutcome(case_id=s["case"].case_id, workflow_status="awaiting_review", response=resp, warnings=resp.warnings)
            return {"final_response": resp, "final_outcome": outcome, "human_review_required": True, "workflow_status": "awaiting_review"}
        return self._run("human_review_gate", state, fn)

    def reject(self, state: MedAssistState):
        errors = state.get("errors", [])
        outcome = CaseOutcome(case_id=state["case"].case_id, workflow_status="rejected_input", errors=errors, warnings=state.get("warnings", []),
                              escalation=EscalationNotice(reason="Input rejected by guardrail; please correct and resubmit.", issues=errors, recommended_action="Correct the listed problems and create a new case."))
        self.d.audit.record("case_rejected", state["case"].case_id, details={"errors": len(errors)})
        return {"final_outcome": outcome, "workflow_status": "rejected_input", "human_review_required": False}

    def escalate(self, state: MedAssistState):
        issues: list[str] = []
        if state.get("validation_result") and not state["validation_result"].valid:
            issues += state["validation_result"].issues
        if state.get("output_check") and not state["output_check"].passed:
            issues += state["output_check"].issues
        errors = state.get("errors", [])
        reason = "Agent/system failure during workflow." if errors else "Validation or output guardrail failed; automated output withheld."
        outcome = CaseOutcome(case_id=state["case"].case_id, workflow_status="escalated", errors=errors, warnings=state.get("warnings", []),
                              escalation=EscalationNotice(reason=reason, issues=issues, warnings=state.get("warnings", [])))
        self.d.audit.record("workflow_escalated", state["case"].case_id, details={"reason": reason, "issues": len(issues), "errors": len(errors)})
        return {"final_outcome": outcome, "workflow_status": "escalated", "human_review_required": True}

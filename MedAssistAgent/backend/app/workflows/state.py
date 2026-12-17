import operator
from typing import Annotated, Optional, TypedDict

from app.guardrails.input_guardrail import InputGuardrailResult
from app.guardrails.output_guardrail import OutputGuardrailResult
from app.schemas.clinical_case import ClinicalCase
from app.schemas.evidence import Evidence
from app.schemas.patient import PatientContext
from app.schemas.reasoning import DomainContext, ReasoningResult
from app.schemas.response import CaseOutcome, FinalClinicalResponse
from app.schemas.risk import RiskAssessment
from app.schemas.validation import ValidationResult


class MedAssistState(TypedDict, total=False):
    """Typed LangGraph state. List fields with operator.add reducers accumulate across nodes."""

    case: ClinicalCase
    deadline: float  # time.monotonic() value; cooperative workflow timeout
    plan: list[str]
    clinical_question: str
    input_check: InputGuardrailResult
    patient_context: PatientContext
    search_query: str
    retrieved_evidence: list[Evidence]
    domain_context: DomainContext
    reasoning_result: ReasoningResult
    risk_assessment: RiskAssessment
    validation_result: ValidationResult
    validation_feedback: list[str]
    attempt: int
    draft_response: FinalClinicalResponse
    output_check: OutputGuardrailResult
    final_response: Optional[FinalClinicalResponse]
    final_outcome: CaseOutcome
    errors: Annotated[list[str], operator.add]
    warnings: Annotated[list[str], operator.add]
    human_review_required: bool
    workflow_status: str

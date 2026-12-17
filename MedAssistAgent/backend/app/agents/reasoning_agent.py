from typing import Optional

from app.llm.base import LLMProvider
from app.prompts.reasoning import build_reasoning_prompt
from app.schemas.clinical_case import ClinicalCase
from app.schemas.evidence import Evidence
from app.schemas.patient import PatientContext
from app.schemas.reasoning import DomainContext, ReasoningResult


class ReasoningAgent:
    """Structured-output reasoning grounded in patient data + retrieved evidence only."""

    def __init__(self, llm: LLMProvider) -> None:
        self.llm = llm

    def run(self, case: ClinicalCase, ctx: PatientContext, evidence: list[Evidence], domain: DomainContext, feedback: Optional[list[str]] = None) -> ReasoningResult:
        payload = {
            "clinical_question": case.clinical_question,
            "additional_context": case.additional_context,
            "patient_context": ctx.model_dump(mode="json"),
            "evidence": [{"evidence_id": e.evidence_id, "title": e.title, "source": e.source, "excerpt": e.excerpt} for e in evidence],
            "domain_context": domain.model_dump(mode="json"),
            "validation_feedback": feedback or [],
        }
        system, prompt = build_reasoning_prompt(payload)
        result = self.llm.generate_structured(prompt, ReasoningResult, system=system)
        return result.model_copy(update={"generated_by": self.llm.name})

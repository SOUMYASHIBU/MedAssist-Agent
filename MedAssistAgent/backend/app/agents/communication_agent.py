from app.core.exceptions import LLMError
from app.llm.base import LLMProvider
from app.prompts.communication import build_summary_prompt
from app.schemas.clinical_case import ClinicalCase
from app.schemas.evidence import Evidence
from app.schemas.patient import PatientContext
from app.schemas.reasoning import ReasoningResult
from app.schemas.response import ClinicalRecommendation, FinalClinicalResponse, QualityInfo
from app.schemas.risk import RiskAssessment
from app.schemas.validation import ValidationResult


class CommunicationAgent:
    """Turns validated internal results into a clinician-facing structured response (no new claims)."""

    def __init__(self, llm: LLMProvider) -> None:
        self.llm = llm

    def run(self, case: ClinicalCase, ctx: PatientContext, evidence: list[Evidence], reasoning: ReasoningResult,
            risk: RiskAssessment, validation: ValidationResult, quality: QualityInfo) -> FinalClinicalResponse:
        draft = (f"{ctx.age}-year-old {ctx.gender} patient (synthetic record {ctx.patient_id}) with {len(ctx.symptoms)} recorded symptom(s). "
                 f"Clinical question: {case.clinical_question} Risk level (demonstration rules): {risk.risk_level}. "
                 f"{len(evidence)} evidence item(s) retrieved.")
        warnings = list(validation.warnings)
        try:
            system, prompt = build_summary_prompt(draft)
            summary = self.llm.generate(prompt, system=system).strip() or draft
        except LLMError:
            summary = draft
            warnings.append("Summary rewrite failed; deterministic summary used.")

        recs = []

        for c in reasoning.considerations:
            if c.basis == "evidence" and c.evidence_ids:
                recs.append(
                    ClinicalRecommendation(
                    text=c.statement,
                    basis="evidence",
                    evidence_ids=c.evidence_ids,
                )
        )
            elif c.basis == "patient_data":
                recs.append(
                    ClinicalRecommendation(
                    text=c.statement,
                    basis="patient_data",
                )
        )
            elif c.basis == "both" and c.evidence_ids:
                recs.append(
                    ClinicalRecommendation(
                    text=c.statement,
                    basis="evidence",
                    evidence_ids=c.evidence_ids,
                )
        )
            else:
                warnings.append(
                    "A consideration was omitted because its evidence basis "
                    "or evidence references were insufficient."
        )

        for ind in risk.indicators:
            recs.append(
                ClinicalRecommendation(
                text=f"For clinician review ({ind.code}, {ind.severity}): {ind.description}",
                basis="risk_rule",
        )
    )

        for item in risk.missing_critical_information:
            recs.append(
                ClinicalRecommendation(
                text=f"For clinician review: obtain/confirm missing information - {item}",
                basis="patient_data",
        )
    )

        return FinalClinicalResponse(
            case_id=case.case_id,
            case_summary=summary,
            key_findings=[
            c.statement for c in reasoning.key_findings + reasoning.observations
            ],
            risk_level=risk.risk_level,
            risk_indicators=risk.indicators,
            evidence=evidence,
            recommendations=recs,
            uncertainty=reasoning.uncertainty,
            quality=quality,
            requires_human_review=True,
            warnings=warnings,
)

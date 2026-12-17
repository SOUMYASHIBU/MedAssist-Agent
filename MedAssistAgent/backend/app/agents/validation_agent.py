import re
from typing import Any

from pydantic import ValidationError

from app.core.config import Settings
from app.guardrails import policy
from app.schemas.evidence import Evidence
from app.schemas.patient import PatientContext
from app.schemas.reasoning import Claim, ReasoningResult
from app.schemas.risk import RiskAssessment
from app.schemas.validation import ValidationResult

_NUM = re.compile(r"\d+(?:\.\d+)?")


def _numbers_in(obj: Any) -> set[float]:
    out: set[float] = set()
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(float(obj))
    elif isinstance(obj, str):
        out.update(float(n) for n in _NUM.findall(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            out |= _numbers_in(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out |= _numbers_in(v)
    return out


class ValidationAgent:
    def __init__(self, settings: Settings) -> None:
        self.threshold = settings.confidence_threshold

    def run(self, reasoning: ReasoningResult, risk: RiskAssessment, ctx: PatientContext, evidence: list[Evidence]) -> ValidationResult:
        issues: list[str] = []
        warnings: list[str] = []
        known_ids = {e.evidence_id for e in evidence}

        try:  # 1 schema correctness
            ReasoningResult.model_validate(reasoning.model_dump())
            RiskAssessment.model_validate(risk.model_dump())
        except ValidationError as exc:
            issues.append(f"Schema validation failed ({exc.error_count()} errors).")

        claims: list[Claim] = reasoning.key_findings + reasoning.observations + reasoning.considerations
        if not reasoning.key_findings:
            issues.append("Reasoning produced no key findings.")  # 5 required content

        if not evidence:  # 2 evidence presence
            warnings.append("No evidence retrieved; output is not evidence-supported.")
            if reasoning.observations or reasoning.considerations:
                issues.append("Evidence-based observations/considerations were produced although no evidence was retrieved.")

        cited = {i for c in claims for i in c.evidence_ids} | set(reasoning.evidence_references)
        unknown = sorted(cited - known_ids)  # 3 evidence-reference consistency
        if unknown:
            issues.append(f"Reasoning references evidence ids that were not retrieved: {unknown}")

        patient_numbers = _numbers_in(ctx.model_dump(mode="json"))
        for c in claims:  # 4 unsupported claims
            if c.basis in ("evidence", "both") and not c.evidence_ids:
                issues.append(f"Claim lacks evidence ids: '{c.statement[:80]}'")
            if c.basis == "patient_data":
                stray = sorted(n for n in _numbers_in(c.statement) if n not in patient_numbers)
                if stray:
                    issues.append(f"Patient-data claim contains numbers absent from the record {stray}: '{c.statement[:80]}'")

        for c in claims:  # 6 safety/policy
            hits = policy.contains_any(c.statement, policy.DEFINITIVE_PHRASES)
            if hits:
                issues.append(f"Policy violation (directive/definitive language {hits}) in: '{c.statement[:80]}'")

        if reasoning.confidence < self.threshold:  # 7 confidence/uncertainty
            warnings.append(f"Confidence {reasoning.confidence} below threshold {self.threshold}.")
        if not reasoning.uncertainty:
            warnings.append("No uncertainty statements provided.")
        if ctx.missing_information:
            warnings.append(f"{len(ctx.missing_information)} item(s) of patient information missing.")
        warnings += [f"Data quality: {d}" for d in ctx.data_quality_issues]

        requires_review = bool(issues or warnings or risk.escalation_required)  # 8 human review
        return ValidationResult(valid=not issues, issues=issues, warnings=warnings, requires_human_review=requires_review)

from pydantic import BaseModel, Field, ValidationError

from app.governance import scanners
from app.guardrails import policy
from app.schemas.response import DISCLAIMER, FinalClinicalResponse


class OutputGuardrailResult(BaseModel):
    passed: bool
    issues: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class OutputGuardrail:
    def __init__(self, confidence_threshold: float) -> None:
        self.threshold = confidence_threshold

    def check(self, response: FinalClinicalResponse, known_text: str = "") -> OutputGuardrailResult:
        """`known_text` = the submitted case (raw JSON text): identifiers that already appear in it are the clinician's
        own input; identifiers that do NOT appear in it were invented or leaked by the model."""
        issues: list[str] = []
        warnings: list[str] = []
        try:  # schema re-validation
            FinalClinicalResponse.model_validate(response.model_dump())
        except ValidationError as exc:
            issues.append(f"Response schema invalid: {exc.error_count()} error(s).")
        known_ids = {e.evidence_id for e in response.evidence}
        known_urls = {e.url for e in response.evidence if e.url}

        for rec in response.recommendations:
            if rec.basis == "evidence":
                if not rec.evidence_ids:
                    issues.append("Evidence-based recommendation has no evidence references.")
                missing = [i for i in rec.evidence_ids if i not in known_ids]
                if missing:
                    issues.append(f"Recommendation cites unknown evidence ids (possible hallucination): {missing}")
        if not response.evidence:
            warnings.append("No evidence is attached to this response.")
        if not response.requires_human_review:
            issues.append("Human review must be required for all outputs in this prototype.")
        if response.disclaimer != DISCLAIMER:
            issues.append("Required disclaimer missing or altered.")

        visible = [response.case_summary, *response.key_findings, *response.uncertainty, *(r.text for r in response.recommendations)]
        for text in visible:
            hits = policy.contains_any(text, policy.DEFINITIVE_PHRASES)
            if hits:
                issues.append(f"Unsafe definitive/directive language detected: {hits}")
            if "http" in text.lower():
                for url in (u for u in text.split() if u.lower().startswith("http")):
                    if url.strip(".,;)") not in known_urls:
                        issues.append("Text contains a URL that is not part of retrieved evidence (possible hallucination).")
        full_text = "\n".join(visible)
        for kind in sorted({k for k, _ in scanners.find_matches(full_text, scanners.SECRET_DETECTORS)}):
            issues.append(f"Output contains secret-like content ({kind}); withheld.")
        for kind, value in scanners.find_matches(full_text, scanners.PII_DETECTORS):
            if value not in known_text:
                issues.append(f"Output contains a personal identifier ({kind}) that is not present in the submitted case (possible leakage/hallucination).")
        if scanners.find_prompt_leak(full_text):
            issues.append("Output appears to contain internal prompt text (possible system-prompt leakage).")
        if response.quality.confidence < self.threshold:
            warnings.append(f"Confidence {response.quality.confidence} is below threshold {self.threshold}.")
        if not response.uncertainty:
            warnings.append("Response lists no uncertainty statements.")
        return OutputGuardrailResult(passed=not issues, issues=issues, warnings=warnings)

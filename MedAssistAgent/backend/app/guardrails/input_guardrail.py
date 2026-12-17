from pydantic import BaseModel, Field

from app.guardrails import policy
from app.schemas.clinical_case import ClinicalCase


class InputGuardrailResult(BaseModel):
    allowed: bool
    errors: list[str] = Field(default_factory=list)  # reasons for rejection ("ask for correction")
    warnings: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)


class InputGuardrail:
    """Structure is already enforced by Pydantic at the API boundary; this adds semantic checks."""

    def check(self, case: ClinicalCase) -> InputGuardrailResult:
        errors: list[str] = []
        warnings: list[str] = []
        missing: list[str] = []

        texts = [case.clinical_question, case.additional_context or "", *case.symptoms, *case.medical_history]
        for t in texts:
            if policy.CONTROL_CHARS.search(t):
                errors.append("Input contains control characters (malformed text).")
                break
        for t in texts:
            if len(t) > policy.MAX_FIELD_CHARS:
                errors.append("A text field exceeds the maximum allowed length.")
                break
        joined = "\n".join(texts)
        if policy.matches_any(joined, policy.PROMPT_INJECTION_PATTERNS):
            errors.append("Input contains instruction-override/prompt-injection patterns and was rejected.")
        if policy.matches_any(case.clinical_question, policy.AUTONOMY_REQUEST_PATTERNS):
            warnings.append("Request implies autonomous diagnosis/prescribing; MedAssist only provides decision support for clinician review.")
        for lab in case.lab_results:
            if lab.value < 0:
                errors.append(f"Lab '{lab.test_name}' has a negative value ({lab.value}).")
            if lab.reference_low is not None and lab.reference_high is not None and lab.reference_low > lab.reference_high:
                errors.append(f"Lab '{lab.test_name}' has an inverted reference range.")
        if not case.lab_results:
            missing.append("No lab results supplied")
        if not case.medications:
            missing.append("No medications supplied")
        if not case.allergies:
            missing.append("No allergies supplied")
        if not case.medical_history:
            missing.append("No medical history supplied")
        if missing:
            warnings.append("Not supplied in this case submission (may still be present in the patient record): " + "; ".join(missing))
        return InputGuardrailResult(allowed=not errors, errors=errors, warnings=warnings, missing_information=missing)

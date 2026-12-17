from typing import Literal

from pydantic import BaseModel, Field

DEMONSTRATION_RULES_NOTICE = (
    "All risk rules in this prototype are DEMONSTRATION RULES. No VALIDATED CLINICAL RULES are "
    "implemented. Outputs must not be used for patient care."
)


class RiskIndicator(BaseModel):
    code: str
    description: str
    severity: Literal["low", "moderate", "high"]
    rule_type: Literal["DEMONSTRATION", "VALIDATED_CLINICAL"] = "DEMONSTRATION"


class RiskAssessment(BaseModel):
    indicators: list[RiskIndicator] = Field(default_factory=list)
    missing_critical_information: list[str] = Field(default_factory=list)
    risk_level: Literal["low", "moderate", "high"] = "low"
    escalation_required: bool = False
    rules_notice: str = DEMONSTRATION_RULES_NOTICE

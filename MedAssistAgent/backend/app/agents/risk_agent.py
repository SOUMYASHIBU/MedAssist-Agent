from app.integrations.base import DrugInformationIntegration
from app.schemas.patient import PatientContext
from app.schemas.reasoning import ReasoningResult
from app.schemas.risk import RiskAssessment, RiskIndicator
from app.tools import risk_tools


class RiskAgent:
    """Deterministic DEMONSTRATION rules only (see tools/risk_tools.py)."""

    def __init__(self, drug: DrugInformationIntegration, confidence_threshold: float) -> None:
        self.drug, self.threshold = drug, confidence_threshold

    def run(self, ctx: PatientContext, reasoning: ReasoningResult, evidence_count: int) -> RiskAssessment:
        indicators: list[RiskIndicator] = []
        indicators += risk_tools.rule_abnormal_labs(ctx)
        indicators += risk_tools.rule_allergy_name_match(ctx)
        indicators += risk_tools.rule_red_flag_symptoms(ctx)
        indicators += risk_tools.rule_low_confidence(reasoning.confidence, self.threshold)
        indicators += risk_tools.rule_no_evidence(evidence_count)
        drug_inds, drug_missing = risk_tools.rule_drug_screening(ctx, self.drug)
        indicators += drug_inds
        missing = list(ctx.missing_information) + drug_missing
        severities = {i.severity for i in indicators}
        level = "high" if "high" in severities else "moderate" if ("moderate" in severities or missing) else "low"
        return RiskAssessment(indicators=indicators, missing_critical_information=missing, risk_level=level,
                              escalation_required=level == "high")

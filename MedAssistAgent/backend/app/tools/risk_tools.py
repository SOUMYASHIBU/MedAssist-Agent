"""DEMONSTRATION risk rules. None of these are validated clinical rules.

Rules use only (a) reference ranges recorded with the lab itself, (b) simple name matching,
(c) a small keyword list for symptom escalation that is a placeholder, NOT clinical guidance.
"""
from app.integrations.base import DrugInformationIntegration
from app.schemas.patient import PatientContext
from app.schemas.risk import RiskIndicator

DEMO_RED_FLAG_SYMPTOMS = ["chest pain", "shortness of breath", "syncope", "loss of consciousness", "severe bleeding", "suicidal"]


def rule_abnormal_labs(ctx: PatientContext) -> list[RiskIndicator]:
    return [RiskIndicator(code="DEMO-LAB-001", severity="moderate",
                          description=f"{lab.test_name} {lab.value} {lab.unit} is {lab.flag} versus the reference range recorded with the result.")
            for lab in ctx.lab_results if lab.flag in ("low", "high")]


def rule_allergy_name_match(ctx: PatientContext) -> list[RiskIndicator]:
    out = []
    for m in ctx.medications:
        for a in ctx.allergies:
            if m.active and (a.lower() in m.name.lower() or m.name.lower() in a.lower()):
                out.append(RiskIndicator(code="DEMO-ALLERGY-001", severity="high",
                                         description=f"Active medication '{m.name}' name-matches recorded allergy '{a}' (simple text match; cross-reactivity not assessed)."))
    return out


def rule_red_flag_symptoms(ctx: PatientContext) -> list[RiskIndicator]:
    out = []
    for s in ctx.symptoms:
        if any(flag in s.lower() for flag in DEMO_RED_FLAG_SYMPTOMS):
            out.append(RiskIndicator(code="DEMO-REDFLAG-001", severity="high",
                                     description=f"Symptom '{s}' matched the demonstration red-flag keyword list; prompt clinician attention suggested."))
    return out


def rule_drug_screening(ctx: PatientContext, drug: DrugInformationIntegration) -> tuple[list[RiskIndicator], list[str]]:
    result = drug.check_interactions(ctx.medications)
    if not result.performed:
        return [], [result.note or "Drug interaction screening not performed."]
    return [RiskIndicator(code="DRUG-INTERACTION", severity="moderate", description=i) for i in result.interactions], []


def rule_low_confidence(confidence: float, threshold: float) -> list[RiskIndicator]:
    if confidence < threshold:
        return [RiskIndicator(code="DEMO-CONF-001", severity="moderate", description=f"Reasoning confidence {confidence} is below the configured threshold {threshold}.")]
    return []


def rule_no_evidence(evidence_count: int) -> list[RiskIndicator]:
    if evidence_count == 0:
        return [RiskIndicator(code="DEMO-EVID-001", severity="moderate", description="No supporting evidence was retrieved for this case.")]
    return []

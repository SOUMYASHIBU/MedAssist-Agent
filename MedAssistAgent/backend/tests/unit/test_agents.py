import pytest

from app.agents.data_agent import DataAgent
from app.agents.domain_agent import DomainAgent
from app.agents.reasoning_agent import ReasoningAgent
from app.agents.research_agent import ResearchAgent
from app.agents.risk_agent import RiskAgent
from app.agents.validation_agent import ValidationAgent
from app.core.exceptions import LLMError, NotFoundError, RetrievalError
from app.integrations.drug.mock_drug import MockDrugIntegration
from app.integrations.imaging.mock_imaging import MockImagingIntegration
from app.integrations.research.mock_research import MockResearchIntegration
from app.llm.mock_provider import MockLLMProvider
from app.schemas.clinical_case import ClinicalCase
from app.schemas.evidence import Evidence
from app.schemas.patient import LabResult, Medication, PatientContext
from app.schemas.reasoning import Claim, ReasoningResult
from app.schemas.risk import RiskAssessment
from uuid import uuid4


def make_case(sample, name):
    return ClinicalCase(case_id=uuid4(), **sample[name])


def ctx_with(**kw):
    base = dict(patient_id="X", age=50, gender="male", symptoms=["cough"], medical_history=[], medications=[], allergies=[], lab_results=[])
    return PatientContext(**{**base, **kw})


def test_data_agent_assembles_context_and_reports_gaps(seeded, sample_cases):
    case = make_case(sample_cases, "case_p003_redflag")
    ctx = DataAgent(seeded.patients, MockImagingIntegration()).run(case)
    assert ctx.patient_id == "P003" and ctx.symptoms == case.symptoms
    assert any("allergy" in m.lower() for m in ctx.missing_information)
    assert any("laboratory" in m.lower() for m in ctx.missing_information)
    assert any("dose" in i for i in ctx.data_quality_issues)


def test_data_agent_unknown_patient(seeded, sample_cases):
    case = make_case(sample_cases, "case_p001_glycemic").model_copy(update={"patient_id": "NOPE"})
    with pytest.raises(NotFoundError):
        DataAgent(seeded.patients, MockImagingIntegration()).run(case)


def test_research_agent_returns_sourced_evidence(seeded, resources, sample_cases):
    from app.integrations.research.local_source import LocalEvidenceSource
    case = make_case(sample_cases, "case_p002_anticoag")
    ctx = DataAgent(seeded.patients, MockImagingIntegration()).run(case)
    out = ResearchAgent(MockLLMProvider(), LocalEvidenceSource(seeded.evidence.retriever), resources.settings).run(case, ctx)
    assert out.evidence and all(e.source and e.excerpt for e in out.evidence)
    assert "warfarin" in out.evidence[0].title.lower()


def test_research_agent_mock_source_is_labelled(resources, sample_cases):
    case = make_case(sample_cases, "case_p001_glycemic")
    out = ResearchAgent(MockLLMProvider(), MockResearchIntegration(), resources.settings).run(case, ctx_with())
    assert out.evidence[0].label == "MOCK EVIDENCE"


def test_research_agent_degrades_on_retrieval_failure(resources, sample_cases):
    class Boom(MockResearchIntegration):
        def search(self, q, k):
            raise RetrievalError("down")
    out = ResearchAgent(MockLLMProvider(), Boom(), resources.settings).run(make_case(sample_cases, "case_p001_glycemic"), ctx_with())
    assert out.evidence == [] and any("retrieval failed" in w.lower() for w in out.warnings)


def test_domain_agent_organises_context(sample_cases):
    ctx = ctx_with(medications=[Medication(name="m")], lab_results=[LabResult(test_name="L", value=9, unit="u", reference_high=5)])
    d = DomainAgent().run(make_case(sample_cases, "case_p001_glycemic"), ctx, [])
    assert "laboratory interpretation" in d.evidence_categories and "lab: L (high)" in d.priority_items


def _reason(ctx, evidence):
    domain = DomainAgent().run.__self__.modules[0].build(None, ctx, evidence)
    from app.schemas.clinical_case import ClinicalCase
    case = ClinicalCase(case_id=uuid4(), patient_id="X", age=50, gender="male", symptoms=["cough"], clinical_question="Question for this patient?")
    return ReasoningAgent(MockLLMProvider()).run(case, ctx, evidence, domain)


def test_reasoning_agent_grounded_in_inputs():
    ev = [Evidence(evidence_id="e1", source="S", title="Doc", excerpt="some excerpt text", relevance_score=0.5)]
    ctx = ctx_with(lab_results=[LabResult(test_name="HbA1c", value=8.2, unit="%", reference_low=4, reference_high=5.6)])
    r = _reason(ctx, ev)
    assert r.generated_by == "mock"
    assert any("8.2" in c.statement for c in r.key_findings)
    assert all(set(c.evidence_ids) <= {"e1"} for c in r.observations + r.considerations)
    r_none = _reason(ctx, [])
    assert r_none.observations == [] and any("No supporting evidence" in u for u in r_none.uncertainty)


def test_risk_agent_demo_rules():
    ctx = ctx_with(symptoms=["chest pain"], allergies=["penicillin"], medications=[Medication(name="penicillin V")],
                   lab_results=[LabResult(test_name="K", value=6, unit="u", reference_low=3.5, reference_high=5)])
    reasoning = ReasoningResult(confidence=0.9, reasoning_summary="s")
    risk = RiskAgent(MockDrugIntegration(), 0.35).run(ctx, reasoning, evidence_count=0)
    codes = {i.code for i in risk.indicators}
    assert {"DEMO-LAB-001", "DEMO-ALLERGY-001", "DEMO-REDFLAG-001", "DEMO-EVID-001"} <= codes
    assert risk.risk_level == "high" and risk.escalation_required
    assert all(i.rule_type == "DEMONSTRATION" for i in risk.indicators)
    assert any("not performed" in m.lower() for m in risk.missing_critical_information)


def test_risk_agent_low_when_clean():
    ctx = ctx_with(medical_history=["h"], medications=[Medication(name="m", dose="1", frequency="d")], allergies=["pollen"],
                   lab_results=[LabResult(test_name="L", value=3, unit="u", reference_low=1, reference_high=5)])
    risk = RiskAgent(MockDrugIntegration(), 0.35).run(ctx, ReasoningResult(confidence=0.9, reasoning_summary="s"), 2)
    assert risk.indicators == []  # drug-screening gap is reported as missing info, not as an indicator


def _validate(resources, reasoning, evidence, ctx=None):
    return ValidationAgent(resources.settings).run(reasoning, RiskAssessment(), ctx or ctx_with(), evidence)


def test_validation_passes_grounded_output(resources):
    ev = [Evidence(evidence_id="e1", source="S", excerpt="x")]
    r = ReasoningResult(key_findings=[Claim(statement="Patient is 50 years old", basis="patient_data")],
                        observations=[Claim(statement="obs", basis="evidence", evidence_ids=["e1"])], uncertainty=["u"], confidence=0.8, reasoning_summary="s")
    v = _validate(resources, r, ev)
    assert v.valid and v.issues == []


def test_validation_catches_problems(resources):
    ev = [Evidence(evidence_id="e1", source="S", excerpt="x")]
    r = ReasoningResult(
        key_findings=[Claim(statement="Value is 99.9", basis="patient_data"), Claim(statement="You must start taking drug", basis="patient_data")],
        observations=[Claim(statement="o1", basis="evidence", evidence_ids=["ghost"]), Claim(statement="o2", basis="evidence")],
        confidence=0.1, reasoning_summary="s")
    v = _validate(resources, r, ev)
    text = " ".join(v.issues)
    assert not v.valid and "ghost" in text and "lacks evidence ids" in text and "absent from the record" in text and "Policy violation" in text
    assert v.requires_human_review and any("below threshold" in w for w in v.warnings)


def test_validation_no_evidence_with_evidence_claims_fails(resources):
    r = ReasoningResult(key_findings=[Claim(statement="ok", basis="patient_data")], observations=[Claim(statement="o", basis="evidence", evidence_ids=["e1"])], confidence=0.9, reasoning_summary="s")
    v = _validate(resources, r, [])
    assert not v.valid


def test_mock_llm_rejects_unknown_schema():
    from pydantic import BaseModel
    from app.llm.base import wrap_payload

    class Other(BaseModel):
        x: int
    with pytest.raises(LLMError):
        MockLLMProvider().generate_structured(wrap_payload({"task": "x"}), Other)

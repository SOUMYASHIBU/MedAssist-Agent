"""Domain Agent: organises domain context for the Reasoning Agent. NOT certified medical expertise.
Add specialties by implementing DomainModule and registering it."""
from abc import ABC, abstractmethod

from app.schemas.clinical_case import ClinicalCase
from app.schemas.evidence import Evidence
from app.schemas.patient import PatientContext
from app.schemas.reasoning import DomainContext


class DomainModule(ABC):
    specialty: str

    @abstractmethod
    def matches(self, case: ClinicalCase, ctx: PatientContext) -> bool: ...

    @abstractmethod
    def build(self, case: ClinicalCase, ctx: PatientContext, evidence: list[Evidence]) -> DomainContext: ...


class GeneralMedicineModule(DomainModule):
    specialty = "general medicine (prototype)"

    def matches(self, case: ClinicalCase, ctx: PatientContext) -> bool:
        return True

    def build(self, case: ClinicalCase, ctx: PatientContext, evidence: list[Evidence]) -> DomainContext:
        categories = ["symptom-related references"]
        priority: list[str] = []
        if ctx.lab_results:
            categories.append("laboratory interpretation")
            priority += [f"lab: {lab.test_name} ({lab.flag})" for lab in ctx.lab_results if lab.flag in ("low", "high")]
        if ctx.medications:
            categories.append("medication safety/monitoring")
            priority += [f"medication: {m.name}" for m in ctx.medications if m.active]
        if ctx.allergies:
            categories.append("allergy considerations")
        found_types = sorted({str(e.metadata.get("doc_type", "general")) for e in evidence})
        return DomainContext(specialty=self.specialty, evidence_categories=categories, priority_items=priority,
                             notes=[f"Retrieved evidence document types: {', '.join(found_types) or 'none'}.", "Domain context organises inputs only; it contains no clinical rules."])


class DomainAgent:
    def __init__(self, modules: list[DomainModule] | None = None) -> None:
        self.modules = modules or [GeneralMedicineModule()]

    def run(self, case: ClinicalCase, ctx: PatientContext, evidence: list[Evidence]) -> DomainContext:
        module = next(m for m in self.modules if m.matches(case, ctx))
        return module.build(case, ctx, evidence)

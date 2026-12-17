from typing import Literal

from pydantic import BaseModel, Field


class Claim(BaseModel):
    """A statement plus where it comes from. basis=patient_data needs no evidence ids;
    basis=evidence|both requires them (enforced by the Validation Agent)."""

    statement: str = Field(min_length=1)
    basis: Literal["patient_data", "evidence", "both"]
    evidence_ids: list[str] = Field(default_factory=list)


class ReasoningResult(BaseModel):
    key_findings: list[Claim] = Field(default_factory=list)
    observations: list[Claim] = Field(default_factory=list)  # evidence-supported
    considerations: list[Claim] = Field(default_factory=list)  # possible, for clinician review
    evidence_references: list[str] = Field(default_factory=list)
    uncertainty: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning_summary: str = Field(min_length=1)
    generated_by: str = "unknown"


class DomainContext(BaseModel):
    """Organised domain context (NOT certified medical expertise)."""

    specialty: str
    evidence_categories: list[str]
    priority_items: list[str]
    notes: list[str] = Field(default_factory=list)

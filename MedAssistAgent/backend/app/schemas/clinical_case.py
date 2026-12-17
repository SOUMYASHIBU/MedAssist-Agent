from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.patient import Gender, LabResult, Medication


class ClinicalCaseCreate(BaseModel):
    """Required: patient_id (links the record), age + gender (encounter snapshot), symptoms (a case
    needs a presenting problem), clinical_question (what the clinician wants support with).
    Optional (default empty): history, medications, allergies, labs, additional_context — they may
    legitimately be absent and are then reported as missing information instead of blocking."""

    patient_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")
    age: int = Field(ge=0, le=120)
    gender: Gender
    symptoms: list[str] = Field(min_length=1)
    clinical_question: str = Field(min_length=10, max_length=2000)
    medical_history: list[str] = Field(default_factory=list)
    medications: list[Medication] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    lab_results: list[LabResult] = Field(default_factory=list)
    additional_context: Optional[str] = Field(default=None, max_length=4000)

    @field_validator("symptoms")
    @classmethod
    def _symptoms_not_blank(cls, v: list[str]) -> list[str]:
        cleaned = [s.strip() for s in v if s and s.strip()]
        if not cleaned:
            raise ValueError("symptoms must contain at least one non-blank entry")
        return cleaned


class ClinicalCase(ClinicalCaseCreate):
    case_id: UUID
    status: str = "created"
    created_at: Optional[datetime] = None

"""Patient-related schemas. ALL DATA IS SYNTHETIC / DEMONSTRATION in this prototype."""
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

Gender = Literal["male", "female", "other", "unknown"]


class Medication(BaseModel):
    """name is required (a medication without a name is meaningless); dose/frequency are optional
    because many records lack them, and the Data Agent reports that as a data-quality issue."""

    name: str = Field(min_length=1, max_length=200)
    dose: Optional[str] = Field(default=None, max_length=100)
    frequency: Optional[str] = Field(default=None, max_length=100)
    active: bool = True


class LabResult(BaseModel):
    """Reference range is recorded WITH the result (as labs do); the system never invents thresholds."""

    test_name: str = Field(min_length=1, max_length=200)
    value: float
    unit: str = Field(min_length=1, max_length=50)
    reference_low: Optional[float] = None
    reference_high: Optional[float] = None
    collected_at: Optional[date] = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def flag(self) -> str:
        """low/high/normal relative to the range supplied with the record, else 'unknown'."""
        if self.reference_low is None and self.reference_high is None:
            return "unknown"
        if self.reference_low is not None and self.value < self.reference_low:
            return "low"
        if self.reference_high is not None and self.value > self.reference_high:
            return "high"
        return "normal"


class PatientCreate(BaseModel):
    """patient_id is a pseudonymous business key (e.g. 'P001'); age/gender required for context."""

    patient_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")
    age: int = Field(ge=0, le=120)
    gender: Gender
    medical_history: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    medications: list[Medication] = Field(default_factory=list)
    lab_results: list[LabResult] = Field(default_factory=list)
    is_synthetic: bool = True

    @field_validator("medical_history", "allergies")
    @classmethod
    def _strip(cls, v: list[str]) -> list[str]:
        return [s.strip() for s in v if s and s.strip()]


class PatientRead(PatientCreate):
    model_config = ConfigDict(from_attributes=True)
    created_at: Optional[datetime] = None


class PatientContext(BaseModel):
    """Structured context assembled by the Data Agent (no clinical interpretation)."""

    patient_id: str
    age: int
    gender: Gender
    symptoms: list[str]
    medical_history: list[str]
    medications: list[Medication]
    allergies: list[str]
    lab_results: list[LabResult]
    imaging_studies: list[str] = Field(default_factory=list)
    data_quality_issues: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    data_provenance: str = "SYNTHETIC / DEMONSTRATION DATA"

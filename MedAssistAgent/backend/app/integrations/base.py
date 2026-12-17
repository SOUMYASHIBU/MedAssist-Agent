"""Integration interfaces. Real adapters (FHIR, PubMed, drug DB, DICOM) are NOT implemented:
each must be built and verified against the vendor's real API docs. Mocks make the MVP run offline."""
from abc import ABC, abstractmethod
from typing import Optional

from pydantic import BaseModel

from app.schemas.evidence import Evidence
from app.schemas.patient import Medication, PatientCreate


class BaseIntegration(ABC):
    name: str = "base"
    is_mock: bool = True

    def healthcheck(self) -> bool:
        return True


class EHRIntegration(BaseIntegration):
    """TODO real: FHIRIntegration - map FHIR Patient/Observation/MedicationRequest resources to PatientCreate."""

    @abstractmethod
    def fetch_patient(self, patient_id: str) -> Optional[PatientCreate]: ...


class ResearchIntegration(BaseIntegration):
    """TODO real: PubMedIntegration - search literature, return Evidence with real PMIDs/URLs only."""

    @abstractmethod
    def search(self, query: str, k: int) -> list[Evidence]: ...


class DrugCheckResult(BaseModel):
    performed: bool
    interactions: list[str] = []
    note: str = ""


class DrugInformationIntegration(BaseIntegration):
    """TODO real: DrugIntegration - interaction/contraindication lookup from a licensed/public drug DB."""

    @abstractmethod
    def check_interactions(self, medications: list[Medication]) -> DrugCheckResult: ...


class ImagingIntegration(BaseIntegration):
    """TODO real: DICOMIntegration - list studies via DICOMweb/PACS."""

    @abstractmethod
    def list_studies(self, patient_id: str) -> list[str]: ...

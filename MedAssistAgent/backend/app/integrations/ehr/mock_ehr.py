import json
from pathlib import Path
from typing import Optional

from app.integrations.base import EHRIntegration
from app.schemas.patient import PatientCreate


class MockEHRIntegration(EHRIntegration):
    """Reads SYNTHETIC patients from data/synthetic_patients/*.json."""

    name = "mock-ehr"

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def _all(self) -> list[PatientCreate]:
        if not self.directory.is_dir():
            return []
        return [PatientCreate.model_validate(json.loads(p.read_text())) for p in sorted(self.directory.glob("*.json"))]

    def fetch_patient(self, patient_id: str) -> Optional[PatientCreate]:
        return next((p for p in self._all() if p.patient_id == patient_id), None)

    def fetch_all(self) -> list[PatientCreate]:
        return self._all()

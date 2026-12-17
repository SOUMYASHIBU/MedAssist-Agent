from typing import Any, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.database.models import ClinicalCaseRecord


class CaseRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, patient_id: str, payload: dict[str, Any]) -> ClinicalCaseRecord:
        record = ClinicalCaseRecord(patient_id=patient_id, payload=payload, status="created")
        self.session.add(record)
        self.session.commit()
        return record

    def get(self, case_id: UUID) -> Optional[ClinicalCaseRecord]:
        return self.session.get(ClinicalCaseRecord, case_id)

    def update_status(self, case_id: UUID, status: str, outcome: Optional[dict[str, Any]] = None) -> None:
        record = self.session.get(ClinicalCaseRecord, case_id)
        if record is None:
            return
        record.status = status
        if outcome is not None:
            record.outcome = outcome
        self.session.commit()

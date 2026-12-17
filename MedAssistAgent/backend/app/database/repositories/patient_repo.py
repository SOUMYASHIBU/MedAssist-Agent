from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import LabResultRecord, MedicationRecord, PatientRecord
from app.schemas.patient import PatientCreate


class PatientRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, patient_id: str) -> Optional[PatientRecord]:
        return self.session.get(PatientRecord, patient_id)

    def list(self, limit: int = 100) -> list[PatientRecord]:
        return list(self.session.scalars(select(PatientRecord).order_by(PatientRecord.patient_id).limit(limit)))

    def create(self, data: PatientCreate) -> PatientRecord:
        record = PatientRecord(
            patient_id=data.patient_id,
            age=data.age,
            gender=data.gender,
            medical_history=data.medical_history,
            allergies=data.allergies,
            is_synthetic=data.is_synthetic,
            medications=[MedicationRecord(**m.model_dump()) for m in data.medications],
            lab_results=[LabResultRecord(**lab.model_dump(exclude={"flag"})) for lab in data.lab_results],
        )
        self.session.add(record)
        self.session.commit()
        return record

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.exceptions import ConflictError, DatabaseError, NotFoundError
from app.database.repositories.patient_repo import PatientRepository
from app.schemas.patient import PatientCreate, PatientRead


class PatientService:
    def __init__(self, repo: PatientRepository) -> None:
        self.repo = repo

    def create_patient(self, data: PatientCreate) -> PatientRead:
        if self.repo.get(data.patient_id) is not None:
            raise ConflictError(f"Patient '{data.patient_id}' already exists")
        try:
            record = self.repo.create(data)
        except IntegrityError as exc:
            self.repo.session.rollback()
            raise ConflictError(f"Patient '{data.patient_id}' already exists") from exc
        except SQLAlchemyError as exc:
            self.repo.session.rollback()
            raise DatabaseError("Failed to create patient") from exc
        return PatientRead.model_validate(record, from_attributes=True)

    def get_patient(self, patient_id: str) -> PatientRead:
        try:
            record = self.repo.get(patient_id)
        except SQLAlchemyError as exc:
            raise DatabaseError("Failed to read patient") from exc
        if record is None:
            raise NotFoundError(f"Patient '{patient_id}' not found")
        return PatientRead.model_validate(record, from_attributes=True)

    def exists(self, patient_id: str) -> bool:
        return self.repo.get(patient_id) is not None

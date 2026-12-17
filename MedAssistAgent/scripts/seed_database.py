"""Load SYNTHETIC patients (via the mock EHR adapter) into the database. Idempotent."""
import _bootstrap  # noqa: F401
from app.core.config import get_settings
from app.core.exceptions import ConflictError
from app.database.session import build_engine, build_session_factory
from app.integrations.ehr.mock_ehr import MockEHRIntegration
from app.database.repositories.patient_repo import PatientRepository
from app.services.patient_service import PatientService


def main() -> None:
    settings = get_settings()
    session = build_session_factory(build_engine(settings.database_url))()
    service = PatientService(PatientRepository(session))
    for patient in MockEHRIntegration(settings.data_dir / "synthetic_patients").fetch_all():
        try:
            service.create_patient(patient)
            print(f"seeded {patient.patient_id}")
        except ConflictError:
            print(f"skipped {patient.patient_id} (exists)")


if __name__ == "__main__":
    main()

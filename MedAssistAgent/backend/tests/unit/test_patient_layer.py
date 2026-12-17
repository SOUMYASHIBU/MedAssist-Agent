import pytest

from app.core.exceptions import ConflictError, NotFoundError
from app.database.repositories.patient_repo import PatientRepository
from app.schemas.patient import LabResult, Medication, PatientCreate


def _patient(pid="T1"):
    return PatientCreate(patient_id=pid, age=40, gender="female", medications=[Medication(name="x", dose="1 mg", frequency="daily")],
                         lab_results=[LabResult(test_name="A", value=2, unit="u", reference_low=1, reference_high=3)])


def test_repository_roundtrip(session):
    repo = PatientRepository(session)
    repo.create(_patient())
    rec = repo.get("T1")
    assert rec.age == 40 and len(rec.medications) == 1 and rec.lab_results[0].test_name == "A"
    assert repo.get("nope") is None


def test_service_create_get_and_conflict(services):
    created = services.patients.create_patient(_patient())
    assert created.patient_id == "T1" and created.lab_results[0].flag == "normal"
    assert services.patients.get_patient("T1").age == 40
    with pytest.raises(ConflictError):
        services.patients.create_patient(_patient())
    with pytest.raises(NotFoundError):
        services.patients.get_patient("missing")

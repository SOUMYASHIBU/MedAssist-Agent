import pytest
from pydantic import ValidationError

from app.schemas.clinical_case import ClinicalCaseCreate
from app.schemas.patient import LabResult, PatientCreate
from app.schemas.response import HumanReviewCreate

BASE = dict(patient_id="P001", age=50, gender="male", symptoms=["cough"], clinical_question="What should be reviewed for this patient?")


def test_valid_case():
    assert ClinicalCaseCreate(**BASE).medications == []


@pytest.mark.parametrize("patch", [{"age": -1}, {"age": 150}, {"symptoms": []}, {"symptoms": ["  "]}, {"clinical_question": "short"}, {"gender": "x"}, {"patient_id": "bad id!"}])
def test_invalid_case_fields(patch):
    with pytest.raises(ValidationError):
        ClinicalCaseCreate(**{**BASE, **patch})


def test_required_fields_not_optional():
    for field in ("patient_id", "age", "gender", "symptoms", "clinical_question"):
        data = {k: v for k, v in BASE.items() if k != field}
        with pytest.raises(ValidationError):
            ClinicalCaseCreate(**data)


def test_lab_flag_uses_recorded_range():
    assert LabResult(test_name="X", value=9, unit="u", reference_low=1, reference_high=5).flag == "high"
    assert LabResult(test_name="X", value=0, unit="u", reference_low=1, reference_high=5).flag == "low"
    assert LabResult(test_name="X", value=3, unit="u", reference_low=1, reference_high=5).flag == "normal"
    assert LabResult(test_name="X", value=3, unit="u").flag == "unknown"


def test_patient_create_strips_blank_history():
    assert PatientCreate(patient_id="P9", age=1, gender="male", medical_history=[" ", "asthma "]).medical_history == ["asthma"]


def test_review_rules():
    with pytest.raises(ValidationError):
        HumanReviewCreate(reviewer="dr", action="modify")
    with pytest.raises(ValidationError):
        HumanReviewCreate(reviewer="dr", action="reject")
    with pytest.raises(ValidationError):
        HumanReviewCreate(reviewer="dr", action="approve", modified_response={"clinician_notes": "x"})
    assert HumanReviewCreate(reviewer="dr", action="modify", modified_response={"clinician_notes": "x"})

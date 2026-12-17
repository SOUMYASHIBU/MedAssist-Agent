"""Deterministic helpers used by the Data Agent: merging record + case data, finding gaps."""
from app.schemas.clinical_case import ClinicalCase
from app.schemas.patient import LabResult, Medication, PatientRead


def merge_medications(record: list[Medication], supplied: list[Medication]) -> list[Medication]:
    merged = {m.name.lower(): m for m in record}
    for m in supplied:
        merged[m.name.lower()] = m  # case-supplied (encounter) data wins
    return list(merged.values())


def merge_labs(record: list[LabResult], supplied: list[LabResult]) -> list[LabResult]:
    seen = {(lab.test_name.lower(), lab.value, lab.collected_at) for lab in record}
    out = list(record)
    for lab in supplied:
        if (lab.test_name.lower(), lab.value, lab.collected_at) not in seen:
            out.append(lab)
    return out


def find_data_quality_issues(case: ClinicalCase, patient: PatientRead, meds: list[Medication], labs: list[LabResult]) -> list[str]:
    issues = []
    if case.age != patient.age:
        issues.append(f"Age mismatch between case ({case.age}) and patient record ({patient.age}); case value used.")
    if case.gender != patient.gender:
        issues.append("Gender mismatch between case and patient record; case value used.")
    for m in meds:
        if not m.dose or not m.frequency:
            issues.append(f"Medication '{m.name}' is missing dose and/or frequency.")
    for lab in labs:
        if lab.reference_low is None and lab.reference_high is None:
            issues.append(f"Lab '{lab.test_name}' has no reference range; cannot be flagged.")
        if lab.collected_at is None:
            issues.append(f"Lab '{lab.test_name}' has no collection date.")
    return issues


def find_missing_information(history: list[str], meds: list[Medication], allergies: list[str], labs: list[LabResult]) -> list[str]:
    missing = []
    if not allergies:
        missing.append("No allergy information recorded (confirm allergy status).")
    if not meds:
        missing.append("No medications recorded.")
    if not labs:
        missing.append("No laboratory results available.")
    if not history:
        missing.append("No medical history recorded.")
    return missing

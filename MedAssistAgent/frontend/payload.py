"""Pure functions that turn form input into backend request payloads (no Streamlit; unit-testable)."""
import math
from typing import Any, Optional


def split_lines(text: str) -> list[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def _clean(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, str):
        return value.strip() or None
    if hasattr(value, "isoformat"):  # date / Timestamp
        return value.isoformat()[:10]
    return value


def rows_to_medications(rows: list[dict]) -> list[dict]:
    meds = []
    for r in rows:
        name = _clean(r.get("name"))
        if name:
            meds.append({"name": name, "dose": _clean(r.get("dose")), "frequency": _clean(r.get("frequency")), "active": bool(r.get("active", True))})
    return meds


def rows_to_labs(rows: list[dict]) -> list[dict]:
    labs = []
    for r in rows:
        name, value, unit = _clean(r.get("test_name")), _clean(r.get("value")), _clean(r.get("unit"))
        if name and value is not None and unit:
            labs.append({"test_name": name, "value": float(value), "unit": unit,
                         "reference_low": _clean(r.get("reference_low")), "reference_high": _clean(r.get("reference_high")),
                         "collected_at": _clean(r.get("collected_at"))})
    return labs


def build_case_payload(patient_id: str, age: int, gender: str, symptoms_text: str, question: str, context: str = "",
                       history_text: str = "", allergies_text: str = "", med_rows: Optional[list[dict]] = None,
                       lab_rows: Optional[list[dict]] = None) -> dict:
    payload = {
        "patient_id": patient_id, "age": int(age), "gender": gender,
        "symptoms": split_lines(symptoms_text), "clinical_question": question.strip(),
        "medical_history": split_lines(history_text), "allergies": split_lines(allergies_text),
        "medications": rows_to_medications(med_rows or []), "lab_results": rows_to_labs(lab_rows or []),
    }
    if context.strip():
        payload["additional_context"] = context.strip()
    return payload


def build_review_payload(reviewer: str, action: str, comments: str = "", new_summary: str = "", clinician_notes: str = "") -> dict:
    payload: dict = {"reviewer": reviewer.strip(), "action": action}
    if comments.strip():
        payload["comments"] = comments.strip()
    if action == "modify":
        mod = {}
        if new_summary.strip():
            mod["case_summary"] = new_summary.strip()
        if clinician_notes.strip():
            mod["clinician_notes"] = clinician_notes.strip()
        payload["modified_response"] = mod
    return payload


def format_validation_errors(details: Any) -> list[str]:
    """Turn FastAPI 422 details into readable lines."""
    if not isinstance(details, list):
        return []
    return [f"{'.'.join(str(p) for p in d.get('loc', []) if p != 'body')}: {d.get('msg', '')}" for d in details if isinstance(d, dict)]

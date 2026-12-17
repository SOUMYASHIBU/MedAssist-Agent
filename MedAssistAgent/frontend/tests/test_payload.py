import math

from payload import build_case_payload, build_review_payload, format_validation_errors, rows_to_labs, rows_to_medications


def test_build_case_payload_cleans_inputs():
    p = build_case_payload("P001", 58, "male", " thirst \n\n fatigue ", " Review control of glucose? ", "", "a\nb", "", [{"name": "x", "dose": float("nan"), "frequency": "", "active": True}, {"name": ""}], [])
    assert p["symptoms"] == ["thirst", "fatigue"] and p["clinical_question"] == "Review control of glucose?"
    assert p["medications"] == [{"name": "x", "dose": None, "frequency": None, "active": True}]
    assert "additional_context" not in p and p["medical_history"] == ["a", "b"]


def test_labs_need_name_value_unit():
    rows = [{"test_name": "A", "value": 2.5, "unit": "u", "reference_low": math.nan, "reference_high": 5.0, "collected_at": ""},
            {"test_name": "B", "value": math.nan, "unit": "u"}, {"test_name": "", "value": 1, "unit": "u"}]
    labs = rows_to_labs(rows)
    assert len(labs) == 1 and labs[0]["reference_low"] is None and labs[0]["reference_high"] == 5.0 and labs[0]["collected_at"] is None


def test_review_payloads():
    assert build_review_payload(" dr ", "approve") == {"reviewer": "dr", "action": "approve"}
    m = build_review_payload("dr", "modify", "c", "", "note")
    assert m["modified_response"] == {"clinician_notes": "note"} and m["comments"] == "c"


def test_format_validation_errors():
    d = [{"loc": ["body", "symptoms"], "msg": "too short"}]
    assert format_validation_errors(d) == ["symptoms: too short"] and format_validation_errors(None) == []


def test_rows_to_medications_default_active():
    assert rows_to_medications([{"name": "m"}])[0]["active"] is True

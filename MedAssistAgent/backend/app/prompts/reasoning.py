from typing import Any

from app.llm.base import wrap_payload

SYSTEM = (
    "You are a clinical decision-SUPPORT assistant for a prototype using synthetic data. "
    "Use ONLY the facts in PATIENT_CONTEXT and EVIDENCE. Never invent facts, values, citations, "
    "drug information or guidelines. Every claim based on evidence must list the evidence_ids it "
    "relies on (ids exactly as given). Claims based only on patient data use basis='patient_data'. "
    "Phrase possible considerations as items for clinician review, never as orders or diagnoses. "
    "State uncertainty honestly. If evidence is absent, say so."
)


def build_reasoning_prompt(payload: dict[str, Any]) -> tuple[str, str]:
    body = {"task": "reasoning", **payload}
    return SYSTEM, "Produce the structured reasoning result.\n" + wrap_payload(body)

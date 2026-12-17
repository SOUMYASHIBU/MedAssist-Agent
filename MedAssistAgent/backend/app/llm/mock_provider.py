"""Deterministic, offline provider for tests and keyless local runs.

It reads the SAME structured payload a real model would receive and builds output ONLY from
that payload (patient data + retrieved evidence). It performs NO clinical reasoning: it
restates recorded facts and points to retrieved sources. Outputs are labelled generated_by=mock.
"""
from typing import Any, Optional

from app.core.exceptions import LLMError
from app.llm.base import LLMProvider, T, extract_payload


class MockLLMProvider(LLMProvider):
    name = "mock"
    is_mock = True

    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        payload = extract_payload(prompt)
        task = payload.get("task")
        if task == "search_query":
            return str(payload["base_query"])
        if task == "summary":
            return str(payload["draft_summary"])
        raise LLMError(f"MockLLMProvider cannot handle task '{task}'")

    def generate_structured(self, prompt: str, schema: type[T], system: Optional[str] = None) -> T:
        payload = extract_payload(prompt)
        if schema.__name__ == "ReasoningResult":
            return self.validate_into(schema, self._reasoning(payload))
        raise LLMError(f"MockLLMProvider does not support schema '{schema.__name__}'")

    @staticmethod
    def _reasoning(p: dict[str, Any]) -> dict[str, Any]:
        ctx, evidence = p["patient_context"], p.get("evidence", [])
        findings: list[dict] = []
        findings.append({"statement": f"Patient is {ctx['age']} years old ({ctx['gender']}); presenting symptoms recorded: {', '.join(ctx['symptoms'])}.", "basis": "patient_data", "evidence_ids": []})
        if ctx["medical_history"]:
            findings.append({"statement": f"Documented history: {', '.join(ctx['medical_history'])}.", "basis": "patient_data", "evidence_ids": []})
        active = [m for m in ctx["medications"] if m.get("active", True)]
        if active:
            findings.append({"statement": "Active medications on record: " + ", ".join(f"{m['name']} {m.get('dose') or ''}".strip() for m in active) + ".", "basis": "patient_data", "evidence_ids": []})
        if ctx["allergies"]:
            findings.append({"statement": f"Recorded allergies: {', '.join(ctx['allergies'])}.", "basis": "patient_data", "evidence_ids": []})
        for lab in ctx["lab_results"]:
            if lab.get("flag") in ("low", "high"):
                findings.append({"statement": f"{lab['test_name']} is {lab['value']} {lab['unit']}, flagged {lab['flag']} against the reference range recorded with the result ({lab['reference_low']} to {lab['reference_high']}).", "basis": "patient_data", "evidence_ids": []})
        top = evidence[:3]
        observations = [{"statement": f"Retrieved source '{e.get('title')}' was matched to the query by text similarity; excerpt: \"{e['excerpt'][:200]}\"", "basis": "evidence", "evidence_ids": [e["evidence_id"]]} for e in top]
        considerations = [{"statement": f"For clinician review: consider the content of '{e.get('title')}' in the context of the clinical question.", "basis": "evidence", "evidence_ids": [e["evidence_id"]]} for e in top]
        uncertainty = ["Evidence is matched by lexical similarity only; relevance to this patient needs clinician judgment."]
        if not evidence:
            uncertainty.append("No supporting evidence was retrieved; no evidence-based observations can be made.")
        uncertainty += [f"Missing information: {m}" for m in ctx.get("missing_information", [])]
        confidence = max(0.05, round(0.25 + 0.15 * min(len(evidence), 3) - 0.05 * len(ctx.get("missing_information", [])), 2))
        return {
            "key_findings": findings,
            "observations": observations,
            "considerations": considerations,
            "evidence_references": [e["evidence_id"] for e in top],
            "uncertainty": uncertainty,
            "confidence": min(confidence, 0.75),
            "reasoning_summary": f"MOCK (deterministic, not clinical analysis): {len(findings)} patient-data findings and {len(observations)} evidence-linked observations assembled for clinician review.",
            "generated_by": "mock",
        }

from app.llm.base import wrap_payload

SYSTEM = (
    "Rewrite the draft case summary for a clinician in 2-4 plain sentences. Use ONLY the draft's "
    "facts. Do not add medical advice, diagnoses, or claims. Return only the summary text."
)


def build_summary_prompt(draft_summary: str) -> tuple[str, str]:
    return SYSTEM, "Rewrite.\n" + wrap_payload({"task": "summary", "draft_summary": draft_summary})

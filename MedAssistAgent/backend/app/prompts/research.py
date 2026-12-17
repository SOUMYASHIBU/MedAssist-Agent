from app.llm.base import wrap_payload

SYSTEM = (
    "You rewrite a clinical question into a concise keyword search query for a document index. "
    "Return only the query text. Do not answer the question. Do not add facts."
)


def build_query_prompt(base_query: str) -> tuple[str, str]:
    return SYSTEM, "Rewrite for retrieval.\n" + wrap_payload({"task": "search_query", "base_query": base_query})

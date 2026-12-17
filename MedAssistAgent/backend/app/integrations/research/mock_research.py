from app.integrations.base import ResearchIntegration
from app.schemas.evidence import Evidence


class MockResearchIntegration(ResearchIntegration):
    """Returns one clearly labelled MOCK EVIDENCE item. Useful to test the agent without a corpus."""

    name = "mock-research"

    def search(self, query: str, k: int) -> list[Evidence]:
        return [Evidence(
            evidence_id="mock-1", source="MOCK EVIDENCE", title="Mock evidence item", url=None,
            excerpt=f"MOCK EVIDENCE placeholder for query: {query[:120]}", relevance_score=0.5,
            retrieval_method="mock", label="MOCK EVIDENCE")][:k]

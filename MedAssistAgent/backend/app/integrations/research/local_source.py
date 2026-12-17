from app.integrations.base import ResearchIntegration
from app.retrieval.retriever import Retriever
from app.schemas.evidence import Evidence


class LocalEvidenceSource(ResearchIntegration):
    """Default research source: the local document index (no external API)."""

    name = "local-retrieval"
    is_mock = False

    def __init__(self, retriever: Retriever, min_score: float = 0.0) -> None:
        self.retriever, self.min_score = retriever, min_score

    def search(self, query: str, k: int) -> list[Evidence]:
        return self.retriever.retrieve(query, k=k, min_score=self.min_score)

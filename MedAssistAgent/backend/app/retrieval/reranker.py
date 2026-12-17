"""Optional reranking. KeywordOverlapReranker blends vector score with exact query-term overlap.
It is a cheap heuristic, not a trained cross-encoder."""
from abc import ABC, abstractmethod

from app.retrieval.embeddings import tokenize
from app.schemas.evidence import Evidence


class Reranker(ABC):
    @abstractmethod
    def rerank(self, query: str, items: list[Evidence]) -> list[Evidence]: ...


class NoopReranker(Reranker):
    def rerank(self, query: str, items: list[Evidence]) -> list[Evidence]:
        return items


class KeywordOverlapReranker(Reranker):
    def __init__(self, weight: float = 0.3) -> None:
        self.weight = weight

    def rerank(self, query: str, items: list[Evidence]) -> list[Evidence]:
        q = set(tokenize(query))
        if not q:
            return items
        out = []
        for e in items:
            overlap = len(q & set(tokenize(e.excerpt + " " + (e.title or "")))) / len(q)
            out.append(e.model_copy(update={"relevance_score": round((1 - self.weight) * e.relevance_score + self.weight * overlap, 4)}))
        return sorted(out, key=lambda e: e.relevance_score, reverse=True)

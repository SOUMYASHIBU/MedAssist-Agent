from app.core.exceptions import RetrievalError
from app.database.repositories.evidence_repo import EvidenceRepository
from app.retrieval.embeddings import Embedder
from app.retrieval.reranker import Reranker
from app.retrieval.vector_store import VectorStore
from app.schemas.evidence import Evidence


class Retriever:
    def __init__(self, store: VectorStore, embedder: Embedder, repo: EvidenceRepository, reranker: Reranker) -> None:
        self.store, self.embedder, self.repo, self.reranker = store, embedder, repo, reranker

    @property
    def method(self) -> str:
        return self.store.method

    def retrieve(self, query: str, k: int = 5, min_score: float = 0.0) -> list[Evidence]:
        if not query.strip():
            return []
        try:
            hits = self.store.search(self.embedder.embed([query])[0], k * 3)
            chunks = self.repo.get_chunks([h[0] for h in hits])
        except RetrievalError:
            raise
        except Exception as exc:
            raise RetrievalError(f"Retrieval failed: {type(exc).__name__}") from exc
        items = []
        for cid, score in hits:
            chunk = chunks.get(cid)
            if chunk is None or score < min_score:
                continue
            doc = chunk.document
            items.append(Evidence(
                evidence_id=str(cid), source=doc.source, title=doc.title, url=doc.url, excerpt=chunk.text,
                relevance_score=round(score, 4), retrieval_method=self.method, label=doc.label,
                metadata={"document_id": str(doc.id), "chunk_index": chunk.chunk_index, "doc_type": doc.doc_type}))
        return self.reranker.rerank(query, items)[:k]

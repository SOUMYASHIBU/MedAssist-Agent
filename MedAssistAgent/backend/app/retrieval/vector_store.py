"""Vector stores. Both store/search only (chunk_id, vector); text/metadata live in the DB.

DatabaseVectorStore  - portable FALLBACK: vectors as JSON in evidence_chunks, brute-force cosine in
                       Python. Exact but O(N); NOT equivalent to indexed vector search. Works on any DB.
PgVectorStore        - PostgreSQL + pgvector (`<=>` cosine distance). Needs the `vector` extension.
"""
import math
import uuid
from abc import ABC, abstractmethod

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ConfigurationError, RetrievalError
from app.database.repositories.evidence_repo import EvidenceRepository


class VectorStore(ABC):
    method: str

    @abstractmethod
    def add(self, chunk_ids: list[uuid.UUID], vectors: list[list[float]]) -> None: ...

    @abstractmethod
    def search(self, vector: list[float], k: int) -> list[tuple[uuid.UUID, float]]:
        """Return (chunk_id, cosine similarity) best first."""



class DatabaseVectorStore(VectorStore):
    method = "hashing-embedding cosine, brute-force fallback (not indexed vector search)"

    def __init__(self, repo: EvidenceRepository) -> None:
        self.repo = repo

    def add(self, chunk_ids: list[uuid.UUID], vectors: list[list[float]]) -> None:
        if len(chunk_ids) != len(vectors):
            raise ValueError("chunk_ids and vectors must have the same length")

        for vector in vectors:
            if not vector or not all(math.isfinite(value) for value in vector):
                raise ValueError("Vectors must be non-empty and contain only finite values")

        self.repo.set_embeddings(chunk_ids, vectors)

    def search(self, vector: list[float], k: int) -> list[tuple[uuid.UUID, float]]:
        if k <= 0:
            raise ValueError("k must be greater than zero")
        if not vector or not all(math.isfinite(value) for value in vector):
            raise ValueError("Query vector must be non-empty and contain only finite values")

        scored = []
        for cid, emb in self.repo.iter_embeddings():
            if len(emb) != len(vector):
                continue
            scored.append((cid, sum(a * b for a, b in zip(vector, emb))))

        scored.sort(key=lambda x: x[1], reverse=True)
        return [(c, s) for c, s in scored[:k] if math.isfinite(s)]



class PgVectorStore(VectorStore):
    method = "hashing-embedding cosine via pgvector"

    def __init__(self, session: Session, dim: int) -> None:
        if session.bind is None or session.bind.dialect.name != "postgresql":
            raise ConfigurationError("VECTOR_STORE=pgvector requires a PostgreSQL DATABASE_URL")
        self.session, self.dim = session, dim
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        try:
            self.session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            self.session.execute(text(
                f"CREATE TABLE IF NOT EXISTS evidence_chunk_vectors (chunk_id uuid PRIMARY KEY "
                f"REFERENCES evidence_chunks(id) ON DELETE CASCADE, embedding vector({self.dim}))"))
            self.session.commit()
        except Exception as exc:
            self.session.rollback()
            raise RetrievalError("Could not prepare pgvector schema (is the extension installed?)") from exc

    @staticmethod
    def _lit(vec: list[float]) -> str:
        return "[" + ",".join(f"{v:.6f}" for v in vec) + "]"

    def add(self, chunk_ids: list[uuid.UUID], vectors: list[list[float]]) -> None:
        for cid, vec in zip(chunk_ids, vectors):
            self.session.execute(
                text("INSERT INTO evidence_chunk_vectors (chunk_id, embedding) VALUES (:id, CAST(:e AS vector)) "
                     "ON CONFLICT (chunk_id) DO UPDATE SET embedding = EXCLUDED.embedding"),
                {"id": cid, "e": self._lit(vec)})

    def search(self, vector: list[float], k: int) -> list[tuple[uuid.UUID, float]]:
        try:
            rows = self.session.execute(
                text("SELECT chunk_id, 1 - (embedding <=> CAST(:q AS vector)) AS score "
                     "FROM evidence_chunk_vectors ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k"),
                {"q": self._lit(vector), "k": k}).all()
        except Exception as exc:
            self.session.rollback()
            raise RetrievalError("pgvector search failed") from exc
        return [(r[0], float(r[1])) for r in rows]


def build_vector_store(session: Session, settings: Settings) -> VectorStore:
    if settings.vector_store == "database":
        return DatabaseVectorStore(EvidenceRepository(session))
    if settings.vector_store == "pgvector":
        return PgVectorStore(session, settings.embedding_dim)
    raise ConfigurationError(f"Unknown VECTOR_STORE '{settings.vector_store}' (database|pgvector)")

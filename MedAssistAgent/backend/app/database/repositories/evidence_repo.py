import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import EvidenceChunk, EvidenceDocument


class EvidenceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def find_document_by_hash(self, content_hash: str) -> Optional[EvidenceDocument]:
        return self.session.scalar(select(EvidenceDocument).where(EvidenceDocument.content_hash == content_hash))

    def add_document(self, document: EvidenceDocument, chunk_texts: list[str]) -> list[EvidenceChunk]:
        chunks = [EvidenceChunk(chunk_index=i, text=t) for i, t in enumerate(chunk_texts)]
        document.chunks = chunks
        self.session.add(document)
        self.session.flush()
        return chunks

    def commit(self) -> None:
        self.session.commit()

    def set_embeddings(self, chunk_ids: list[uuid.UUID], vectors: list[list[float]]) -> None:
        for cid, vec in zip(chunk_ids, vectors):
            chunk = self.session.get(EvidenceChunk, cid)
            if chunk is not None:
                chunk.embedding = vec

    def iter_embeddings(self) -> list[tuple[uuid.UUID, list[float]]]:
        rows = self.session.execute(select(EvidenceChunk.id, EvidenceChunk.embedding).where(EvidenceChunk.embedding.is_not(None)))
        return [(r[0], r[1]) for r in rows]

    def get_chunks(self, chunk_ids: list[uuid.UUID]) -> dict[uuid.UUID, EvidenceChunk]:
        if not chunk_ids:
            return {}
        rows = self.session.scalars(select(EvidenceChunk).where(EvidenceChunk.id.in_(chunk_ids)))
        chunks = {c.id: c for c in rows}
        for c in chunks.values():
            _ = c.document  # load relationship while the session is open
        return chunks

    def count_documents(self) -> int:
        return self.session.scalar(select(func.count()).select_from(EvidenceDocument)) or 0

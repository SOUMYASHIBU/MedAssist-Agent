import hashlib
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import DatabaseError
from app.governance import scanners
from app.database.models import EvidenceDocument
from app.database.repositories.evidence_repo import EvidenceRepository
from app.retrieval.chunker import chunk_text
from app.retrieval.document_loader import RawDocument, load_directory
from app.retrieval.document_processor import clean_text
from app.retrieval.embeddings import Embedder
from app.retrieval.retriever import Retriever
from app.retrieval.vector_store import VectorStore
from app.schemas.evidence import EvidenceDocumentCreate, EvidenceIngestResponse, EvidenceSearchResponse


class EvidenceService:
    """RAG ingestion pipeline: load -> clean -> chunk -> embed -> store; plus search."""

    def __init__(self, repo: EvidenceRepository, embedder: Embedder, store: VectorStore, retriever: Retriever) -> None:
        self.repo, self.embedder, self.store, self.retriever = repo, embedder, store, retriever

    def ingest_raw(self, docs: list[RawDocument]) -> EvidenceIngestResponse:
        ingested = skipped = chunks_total = 0
        rejected: list[str] = []
        try:
            for raw in docs:
                content = clean_text(raw.content)
                if scanners.find_injection(f"{raw.title}\n{content}"):
                    rejected.append(raw.title)  # quarantine: never index instruction-like source text
                    continue
                digest = hashlib.sha256(f"{raw.source}|{raw.title}|{content}".encode()).hexdigest()
                if not content or self.repo.find_document_by_hash(digest):
                    skipped += 1
                    continue
                doc = EvidenceDocument(source=raw.source, title=raw.title, url=raw.url, label=raw.label, doc_type=raw.doc_type, content=content, content_hash=digest)
                chunk_rows = self.repo.add_document(doc, chunk_text(content))
                vectors = self.embedder.embed([c.text for c in chunk_rows])
                self.store.add([c.id for c in chunk_rows], vectors)
                ingested += 1
                chunks_total += len(chunk_rows)
            self.repo.commit()
        except Exception as exc:
            self.repo.session.rollback()

            if isinstance(exc, SQLAlchemyError):
                raise DatabaseError("Evidence ingestion failed") from exc

            raise
        return EvidenceIngestResponse(documents_ingested=ingested, documents_skipped_duplicates=skipped, chunks_created=chunks_total,
                                      retrieval_note=self.store.method, documents_rejected_unsafe=len(rejected), rejected_titles=rejected)

    def ingest_documents(self, docs: list[EvidenceDocumentCreate]) -> EvidenceIngestResponse:
        return self.ingest_raw([RawDocument(title=d.title, source=d.source, content=d.content, url=d.url, label=d.label, doc_type=d.doc_type) for d in docs])

    def ingest_directory(self, directory: Path) -> EvidenceIngestResponse:
        return self.ingest_raw(load_directory(directory))

    def search(self, query: str, k: int, min_score: float = 0.0) -> EvidenceSearchResponse:
        results = self.retriever.retrieve(query, k=k, min_score=min_score)
        return EvidenceSearchResponse(query=query, count=len(results), retrieval_note=self.retriever.method, results=results)

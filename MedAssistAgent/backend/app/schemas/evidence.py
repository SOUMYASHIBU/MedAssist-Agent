from typing import Any, Optional

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    """One retrieved evidence chunk with preserved source metadata. Never fabricated."""

    evidence_id: str
    source: str
    title: Optional[str] = None
    url: Optional[str] = None
    excerpt: str
    relevance_score: float = 0.0
    retrieval_method: str = "unknown"
    label: Optional[str] = None  # e.g. "DEMONSTRATION DOCUMENT"
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvidenceDocumentCreate(BaseModel):
    source: str = Field(min_length=1, max_length=300)
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=20)
    url: Optional[str] = None
    label: Optional[str] = "DEMONSTRATION DOCUMENT"
    doc_type: str = "general"


class EvidenceIngestRequest(BaseModel):
    documents: list[EvidenceDocumentCreate] = Field(default_factory=list)
    use_default_corpus: bool = False


class EvidenceIngestResponse(BaseModel):
    documents_ingested: int
    documents_skipped_duplicates: int
    chunks_created: int
    retrieval_note: str
    documents_rejected_unsafe: int = 0  # instruction-like content (possible prompt injection) -> not ingested
    rejected_titles: list[str] = Field(default_factory=list)


class EvidenceSearchResponse(BaseModel):
    query: str
    count: int
    retrieval_note: str
    results: list[Evidence]


class ResearchOutput(BaseModel):
    query: str
    evidence: list[Evidence]
    warnings: list[str] = Field(default_factory=list)

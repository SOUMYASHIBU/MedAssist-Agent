from tests.conftest import DATA
from app.retrieval.chunker import chunk_text
from app.retrieval.document_loader import parse_document
from app.retrieval.embeddings import HashingEmbedder
from app.schemas.evidence import EvidenceDocumentCreate
from unittest.mock import Mock

from app.services.evidence_service import EvidenceService
from app.retrieval.document_loader import RawDocument

import pytest
from app.database.models import EvidenceDocument
import uuid

from app.retrieval.vector_store import DatabaseVectorStore

def test_chunker_respects_max_and_keeps_text():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 40 for i in range(10))
    chunks = chunk_text(text, max_chars=300)
    assert all(len(c) <= 300 for c in chunks) and len(chunks) > 1


def test_loader_parses_header_and_preserves_metadata():
    doc = parse_document("Title: T\nSource: S\nURL: http://x.test/a\nLabel: DEMONSTRATION DOCUMENT\n\nBody text here.", "fallback")
    assert (doc.title, doc.source, doc.url, doc.label, doc.content) == ("T", "S", "http://x.test/a", "DEMONSTRATION DOCUMENT", "Body text here.")


def test_embedder_is_deterministic_and_normalised():
    e = HashingEmbedder(128)
    a, b = e.embed(["metformin kidney"])[0], e.embed(["metformin kidney"])[0]
    assert a == b and abs(sum(x * x for x in a) - 1) < 1e-9


def test_ingest_idempotent_and_search_ranks_relevant_first(seeded):
    again = seeded.evidence.ingest_directory(DATA / "medical_documents")
    assert again.documents_ingested == 0 and again.documents_skipped_duplicates == 4
    res = seeded.evidence.search("warfarin INR bleeding monitoring", k=3)
    assert res.results and "warfarin" in res.results[0].title.lower()
    top = res.results[0]
    assert top.source and top.label == "DEMONSTRATION DOCUMENT" and top.excerpt and "fallback" in res.retrieval_note


def test_ingest_api_documents(services):
    out = services.evidence.ingest_documents([EvidenceDocumentCreate(source="S", title="T", content="Some content about topic alpha beta gamma.")])
    assert out.documents_ingested == 1
    assert services.evidence.search("alpha beta", 2).count == 1


def test_ingest_rolls_back_when_embedding_fails(services):
    evidence = services.evidence
    evidence.embedder = Mock()
    evidence.embedder.embed.side_effect = RuntimeError("Embedding failed")

    with pytest.raises(RuntimeError, match="Embedding failed"):
        evidence.ingest_raw([
            RawDocument(
                title="Rollback test",
                source="unit-test",
                content="Synthetic evidence for rollback testing."
            )
        ])

    assert evidence.repo.session.query(EvidenceDocument).filter_by(
        title="Rollback test"
    ).count() == 0




def test_database_vector_store_returns_cosine_scores():
    repo = Mock()
    repo.iter_embeddings.return_value = [
        (uuid.UUID(int=1), [1.0, 0.0]),
        (uuid.UUID(int=2), [0.0, 1.0]),
    ]

    store = DatabaseVectorStore(repo)

    results = store.search([1.0, 0.0], k=2)
    scores = dict(results)

    assert scores[uuid.UUID(int=1)] == pytest.approx(1.0)
    assert scores[uuid.UUID(int=2)] == pytest.approx(0.0)




def test_database_vector_store_rejects_mismatched_input_lengths(services):
    store = DatabaseVectorStore(services.evidence.repo)

    with pytest.raises(ValueError):
        store.add(
            [uuid.uuid4(), uuid.uuid4()],
            [[1.0, 0.0]],
        )


def test_database_vector_store_rejects_invalid_k(services):
    store = DatabaseVectorStore(services.evidence.repo)

    with pytest.raises(ValueError):
        store.search([1.0, 0.0], k=0)

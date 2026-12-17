"""Ingest local evidence documents into the configured vector store.
Usage: python scripts/ingest_documents.py [directory]   (default: data/medical_documents)"""
import sys
from pathlib import Path

import _bootstrap  # noqa: F401
from app.core.config import get_settings
from app.database.session import build_engine, build_session_factory
from app.dependencies import AppResources, build_services
from app.core.observability import NoopTracer
from app.core.security import RateLimiter
from app.llm.factory import build_llm_provider
from app.retrieval.embeddings import build_embedder


def main() -> None:
    settings = get_settings()
    engine = build_engine(settings.database_url)
    factory = build_session_factory(engine)
    drug, imaging = AppResources.default_integrations()
    res = AppResources(settings, engine, factory, build_llm_provider(settings), build_embedder(settings), NoopTracer(), drug, imaging, RateLimiter(0))
    session = factory()
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else settings.data_dir / "medical_documents"
    print(build_services(session, res).evidence.ingest_directory(directory))


if __name__ == "__main__":
    main()

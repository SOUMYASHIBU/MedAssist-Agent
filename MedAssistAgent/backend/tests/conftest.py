import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.observability import NoopTracer
from app.core.security import RateLimiter
from app.database.base import Base
from app.database.session import build_engine, build_session_factory
from app.dependencies import AppResources, build_services
from app.integrations.ehr.mock_ehr import MockEHRIntegration
from app.llm.mock_provider import MockLLMProvider
from app.main import create_app
from app.retrieval.embeddings import HashingEmbedder

DATA = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture
def settings() -> Settings:
    return Settings(database_url="sqlite://", llm_provider="mock", auto_create_tables=True, data_dir=DATA, api_key="", _env_file=None)


@pytest.fixture
def resources(settings) -> AppResources:
    engine = build_engine(settings.database_url)
    Base.metadata.create_all(engine)
    drug, imaging = AppResources.default_integrations()
    return AppResources(settings=settings, engine=engine, session_factory=build_session_factory(engine), llm=MockLLMProvider(),
                        embedder=HashingEmbedder(settings.embedding_dim), tracer=NoopTracer(), drug=drug, imaging=imaging,
                        rate_limiter=RateLimiter(0))


@pytest.fixture
def session(resources):
    s = resources.session_factory()
    yield s
    s.close()


@pytest.fixture
def services(session, resources):
    return build_services(session, resources)


@pytest.fixture
def seeded(services, resources):
    """Synthetic patients + demonstration corpus loaded."""
    for p in MockEHRIntegration(DATA / "synthetic_patients").fetch_all():
        services.patients.create_patient(p)
    services.evidence.ingest_directory(DATA / "medical_documents")
    return services


@pytest.fixture
def client(settings, resources):
    app = create_app(settings, resources)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def sample_cases() -> dict:
    return {p.stem: json.loads(p.read_text()) for p in sorted((DATA / "sample_cases").glob("*.json"))}

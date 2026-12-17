"""Client tested against the REAL backend app (in-process); UI smoke-tested with Streamlit's AppTest."""
import json
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from api_client import ApiError, MedAssistClient

DATA = Path(__file__).resolve().parents[2] / "data"
APP = str(Path(__file__).resolve().parents[1] / "medassist_ui.py")


@pytest.fixture
def backend_client(tmp_path):
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.core.observability import NoopTracer
    from app.core.security import RateLimiter
    from app.database.base import Base
    from app.database.session import build_engine, build_session_factory
    from app.dependencies import AppResources
    from app.llm.mock_provider import MockLLMProvider
    from app.main import create_app
    from app.retrieval.embeddings import HashingEmbedder

    s = Settings(database_url="sqlite://", auto_create_tables=True, data_dir=DATA, _env_file=None)
    engine = build_engine(s.database_url)
    Base.metadata.create_all(engine)
    d, i = AppResources.default_integrations()
    res = AppResources(s, engine, build_session_factory(engine), MockLLMProvider(), HashingEmbedder(s.embedding_dim), NoopTracer(), d, i, RateLimiter(0))
    with TestClient(create_app(s, res)) as tc:
        client = MedAssistClient(http_client=tc)
        for f in sorted((DATA / "synthetic_patients").glob("*.json")):
            client.create_patient(json.loads(f.read_text()))
        client.ingest_default_corpus()
        yield client


def test_client_full_flow(backend_client):
    c = backend_client
    assert c.health()["database"] == "ok"
    assert c.get_patient("P001")["patient_id"] == "P001"
    case = c.create_case(json.loads((DATA / "sample_cases/case_p002_anticoag.json").read_text()))
    result = c.run_case(case["case_id"])
    assert result["case_status"] == "awaiting_review"
    c.submit_review(case["case_id"], {"reviewer": "dr", "action": "approve"})
    assert c.get_result(case["case_id"])["case_status"] == "approved"
    assert c.search_evidence("warfarin INR", 2)["count"] >= 1


def test_client_raises_structured_errors(backend_client):
    with pytest.raises(ApiError) as e:
        backend_client.get_patient("NOPE")
    assert e.value.status == 404 and e.value.code == "not_found"
    with pytest.raises(ApiError) as e2:
        backend_client.create_case({"patient_id": "P001"})
    assert e2.value.status == 422 and e2.value.details



def test_client_connection_error():
    import httpx
    from unittest.mock import Mock

    mock_http = Mock()
    mock_http.request.side_effect = httpx.ConnectError(
        "Connection refused"
    )

    client = MedAssistClient(
        "http://127.0.0.1:9",
        timeout=2,
        http_client=mock_http,
    )

    with pytest.raises(ApiError) as e:
        client.health()

    assert e.value.code == "connection_error"
    assert "Cannot reach the backend" in e.value.message



def _app(client) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["client_override"] = client
    return at


def test_ui_new_case_flow(backend_client):
    at = _app(backend_client).run()
    assert not at.exception
    assert any("DECISION SUPPORT PROTOTYPE" in w.value for w in at.warning)
    # load a sample, then run
    next(b for b in at.button if b.label == "Load sample").click().run()
    assert at.session_state["nc_patient"] == "P001"
    next(b for b in at.button if b.label == "Create case and run workflow").click().run()
    assert not at.exception, at.exception
    assert any("Workflow finished" in s.value for s in at.success)
    assert at.session_state["last_result"]["case_status"] == "awaiting_review"
    assert any("Key findings" in s.value for s in at.subheader)


def test_ui_review_flow(backend_client):
    case = backend_client.create_case(json.loads((DATA / "sample_cases/case_p001_glycemic.json").read_text()))
    result = backend_client.run_case(case["case_id"])
    at = _app(backend_client)
    at.session_state["last_case_id"] = case["case_id"]
    at.session_state["last_result"] = result
    at.run()
    at.sidebar.radio[0].set_value("Case result & review").run()
    assert not at.exception, at.exception
    at.text_input(key="rv_reviewer").set_value("dr_demo")
    next(b for b in at.button if b.label == "Submit decision").click().run()
    assert not at.exception, at.exception
    assert backend_client.get_result(case["case_id"])["case_status"] == "approved"



def test_ui_backend_down_shows_error():
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["base_url"] = "http://127.0.0.1:9"
    at.run()

    # The UI checks connectivity when this button is clicked.
    next(
        b for b in at.button if b.label == "Check backend"
    ).click().run()

    assert not at.exception
    assert any(
        "Cannot reach" in e.value or "did not respond in time" in e.value
        for e in at.sidebar.error
    )

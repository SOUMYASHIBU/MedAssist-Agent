import pytest
from starlette.requests import Request

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import Principal, authenticate, authorize


def make_request(api_key=""):
    return Request({
        "type": "http", "method": "GET", "path": "/patients",
        "headers": [(b"x-api-key", api_key.encode())],
        "query_string": b"", "server": ("testserver", 80),
        "client": ("testclient", 50000), "scheme": "http",
    })


def test_local_no_key_uses_explicit_dev_principal():
    principal = authenticate(make_request(), Settings(_env_file=None, app_env="local"))
    assert principal == Principal(name="anonymous-dev", role="anonymous-dev")


def test_authentication_rejects_missing_key_outside_local():
    with pytest.raises(AuthenticationError):
        authenticate(make_request(), Settings(_env_file=None, app_env="production"))


def test_api_keys_resolve_to_roles():
    settings = Settings(_env_file=None, app_env="production", api_key="clin", admin_api_key="admin", read_only_api_key="view")
    assert authenticate(make_request("clin"), settings).role == "clinician"
    assert authenticate(make_request("admin"), settings).role == "admin"
    assert authenticate(make_request("view"), settings).role == "viewer"


def test_viewer_is_read_only():
    viewer = Principal(name="viewer", role="viewer")
    authorize(viewer, "/patients/P001", "GET")
    with pytest.raises(AuthorizationError):
        authorize(viewer, "/patients", "POST")


def test_clinician_cannot_ingest_evidence_but_can_review():
    clinician = Principal(name="clinician", role="clinician")
    authorize(clinician, "/reviews/123", "POST")
    with pytest.raises(AuthorizationError):
        authorize(clinician, "/evidence/ingest", "POST")


def test_admin_can_ingest_evidence():
    authorize(Principal(name="admin", role="admin"), "/evidence/ingest", "POST")

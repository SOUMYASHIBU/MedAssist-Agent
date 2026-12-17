"""Application authentication, role-based authorization and AI gateway preflight.

The anonymous-dev principal is intentionally available only when API keys are not
configured and APP_ENV is local/development/test. This is a development bypass,
not a production authentication mechanism.
"""
import hmac
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader

api_key_header = APIKeyHeader(
    name="X-API-Key",
    scheme_name="APIKeyHeader",
    auto_error=False
)


from app.core.config import Settings
from app.core.exceptions import AIDisabledError, AuthenticationError, AuthorizationError, InputRejectedError, PolicyViolationError, RateLimitError
from typing import Optional


@dataclass(frozen=True)
class Principal:
    name: str
    role: str


def authenticate(request: Request, settings: Settings) -> Principal:
    """Authenticate configured role-specific API keys using constant-time comparison."""
    supplied = request.headers.get("X-API-Key", "")
    credentials = (
        (settings.admin_api_key, Principal(name="admin-api-key", role="admin")),
        (settings.api_key, Principal(name="clinician-api-key", role="clinician")),
        (settings.read_only_api_key, Principal(name="read-only-api-key", role="viewer")),
    )
    configured = [(key, principal) for key, principal in credentials if key]

    if not configured:
        if settings.is_dev_env:
            return Principal(name="anonymous-dev", role="anonymous-dev")
        raise AuthenticationError("API authentication is not configured")

    for expected, principal in configured:
        if supplied and hmac.compare_digest(supplied, expected):
            return principal
    raise AuthenticationError("Missing or invalid API key")


# Operational / governance data: only the admin role may read it (clinician and viewer get 403 even on GET).
ADMIN_ONLY_PREFIXES = ("/audit", "/usage", "/governance")


def is_admin_like(principal: Principal) -> bool:
    """admin, or the explicit local-development bypass principal."""
    return principal.role in {"admin", "anonymous-dev"}


def authorize(principal: Principal, action: str, method: str = "GET") -> None:
    """Enforce role permissions for an API path and HTTP method."""
    method = method.upper()
    path = action.rstrip("/") or "/"

    # Local development bypass preserves the existing demo workflow. It is never
    # issued by authenticate() when APP_ENV is non-development.
    if principal.role == "anonymous-dev":
        return

    if principal.role == "admin":
        return

    if any(path == prefix or path.startswith(prefix + "/") for prefix in ADMIN_ONLY_PREFIXES):
        raise AuthorizationError("Administrator role required")

    if principal.role == "viewer":
        if method in {"GET", "HEAD"}:
            return
        raise AuthorizationError("Read-only role cannot modify MedAssist data")

    if principal.role == "clinician":
        if method in {"GET", "HEAD"}:
            return
        if method == "POST" and path != "/evidence/ingest":
            return
        raise AuthorizationError("Clinician role is not permitted to perform this action")

    raise AuthorizationError("Role is not permitted to perform this action")


class RateLimiter:
    """Naive per-client sliding window; per-process memory only (not for multi-worker use)."""

    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, client: str) -> None:
        if self.per_minute <= 0:
            return
        now = time.monotonic()
        q = self._hits[client]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= self.per_minute:
            raise RateLimitError("Rate limit exceeded")
        q.append(now)


class AIGateway:
    """Preflight policy for anything that will reach the LLM layer.

    Checks (in order): kill switch, payload size, data-egress policy (real patient data must not go to an
    external model unless explicitly allowed). Prompt redaction happens separately at the LLM boundary.
    """

    def __init__(self, settings: Settings, llm_is_external: Optional[bool] = None) -> None:
        self.settings = settings
        self.max_chars = settings.max_case_payload_chars
        # External = anything that is not the offline mock provider.
        self.llm_is_external = (settings.llm_provider.lower() != "mock") if llm_is_external is None else llm_is_external

    def preflight(self, case_json: str, patient_is_synthetic: Optional[bool] = None) -> None:
        if not self.settings.ai_runs_enabled:
            raise AIDisabledError("AI processing is disabled by policy (AI_RUNS_ENABLED=false)")
        if len(case_json) > self.max_chars:
            raise InputRejectedError(
                f"Case payload too large for AI processing ({len(case_json)} > {self.max_chars} chars)"
            )
        if self.llm_is_external and patient_is_synthetic is False and not self.settings.allow_non_synthetic_data_to_llm:
            raise PolicyViolationError(
                "Non-synthetic patient data may not be sent to an external LLM provider "
                "(ALLOW_NON_SYNTHETIC_DATA_TO_LLM=false)"
            )

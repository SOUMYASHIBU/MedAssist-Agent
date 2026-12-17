"""Who accessed what: audit rows for authenticated API calls and for denied attempts (no PHI, no query strings)."""
import logging
from typing import Optional
from uuid import UUID

from fastapi import Request

from app.core.config import Settings
from app.core.exceptions import MedAssistError, RateLimitError
from app.core.security import Principal, RateLimiter
from app.services.audit_service import AuditService

security_log = logging.getLogger("medassist.security")


def _route(request: Request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", None) or request.url.path  # the TEMPLATE (/clinical-cases/{case_id}), not the raw URL


def _case_id(request: Request) -> Optional[UUID]:
    raw = request.path_params.get("case_id")
    try:
        return UUID(str(raw)) if raw else None
    except ValueError:
        return None


class AccessAuditor:
    """Denied attempts are always logged; they are written to the database only up to a per-client cap so that
    an attacker hammering the API with bad keys cannot also flood the audit table."""

    def __init__(self, audit: AuditService, settings: Settings, denial_throttle: Optional[RateLimiter]) -> None:
        self.audit, self.settings, self.throttle = audit, settings, denial_throttle

    def granted(self, request: Request, principal: Principal) -> None:
        if not self.settings.audit_api_access:
            return
        details = {"method": request.method, "route": _route(request), "role": principal.role}
        if request.path_params.get("patient_id"):
            details["patient_id"] = str(request.path_params["patient_id"])
        self.audit.record("api_access", _case_id(request), actor=principal.name, details=details)

    def denied(self, request: Request, exc: MedAssistError, actor: str = "unauthenticated") -> None:
        client = request.client.host if request.client else "unknown"
        security_log.warning("access denied", extra={"stage": "access_denied", "status": exc.code})
        if not self.settings.audit_api_access or isinstance(exc, RateLimitError):
            return
        if self.throttle is not None:
            try:
                self.throttle.check(client)
            except RateLimitError:
                return  # log-only beyond the cap
        self.audit.record("access_denied", _case_id(request), actor=actor,
                          details={"method": request.method, "route": _route(request), "status": exc.status_code, "code": exc.code, "client": client})

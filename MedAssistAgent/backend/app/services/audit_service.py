import logging
from typing import Any, Optional
from uuid import UUID

from app.core.logging import request_id_var
from app.database.repositories.audit_repo import AuditRepository
from app.schemas.response import AuditRecord

logger = logging.getLogger("medassist.audit")


class AuditService:
    """Single place that writes audit events and agent-run records. Never stores clinical content."""

    def __init__(self, repo: AuditRepository) -> None:
        self.repo = repo

    def _rid(self) -> Optional[str]:
        rid = request_id_var.get()
        return None if rid == "-" else rid

    def record(self, event_type: str, case_id: Optional[UUID], actor: str = "system", details: Optional[dict[str, Any]] = None) -> None:
        try:
            self.repo.add_audit(event_type, actor, details or {}, case_id, self._rid())
        except Exception:  # audit failure must be loud in logs but must not hide the original outcome
            self.repo.rollback()
            logger.exception("audit write failed", extra={"stage": event_type})

    def record_agent_run(self, case_id: UUID, agent: str, status: str, latency_ms: float, error: Optional[str]) -> None:
        try:
            self.repo.add_agent_run(case_id, agent, status, latency_ms, error)
        except Exception:
            self.repo.rollback()
            logger.exception("agent run write failed", extra={"agent": agent})
        self.record("agent_executed", case_id, details={"agent": agent, "status": status, "latency_ms": latency_ms})

    def record_validation(self, case_id: UUID, attempt: int, valid: bool, issues: list[str], warnings: list[str], review: bool) -> None:
        try:
            self.repo.add_validation(case_id, attempt, valid, issues, warnings, review)
        except Exception:
            self.repo.rollback()
            logger.exception("validation write failed")
        self.record("validation_completed", case_id, details={"valid": valid, "issues": len(issues), "warnings": len(warnings), "attempt": attempt})

    def trail(self, case_id: UUID) -> list[AuditRecord]:
        return [AuditRecord(audit_id=r.id, case_id=r.case_id, event_type=r.event_type, actor=r.actor, details=r.details, request_id=r.request_id, created_at=r.created_at) for r in self.repo.list_audit(case_id)]

from typing import Any, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.base import utcnow
from app.database.models import AgentRunRecord, AuditLog, HumanReviewRecord, ValidationRecord
from app.governance.audit_chain import GENESIS_HASH, compute_entry_hash


class AuditRepository:
    """Audit log, agent runs and validation results (append-only records)."""

    def __init__(self, session: Session, chain: bool = True) -> None:
        self.session = session
        self.chain = chain  # tamper-evident hash chain (see governance/audit_chain.py)

    def add_audit(self, event_type: str, actor: str, details: dict[str, Any], case_id: Optional[UUID], request_id: Optional[str]) -> AuditLog:
        if not self.chain:
            rec = AuditLog(event_type=event_type, actor=actor, details=details, case_id=case_id, request_id=request_id)
            self.session.add(rec)
            self.session.commit()
            return rec
        # The unique index on `seq` makes concurrent writers collide instead of forking the chain; the loser retries.
        for attempt in range(5):
            last = self.session.execute(
                select(AuditLog.seq, AuditLog.entry_hash).where(AuditLog.seq.is_not(None)).order_by(AuditLog.seq.desc()).limit(1)
            ).first()
            seq = (last.seq + 1) if last else 1
            prev_hash = last.entry_hash if last else GENESIS_HASH
            created = utcnow()
            rec = AuditLog(
                event_type=event_type, actor=actor, details=details, case_id=case_id, request_id=request_id, created_at=created,
                seq=seq, prev_hash=prev_hash,
                entry_hash=compute_entry_hash(prev_hash, seq, case_id, event_type, actor, details, request_id, created),
            )
            self.session.add(rec)
            try:
                self.session.commit()
                return rec
            except IntegrityError:
                self.session.rollback()
                if attempt == 4:
                    raise
        raise RuntimeError("unreachable")  # pragma: no cover

    def list_audit(self, case_id: UUID) -> list[AuditLog]:
        return list(self.session.scalars(select(AuditLog).where(AuditLog.case_id == case_id).order_by(AuditLog.created_at)))

    def add_agent_run(self, case_id: UUID, agent_name: str, status: str, latency_ms: float, error: Optional[str]) -> None:
        self.session.add(AgentRunRecord(case_id=case_id, agent_name=agent_name, status=status, latency_ms=latency_ms, error=error))
        self.session.commit()

    def list_agent_runs(self, case_id: UUID) -> list[AgentRunRecord]:
        return list(self.session.scalars(select(AgentRunRecord).where(AgentRunRecord.case_id == case_id).order_by(AgentRunRecord.created_at)))

    def add_validation(self, case_id: UUID, attempt: int, valid: bool, issues: list[str], warnings: list[str], requires_review: bool) -> None:
        self.session.add(ValidationRecord(case_id=case_id, attempt=attempt, valid=valid, issues=issues, warnings=warnings, requires_human_review=requires_review))
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()


class ReviewRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, case_id: UUID, reviewer: str, action: str, comments: Optional[str], original: dict[str, Any], modified: Optional[dict[str, Any]]) -> HumanReviewRecord:
        rec = HumanReviewRecord(case_id=case_id, reviewer=reviewer, action=action, comments=comments, original_response=original, modified_response=modified)
        self.session.add(rec)
        self.session.commit()
        return rec

    def list_for_case(self, case_id: UUID) -> list[HumanReviewRecord]:
        return list(self.session.scalars(select(HumanReviewRecord).where(HumanReviewRecord.case_id == case_id).order_by(HumanReviewRecord.created_at)))

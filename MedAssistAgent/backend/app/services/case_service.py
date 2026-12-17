import time
from typing import Any, Callable
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import ConflictError, DatabaseError, NotFoundError
from app.core.logging import case_id_var
from app.database.repositories.case_repo import CaseRepository
from app.schemas.clinical_case import ClinicalCase, ClinicalCaseCreate
from app.schemas.response import CaseOutcome, CaseResultResponse
from app.services.audit_service import AuditService
from app.services.patient_service import PatientService
from app.services.review_service import ReviewService

WorkflowRunner = Callable[[dict[str, Any]], dict[str, Any]]


class CaseService:
    def __init__(self, repo: CaseRepository, patients: PatientService, audit: AuditService, reviews: ReviewService, workflow: WorkflowRunner, timeout_s: float) -> None:
        self.repo, self.patients, self.audit, self.reviews, self.workflow, self.timeout_s = repo, patients, audit, reviews, workflow, timeout_s

    def create_case(self, data: ClinicalCaseCreate) -> ClinicalCase:
        if not self.patients.exists(data.patient_id):
            raise NotFoundError(f"Patient '{data.patient_id}' not found; create the patient first")
        try:
            rec = self.repo.create(data.patient_id, data.model_dump(mode="json"))
        except SQLAlchemyError as exc:
            self.repo.session.rollback()
            raise DatabaseError("Failed to create case") from exc
        self.audit.record("case_created", rec.case_id, details={"patient_id": data.patient_id})
        return self._to_case(rec)

    def get_case(self, case_id: UUID) -> ClinicalCase:
        rec = self.repo.get(case_id)
        if rec is None:
            raise NotFoundError(f"Case '{case_id}' not found")
        return self._to_case(rec)

    @staticmethod
    def _to_case(rec) -> ClinicalCase:
        return ClinicalCase(case_id=rec.case_id, status=rec.status, created_at=rec.created_at, **rec.payload)

    def run_case(self, case_id: UUID) -> CaseResultResponse:
        case = self.get_case(case_id)
        if case.status == "running":
            raise ConflictError("Case is already running")
        if case.status in ("approved", "modified", "rejected"):
            raise ConflictError(f"Case already reviewed (status '{case.status}'); create a new case to re-run")
        case_id_var.set(str(case_id))
        self.repo.update_status(case_id, "running")
        self.audit.record("workflow_started", case_id)
        deadline = time.monotonic() + self.timeout_s
        try:
            final = self.workflow({"case": case, "deadline": deadline})
        except Exception:
            self.repo.session.rollback()
            self.repo.update_status(case_id, "failed")
            self.audit.record("workflow_failed", case_id)
            raise
        outcome: CaseOutcome = final["final_outcome"]
        self.repo.update_status(case_id, outcome.workflow_status, outcome.model_dump(mode="json"))
        self.audit.record("final_response_generated", case_id, details={"workflow_status": outcome.workflow_status})
        return CaseResultResponse(case_id=case_id, case_status=outcome.workflow_status, outcome=outcome)

    def get_result(self, case_id: UUID) -> CaseResultResponse:
        rec = self.repo.get(case_id)
        if rec is None:
            raise NotFoundError(f"Case '{case_id}' not found")
        if not rec.outcome:
            raise ConflictError(f"Case has no result yet (status '{rec.status}'); POST /clinical-cases/{{id}}/run first")
        return CaseResultResponse(case_id=case_id, case_status=rec.status, outcome=CaseOutcome.model_validate(rec.outcome), latest_review=self.reviews.latest(case_id))

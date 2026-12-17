from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import ConflictError, DatabaseError, NotFoundError
from app.database.repositories.audit_repo import ReviewRepository
from app.database.repositories.case_repo import CaseRepository
from app.schemas.response import CaseOutcome, HumanReview, HumanReviewCreate
from app.services.audit_service import AuditService

_STATUS = {"approve": "approved", "modify": "modified", "reject": "rejected"}


def to_review(rec) -> HumanReview:
    return HumanReview(review_id=rec.id, case_id=rec.case_id, reviewer=rec.reviewer, action=rec.action, comments=rec.comments, original_response=rec.original_response, modified_response=rec.modified_response, created_at=rec.created_at)


class ReviewService:
    """Human-in-the-loop decisions. Only outcomes that produced a response can be reviewed."""

    def __init__(self, cases: CaseRepository, reviews: ReviewRepository, audit: AuditService) -> None:
        self.cases, self.reviews, self.audit = cases, reviews, audit


    def submit(self, case_id: UUID, data: HumanReviewCreate) -> HumanReview:
        case = self.cases.get(case_id)
        if case is None:
            raise NotFoundError(f"Case '{case_id}' not found")
        if not case.outcome:
            raise ConflictError("Case has not been run; nothing to review")

        outcome = CaseOutcome.model_validate(case.outcome)

        if outcome.response is None:
            raise ConflictError(
                f"Case outcome is '{outcome.workflow_status}' and has no response to review"
            )

        if case.status != "awaiting_review":
            raise ConflictError(f"Case already reviewed (status '{case.status}')")

        try:
            rec = self.reviews.add(
                case_id,
                data.reviewer,
                data.action,
                data.comments,
                outcome.response.model_dump(mode="json"),
                data.modified_response.model_dump(mode="json")
                if data.modified_response else None,
            )

            new_status = _STATUS[data.action]
            outcome.response.human_review_status = new_status

            # Keep workflow_status as a valid CaseOutcome status.
            self.cases.update_status(
                case_id,
                new_status,
                outcome.model_dump(mode="json"),
)

        except SQLAlchemyError as exc:
            self.reviews.session.rollback()
            raise DatabaseError("Failed to store review") from exc

        self.audit.record(
            "human_review_submitted",
            case_id,
            actor=data.reviewer,
            details={"action": data.action},
        )
        return to_review(rec)


    def list_reviews(self, case_id: UUID) -> list[HumanReview]:
        if self.cases.get(case_id) is None:
            raise NotFoundError(f"Case '{case_id}' not found")
        return [to_review(r) for r in self.reviews.list_for_case(case_id)]

    def latest(self, case_id: UUID):
        recs = self.reviews.list_for_case(case_id)
        return to_review(recs[-1]) if recs else None

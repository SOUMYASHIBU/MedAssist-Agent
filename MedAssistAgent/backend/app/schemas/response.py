from datetime import datetime, timezone
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.evidence import Evidence
from app.schemas.risk import RiskIndicator

DISCLAIMER = (
    "DECISION SUPPORT PROTOTYPE - NOT a medical device. Built on synthetic/demonstration data. "
    "Not an autonomous diagnosis or treatment system. The clinician remains the final decision-maker."
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ClinicalRecommendation(BaseModel):
    """A suggestion FOR CLINICIAN REVIEW. basis=evidence requires evidence_ids."""

    text: str = Field(min_length=1)
    basis: Literal["evidence", "patient_data", "risk_rule"]
    evidence_ids: list[str] = Field(default_factory=list)
    requires_clinician_review: bool = True


class QualityInfo(BaseModel):
    confidence: float
    evidence_count: int
    citation_coverage: float
    top_retrieval_score: float
    validation_passed: bool
    mock_llm: bool


class FinalClinicalResponse(BaseModel):
    case_id: UUID
    case_summary: str
    key_findings: list[str]
    risk_level: Literal["low", "moderate", "high"]
    risk_indicators: list[RiskIndicator]
    evidence: list[Evidence]
    recommendations: list[ClinicalRecommendation]
    uncertainty: list[str]
    quality: QualityInfo
    requires_human_review: bool = True
    human_review_status: Literal["pending", "approved", "modified", "rejected"] = "pending"
    warnings: list[str] = Field(default_factory=list)
    disclaimer: str = DISCLAIMER
    generated_at: datetime = Field(default_factory=_now)


class EscalationNotice(BaseModel):
    reason: str
    issues: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    recommended_action: str = "Manual clinician review required; no automated recommendation is provided."


class CaseOutcome(BaseModel):
    """What a workflow run produces: a response awaiting review, an escalation, or a rejection."""

    case_id: UUID
    workflow_status: Literal["awaiting_review", "escalated", "rejected_input"]
    response: Optional[FinalClinicalResponse] = None
    escalation: Optional[EscalationNotice] = None
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=_now)

    @model_validator(mode="after")
    def _consistent(self) -> "CaseOutcome":
        if self.workflow_status == "awaiting_review" and self.response is None:
            raise ValueError("awaiting_review outcome requires a response")
        return self


class ResponseModification(BaseModel):
    """Clinician edits stored with a 'modify' review. At least one field must be set."""

    case_summary: Optional[str] = None
    key_findings: Optional[list[str]] = None
    recommendations: Optional[list[ClinicalRecommendation]] = None
    clinician_notes: Optional[str] = None

    @model_validator(mode="after")
    def _non_empty(self) -> "ResponseModification":
        if not any(v is not None for v in self.model_dump().values()):
            raise ValueError("modified_response must change at least one field")
        return self


class HumanReviewCreate(BaseModel):
    reviewer: Optional[str] = Field(default=None, max_length=200)  # populated from authenticated principal by the API route
    action: Literal["approve", "modify", "reject"]
    comments: Optional[str] = Field(default=None, max_length=4000)
    modified_response: Optional[ResponseModification] = None

    @model_validator(mode="after")
    def _rules(self) -> "HumanReviewCreate":
        if self.action == "modify" and self.modified_response is None:
            raise ValueError("action 'modify' requires modified_response")
        if self.action != "modify" and self.modified_response is not None:
            raise ValueError("modified_response is only allowed with action 'modify'")
        if self.action == "reject" and not (self.comments and self.comments.strip()):
            raise ValueError("action 'reject' requires comments")
        return self


class HumanReview(BaseModel):
    review_id: UUID
    case_id: UUID
    reviewer: str
    action: str
    comments: Optional[str]
    original_response: dict[str, Any]
    modified_response: Optional[dict[str, Any]]
    created_at: datetime


class AuditRecord(BaseModel):
    audit_id: UUID
    case_id: Optional[UUID]
    event_type: str
    actor: str
    details: dict[str, Any]
    request_id: Optional[str]
    created_at: datetime


class CaseResultResponse(BaseModel):
    case_id: UUID
    case_status: str
    outcome: CaseOutcome
    latest_review: Optional[HumanReview] = None


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Any = None
    request_id: Optional[str] = None


class ErrorResponse(BaseModel):
    error: ErrorBody

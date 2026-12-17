import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, utcnow


class ClinicalCaseRecord(Base):
    __tablename__ = "clinical_cases"

    case_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.patient_id"), index=True)
    payload: Mapped[dict] = mapped_column(JSON)  # the submitted ClinicalCaseCreate
    status: Mapped[str] = mapped_column(String(32), default="created", index=True)
    outcome: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)  # CaseOutcome JSON
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

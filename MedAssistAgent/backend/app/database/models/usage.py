
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, utcnow


class LLMUsageRecord(Base):
    """Stores token consumption and estimated cost for each LLM API attempt."""

    __tablename__ = "llm_usage_records"
    __table_args__ = (Index("ix_llm_usage_records_created_at", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    case_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("clinical_cases.case_id"),
        nullable=True,
        index=True,
    )

    agent_name: Mapped[str] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(150))

    input_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    estimated_cost: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
    )
    currency: Mapped[str] = mapped_column(String(8), default="USD")

    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # True => token counts were reported by the provider; False => ESTIMATED (~4 chars/token)
    usage_available: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )

    status: Mapped[str] = mapped_column(String(16), default="success")  # success | error
    error_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    request_id: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )

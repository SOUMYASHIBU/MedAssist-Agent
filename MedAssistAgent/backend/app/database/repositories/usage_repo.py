from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import case as sql_case
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import ClinicalCaseRecord, LLMUsageRecord


@dataclass
class Totals:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cost: float = 0.0  # sum over calls that HAVE a cost
    calls_without_cost: int = 0  # prices were not configured for these calls -> cost unknown
    estimated_calls: int = 0  # token counts were estimated, not provider-reported
    errors: int = 0


def _totals(row) -> Totals:
    return Totals(
        calls=int(row.calls or 0), input_tokens=int(row.input_tokens or 0), output_tokens=int(row.output_tokens or 0),
        total_tokens=int(row.total_tokens or 0), cost=float(row.cost or 0.0), calls_without_cost=int(row.no_cost or 0),
        estimated_calls=int(row.estimated or 0), errors=int(row.errors or 0),
    )


_AGG = (
    func.count(LLMUsageRecord.id).label("calls"),
    func.coalesce(func.sum(LLMUsageRecord.input_tokens), 0).label("input_tokens"),
    func.coalesce(func.sum(LLMUsageRecord.output_tokens), 0).label("output_tokens"),
    func.coalesce(func.sum(LLMUsageRecord.total_tokens), 0).label("total_tokens"),
    func.coalesce(func.sum(LLMUsageRecord.estimated_cost), 0.0).label("cost"),
    func.coalesce(func.sum(sql_case((LLMUsageRecord.estimated_cost.is_(None), 1), else_=0)), 0).label("no_cost"),
    func.coalesce(func.sum(sql_case((LLMUsageRecord.usage_available.is_(False), 1), else_=0)), 0).label("estimated"),
    func.coalesce(func.sum(sql_case((LLMUsageRecord.status == "error", 1), else_=0)), 0).label("errors"),
)


class UsageRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def case_exists(self, case_id: UUID) -> bool:
        return self.session.get(ClinicalCaseRecord, case_id) is not None

    def add_many(self, records: list[LLMUsageRecord]) -> None:
        self.session.add_all(records)
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()

    def case_totals(self, case_id: UUID) -> Totals:
        return _totals(self.session.execute(select(*_AGG).where(LLMUsageRecord.case_id == case_id)).one())

    def totals_since(self, since: datetime) -> Totals:
        return _totals(self.session.execute(select(*_AGG).where(LLMUsageRecord.created_at >= since)).one())

    def grouped_since(self, since: datetime, column) -> list[tuple[str, Totals]]:
        rows = self.session.execute(select(column.label("key"), *_AGG).where(LLMUsageRecord.created_at >= since).group_by(column).order_by(column)).all()
        return [(str(r.key), _totals(r)) for r in rows]

    def by_day_since(self, since: datetime) -> list[tuple[str, Totals]]:
        return self.grouped_since(since, func.date(LLMUsageRecord.created_at))

    def by_agent_for_case(self, case_id: UUID) -> list[tuple[str, Totals]]:
        rows = self.session.execute(select(LLMUsageRecord.agent_name.label("key"), *_AGG).where(LLMUsageRecord.case_id == case_id)
                                    .group_by(LLMUsageRecord.agent_name).order_by(LLMUsageRecord.agent_name)).all()
        return [(str(r.key), _totals(r)) for r in rows]

    def list_for_case(self, case_id: UUID, limit: int = 200) -> list[LLMUsageRecord]:
        return list(self.session.scalars(select(LLMUsageRecord).where(LLMUsageRecord.case_id == case_id).order_by(LLMUsageRecord.created_at).limit(limit)))

    def top_cases_since(self, since: datetime, limit: int = 5) -> list[tuple[Optional[UUID], Totals]]:
        rows = self.session.execute(
            select(LLMUsageRecord.case_id.label("key"), *_AGG).where(LLMUsageRecord.created_at >= since)
            .group_by(LLMUsageRecord.case_id).order_by(func.sum(LLMUsageRecord.total_tokens).desc()).limit(limit)
        ).all()
        return [(r.key, _totals(r)) for r in rows]

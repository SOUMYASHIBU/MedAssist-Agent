"""Cost analysis + budget enforcement. Implements the LLMCallObserver protocol used by InstrumentedLLMProvider.

Attribution comes from context variables: `case_id_var` (set in CaseService.run_case) and `agent_var`
(set by the workflow node wrapper), so no agent code needed to change.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.core.exceptions import BudgetExceededError, NotFoundError
from app.core.logging import agent_var, case_id_var
from app.costing.pricing import PricingTable
from app.database.models import LLMUsageRecord
from app.database.repositories.usage_repo import Totals, UsageRepository
from app.llm.instrumented import LLMCallRecord
from app.schemas.usage import BudgetLimit, BudgetStatus, CaseUsageReport, UsageCall, UsageGroup, UsageSummary, UsageTotals
from app.services.audit_service import AuditService

logger = logging.getLogger("medassist.usage")


def _utc_day_start() -> datetime:
    return datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def _current_case_id() -> Optional[UUID]:
    raw = case_id_var.get()
    try:
        return UUID(raw) if raw and raw != "-" else None
    except ValueError:
        return None


class UsageService:
    def __init__(self, repo: UsageRepository, audit: AuditService, settings: Settings, pricing: PricingTable) -> None:
        self.repo, self.audit, self.settings, self.pricing = repo, audit, settings, pricing

    # ------------------------------------------------------------------ observer (called around each LLM call)
    def before_call(self) -> None:
        s, case_id = self.settings, _current_case_id()
        if case_id and (s.budget_max_calls_per_case or s.budget_max_tokens_per_case):
            t = self.repo.case_totals(case_id)
            if s.budget_max_calls_per_case and t.calls >= s.budget_max_calls_per_case:
                self._block(case_id, "per_case", "calls", s.budget_max_calls_per_case, t.calls)
            if s.budget_max_tokens_per_case and t.total_tokens >= s.budget_max_tokens_per_case:
                self._block(case_id, "per_case", "tokens", s.budget_max_tokens_per_case, t.total_tokens)
        if s.budget_daily_tokens or (s.budget_daily_cost and self.pricing.configured):
            d = self.repo.totals_since(_utc_day_start())
            if s.budget_daily_tokens and d.total_tokens >= s.budget_daily_tokens:
                self._block(case_id, "daily", "tokens", s.budget_daily_tokens, d.total_tokens)
            if s.budget_daily_cost and self.pricing.configured and d.cost >= s.budget_daily_cost:
                self._block(case_id, "daily", "cost", s.budget_daily_cost, d.cost)

    def _block(self, case_id: Optional[UUID], scope: str, metric: str, limit: float, used: float) -> None:
        details = {"scope": scope, "metric": metric, "limit": limit, "used": used, "agent": agent_var.get()}
        self.audit.record("llm_budget_blocked", case_id, details=details)
        logger.warning("llm call blocked by budget", extra={"stage": "budget", "status": f"{scope}:{metric}"})
        raise BudgetExceededError(f"LLM budget exceeded ({scope} {metric}: used {used} of {limit})", details)

    def after_call(self, records: list[LLMCallRecord]) -> None:
        case_id, agent = _current_case_id(), agent_var.get()
        rows = [
            LLMUsageRecord(
                case_id=case_id, agent_name=agent if agent != "-" else "unattributed", provider=r.provider, model=r.model,
                input_tokens=r.input_tokens, output_tokens=r.output_tokens, total_tokens=r.total_tokens,
                estimated_cost=self.pricing.estimate(r.input_tokens, r.output_tokens), currency=self.pricing.currency,
                latency_ms=r.latency_ms, usage_available=r.usage_available, request_id=self._rid(), status=r.status, error_type=r.error_type,
            )
            for r in records
        ]
        try:
            self.repo.add_many(rows)
        except SQLAlchemyError:
            self.repo.rollback()
            logger.exception("usage write failed")
        redactions: dict[str, int] = {}
        for r in records:
            for kind, n in r.redactions.items():
                redactions[kind] = redactions.get(kind, 0) + n
        if redactions:  # counts only - never the redacted content
            self.audit.record("llm_prompt_redacted", case_id, details={"agent": agent, "redactions": redactions})

    @staticmethod
    def _rid() -> Optional[str]:
        from app.core.logging import request_id_var
        rid = request_id_var.get()
        return None if rid == "-" else rid

    # ------------------------------------------------------------------ reporting
    def _totals(self, t: Totals) -> UsageTotals:
        return UsageTotals(calls=t.calls, input_tokens=t.input_tokens, output_tokens=t.output_tokens, total_tokens=t.total_tokens,
                           estimated_cost=round(t.cost, 8), currency=self.pricing.currency, cost_complete=t.calls_without_cost == 0,
                           calls_without_cost=t.calls_without_cost, estimated_token_calls=t.estimated_calls, error_calls=t.errors)

    def _group(self, key: str, t: Totals) -> UsageGroup:
        return UsageGroup(key=key, **self._totals(t).model_dump())

    def summary(self, days: int = 7) -> UsageSummary:
        since = datetime.now(timezone.utc) - timedelta(days=days)
        total = self.repo.totals_since(since)
        note = ""
        if not self.pricing.configured:
            note = "Pricing is not configured (LLM_INPUT_PRICE_PER_1M / LLM_OUTPUT_PRICE_PER_1M): token counts are valid, costs are unknown."
        elif total.estimated_calls:
            note = "Some calls have ESTIMATED token counts (provider returned no usage, e.g. the mock provider); their costs are estimates."
        return UsageSummary(
            window_days=days, since=since, pricing_configured=self.pricing.configured, totals=self._totals(total),
            by_agent=[self._group(k, t) for k, t in self.repo.grouped_since(since, LLMUsageRecord.agent_name)],
            by_model=[self._group(k, t) for k, t in self.repo.grouped_since(since, LLMUsageRecord.model)],
            by_day=[self._group(k, t) for k, t in self.repo.by_day_since(since)],
            top_cases=[self._group(str(k) if k else "unattributed", t) for k, t in self.repo.top_cases_since(since)],
            note=note,
        )

    def case_report(self, case_id: UUID) -> CaseUsageReport:
        if not self.repo.case_exists(case_id):
            raise NotFoundError(f"Case '{case_id}' not found")
        calls = [UsageCall(created_at=r.created_at, agent=r.agent_name, provider=r.provider, model=r.model, input_tokens=r.input_tokens,
                           output_tokens=r.output_tokens, total_tokens=r.total_tokens, estimated_cost=r.estimated_cost, currency=r.currency,
                           latency_ms=r.latency_ms, status=r.status, error_type=r.error_type,
                           usage_source="provider" if r.usage_available else "estimated") for r in self.repo.list_for_case(case_id)]
        return CaseUsageReport(case_id=case_id, pricing_configured=self.pricing.configured, totals=self._totals(self.repo.case_totals(case_id)),
                               by_agent=[self._group(k, t) for k, t in self.repo.by_agent_for_case(case_id)], calls=calls)

    def budget_status(self) -> BudgetStatus:
        s = self.settings
        day = self.repo.totals_since(_utc_day_start())
        limits: list[BudgetLimit] = []

        def add(scope: str, metric: str, limit: float, used: Optional[float]) -> None:
            if limit:
                limits.append(BudgetLimit(scope=scope, metric=metric, limit=limit, used=used,
                                          remaining=None if used is None else max(0.0, round(limit - used, 8)),
                                          exceeded=used is not None and used >= limit))

        add("daily", "tokens", s.budget_daily_tokens, day.total_tokens)
        add("daily", "cost", s.budget_daily_cost, round(day.cost, 8) if self.pricing.configured else None)
        add("per_case", "calls", s.budget_max_calls_per_case, None)   # per-case limits are checked per run, not aggregated
        add("per_case", "tokens", s.budget_max_tokens_per_case, None)
        note = "" if limits else "No budgets configured (BUDGET_* settings are 0 = unlimited)."
        if s.budget_daily_cost and not self.pricing.configured:
            note = "BUDGET_DAILY_COST is set but pricing is not configured, so the cost limit cannot be enforced."
        return BudgetStatus(day_utc=_utc_day_start().date().isoformat(), pricing_configured=self.pricing.configured, currency=self.pricing.currency, limits=limits, note=note)

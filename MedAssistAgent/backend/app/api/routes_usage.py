from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.security import Principal
from app.dependencies import Services, get_services, require_admin
from app.schemas.usage import BudgetStatus, CaseUsageReport, UsageSummary

router = APIRouter(prefix="/usage", tags=["cost analysis"])


@router.get("/summary", response_model=UsageSummary)
def usage_summary(days: int = Query(7, ge=1, le=90), svc: Services = Depends(get_services), _: Principal = Depends(require_admin)):
    """Tokens and estimated cost for the last N days, grouped by agent, model, day and top cases. Admin only."""
    return svc.usage.summary(days)


@router.get("/budget", response_model=BudgetStatus)
def usage_budget(svc: Services = Depends(get_services), _: Principal = Depends(require_admin)):
    """Today's (UTC) consumption against the configured daily budgets. Admin only."""
    return svc.usage.budget_status()


@router.get("/cases/{case_id}", response_model=CaseUsageReport)
def case_usage(case_id: UUID, svc: Services = Depends(get_services), _: Principal = Depends(require_admin)):
    """Per-case cost report: totals, per-agent breakdown and every LLM call. Admin only."""
    return svc.usage.case_report(case_id)

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class UsageTotals(BaseModel):
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost: float = 0.0  # sum over calls whose cost is known
    currency: str = "USD"
    cost_complete: bool = True  # False => some calls have unknown cost (prices not configured)
    calls_without_cost: int = 0
    estimated_token_calls: int = 0  # calls whose token counts are estimates, not provider-reported
    error_calls: int = 0


class UsageGroup(UsageTotals):
    key: str


class UsageSummary(BaseModel):
    window_days: int
    since: datetime
    pricing_configured: bool
    totals: UsageTotals
    by_agent: list[UsageGroup] = Field(default_factory=list)
    by_model: list[UsageGroup] = Field(default_factory=list)
    by_day: list[UsageGroup] = Field(default_factory=list)
    top_cases: list[UsageGroup] = Field(default_factory=list)
    note: str = ""


class UsageCall(BaseModel):
    created_at: datetime
    agent: str
    provider: str
    model: str
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    estimated_cost: Optional[float] = None
    currency: str = "USD"
    latency_ms: Optional[float] = None
    status: str = "success"
    error_type: Optional[str] = None
    usage_source: str = "estimated"  # provider | estimated


class CaseUsageReport(BaseModel):
    case_id: UUID
    pricing_configured: bool
    totals: UsageTotals
    by_agent: list[UsageGroup] = Field(default_factory=list)
    calls: list[UsageCall] = Field(default_factory=list)


class BudgetLimit(BaseModel):
    scope: str  # daily | per_case
    metric: str  # tokens | cost | calls
    limit: float
    used: Optional[float] = None
    remaining: Optional[float] = None
    exceeded: bool = False


class BudgetStatus(BaseModel):
    day_utc: str
    pricing_configured: bool
    currency: str
    limits: list[BudgetLimit] = Field(default_factory=list)
    note: str = ""

import pytest

from app.core.exceptions import BudgetExceededError, LLMError, PolicyViolationError
from app.costing.pricing import PricingTable
from app.core.config import Settings
from app.dependencies import build_services
from app.governance.redaction import build_sanitizer
from app.llm.instrumented import AttemptUsage, InstrumentedLLMProvider, report_attempt
from app.llm.mock_provider import MockLLMProvider
from app.schemas.clinical_case import ClinicalCaseCreate


class Obs:
    def __init__(self):
        self.records, self.before = [], 0

    def before_call(self):
        self.before += 1

    def after_call(self, records):
        self.records += records


class Reporting(MockLLMProvider):
    """Behaves like a real provider: reports provider usage, 2 attempts for one logical call."""
    def generate(self, prompt, system=None):
        report_attempt(AttemptUsage(10, False, 100, 0, 100))
        report_attempt(AttemptUsage(20, True, 120, 30, 150))
        return "ok"


def test_pricing_math_and_unconfigured():
    assert PricingTable().estimate(1000, 1000) is None
    assert PricingTable(1.0, 2.0).estimate(1_000_000, 500_000) == 2.0


def test_provider_reported_usage_counts_each_attempt():
    o = Obs()
    InstrumentedLLMProvider(Reporting(), o).generate("hi")
    assert [(r.input_tokens, r.output_tokens, r.usage_available, r.status) for r in o.records] == [(100, 0, True, "error"), (120, 30, True, "success")]


def test_estimates_when_provider_reports_nothing():
    o = Obs()
    InstrumentedLLMProvider(MockLLMProvider(), o).generate('<<<INPUT_JSON\n{"task":"search_query","base_query":"abc"}\nINPUT_JSON>>>')
    r = o.records[0]
    assert not r.usage_available and r.input_tokens > 0 and r.output_tokens > 0 and r.status == "success"


def test_error_is_recorded_and_reraised():
    class Boom(MockLLMProvider):
        def generate(self, *a, **k):
            raise LLMError("down")
    o = Obs()
    with pytest.raises(LLMError):
        InstrumentedLLMProvider(Boom(), o).generate("x")
    assert o.records[0].status == "error" and o.records[0].error_type == "LLMError"


def test_prompt_is_redacted_before_reaching_provider():
    seen = {}

    class Spy(MockLLMProvider):
        def generate(self, prompt, system=None):
            seen["p"] = prompt
            return "ok"
    o = Obs()
    InstrumentedLLMProvider(Spy(), o, build_sanitizer(Settings(_env_file=None))).generate("mail me at a@b.org")
    assert "a@b.org" not in seen["p"] and o.records[0].redactions == {"email": 1}


def test_block_mode_stops_call_entirely():
    called = {"n": 0}

    class Spy(MockLLMProvider):
        def generate(self, prompt, system=None):
            called["n"] += 1
            return "ok"
    o = Obs()
    with pytest.raises(PolicyViolationError):
        InstrumentedLLMProvider(Spy(), o, build_sanitizer(Settings(_env_file=None, phi_redaction_mode="block"))).generate("a@b.org")
    assert called["n"] == 0 and o.before == 0 and not o.records


def _run(resources, session, settings, payload):
    resources.settings = settings
    svc = build_services(session, resources)
    case = svc.cases.create_case(ClinicalCaseCreate(**payload))
    return svc, case, svc.cases.run_case(case.case_id)


def test_usage_is_attributed_per_agent_and_costed(seeded, resources, session, settings, sample_cases):
    s = settings.model_copy(update={"llm_input_price_per_1m": 1.0, "llm_output_price_per_1m": 2.0})
    svc, case, result = _run(resources, session, s, sample_cases["case_p001_glycemic"])
    assert result.outcome.workflow_status == "awaiting_review"
    rep = svc.usage.case_report(case.case_id)
    assert {c.agent for c in rep.calls} == {"research_agent", "reasoning_agent", "communication_agent"}
    assert rep.totals.calls == len(rep.calls) == 3
    assert rep.totals.estimated_cost == pytest.approx(sum(c.estimated_cost for c in rep.calls))
    assert rep.totals.estimated_cost > 0 and rep.totals.estimated_token_calls == 3


def test_costs_unknown_without_pricing(seeded, resources, session, settings, sample_cases):
    svc, case, _ = _run(resources, session, settings, sample_cases["case_p001_glycemic"])
    t = svc.usage.case_report(case.case_id).totals
    assert t.total_tokens > 0 and t.calls_without_cost == 3 and not t.cost_complete


def test_per_case_call_budget_escalates_cleanly(seeded, resources, session, settings, sample_cases):
    s = settings.model_copy(update={"budget_max_calls_per_case": 1})
    svc, case, result = _run(resources, session, s, sample_cases["case_p001_glycemic"])
    assert result.outcome.workflow_status == "escalated"
    assert any("budget" in e.lower() for e in result.outcome.errors)
    assert svc.usage.case_report(case.case_id).totals.calls == 1
    assert "llm_budget_blocked" in [a.event_type for a in svc.audit.trail(case.case_id)]


def test_daily_token_budget_blocks_next_case(seeded, resources, session, settings, sample_cases):
    s = settings.model_copy(update={"budget_daily_tokens": 50})
    _run(resources, session, s, sample_cases["case_p001_glycemic"])
    svc, case, result = _run(resources, session, s, sample_cases["case_p002_anticoag"])
    assert result.outcome.workflow_status == "escalated"
    assert svc.usage.case_report(case.case_id).totals.calls == 0
    assert svc.usage.budget_status().limits[0].exceeded


def test_unit_budget_error_type():
    assert BudgetExceededError("x").status_code == 429


def test_openai_compatible_reports_exact_usage_and_sends_token_cap():
    import httpx
    from pydantic import BaseModel
    from app.llm.openai_compatible import OpenAICompatibleProvider

    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(__import__("json").loads(request.content))
        n = len(sent)
        content = "not json" if n == 1 else '{"a": 1}'  # first attempt malformed -> provider retries once
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                         "usage": {"prompt_tokens": 100 * n, "completion_tokens": 10 * n, "total_tokens": 110 * n}})

    class Out(BaseModel):
        a: int

    inner = OpenAICompatibleProvider("http://x/v1", "k", "model-x", client=httpx.Client(transport=httpx.MockTransport(handler)),
                                     max_output_tokens=256, max_tokens_param="max_completion_tokens")
    o = Obs()
    assert InstrumentedLLMProvider(inner, o).generate_structured("p", Out).a == 1
    assert [(r.input_tokens, r.output_tokens, r.total_tokens, r.usage_available) for r in o.records] == [(100, 10, 110, True), (200, 20, 220, True)]
    assert all(b["max_completion_tokens"] == 256 and "max_tokens" not in b for b in sent)
    assert o.records[0].model == "model-x"


def test_http_failure_is_recorded_as_error_attempt():
    import httpx
    from app.llm.openai_compatible import OpenAICompatibleProvider
    inner = OpenAICompatibleProvider("http://x/v1", "k", "m", client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    o = Obs()
    with pytest.raises(LLMError):
        InstrumentedLLMProvider(inner, o).generate("p")
    assert o.records[0].status == "error" and o.records[0].error_type == "LLMError"

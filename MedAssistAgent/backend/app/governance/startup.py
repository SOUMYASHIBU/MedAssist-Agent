"""Fail-closed configuration checks, run at application start (and reused by GET /governance/status)."""
from dataclasses import dataclass

from app.core.config import Settings


@dataclass(frozen=True)
class Finding:
    severity: str  # error | warning
    code: str
    message: str


def validate_settings(s: Settings) -> list[Finding]:
    f: list[Finding] = []
    provider = s.llm_provider.lower()
    external = provider != "mock"

    keys = {"API_KEY": s.api_key, "ADMIN_API_KEY": s.admin_api_key, "READ_ONLY_API_KEY": s.read_only_api_key}
    configured = {name: value for name, value in keys.items() if value}

    # The same value for two roles silently grants the HIGHER role to the lower one (admin is matched first).
    seen: dict[str, str] = {}
    for name, value in configured.items():
        if value in seen:
            f.append(Finding("error", "duplicate_api_key", f"{name} and {seen[value]} have the same value; roles would be indistinguishable."))
        seen[value] = name

    if s.is_dev_env:
        if not configured:
            f.append(Finding("warning", "dev_auth_bypass", "No API keys configured: every request is treated as 'anonymous-dev' (local development only)."
                             + (" A real LLM provider is configured - set API keys." if external else "")))
    else:
        if not s.api_key:
            f.append(Finding("error", "missing_api_key", f"API_KEY (clinician) is required when APP_ENV='{s.app_env}'."))
        if not s.admin_api_key:
            f.append(Finding("error", "missing_admin_api_key", f"ADMIN_API_KEY is required when APP_ENV='{s.app_env}'."))
        for name, value in configured.items():
            if len(value) < 24:
                f.append(Finding("error", "weak_api_key", f"{name} is shorter than 24 characters."))
        if s.rate_limit_per_minute <= 0:
            f.append(Finding("warning", "rate_limit_disabled", "RATE_LIMIT_PER_MINUTE is 0 (no request throttling)."))
        if external and s.run_rate_limit_per_minute <= 0:
            f.append(Finding("warning", "run_rate_limit_disabled", "RUN_RATE_LIMIT_PER_MINUTE is 0: nothing throttles LLM-spending runs per user."))
        if s.docs_enabled:
            f.append(Finding("warning", "api_docs_exposed", "ENABLE_API_DOCS=true exposes /docs and /openapi.json outside development."))

    mode = s.phi_redaction_mode.lower()
    if mode not in {"off", "redact", "block"}:
        f.append(Finding("error", "invalid_redaction_mode", "PHI_REDACTION_MODE must be off, redact or block."))
    elif mode == "off" and external:
        f.append(Finding("error" if not s.is_dev_env else "warning", "redaction_off", "PHI_REDACTION_MODE=off while an external LLM provider is configured."))

    allowed = s.allowed_models()
    if allowed and external and s.llm_model not in allowed:
        f.append(Finding("error", "model_not_allowed", f"LLM_MODEL '{s.llm_model}' is not in ALLOWED_LLM_MODELS."))

    if external and s.allow_non_synthetic_data_to_llm:
        f.append(Finding("warning", "non_synthetic_to_llm_allowed", "Non-synthetic patient data may be sent to the external LLM provider; confirm contractual/regulatory approval."))
    if external and not (s.llm_input_price_per_1m > 0 or s.llm_output_price_per_1m > 0):
        f.append(Finding("warning", "pricing_not_configured", "LLM prices are not configured: token usage is tracked but costs are reported as unknown."))
    if s.budget_daily_cost and not (s.llm_input_price_per_1m > 0 or s.llm_output_price_per_1m > 0):
        f.append(Finding("warning", "cost_budget_without_pricing", "BUDGET_DAILY_COST is set but prices are not configured; the cost limit cannot be enforced (token limits still work)."))
    if not s.audit_hash_chain:
        f.append(Finding("warning", "audit_chain_off", "AUDIT_HASH_CHAIN=false: audit rows are not tamper-evident."))
    return f

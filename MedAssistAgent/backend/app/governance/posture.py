"""Security/governance posture snapshot for GET /governance/status. Never includes secret values."""
from typing import Any

from app.core.config import Settings
from app.governance.startup import validate_settings


def build_posture(s: Settings, llm_name: str, llm_is_mock: bool) -> dict[str, Any]:
    roles = [role for role, key in (("clinician", s.api_key), ("admin", s.admin_api_key), ("viewer", s.read_only_api_key)) if key]
    return {
        "environment": {"app_env": s.app_env, "is_dev_env": s.is_dev_env, "api_docs_exposed": s.docs_enabled},
        "authentication": {
            "roles_with_keys": roles,
            "anonymous_dev_bypass_active": not roles and s.is_dev_env,
            "rate_limit_per_minute": s.rate_limit_per_minute,
            "run_rate_limit_per_minute": s.run_rate_limit_per_minute,
        },
        "llm": {
            "provider": llm_name, "is_mock": llm_is_mock, "model": s.llm_model or None,
            "allowed_models": sorted(s.allowed_models()) or None,
            "max_output_tokens": s.llm_max_output_tokens or None,
            "ai_runs_enabled": s.ai_runs_enabled,
        },
        "data_governance": {
            "phi_redaction_mode": s.phi_redaction_mode,
            "allow_non_synthetic_data_to_llm": s.allow_non_synthetic_data_to_llm,
            "max_request_body_bytes": s.max_request_body_bytes or None,
            "max_case_payload_chars": s.max_case_payload_chars,
        },
        "audit": {"api_access_audited": s.audit_api_access, "hash_chain_enabled": s.audit_hash_chain},
        "cost": {
            "pricing_configured": s.llm_input_price_per_1m > 0 or s.llm_output_price_per_1m > 0,
            "currency": s.llm_price_currency,
            "budgets": {
                "per_case_calls": s.budget_max_calls_per_case or None, "per_case_tokens": s.budget_max_tokens_per_case or None,
                "daily_tokens": s.budget_daily_tokens or None, "daily_cost": s.budget_daily_cost or None,
            },
        },
        "findings": [{"severity": x.severity, "code": x.code, "message": x.message} for x in validate_settings(s)],
    }

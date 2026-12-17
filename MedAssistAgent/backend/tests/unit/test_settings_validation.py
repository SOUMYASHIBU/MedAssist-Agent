from app.core.config import Settings
from app.governance.startup import validate_settings

K = "k" * 24


def codes(**kw):
    return {(f.severity, f.code) for f in validate_settings(Settings(_env_file=None, **kw))}


def test_dev_defaults_only_warn():
    assert all(sev == "warning" for sev, _ in codes(app_env="local"))


def test_production_requires_strong_distinct_keys():
    assert ("error", "missing_api_key") in codes(app_env="production")
    assert ("error", "weak_api_key") in codes(app_env="production", api_key="short", admin_api_key=K)
    assert ("error", "duplicate_api_key") in codes(app_env="production", api_key=K, admin_api_key=K)
    assert not [c for c in codes(app_env="production", api_key=K, admin_api_key="a" * 24) if c[0] == "error"]


def test_duplicate_keys_error_even_in_dev():
    assert ("error", "duplicate_api_key") in codes(app_env="local", api_key="x", read_only_api_key="x")


def test_model_allowlist_and_redaction_mode():
    assert ("error", "model_not_allowed") in codes(llm_provider="groq", llm_model="m1", allowed_llm_models="m2,m3")
    assert ("error", "invalid_redaction_mode") in codes(phi_redaction_mode="maybe")
    assert ("error", "redaction_off") in codes(app_env="production", llm_provider="groq", phi_redaction_mode="off", api_key=K, admin_api_key="a" * 24)

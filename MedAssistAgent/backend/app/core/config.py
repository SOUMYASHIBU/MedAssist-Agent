"""Application settings, loaded from environment variables / .env (no secrets in code)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[3]

# Environments in which the anonymous-dev bypass and open API docs are tolerated.
DEV_ENVS = frozenset({"local", "development", "dev", "test"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_env: str = "local"
    debug: bool = False
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg2://medassist:medassist@localhost:5432/medassist"
    auto_create_tables: bool = False  # dev/test convenience; use Alembic otherwise

    # LLM layer (mock needs no key)
    llm_provider: str = "mock"  # mock | groq | openai_compatible
    llm_model: str = ""
    llm_base_url: str = ""  # only for openai_compatible (or to override Groq's default)
    llm_timeout_seconds: float = 30.0
    groq_api_key: str = ""
    openai_api_key: str = ""

    # Retrieval
    vector_store: str = "database"  # database (brute-force fallback) | pgvector
    embedding_model: str = "hashing"  # only "hashing" is implemented
    embedding_dim: int = 1024
    retrieval_top_k: int = 5
    retrieval_min_score: float = 0.12
    data_dir: Path = _REPO_ROOT / "data"

    # Workflow policy
    confidence_threshold: float = 0.35
    max_regenerations: int = 1
    workflow_timeout_seconds: float = 120.0
    max_case_payload_chars: int = 20000

    # API keys map to fixed roles. Keep empty only for local development.
    api_key: str = ""  # clinician key (legacy setting retained for compatibility)
    admin_api_key: str = ""
    read_only_api_key: str = ""
    rate_limit_per_minute: int = 0  # 0 => disabled
    run_rate_limit_per_minute: int = 0  # stricter per-principal limit for POST .../run (LLM spend); 0 => disabled

    # ---- Cost analysis (prices are CONFIGURATION: copy them from your provider's current price list) ----
    llm_input_price_per_1m: float = 0.0   # currency units per 1M input tokens; 0 => pricing not configured
    llm_output_price_per_1m: float = 0.0  # currency units per 1M output tokens
    llm_price_currency: str = "USD"
    llm_max_output_tokens: int = 0        # per-call output cap sent to the provider; 0 => provider default
    llm_max_tokens_param: str = "max_tokens"  # some providers/models require "max_completion_tokens"
    budget_max_calls_per_case: int = 0    # 0 => unlimited
    budget_max_tokens_per_case: int = 0
    budget_daily_tokens: int = 0          # UTC day, whole service
    budget_daily_cost: float = 0.0        # UTC day, whole service, in llm_price_currency

    # ---- Governance & security ----
    ai_runs_enabled: bool = True          # kill switch: false blocks every AI workflow run
    phi_redaction_mode: str = "redact"    # off | redact | block  (applied to every prompt leaving for the LLM)
    allow_non_synthetic_data_to_llm: bool = False  # keep false unless the provider is contractually approved
    allowed_llm_models: str = ""          # comma-separated allow-list; empty => no restriction
    audit_api_access: bool = True         # write an audit row for every authenticated API call + denied attempts
    audit_hash_chain: bool = True         # tamper-evident (hash-chained) audit log
    max_request_body_bytes: int = 1_000_000  # 0 => unlimited
    enable_api_docs: bool = False         # /docs, /redoc, /openapi.json: always on in dev envs, off elsewhere unless true

    @property
    def is_dev_env(self) -> bool:
        return self.app_env.lower() in DEV_ENVS

    @property
    def docs_enabled(self) -> bool:
        return self.is_dev_env or self.enable_api_docs

    def allowed_models(self) -> set[str]:
        return {m.strip() for m in self.allowed_llm_models.split(",") if m.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()

from app.core.config import Settings
from app.core.exceptions import ConfigurationError
from app.llm.base import LLMProvider
from app.llm.groq_provider import GroqProvider
from app.llm.mock_provider import MockLLMProvider
from app.llm.openai_compatible import OpenAICompatibleProvider


def build_llm_provider(settings: Settings) -> LLMProvider:
    provider = settings.llm_provider.lower()
    if provider == "mock":
        return MockLLMProvider()
    if provider == "groq":
        return GroqProvider(settings.groq_api_key, settings.llm_model, settings.llm_base_url, settings.llm_timeout_seconds,
                            max_output_tokens=settings.llm_max_output_tokens, max_tokens_param=settings.llm_max_tokens_param)
    if provider == "openai_compatible":
        return OpenAICompatibleProvider(settings.llm_base_url, settings.openai_api_key, settings.llm_model, settings.llm_timeout_seconds,
                                        max_output_tokens=settings.llm_max_output_tokens, max_tokens_param=settings.llm_max_tokens_param)
    raise ConfigurationError(f"Unknown LLM_PROVIDER '{settings.llm_provider}' (use mock|groq|openai_compatible)")

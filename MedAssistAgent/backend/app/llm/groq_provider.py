"""Groq via its OpenAI-compatible endpoint. Isolated here; swap by changing LLM_PROVIDER."""
from app.llm.openai_compatible import OpenAICompatibleProvider

GROQ_DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"  # verify in Groq docs


class GroqProvider(OpenAICompatibleProvider):
    name = "groq"

    def __init__(self, api_key: str, model: str, base_url: str = "", timeout: float = 30.0,
                 max_output_tokens: int = 0, max_tokens_param: str = "max_tokens") -> None:
        super().__init__(base_url or GROQ_DEFAULT_BASE_URL, api_key, model, timeout,
                         max_output_tokens=max_output_tokens, max_tokens_param=max_tokens_param)

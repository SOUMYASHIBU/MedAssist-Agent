"""Provider for any server exposing the OpenAI-style POST {base_url}/chat/completions API.

VERIFY against your provider's docs before production: base URL, model names,
`response_format` support. Model name is configuration, never hard-coded.
"""
import time
from typing import Optional

import httpx

from app.core.exceptions import LLMError
from app.llm.base import LLMProvider, T, parse_json_object
from app.llm.instrumented import AttemptUsage, report_attempt


def _as_int(value) -> Optional[int]:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class OpenAICompatibleProvider(LLMProvider):
    name = "openai_compatible"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 30.0, client: Optional[httpx.Client] = None,
                 max_output_tokens: int = 0, max_tokens_param: str = "max_tokens") -> None:
        if not (base_url and api_key and model):
            raise LLMError("base_url, api_key and model are required for this provider")
        self.max_output_tokens = max_output_tokens  # 0 => provider default (cost/runaway control when > 0)
        self.max_tokens_param = max_tokens_param  # VERIFY in your provider's docs ("max_tokens" vs "max_completion_tokens")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self._client = client or httpx.Client(timeout=timeout)

    def _chat(self, messages: list[dict], json_mode: bool) -> str:
        body: dict = {"model": self.model, "messages": messages, "temperature": 0}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if self.max_output_tokens > 0:
            body[self.max_tokens_param] = self.max_output_tokens
        started = time.perf_counter()
        usage: dict = {}
        ok = False
        try:
            resp = self._client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage") or {}  # captured before parsing: tokens are billed even if the content is unusable
            content = data["choices"][0]["message"]["content"]
            ok = True
            return content
        except httpx.TimeoutException as exc:
            raise LLMError("LLM request timed out") from exc
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError, AttributeError) as exc:
            raise LLMError(f"LLM request failed: {type(exc).__name__}") from exc
        finally:  # one AttemptUsage per API attempt (cost metering reads these; no content is recorded)
            report_attempt(AttemptUsage(
                latency_ms=(time.perf_counter() - started) * 1000, ok=ok,
                input_tokens=_as_int(usage.get("prompt_tokens")), output_tokens=_as_int(usage.get("completion_tokens")),
                total_tokens=_as_int(usage.get("total_tokens")),
            ))

    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        return self._chat(messages, json_mode=False)

    def generate_structured(self, prompt: str, schema: type[T], system: Optional[str] = None) -> T:
        sys_text = ((system + "\n\n") if system else "") + self.schema_instruction(schema)
        messages = [{"role": "system", "content": sys_text}, {"role": "user", "content": prompt}]
        last_error: Optional[LLMError] = None
        for _ in range(2):  # one retry on malformed output
            try:
                return self.validate_into(schema, parse_json_object(self._chat(messages, json_mode=True)))
            except LLMError as exc:
                last_error = exc
        assert last_error is not None
        raise last_error

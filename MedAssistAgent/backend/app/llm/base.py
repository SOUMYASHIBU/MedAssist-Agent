"""LLM provider interface. The rest of the app depends ONLY on this module."""
import json
import re
from abc import ABC, abstractmethod
from typing import Any, Optional, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.exceptions import LLMError

T = TypeVar("T", bound=BaseModel)

PAYLOAD_START = "<<<INPUT_JSON"
PAYLOAD_END = "INPUT_JSON>>>"


def wrap_payload(payload: dict[str, Any]) -> str:
    """Embed the structured input in a prompt. Real models read it as data; the mock parses it."""
    return f"{PAYLOAD_START}\n{json.dumps(payload, default=str)}\n{PAYLOAD_END}"


def extract_payload(prompt: str) -> dict[str, Any]:
    match = re.search(re.escape(PAYLOAD_START) + r"\n(.*?)\n" + re.escape(PAYLOAD_END), prompt, re.DOTALL)
    if not match:
        raise LLMError("Prompt does not contain a structured payload")
    return json.loads(match.group(1))


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse model output as a JSON object, tolerating ```json fences."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMError(f"Model did not return valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise LLMError("Model JSON output must be an object")
    return data


class LLMProvider(ABC):
    name: str = "base"
    is_mock: bool = False

    @abstractmethod
    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        """Free-text generation (only for low-risk text such as query rewriting / summaries)."""

    @abstractmethod
    def generate_structured(self, prompt: str, schema: type[T], system: Optional[str] = None) -> T:
        """Return an instance of `schema`; raise LLMError if output cannot be validated."""

    @staticmethod
    def schema_instruction(schema: type[BaseModel]) -> str:
        return (
            "Respond with ONE JSON object only (no prose, no markdown) that conforms to this JSON Schema:\n"
            + json.dumps(schema.model_json_schema())
        )

    @staticmethod
    def validate_into(schema: type[T], data: dict[str, Any]) -> T:
        try:
            return schema.model_validate(data)
        except ValidationError as exc:
            raise LLMError("Model output failed schema validation", details=exc.errors()) from exc

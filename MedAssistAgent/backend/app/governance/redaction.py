"""Prompt sanitiser plugged into InstrumentedLLMProvider (everything that leaves for the LLM passes here)."""
from typing import Optional

from app.core.config import Settings
from app.core.exceptions import PolicyViolationError
from app.governance import scanners
from app.llm.instrumented import Sanitizer


def build_sanitizer(settings: Settings) -> Optional[Sanitizer]:
    mode = settings.phi_redaction_mode.lower()
    if mode == "off":
        return None

    def sanitize(text: str) -> tuple[str, dict[str, int]]:
        redacted, counts = scanners.redact(text)
        if counts and mode == "block":
            # Only detector KINDS and counts are reported - never the matched content.
            raise PolicyViolationError("Prompt contains personal identifiers or secrets and PHI_REDACTION_MODE=block", details={"detected": counts})
        return redacted, counts

    return sanitize

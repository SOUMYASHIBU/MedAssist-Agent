"""Token pricing. Prices are CONFIGURATION (never hard-coded): providers change them often."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.core.config import Settings


@dataclass(frozen=True)
class PricingTable:
    input_per_1m: float = 0.0
    output_per_1m: float = 0.0
    currency: str = "USD"

    @classmethod
    def from_settings(cls, s: Settings) -> "PricingTable":
        return cls(s.llm_input_price_per_1m, s.llm_output_price_per_1m, s.llm_price_currency)

    @property
    def configured(self) -> bool:
        return self.input_per_1m > 0 or self.output_per_1m > 0

    def estimate(self, input_tokens: int, output_tokens: int) -> Optional[float]:
        """Estimated cost, or None when no prices are configured (cost unknown, NOT zero)."""
        if not self.configured:
            return None
        return round(input_tokens / 1_000_000 * self.input_per_1m + output_tokens / 1_000_000 * self.output_per_1m, 8)

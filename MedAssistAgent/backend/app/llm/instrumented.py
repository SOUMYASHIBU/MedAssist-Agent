"""Cross-cutting LLM instrumentation (cost metering + prompt sanitising + budget hooks).

`InstrumentedLLMProvider` wraps ANY `LLMProvider` (mock, Groq, OpenAI-compatible, ...) so that the
agents stay unchanged:

1. sanitise the prompt/system text (PHI/secret redaction or blocking) BEFORE it leaves the process;
2. ask the observer whether the call is allowed (budget guard) -> may raise;
3. run the call while collecting per-attempt token usage that real providers report through
   `report_attempt()` (a structured call that is retried is therefore billed as two attempts);
4. hand one `LLMCallRecord` per attempt to the observer (the usage service persists them).

If a provider does not report usage (the mock, or a server that omits `usage`) the record carries an
ESTIMATE (~4 characters per token) and `usage_available=False`, so reports can label it as estimated.
"""
from __future__ import annotations

import logging
import math
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Callable, Optional, Protocol

from app.llm.base import LLMProvider, T

logger = logging.getLogger("medassist.llm.instrumented")


@dataclass
class AttemptUsage:
    """One HTTP attempt against the model API. Providers append these via `report_attempt`."""

    latency_ms: float
    ok: bool
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None


usage_collector_var: ContextVar[Optional[list[AttemptUsage]]] = ContextVar("llm_usage_collector", default=None)


def report_attempt(attempt: AttemptUsage) -> None:
    """Called by real providers after each API attempt. No-op when nobody is collecting."""
    collector = usage_collector_var.get()
    if collector is not None:
        collector.append(attempt)


@dataclass
class LLMCallRecord:
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    usage_available: bool  # True => tokens were reported by the provider; False => estimated
    latency_ms: float
    status: str  # success | error
    error_type: Optional[str] = None
    redactions: dict[str, int] = field(default_factory=dict)


class LLMCallObserver(Protocol):
    def before_call(self) -> None:
        """Raise (e.g. BudgetExceededError) to veto the call."""

    def after_call(self, records: list[LLMCallRecord]) -> None: ...


# text -> (sanitised text, {detector kind: count}); may raise PolicyViolationError in "block" mode
Sanitizer = Callable[[str], tuple[str, dict[str, int]]]


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 chars/token). Only used when the provider reports no usage."""
    return math.ceil(len(text) / 4) if text else 0


def _merge(a: dict[str, int], b: dict[str, int]) -> dict[str, int]:
    out = dict(a)
    for k, v in b.items():
        out[k] = out.get(k, 0) + v
    return out


class InstrumentedLLMProvider(LLMProvider):
    def __init__(self, inner: LLMProvider, observer: Optional[LLMCallObserver] = None, sanitizer: Optional[Sanitizer] = None) -> None:
        self._inner = inner
        self._observer = observer
        self._sanitizer = sanitizer
        # The agents read these (e.g. `generated_by=llm.name`, mock labelling), so mirror the wrapped provider.
        self.name = inner.name
        self.is_mock = inner.is_mock
        self.model = getattr(inner, "model", "") or ""

    # -- LLMProvider interface ------------------------------------------------------------------
    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        return self._invoke(lambda p, s: self._inner.generate(p, system=s), prompt, system, lambda out: out)

    def generate_structured(self, prompt: str, schema: type[T], system: Optional[str] = None) -> T:
        return self._invoke(lambda p, s: self._inner.generate_structured(p, schema, system=s), prompt, system, lambda out: out.model_dump_json())

    # -- internals -------------------------------------------------------------------------------
    def _invoke(self, call, prompt: str, system: Optional[str], to_text):
        redactions: dict[str, int] = {}
        if self._sanitizer is not None:
            prompt, counts = self._sanitizer(prompt)
            redactions = _merge(redactions, counts)
            if system:
                system, counts = self._sanitizer(system)
                redactions = _merge(redactions, counts)
        if self._observer is not None:
            self._observer.before_call()  # may raise BudgetExceededError

        collector: list[AttemptUsage] = []
        token = usage_collector_var.set(collector)
        started = time.perf_counter()
        status, error_type, output_text = "success", None, ""
        try:
            result = call(prompt, system)
            output_text = to_text(result)
            return result
        except Exception as exc:
            status, error_type = "error", type(exc).__name__
            raise
        finally:
            usage_collector_var.reset(token)
            if self._observer is not None:
                total_ms = (time.perf_counter() - started) * 1000
                records = self._build_records(collector, prompt, system or "", output_text, status, error_type, total_ms, redactions)
                try:
                    self._observer.after_call(records)
                except Exception:  # metering must never mask the real outcome of the LLM call
                    logger.exception("usage recording failed")

    def _build_records(self, attempts: list[AttemptUsage], prompt: str, system: str, output_text: str, status: str,
                       error_type: Optional[str], total_ms: float, redactions: dict[str, int]) -> list[LLMCallRecord]:
        est_in = estimate_tokens(prompt) + estimate_tokens(system)
        est_out = estimate_tokens(output_text)
        model = self.model or "n/a"
        if not attempts:  # provider reported nothing (mock / usage omitted) -> one estimated record
            return [LLMCallRecord(self.name, model, est_in, est_out, est_in + est_out, False, round(total_ms, 2), status, error_type, redactions)]
        records: list[LLMCallRecord] = []
        for i, a in enumerate(attempts):
            last = i == len(attempts) - 1
            reported = a.input_tokens is not None or a.output_tokens is not None or a.total_tokens is not None
            if reported:
                tin, tout = a.input_tokens or 0, a.output_tokens or 0
                ttot = a.total_tokens if a.total_tokens is not None else tin + tout
            else:
                tin, tout = est_in, est_out if (last and a.ok) else 0
                ttot = tin + tout
            attempt_status = "success" if a.ok else "error"
            records.append(LLMCallRecord(
                self.name, model, tin, tout, ttot, reported, round(a.latency_ms, 2), attempt_status,
                error_type if (last and attempt_status == "error") else None,
                redactions if i == 0 else {},  # count redactions once per logical call
            ))
        if status == "error" and records and records[-1].status == "success":
            # HTTP succeeded but the output was unusable (e.g. schema validation) -> keep the real tokens, flag the call
            records[-1].error_type = error_type
        return records

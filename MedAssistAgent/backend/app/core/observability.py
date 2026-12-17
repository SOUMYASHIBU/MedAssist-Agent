"""Observability abstraction. Default = log + timing. No OpenTelemetry/Langfuse dependency.

Extension points (see README): implement `Tracer` with OpenTelemetry spans or Langfuse
traces and pass it to AppResources. Nothing else in the code base needs to change.
"""
import logging
import time
from contextlib import contextmanager
from typing import Any, Iterator, Protocol

logger = logging.getLogger("medassist.trace")


class Tracer(Protocol):
    def span(self, name: str, **attributes: Any) -> Any:
        """Return a context manager wrapping one unit of work."""


class LoggingTracer:
    @contextmanager
    def span(self, name: str, **attributes: Any) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            logger.info(
                "span finished",
                extra={"stage": name, "latency_ms": round((time.perf_counter() - start) * 1000, 2)},
            )


class NoopTracer:
    @contextmanager
    def span(self, name: str, **attributes: Any) -> Iterator[None]:
        yield

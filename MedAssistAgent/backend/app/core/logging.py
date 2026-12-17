"""Structured JSON logging with request/case context. Never log patient clinical content."""
import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
case_id_var: ContextVar[str] = ContextVar("case_id", default="-")
agent_var: ContextVar[str] = ContextVar("agent", default="-")  # set by the workflow node wrapper; used for cost attribution


class JsonFormatter(logging.Formatter):
    _EXTRA = ("agent", "stage", "status", "latency_ms")

    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
            "case_id": case_id_var.get(),
        }
        for key in self._EXTRA:
            if hasattr(record, key):
                data[key] = getattr(record, key)
        if record.exc_info:
            data["exc"] = self.formatException(record.exc_info)
        return json.dumps(data, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())

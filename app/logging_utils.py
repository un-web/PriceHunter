"""Structured local logging with redaction and per-run correlation fields."""

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

run_id: ContextVar[str | None] = ContextVar("pricehunter_run_id", default=None)
scenario_id: ContextVar[str | None] = ContextVar(
    "pricehunter_scenario_id", default=None
)

_SECRET_PATTERNS = (
    (re.compile(r"(?i)bearer\s+[^\s]+"), "Bearer [REDACTED]"),
    (
        re.compile(
            r"(?i)(bot_token|api_key|password|secret|authorization)\s*[:=]\s*[^\s,;]+"
        ),
        r"\1=[REDACTED]",
    ),
    (
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
    (
        re.compile(r"(?i)([?&](?:token|key|password|email|code)=)[^&\s]+"),
        r"\1[REDACTED]",
    ),
)


def redact(value: str) -> str:
    """Remove common credential and recipient patterns from arbitrary text."""
    result = value
    for pattern, replacement in _SECRET_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


class JsonFormatter(logging.Formatter):
    """Emit deterministic machine-readable log records without unsafe extras."""

    def format(self, record: logging.LogRecord) -> str:
        data = {
            "timestamp": datetime.fromtimestamp(
                record.created, tz=timezone.utc
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
            "run_id": run_id.get(),
            "scenario_id": scenario_id.get(),
        }
        if record.exc_info:
            data["exception"] = redact(self.formatException(record.exc_info))
        return json.dumps(data, ensure_ascii=False)


class ResilientStreamHandler(logging.StreamHandler):
    """A broken log output must not terminate catalog processing."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            super().emit(record)
        except Exception:
            pass


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure the Price Hunter logger once, without changing root logging."""
    logger = logging.getLogger("pricehunter")
    logger.setLevel(level)
    logger.propagate = False
    if not logger.handlers:
        handler = ResilientStreamHandler(sys.stderr)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    return logger

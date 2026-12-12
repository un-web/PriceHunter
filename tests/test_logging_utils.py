"""Structured logging and redaction tests."""

import io
import json
import logging

from app.logging_utils import (
    JsonFormatter,
    ResilientStreamHandler,
    configure_logging,
    redact,
    run_id,
    scenario_id,
)


def test_redaction_removes_credentials_and_addresses() -> None:
    message = (
        "password=hunter-123 bot_token=123:ABCD "
        "Authorization: Bearer abc123 recipient=jane@example.org "
        "https://example.test/?token=abc&code=123"
    )
    result = redact(message)
    assert "hunter-123" not in result
    assert "123:ABCD" not in result
    assert "abc123" not in result
    assert "jane@example.org" not in result
    assert "token=[REDACTED]" in result


def test_json_logging_context_and_redaction() -> None:
    stream = io.StringIO()
    handler = ResilientStreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("pricehunter.test_logging")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel("INFO")
    token_run = run_id.set("job-42")
    token_scenario = scenario_id.set("scenario-5")
    try:
        logger.info("SMTP password=hidden-value to user@example.com")
    finally:
        run_id.reset(token_run)
        scenario_id.reset(token_scenario)
        logger.handlers.clear()
    record = json.loads(stream.getvalue())
    assert record["run_id"] == "job-42"
    assert record["scenario_id"] == "scenario-5"
    assert record["level"] == "INFO"
    assert "hidden-value" not in record["message"]
    assert "user@example.com" not in record["message"]


def test_repeated_configuration_does_not_duplicate_handlers() -> None:
    logger = configure_logging("WARNING")
    count = len(logger.handlers)
    assert configure_logging("WARNING") is logger
    assert len(logger.handlers) == count


def test_resilient_handler_handles_broken_stream() -> None:
    class BrokenStream:
        def write(self, text: str) -> None:
            raise OSError("closed")

        def flush(self) -> None:
            raise OSError("closed")

    handler = ResilientStreamHandler(BrokenStream())
    handler.setFormatter(JsonFormatter())
    record = logging.LogRecord(
        "pricehunter.test", logging.ERROR, __file__, 1, "message", (), None
    )
    handler.emit(record)

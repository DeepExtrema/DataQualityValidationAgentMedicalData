"""Structured logging configuration for DQV Agent.

Uses stdlib logging with JSON formatting.
Includes trace_id, run_id, and idempotency_key in every log record.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime
from typing import Any


class JSONFormatter(logging.Formatter):
    """JSON log formatter for structured logging."""

    def format(self, record: logging.LogRecord) -> str:
        """Format a log record as JSON."""
        log_data: dict[str, Any] = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add DQV-specific fields if present
        if hasattr(record, "trace_id"):
            log_data["trace_id"] = record.trace_id
        if hasattr(record, "run_id"):
            log_data["run_id"] = record.run_id
        if hasattr(record, "idempotency_key"):
            log_data["idempotency_key"] = record.idempotency_key
        if hasattr(record, "component"):
            log_data["component"] = record.component

        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data)


class DQVLoggerAdapter(logging.LoggerAdapter):
    """Logger adapter that adds DQV context to log records."""

    def process(
        self, msg: str, kwargs: dict[str, Any]
    ) -> tuple[str, dict[str, Any]]:
        """Process the logging call to add extra context."""
        extra = kwargs.get("extra", {})
        extra.update(self.extra or {})
        kwargs["extra"] = extra
        return msg, kwargs


def configure_logging(
    *,
    level: int = logging.INFO,
    use_json: bool = True,
) -> None:
    """Configure logging for the DQV Agent.

    Args:
        level: Logging level
        use_json: Whether to use JSON formatting
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Create console handler
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)

    if use_json:
        handler.setFormatter(JSONFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
            )
        )

    root_logger.addHandler(handler)


def get_logger(
    name: str,
    *,
    trace_id: str | None = None,
    run_id: str | None = None,
    idempotency_key: str | None = None,
    component: str | None = None,
) -> logging.Logger | DQVLoggerAdapter:
    """Get a logger with optional DQV context.

    Args:
        name: Logger name
        trace_id: Optional trace ID to include in all logs
        run_id: Optional run ID to include in all logs
        idempotency_key: Optional idempotency key to include in all logs
        component: Optional component name to include in all logs

    Returns:
        Logger or LoggerAdapter with context
    """
    logger = logging.getLogger(name)

    extra: dict[str, Any] = {}
    if trace_id:
        extra["trace_id"] = trace_id
    if run_id:
        extra["run_id"] = run_id
    if idempotency_key:
        extra["idempotency_key"] = idempotency_key
    if component:
        extra["component"] = component

    if extra:
        return DQVLoggerAdapter(logger, extra)
    return logger


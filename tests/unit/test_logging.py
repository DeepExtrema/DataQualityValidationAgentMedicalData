"""Unit tests for observability logging module.

Tests structured logging, JSON formatting, and context propagation.
"""

from __future__ import annotations

import json
import logging
from io import StringIO
from typing import Any

import pytest


# ============================================
# JSONFormatter Tests
# ============================================


class TestJSONFormatter:
    """Tests for JSONFormatter."""

    def test_format_basic_message(self) -> None:
        """JSONFormatter should format basic messages to JSON."""
        from src.observability.logging import JSONFormatter

        formatter = JSONFormatter()

        # Create a log record
        record = logging.LogRecord(
            name="test_logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        output = formatter.format(record)

        # Should be valid JSON
        data = json.loads(output)
        assert data["message"] == "Test message"
        assert data["level"] == "INFO"
        assert data["logger"] == "test_logger"
        assert "timestamp" in data

    def test_format_with_extra_fields(self) -> None:
        """JSONFormatter should include extra fields."""
        from src.observability.logging import JSONFormatter

        formatter = JSONFormatter()

        record = logging.LogRecord(
            name="test",
            level=logging.WARNING,
            pathname="test.py",
            lineno=10,
            msg="Warning message",
            args=(),
            exc_info=None,
        )
        # Add extra fields
        record.trace_id = "trace-123"  # type: ignore[attr-defined]
        record.run_id = "run-456"  # type: ignore[attr-defined]

        output = formatter.format(record)
        data = json.loads(output)

        assert data["trace_id"] == "trace-123"
        assert data["run_id"] == "run-456"

    def test_format_with_exception(self) -> None:
        """JSONFormatter should include exception info."""
        from src.observability.logging import JSONFormatter

        formatter = JSONFormatter()

        try:
            raise ValueError("Test error")
        except ValueError:
            import sys

            exc_info = sys.exc_info()

        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname="test.py",
            lineno=10,
            msg="Error occurred",
            args=(),
            exc_info=exc_info,
        )

        output = formatter.format(record)
        data = json.loads(output)

        assert "exception" in data
        assert "ValueError" in data["exception"]

    def test_format_different_levels(self) -> None:
        """JSONFormatter should handle all log levels."""
        from src.observability.logging import JSONFormatter

        formatter = JSONFormatter()

        levels = [
            (logging.DEBUG, "DEBUG"),
            (logging.INFO, "INFO"),
            (logging.WARNING, "WARNING"),
            (logging.ERROR, "ERROR"),
            (logging.CRITICAL, "CRITICAL"),
        ]

        for level, level_name in levels:
            record = logging.LogRecord(
                name="test",
                level=level,
                pathname="test.py",
                lineno=10,
                msg=f"{level_name} message",
                args=(),
                exc_info=None,
            )

            output = formatter.format(record)
            data = json.loads(output)

            assert data["level"] == level_name

    def test_format_with_idempotency_key(self) -> None:
        """JSONFormatter should include idempotency_key."""
        from src.observability.logging import JSONFormatter

        formatter = JSONFormatter()

        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test",
            args=(),
            exc_info=None,
        )
        record.idempotency_key = "key-123"  # type: ignore[attr-defined]

        output = formatter.format(record)
        data = json.loads(output)

        assert data["idempotency_key"] == "key-123"

    def test_format_with_component(self) -> None:
        """JSONFormatter should include component."""
        from src.observability.logging import JSONFormatter

        formatter = JSONFormatter()

        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test",
            args=(),
            exc_info=None,
        )
        record.component = "lane_a"  # type: ignore[attr-defined]

        output = formatter.format(record)
        data = json.loads(output)

        assert data["component"] == "lane_a"


# ============================================
# DQVLoggerAdapter Tests
# ============================================


class TestDQVLoggerAdapter:
    """Tests for DQVLoggerAdapter."""

    def test_process_merges_context(self) -> None:
        """DQVLoggerAdapter.process() should merge extra fields."""
        from src.observability.logging import DQVLoggerAdapter

        logger = logging.getLogger("test_adapter")
        adapter = DQVLoggerAdapter(
            logger,
            extra={"trace_id": "trace-123", "run_id": "run-456"},
        )

        msg, kwargs = adapter.process("Test message", {"extra": {"custom": "value"}})

        assert msg == "Test message"
        assert kwargs["extra"]["trace_id"] == "trace-123"
        assert kwargs["extra"]["run_id"] == "run-456"
        assert kwargs["extra"]["custom"] == "value"

    def test_process_handles_no_extra(self) -> None:
        """DQVLoggerAdapter.process() should handle missing extra."""
        from src.observability.logging import DQVLoggerAdapter

        logger = logging.getLogger("test_adapter2")
        adapter = DQVLoggerAdapter(
            logger,
            extra={"trace_id": "trace-123"},
        )

        msg, kwargs = adapter.process("Test message", {})

        assert kwargs["extra"]["trace_id"] == "trace-123"

    def test_adapter_logging_integration(self) -> None:
        """DQVLoggerAdapter should log with context."""
        from src.observability.logging import DQVLoggerAdapter, JSONFormatter

        # Create a test handler with string buffer
        buffer = StringIO()
        handler = logging.StreamHandler(buffer)
        handler.setFormatter(JSONFormatter())

        logger = logging.getLogger("test_adapter_log_integration")
        logger.handlers = [handler]
        logger.setLevel(logging.DEBUG)

        adapter = DQVLoggerAdapter(
            logger,
            extra={"trace_id": "trace-123"},
        )

        adapter.info("Test message", extra={"component": "test"})

        # Get the output
        output = buffer.getvalue()
        data = json.loads(output)

        assert data["message"] == "Test message"
        assert data["trace_id"] == "trace-123"
        assert data["component"] == "test"


# ============================================
# configure_logging Tests
# ============================================


class TestConfigureLogging:
    """Tests for configure_logging function."""

    def test_configure_json_format(self) -> None:
        """configure_logging should set up JSON formatting."""
        from src.observability.logging import configure_logging

        # Configure with JSON
        configure_logging(use_json=True)

        # Should not raise errors
        logger = logging.getLogger("test_config_json")
        logger.info("Test JSON logging")

    def test_configure_plain_format(self) -> None:
        """configure_logging should set up plain formatting."""
        from src.observability.logging import configure_logging

        configure_logging(use_json=False)

        logger = logging.getLogger("test_config_plain")
        logger.info("Test plain logging")

    def test_configure_log_level(self) -> None:
        """configure_logging should respect log level."""
        from src.observability.logging import configure_logging

        configure_logging(level=logging.DEBUG, use_json=False)

        root_logger = logging.getLogger()
        # The level should be at most DEBUG
        assert root_logger.level <= logging.DEBUG


# ============================================
# get_logger Tests
# ============================================


class TestGetLogger:
    """Tests for get_logger function."""

    def test_get_logger_with_context(self) -> None:
        """get_logger should return adapter with context."""
        from src.observability.logging import DQVLoggerAdapter, get_logger

        logger = get_logger("test_logger_ctx", trace_id="trace-1", run_id="run-1")

        assert isinstance(logger, DQVLoggerAdapter)

    def test_get_logger_without_context(self) -> None:
        """get_logger should return plain logger without context."""
        from src.observability.logging import get_logger

        logger = get_logger("test_logger_no_ctx")

        # Should be a plain logger, not an adapter
        assert isinstance(logger, logging.Logger)

    def test_get_logger_with_all_context(self) -> None:
        """get_logger should include all context fields."""
        from src.observability.logging import DQVLoggerAdapter, get_logger

        logger = get_logger(
            "test_logger_full",
            trace_id="trace-123",
            run_id="run-456",
            idempotency_key="key-789",
            component="test_component",
        )

        assert isinstance(logger, DQVLoggerAdapter)
        # The extra dict should contain all fields
        assert logger.extra is not None
        assert logger.extra.get("trace_id") == "trace-123"
        assert logger.extra.get("run_id") == "run-456"
        assert logger.extra.get("idempotency_key") == "key-789"
        assert logger.extra.get("component") == "test_component"

    def test_get_logger_logging_output(self) -> None:
        """get_logger should produce correct log output."""
        from src.observability.logging import JSONFormatter, get_logger

        # Set up handler to capture output
        buffer = StringIO()
        handler = logging.StreamHandler(buffer)
        handler.setFormatter(JSONFormatter())

        base_logger = logging.getLogger("test_context_logger_output")
        base_logger.handlers = [handler]
        base_logger.setLevel(logging.DEBUG)
        base_logger.propagate = False

        adapter = get_logger(
            "test_context_logger_output",
            trace_id="trace-context",
            run_id="run-context",
        )

        adapter.info("Context test")  # type: ignore[union-attr]

        output = buffer.getvalue()
        data = json.loads(output)

        assert data["trace_id"] == "trace-context"
        assert data["run_id"] == "run-context"

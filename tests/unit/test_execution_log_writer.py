"""Tests for ExecutionLogWriter - JSONL telemetry sink.

Tests FIRST approach: validates execution logs are written correctly.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.contracts.common_models import (
    ComponentName,
    TelemetryEvent,
    TelemetryEventType,
    TelemetryStatus,
)


class TestExecutionLogWriterJSONL:
    """Tests for JSONL output."""

    def test_jsonl_exists_after_producing_run(self, tmp_path: Path) -> None:
        """execution_log.jsonl should exist after a producing run (cache miss)."""
        from src.observability.execution_log_writer import ExecutionLogWriter
        from src.observability.telemetry import TelemetryImpl

        artifact_root = tmp_path / "artifacts" / "trace1" / "key1"
        artifact_root.mkdir(parents=True)

        telemetry = TelemetryImpl()
        writer = ExecutionLogWriter(telemetry, str(artifact_root))

        # Emit some events
        event1 = TelemetryEvent(
            event_type=TelemetryEventType.DQV_STARTED,
            trace_id="trace1",
            run_id="run1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            latency_ms=0,
            idempotency_key="key1",
        )
        telemetry.emit(event1)

        event2 = TelemetryEvent(
            event_type=TelemetryEventType.DQV_COMPLETED,
            trace_id="trace1",
            run_id="run1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            latency_ms=100,
            idempotency_key="key1",
        )
        telemetry.emit(event2)

        # Flush (simulating producing run end)
        writer.flush()

        # Check JSONL exists
        jsonl_path = artifact_root / "execution_log.jsonl"
        assert jsonl_path.exists(), "execution_log.jsonl should exist after flush"

        # Parse JSONL
        lines = jsonl_path.read_text().strip().split("\n")
        assert len(lines) == 2, "Should have 2 log entries"

        entry1 = json.loads(lines[0])
        assert entry1["event_type"] == "dqv.started"
        assert entry1["trace_id"] == "trace1"

        entry2 = json.loads(lines[1])
        assert entry2["event_type"] == "dqv.completed"

    def test_jsonl_contains_lane_a_and_lane_b_events(self, tmp_path: Path) -> None:
        """JSONL should contain both Lane A and Lane B events."""
        from src.observability.execution_log_writer import ExecutionLogWriter
        from src.observability.telemetry import TelemetryImpl

        artifact_root = tmp_path / "artifacts"
        artifact_root.mkdir()

        telemetry = TelemetryImpl()
        writer = ExecutionLogWriter(telemetry, str(artifact_root))

        # Lane A event
        lane_a_event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_COMPLETED,
            trace_id="trace1",
            run_id="run1",
            component=ComponentName.LANE_A_TFDV_RUNNER,
            status=TelemetryStatus.OK,
            latency_ms=200,
            idempotency_key="key1",
        )
        telemetry.emit(lane_a_event)

        # Lane B event
        lane_b_event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_COMPLETED,
            trace_id="trace1",
            run_id="run1",
            component=ComponentName.LANE_B_MDPT_DFTEST_RUNNER,
            status=TelemetryStatus.OK,
            latency_ms=300,
            idempotency_key="key1",
        )
        telemetry.emit(lane_b_event)

        # Gate event
        gate_event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_GATE_FAIL,
            trace_id="trace1",
            run_id="run1",
            component=ComponentName.POLICY_THRESHOLD_STRATEGY,
            status=TelemetryStatus.FAIL,
            latency_ms=10,
            idempotency_key="key1",
        )
        telemetry.emit(gate_event)

        writer.flush()

        jsonl_path = artifact_root / "execution_log.jsonl"
        lines = jsonl_path.read_text().strip().split("\n")
        assert len(lines) == 3

        # Parse and check components
        components = [json.loads(line)["component"] for line in lines]
        assert "lane_a_tfdv_runner" in components
        assert "lane_b_mdpt_dftest_runner" in components
        assert "policy_threshold_strategy" in components


class TestExecutionLogWriterSubscriber:
    """Tests for subscriber exception handling."""

    def test_subscriber_exception_does_not_crash_validate(
        self, tmp_path: Path
    ) -> None:
        """Subscriber exceptions should be swallowed (fail-open)."""
        from src.observability.telemetry import TelemetryImpl

        telemetry = TelemetryImpl()

        # Add a subscriber that raises
        def bad_subscriber(event: TelemetryEvent) -> None:
            raise RuntimeError("Subscriber failure")

        telemetry.subscribe(bad_subscriber)

        # Emit should not raise
        event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_STARTED,
            trace_id="trace1",
            run_id="run1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            latency_ms=0,
            idempotency_key="key1",
        )

        # This should not raise
        telemetry.emit(event)


class TestExecutionLogWriterProducingRunError:
    """Tests for execution log on producing run errors."""

    def test_producing_run_error_still_writes_jsonl(self, tmp_path: Path) -> None:
        """JSONL should be written even if producing run has errors.

        The flush should happen in a finally block.
        """
        from src.observability.execution_log_writer import ExecutionLogWriter
        from src.observability.telemetry import TelemetryImpl

        artifact_root = tmp_path / "artifacts"
        artifact_root.mkdir()

        telemetry = TelemetryImpl()
        writer = ExecutionLogWriter(telemetry, str(artifact_root))

        # Emit start event
        start_event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_STARTED,
            trace_id="trace1",
            run_id="run1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            latency_ms=0,
            idempotency_key="key1",
        )
        telemetry.emit(start_event)

        # Emit error event
        error_event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_ERROR,
            trace_id="trace1",
            run_id="run1",
            component=ComponentName.LANE_A_TFDV_RUNNER,
            status=TelemetryStatus.FAIL,
            latency_ms=50,
            idempotency_key="key1",
            metadata={"error": "TFDV failure"},
        )
        telemetry.emit(error_event)

        # Simulate finally block - flush even on error
        writer.flush()

        # JSONL should exist with both events
        jsonl_path = artifact_root / "execution_log.jsonl"
        assert jsonl_path.exists()

        lines = jsonl_path.read_text().strip().split("\n")
        assert len(lines) == 2

        # Verify error event is captured
        error_line = json.loads(lines[1])
        assert error_line["event_type"] == "dqv.error"
        assert error_line["status"] == "fail"


class TestExecutionLogWriterCacheHit:
    """Tests for cache hit behavior."""

    def test_cache_hit_does_not_modify_jsonl(self, tmp_path: Path) -> None:
        """Cache hit should not modify existing execution_log.jsonl.

        The mtime and content should be stable.
        """
        from src.observability.execution_log_writer import ExecutionLogWriter
        from src.observability.telemetry import TelemetryImpl

        artifact_root = tmp_path / "artifacts"
        artifact_root.mkdir()

        # First: producing run creates JSONL
        telemetry1 = TelemetryImpl()
        writer1 = ExecutionLogWriter(telemetry1, str(artifact_root))

        event1 = TelemetryEvent(
            event_type=TelemetryEventType.DQV_COMPLETED,
            trace_id="trace1",
            run_id="run1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            latency_ms=100,
            idempotency_key="key1",
        )
        telemetry1.emit(event1)
        writer1.flush()

        jsonl_path = artifact_root / "execution_log.jsonl"
        original_content = jsonl_path.read_text()
        original_mtime = jsonl_path.stat().st_mtime

        # Second: cache hit should NOT modify the file
        # Cache hit means we skip the producing run entirely
        # Simulate by creating a new writer but NOT flushing (or flush_if_producing_run=False)
        telemetry2 = TelemetryImpl()
        writer2 = ExecutionLogWriter(
            telemetry2, str(artifact_root), is_producing_run=False
        )

        # Emit event (would happen on cache hit path)
        cache_hit_event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_CACHE_HIT,
            trace_id="trace1",
            run_id="run2",  # Different run
            component=ComponentName.CACHE_RESULT_REGISTRY,
            status=TelemetryStatus.OK,
            latency_ms=5,
            idempotency_key="key1",
        )
        telemetry2.emit(cache_hit_event)

        # Flush on cache hit should be no-op
        writer2.flush()

        # Content should be unchanged
        assert jsonl_path.read_text() == original_content

        # mtime should be unchanged (or close enough)
        import time

        time.sleep(0.01)  # Small delay
        current_mtime = jsonl_path.stat().st_mtime
        assert current_mtime == original_mtime, "mtime changed on cache hit"


class TestExecutionLogEntryModel:
    """Tests for ExecutionLogEntry Pydantic model."""

    def test_execution_log_entry_is_strict(self) -> None:
        """ExecutionLogEntry should reject extra fields."""
        from src.observability.execution_log_writer import ExecutionLogEntry

        with pytest.raises(Exception):  # ValidationError
            ExecutionLogEntry(
                timestamp="2024-01-01T00:00:00Z",
                event_type="dqv.started",
                trace_id="trace1",
                run_id="run1",
                component="core_engine",
                status="ok",
                latency_ms=0,
                idempotency_key="key1",
                extra_forbidden_field="should fail",  # type: ignore[call-arg]
            )

    def test_execution_log_entry_from_telemetry_event(self) -> None:
        """ExecutionLogEntry should be creatable from TelemetryEvent."""
        from src.observability.execution_log_writer import ExecutionLogEntry

        event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_STARTED,
            trace_id="trace1",
            run_id="run1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            latency_ms=100,
            idempotency_key="key1",
            metadata={"key": "value"},
        )

        entry = ExecutionLogEntry.from_telemetry_event(event)

        assert entry.trace_id == "trace1"
        assert entry.run_id == "run1"
        assert entry.event_type == "dqv.started"
        assert entry.component == "dqv_core_engine"
        assert entry.status == "ok"
        assert entry.latency_ms == 100
        assert entry.idempotency_key == "key1"
        assert entry.metadata == {"key": "value"}


"""Unit tests for Telemetry/Observability."""

from __future__ import annotations

import pytest

from src.contracts.common_models import (
    ComponentName,
    TelemetryEvent,
    TelemetryEventType,
    TelemetryStatus,
)
from src.observability.telemetry import TelemetryImpl, TelemetrySinkForTests


class TestTelemetryImpl:
    """Test TelemetryImpl."""

    def test_emit_does_not_crash(self) -> None:
        """emit() should never crash, even on errors."""
        telemetry = TelemetryImpl(enable_otel=False)
        event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_STARTED,
            trace_id="trace-1",
            run_id="run-1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="key-1",
        )

        # Should not raise
        telemetry.emit(event)

    def test_emit_simple(self) -> None:
        """emit_simple() should create and emit event."""
        telemetry = TelemetryImpl(enable_otel=False)

        # Should not raise
        telemetry.emit_simple(
            TelemetryEventType.DQV_COMPLETED,
            trace_id="trace-1",
            run_id="run-1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="key-1",
        )

    def test_span_context_manager(self) -> None:
        """span() should work as context manager."""
        telemetry = TelemetryImpl(enable_otel=False)

        with telemetry.span(
            "test_span",
            trace_id="trace-1",
            component=ComponentName.DQV_CORE_ENGINE,
        ) as span:
            span.set_attribute("key", "value")
            span.set_status("OK")

    def test_span_records_exception(self) -> None:
        """span() should record exceptions."""
        telemetry = TelemetryImpl(enable_otel=False)

        with pytest.raises(ValueError):
            with telemetry.span(
                "test_span",
                trace_id="trace-1",
                component=ComponentName.DQV_CORE_ENGINE,
            ) as span:
                raise ValueError("test error")

    def test_subscriber_mechanism(self) -> None:
        """Telemetry should support subscribers."""
        telemetry = TelemetryImpl(enable_otel=False)

        captured: list[TelemetryEvent] = []

        def capture(event: TelemetryEvent) -> None:
            captured.append(event)

        telemetry.subscribe(capture)

        event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_STARTED,
            trace_id="trace-1",
            run_id="run-1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="key-1",
        )
        telemetry.emit(event)

        assert len(captured) == 1
        assert captured[0].event_type == TelemetryEventType.DQV_STARTED


class TestTelemetrySinkForTests:
    """Test TelemetrySinkForTests."""

    def test_captures_events(self) -> None:
        """TestTelemetrySink should capture emitted events."""
        sink = TelemetrySinkForTests()

        sink.emit_simple(
            TelemetryEventType.DQV_STARTED,
            trace_id="trace-1",
            run_id="run-1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="key-1",
        )

        assert len(sink.events) == 1
        assert sink.events[0].event_type == TelemetryEventType.DQV_STARTED

    def test_clear(self) -> None:
        """clear() should remove all events."""
        sink = TelemetrySinkForTests()
        sink.emit_simple(
            TelemetryEventType.DQV_COMPLETED,
            trace_id="trace-1",
            run_id="run-1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="key-1",
        )

        sink.clear()

        assert len(sink.events) == 0

    def test_get_events_by_type(self) -> None:
        """get_events_by_type() should filter by event type."""
        sink = TelemetrySinkForTests()
        sink.emit_simple(
            TelemetryEventType.DQV_STARTED,
            trace_id="t1",
            run_id="r1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )
        sink.emit_simple(
            TelemetryEventType.DQV_COMPLETED,
            trace_id="t1",
            run_id="r1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )

        results = sink.get_events_by_type(TelemetryEventType.DQV_STARTED)

        assert len(results) == 1
        assert results[0].event_type == TelemetryEventType.DQV_STARTED

    def test_get_events_by_component(self) -> None:
        """get_events_by_component() should filter by component."""
        sink = TelemetrySinkForTests()
        sink.emit_simple(
            TelemetryEventType.DQV_STARTED,
            trace_id="t1",
            run_id="r1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )
        sink.emit_simple(
            TelemetryEventType.DQV_COMPLETED,
            trace_id="t1",
            run_id="r1",
            component=ComponentName.LANE_A_TFDV_RUNNER,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )

        results = sink.get_events_by_component(ComponentName.DQV_CORE_ENGINE)

        assert len(results) == 1
        assert results[0].component == ComponentName.DQV_CORE_ENGINE

    def test_assert_event_emitted(self) -> None:
        """assert_event_emitted() should pass when event exists."""
        sink = TelemetrySinkForTests()
        sink.emit_simple(
            TelemetryEventType.DQV_STARTED,
            trace_id="trace-1",
            run_id="run-1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )

        # Should not raise
        sink.assert_event_emitted(TelemetryEventType.DQV_STARTED)
        sink.assert_event_emitted(TelemetryEventType.DQV_STARTED, trace_id="trace-1")

    def test_assert_event_emitted_raises_on_missing(self) -> None:
        """assert_event_emitted() should raise when event missing."""
        sink = TelemetrySinkForTests()

        with pytest.raises(AssertionError):
            sink.assert_event_emitted(TelemetryEventType.DQV_ERROR)

    def test_assert_trace_id_propagated(self) -> None:
        """assert_trace_id_propagated() should verify all events have trace_id."""
        sink = TelemetrySinkForTests()
        sink.emit_simple(
            TelemetryEventType.DQV_STARTED,
            trace_id="trace-1",
            run_id="r1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )
        sink.emit_simple(
            TelemetryEventType.DQV_COMPLETED,
            trace_id="trace-1",
            run_id="r1",
            component=ComponentName.LANE_A_TFDV_RUNNER,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )

        # Should not raise
        sink.assert_trace_id_propagated("trace-1")

    def test_assert_trace_id_propagated_raises_on_mismatch(self) -> None:
        """assert_trace_id_propagated() should raise on trace_id mismatch."""
        sink = TelemetrySinkForTests()
        sink.emit_simple(
            TelemetryEventType.DQV_STARTED,
            trace_id="trace-1",
            run_id="r1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )
        sink.emit_simple(
            TelemetryEventType.DQV_COMPLETED,
            trace_id="trace-2",  # Different trace_id
            run_id="r1",
            component=ComponentName.LANE_A_TFDV_RUNNER,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )

        with pytest.raises(AssertionError):
            sink.assert_trace_id_propagated("trace-1")

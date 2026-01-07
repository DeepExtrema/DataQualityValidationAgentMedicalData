"""Protocol for Observability/Telemetry."""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Generator, Protocol


if TYPE_CHECKING:
    from src.contracts.common_models import ComponentName, TelemetryEvent, TelemetryStatus


class SpanContext(Protocol):
    """Protocol for a tracing span context (context manager)."""

    def set_attribute(self, key: str, value: Any) -> None:
        """Set an attribute on the span."""
        ...  # pragma: no cover

    def set_status(self, status: str, message: str | None = None) -> None:
        """Set the span status."""
        ...  # pragma: no cover

    def record_exception(self, exception: BaseException) -> None:
        """Record an exception on the span."""
        ...  # pragma: no cover


class Telemetry(Protocol):
    """Protocol for telemetry/observability.

    Provides:
    - Event emission
    - Span creation for tracing
    - Safe fallback on sink failure (never crashes workflow)
    """

    def emit(self, event: "TelemetryEvent") -> None:
        """Emit a telemetry event.

        This must be safe - if the telemetry sink fails, it should
        log a warning and continue, never crash the workflow.

        Args:
            event: The telemetry event to emit
        """
        ...  # pragma: no cover

    def emit_simple(
        self,
        event_name: str,
        *,
        trace_id: str,
        run_id: str,
        component: "ComponentName",
        status: "TelemetryStatus",
        idempotency_key: str | None = None,
        latency_ms: int = 0,
        message: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Convenience method to emit an event without constructing TelemetryEvent.

        Args:
            event_name: Event name (e.g., 'dqv.started')
            trace_id: Trace ID
            run_id: Run ID
            component: Component name
            status: Event status
            idempotency_key: Optional idempotency key
            latency_ms: Latency in milliseconds
            message: Optional message
            metadata: Optional metadata dict
        """
        ...  # pragma: no cover

    @contextmanager
    def span(
        self,
        name: str,
        *,
        trace_id: str,
        component: "ComponentName",
    ) -> Generator["SpanContext", None, None]:
        """Create a tracing span context.

        Args:
            name: Span name
            trace_id: Trace ID to associate with
            component: Component creating the span

        Yields:
            SpanContext for the duration of the block
        """
        ...  # pragma: no cover


class TestTelemetrySink(Protocol):
    """Protocol for a test telemetry sink that captures events for assertions.

    Used in unit/integration tests to verify telemetry behavior.
    """

    @property
    def events(self) -> list["TelemetryEvent"]:
        """Get all captured events."""
        ...  # pragma: no cover

    def clear(self) -> None:
        """Clear captured events."""
        ...  # pragma: no cover

    def get_events_by_name(self, event_name: str) -> list["TelemetryEvent"]:
        """Get events filtered by name."""
        ...  # pragma: no cover

    def get_events_by_component(
        self, component: "ComponentName"
    ) -> list["TelemetryEvent"]:
        """Get events filtered by component."""
        ...  # pragma: no cover

    def assert_event_emitted(
        self,
        event_name: str,
        *,
        trace_id: str | None = None,
        component: "ComponentName | None" = None,
    ) -> None:
        """Assert that an event with given criteria was emitted.

        Raises:
            AssertionError: If no matching event found
        """
        ...  # pragma: no cover

    def assert_trace_id_propagated(self, trace_id: str) -> None:
        """Assert that all events contain the given trace_id.

        Raises:
            AssertionError: If any event has a different trace_id
        """
        ...  # pragma: no cover


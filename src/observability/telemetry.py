"""Telemetry implementation using OpenTelemetry SDK.

Provides:
- Event emission with safe fallback
- Span creation for tracing
- TelemetrySinkForTests for deterministic test assertions
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Callable, Generator

from src.contracts.common_models import (
    ComponentName,
    TelemetryEvent,
    TelemetryEventType,
    TelemetryStatus,
)


if TYPE_CHECKING:
    pass


logger = logging.getLogger(__name__)

# Type alias for subscriber callbacks
TelemetrySubscriber = Callable[[TelemetryEvent], None]


class SpanContextImpl:
    """Simple span context implementation for tracing."""

    def __init__(
        self,
        name: str,
        trace_id: str,
        component: ComponentName,
    ) -> None:
        self.name = name
        self.trace_id = trace_id
        self.component = component
        self._attributes: dict[str, Any] = {}
        self._status: str = "OK"
        self._status_message: str | None = None
        self._exception: BaseException | None = None

    def set_attribute(self, key: str, value: Any) -> None:
        """Set an attribute on the span."""
        self._attributes[key] = value

    def set_status(self, status: str, message: str | None = None) -> None:
        """Set the span status."""
        self._status = status
        self._status_message = message

    def record_exception(self, exception: BaseException) -> None:
        """Record an exception on the span."""
        self._exception = exception
        self._status = "ERROR"
        self._status_message = str(exception)


class TelemetryImpl:
    """Telemetry implementation using OpenTelemetry (or fallback to logging).

    This implementation is safe - if telemetry sinks fail, it falls back
    to logging and never crashes the workflow.
    """

    def __init__(
        self,
        service_name: str = "dqv_agent",
        *,
        enable_otel: bool = True,
    ) -> None:
        """Initialize telemetry.

        Args:
            service_name: Name of the service for tracing
            enable_otel: Whether to attempt OTel initialization
        """
        self._service_name = service_name
        self._tracer = None
        self._otel_available = False
        self._subscribers: list[TelemetrySubscriber] = []

        if enable_otel:
            try:
                from opentelemetry import trace
                from opentelemetry.sdk.trace import TracerProvider

                provider = TracerProvider()
                trace.set_tracer_provider(provider)
                self._tracer = trace.get_tracer(service_name)
                self._otel_available = True
            except ImportError:
                logger.debug("OpenTelemetry not available, using fallback logging")

    def subscribe(self, callback: TelemetrySubscriber) -> None:
        """Subscribe to telemetry events.

        Args:
            callback: Function to call with each emitted event
        """
        self._subscribers.append(callback)

    def emit(self, event: TelemetryEvent) -> None:
        """Emit a telemetry event.

        Safe - never crashes, falls back to logging on failure.
        Subscribers are called with fail-open behavior (exceptions swallowed).
        """
        try:
            # Log the event (always works)
            log_data = {
                "event_type": event.event_type.value,
                "trace_id": event.trace_id,
                "run_id": event.run_id,
                "component": event.component.value,
                "status": event.status.value,
                "latency_ms": event.latency_ms,
            }
            if event.idempotency_key:
                log_data["idempotency_key"] = event.idempotency_key
            if event.message:
                log_data["message"] = event.message

            logger.info("Telemetry event: %s", log_data)

            # Notify subscribers (fail-open)
            for subscriber in self._subscribers:
                try:
                    subscriber(event)
                except Exception as sub_err:
                    # Never let subscriber errors crash the workflow
                    logger.warning("Subscriber failed: %s", sub_err)

            # TODO: Send to OTel collector if configured

        except Exception as e:
            # Never crash - just log the failure
            logger.warning("Failed to emit telemetry event: %s", e)

    def emit_simple(
        self,
        event_type: TelemetryEventType,
        *,
        trace_id: str,
        run_id: str,
        component: ComponentName,
        status: TelemetryStatus,
        idempotency_key: str = "",
        latency_ms: int = 0,
        message: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Convenience method to emit an event."""
        event = TelemetryEvent(
            event_type=event_type,
            trace_id=trace_id,
            run_id=run_id,
            component=component,
            status=status,
            idempotency_key=idempotency_key,
            latency_ms=latency_ms,
            message=message,
            metadata=metadata,
        )
        self.emit(event)

    @contextmanager
    def span(
        self,
        name: str,
        *,
        trace_id: str,
        component: ComponentName,
    ) -> Generator[SpanContextImpl, None, None]:
        """Create a tracing span context."""
        span_ctx = SpanContextImpl(name, trace_id, component)

        try:
            yield span_ctx
        except Exception as e:
            span_ctx.record_exception(e)
            raise
        finally:
            # Log span completion
            logger.debug(
                "Span completed: name=%s, trace_id=%s, status=%s",
                name,
                trace_id,
                span_ctx._status,
            )


class TelemetrySinkForTests:
    """Test telemetry sink that captures events for assertions.

    Used in unit/integration tests to verify telemetry behavior
    without needing an external collector.

    Also implements the Telemetry protocol for convenience.
    """

    def __init__(self) -> None:
        self._events: list[TelemetryEvent] = []

    @property
    def events(self) -> list[TelemetryEvent]:
        """Get all captured events."""
        return self._events.copy()

    def clear(self) -> None:
        """Clear captured events."""
        self._events.clear()

    def emit(self, event: TelemetryEvent) -> None:
        """Capture the event."""
        self._events.append(event)

    def emit_simple(
        self,
        event_type: TelemetryEventType,
        *,
        trace_id: str,
        run_id: str,
        component: ComponentName,
        status: TelemetryStatus,
        idempotency_key: str = "",
        latency_ms: int = 0,
        message: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Convenience method to emit an event."""
        event = TelemetryEvent(
            event_type=event_type,
            trace_id=trace_id,
            run_id=run_id,
            component=component,
            status=status,
            idempotency_key=idempotency_key,
            latency_ms=latency_ms,
            message=message,
            metadata=metadata,
        )
        self.emit(event)

    @contextmanager
    def span(
        self,
        name: str,
        *,
        trace_id: str,
        component: ComponentName,
    ) -> Generator[SpanContextImpl, None, None]:
        """Create a tracing span context."""
        span_ctx = SpanContextImpl(name, trace_id, component)
        yield span_ctx

    def get_events_by_type(self, event_type: TelemetryEventType) -> list[TelemetryEvent]:
        """Get events filtered by type."""
        return [e for e in self._events if e.event_type == event_type]

    def get_events_by_component(
        self, component: ComponentName
    ) -> list[TelemetryEvent]:
        """Get events filtered by component."""
        return [e for e in self._events if e.component == component]

    def assert_event_emitted(
        self,
        event_type: TelemetryEventType,
        *,
        trace_id: str | None = None,
        component: ComponentName | None = None,
    ) -> None:
        """Assert that an event with given criteria was emitted."""
        for event in self._events:
            if event.event_type != event_type:
                continue
            if trace_id is not None and event.trace_id != trace_id:
                continue
            if component is not None and event.component != component:
                continue
            return  # Found matching event

        msg = f"No event matching: type={event_type.value}"
        if trace_id:
            msg += f", trace_id={trace_id}"
        if component:
            msg += f", component={component}"
        raise AssertionError(msg)

    def assert_trace_id_propagated(self, trace_id: str) -> None:
        """Assert that all events contain the given trace_id."""
        for i, event in enumerate(self._events):
            if event.trace_id != trace_id:
                raise AssertionError(
                    f"Event {i} ({event.event_type.value}) has trace_id={event.trace_id}, "
                    f"expected {trace_id}"
                )

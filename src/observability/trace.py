"""Trace context utilities for DQV Agent."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TraceContext:
    """Immutable context for distributed tracing.

    Contains all the identifiers needed to correlate logs, events, and artifacts.
    """

    trace_id: str
    run_id: str
    idempotency_key: str | None = None


def create_trace_context(
    trace_id: str,
    run_id: str,
    *,
    idempotency_key: str | None = None,
) -> TraceContext:
    """Create a trace context.

    Args:
        trace_id: Trace ID from the request
        run_id: Unique run ID for this invocation
        idempotency_key: Optional idempotency key

    Returns:
        TraceContext instance
    """
    return TraceContext(
        trace_id=trace_id,
        run_id=run_id,
        idempotency_key=idempotency_key,
    )


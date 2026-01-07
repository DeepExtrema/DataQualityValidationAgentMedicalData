"""Execution log writer - JSONL telemetry sink.

Subscribes to telemetry events and writes them to execution_log.jsonl.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from src.contracts.common_models import TelemetryEvent
    from src.observability.telemetry import TelemetryImpl


class ExecutionLogEntry(BaseModel):
    """Single entry in the execution log.

    Strict Pydantic model - no extra fields allowed.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp: str = Field(..., description="ISO 8601 timestamp")
    event_type: str = Field(..., description="Event type (e.g., dqv.started)")
    trace_id: str = Field(..., description="Trace ID")
    run_id: str = Field(..., description="Run ID")
    component: str = Field(..., description="Component name")
    status: str = Field(..., description="Status (ok, fail, error)")
    latency_ms: int = Field(..., description="Latency in milliseconds")
    idempotency_key: str = Field(..., description="Idempotency key")
    metadata: dict[str, Any] | None = Field(
        default=None, description="Optional metadata"
    )

    @classmethod
    def from_telemetry_event(cls, event: "TelemetryEvent") -> "ExecutionLogEntry":
        """Create an ExecutionLogEntry from a TelemetryEvent.

        Args:
            event: Telemetry event

        Returns:
            ExecutionLogEntry
        """
        return cls(
            timestamp=datetime.now(timezone.utc).isoformat(),
            event_type=event.event_type.value,
            trace_id=event.trace_id,
            run_id=event.run_id,
            component=event.component.value,
            status=event.status.value,
            latency_ms=event.latency_ms,
            idempotency_key=event.idempotency_key,
            metadata=event.metadata,
        )


class ExecutionLogWriter:
    """Writes telemetry events to execution_log.jsonl.

    - Subscribes to TelemetryImpl events
    - Buffers events during run
    - Flushes to JSONL on producing run completion
    - No-op on cache hit (preserves existing log)
    """

    def __init__(
        self,
        telemetry: "TelemetryImpl",
        artifact_root: str,
        *,
        is_producing_run: bool = True,
    ) -> None:
        """Initialize the writer.

        Args:
            telemetry: Telemetry instance to subscribe to
            artifact_root: Directory for execution_log.jsonl
            is_producing_run: If False, flush is a no-op (cache hit case)
        """
        self._artifact_root = Path(artifact_root)
        self._is_producing_run = is_producing_run
        self._buffer: list[ExecutionLogEntry] = []

        # Subscribe to telemetry events
        telemetry.subscribe(self._on_event)

    def _on_event(self, event: "TelemetryEvent") -> None:
        """Handle incoming telemetry event.

        Args:
            event: Telemetry event
        """
        entry = ExecutionLogEntry.from_telemetry_event(event)
        self._buffer.append(entry)

    def flush(self) -> None:
        """Flush buffered events to execution_log.jsonl.

        Only writes if this is a producing run.
        """
        if not self._is_producing_run:
            return

        if not self._buffer:
            return

        # Ensure artifact root exists
        self._artifact_root.mkdir(parents=True, exist_ok=True)

        # Write JSONL (one JSON object per line)
        log_path = self._artifact_root / "execution_log.jsonl"

        with open(log_path, "w", encoding="utf-8") as f:
            for entry in self._buffer:
                line = json.dumps(entry.model_dump(exclude_none=True))
                f.write(line + "\n")

        # Clear buffer
        self._buffer.clear()


"""Common models shared across DQV Agent components.

This module defines:
- Enums: GateDecision, LaneStatus, ErrorType, ComponentName, TelemetryStatus
- Value objects: ArtifactURI, ErrorPayload, TelemetryEvent
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class GateDecision(str, Enum):
    """Overall gate decision from DQV validation."""

    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"


class LaneStatus(str, Enum):
    """Status of an individual validation lane."""

    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    SKIPPED = "SKIPPED"
    ERROR = "ERROR"


class ErrorType(str, Enum):
    """Allowed error types with defined retryability.

    Retryability rules:
    - INVALID_REQUEST: not retryable
    - DATASET_UNREADABLE: retryable
    - CORRUPT_INPUT: not retryable
    - TFDV_FAILURE: retryable only when IO-related
    - MDPT_FAILURE: retryable only when subprocess/system
    - ARTIFACT_STORE_FAILURE: retryable
    - CACHE_FAILURE: retryable
    - POLICY_FAILURE: not retryable
    """

    INVALID_REQUEST = "INVALID_REQUEST"
    DATASET_UNREADABLE = "DATASET_UNREADABLE"
    CORRUPT_INPUT = "CORRUPT_INPUT"
    TFDV_FAILURE = "TFDV_FAILURE"
    MDPT_FAILURE = "MDPT_FAILURE"
    ARTIFACT_STORE_FAILURE = "ARTIFACT_STORE_FAILURE"
    CACHE_FAILURE = "CACHE_FAILURE"
    POLICY_FAILURE = "POLICY_FAILURE"


# Retryability mapping for error types
ERROR_RETRYABILITY: dict[ErrorType, bool | str] = {
    ErrorType.INVALID_REQUEST: False,
    ErrorType.DATASET_UNREADABLE: True,
    ErrorType.CORRUPT_INPUT: False,
    ErrorType.TFDV_FAILURE: "io_only",  # Retryable only when IO-related
    ErrorType.MDPT_FAILURE: "subprocess_only",  # Retryable only when subprocess/system
    ErrorType.ARTIFACT_STORE_FAILURE: True,
    ErrorType.CACHE_FAILURE: True,
    ErrorType.POLICY_FAILURE: False,
}


class ComponentName(str, Enum):
    """Allowed component names for telemetry events.

    These must match the package names in src/.
    """

    DQV_API_INTERFACE_LAYER = "dqv_api_interface_layer"
    DQV_CORE_ENGINE = "dqv_core_engine"
    DATA_ACCESS_ADAPTERS = "data_access_adapters"
    LANE_A_TFDV_RUNNER = "lane_a_tfdv_runner"
    LANE_B_MDPT_DFTEST_RUNNER = "lane_b_mdpt_dftest_runner"
    ARTIFACT_STORE_ADAPTER = "artifact_store_adapter"
    CACHE_RESULT_REGISTRY = "cache_result_registry"
    OBSERVABILITY = "observability"
    POLICY_THRESHOLD_STRATEGY = "policy_threshold_strategy"


class TelemetryStatus(str, Enum):
    """Status values for telemetry events."""

    STARTED = "started"
    OK = "ok"
    WARN = "warn"
    FAIL = "fail"
    ERROR = "error"


class TelemetryEventType(str, Enum):
    """Standard telemetry event types."""

    DQV_STARTED = "dqv.started"
    DQV_COMPLETED = "dqv.completed"
    DQV_ERROR = "dqv.error"
    DQV_CACHE_HIT = "dqv.cache_hit"
    DQV_GATE_FAIL = "dqv.gate_fail"
    # Engine-level events
    DQV_ENGINE_STARTED = "dqv.engine.started"
    DQV_ENGINE_COMPLETED = "dqv.engine.completed"


class ArtifactURI(BaseModel):
    """A URI reference to a persisted artifact.

    Examples:
    - file://./artifacts/trace-123/key-abc/dqv_report.json
    - s3://bucket/prefix/trace-123/key-abc/dqv_report.json
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    uri: str = Field(..., description="Full URI to the artifact")
    content_type: str = Field(
        default="application/json", description="MIME type of the artifact"
    )
    size_bytes: int | None = Field(default=None, ge=0, description="Size in bytes")

    def __str__(self) -> str:
        return self.uri


class ErrorPayload(BaseModel):
    """Error information for DQVErrorResponse.

    Includes error type, message, retryability, and optional failed lane info.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    error_type: ErrorType = Field(..., description="Categorized error type")
    message: str = Field(..., description="Human-readable error message")
    retryable: bool = Field(..., description="Whether the operation can be retried")
    failed_lane: str | None = Field(
        default=None, description="Which lane failed (if applicable)"
    )
    details: dict[str, Any] | None = Field(
        default=None, description="Additional error context (PII-safe)"
    )

    @classmethod
    def from_error_type(
        cls,
        error_type: ErrorType,
        message: str,
        *,
        is_io_error: bool = False,
        is_subprocess_error: bool = False,
        failed_lane: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> "ErrorPayload":
        """Create an ErrorPayload with correct retryability based on error type."""
        retryability = ERROR_RETRYABILITY[error_type]

        if retryability == "io_only":
            retryable = is_io_error
        elif retryability == "subprocess_only":
            retryable = is_subprocess_error
        elif isinstance(retryability, bool):
            retryable = retryability
        else:
            retryable = False

        return cls(
            error_type=error_type,
            message=message,
            retryable=retryable,
            failed_lane=failed_lane,
            details=details,
        )


class TelemetryEvent(BaseModel):
    """A structured telemetry event.

    Required fields on every event:
    - trace_id, run_id, component, status, latency_ms
    - idempotency_key where applicable
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Required fields
    event_type: TelemetryEventType = Field(
        ..., description="Event type enum"
    )
    trace_id: str = Field(..., description="Trace ID for distributed tracing")
    run_id: str = Field(..., description="Unique run ID for this invocation")
    component: ComponentName = Field(..., description="Component that emitted the event")
    status: TelemetryStatus = Field(..., description="Status at time of event")
    timestamp: datetime = Field(
        default_factory=datetime.utcnow, description="When the event occurred"
    )
    latency_ms: int = Field(default=0, ge=0, description="Latency in milliseconds")

    # Optional fields
    idempotency_key: str = Field(
        default="", description="Idempotency key (where applicable)"
    )
    message: str | None = Field(default=None, description="Optional message")
    metadata: dict[str, Any] | None = Field(
        default=None, description="Additional metadata (PII-safe)"
    )

    @property
    def event_name(self) -> str:
        """Backward-compatible property for event name."""
        return self.event_type.value


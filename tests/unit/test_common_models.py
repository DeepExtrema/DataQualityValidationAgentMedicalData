"""Unit tests for common_models module."""

from __future__ import annotations

from datetime import datetime

import pytest

from src.contracts.common_models import (
    ArtifactURI,
    ComponentName,
    ErrorPayload,
    ErrorType,
    ERROR_RETRYABILITY,
    GateDecision,
    LaneStatus,
    TelemetryEvent,
    TelemetryEventType,
    TelemetryStatus,
)


class TestEnums:
    """Test enum definitions."""

    def test_gate_decision_values(self) -> None:
        """GateDecision should have PASS, WARN, FAIL."""
        assert GateDecision.PASS.value == "PASS"
        assert GateDecision.WARN.value == "WARN"
        assert GateDecision.FAIL.value == "FAIL"

    def test_lane_status_values(self) -> None:
        """LaneStatus should include SKIPPED and ERROR."""
        assert LaneStatus.PASS.value == "PASS"
        assert LaneStatus.WARN.value == "WARN"
        assert LaneStatus.FAIL.value == "FAIL"
        assert LaneStatus.SKIPPED.value == "SKIPPED"
        assert LaneStatus.ERROR.value == "ERROR"

    def test_error_type_completeness(self) -> None:
        """All ErrorType values should have retryability defined."""
        for error_type in ErrorType:
            assert error_type in ERROR_RETRYABILITY

    def test_component_names_match_packages(self) -> None:
        """ComponentName values should match package names."""
        expected = {
            "dqv_api_interface_layer",
            "dqv_core_engine",
            "data_access_adapters",
            "lane_a_tfdv_runner",
            "lane_b_mdpt_dftest_runner",
            "artifact_store_adapter",
            "cache_result_registry",
            "observability",
            "policy_threshold_strategy",  # Added
        }
        actual = {c.value for c in ComponentName}
        assert actual == expected


class TestArtifactURI:
    """Test ArtifactURI model."""

    def test_create_artifact_uri(self) -> None:
        """ArtifactURI should store URI and content type."""
        uri = ArtifactURI(
            uri="file://./artifacts/report.json",
            content_type="application/json",
            size_bytes=1024,
        )
        assert str(uri) == "file://./artifacts/report.json"
        assert uri.content_type == "application/json"
        assert uri.size_bytes == 1024

    def test_artifact_uri_defaults(self) -> None:
        """ArtifactURI should have sensible defaults."""
        uri = ArtifactURI(uri="s3://bucket/key")
        assert uri.content_type == "application/json"
        assert uri.size_bytes is None

    def test_artifact_uri_is_frozen(self) -> None:
        """ArtifactURI should be immutable."""
        uri = ArtifactURI(uri="file://./test")
        with pytest.raises(Exception):  # ValidationError on frozen models
            uri.uri = "new_value"  # type: ignore[misc]


class TestTelemetryEvent:
    """Test TelemetryEvent model."""

    def test_create_telemetry_event(self) -> None:
        """TelemetryEvent should store all required fields."""
        event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_STARTED,
            trace_id="trace-123",
            run_id="run-456",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.STARTED,
            latency_ms=100,
            idempotency_key="key-789",
        )
        assert event.event_type == TelemetryEventType.DQV_STARTED
        assert event.event_name == "dqv.started"  # Backward compat property
        assert event.trace_id == "trace-123"
        assert event.run_id == "run-456"
        assert event.component == ComponentName.DQV_CORE_ENGINE
        assert event.status == TelemetryStatus.STARTED
        assert event.latency_ms == 100

    def test_telemetry_event_timestamp_default(self) -> None:
        """TelemetryEvent should have auto-generated timestamp."""
        event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_COMPLETED,
            trace_id="t",
            run_id="r",
            component=ComponentName.OBSERVABILITY,
            status=TelemetryStatus.OK,
            idempotency_key="k",
        )
        assert isinstance(event.timestamp, datetime)

    def test_telemetry_event_optional_fields(self) -> None:
        """TelemetryEvent optional fields should be None by default."""
        event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_COMPLETED,
            trace_id="t",
            run_id="r",
            component=ComponentName.OBSERVABILITY,
            status=TelemetryStatus.OK,
            idempotency_key="k",
        )
        assert event.message is None
        assert event.metadata is None


class TestErrorPayload:
    """Test ErrorPayload model."""

    def test_create_error_payload(self) -> None:
        """ErrorPayload should store error info."""
        error = ErrorPayload(
            error_type=ErrorType.INVALID_REQUEST,
            message="Missing required field",
            retryable=False,
        )
        assert error.error_type == ErrorType.INVALID_REQUEST
        assert error.message == "Missing required field"
        assert not error.retryable

    def test_error_payload_with_failed_lane(self) -> None:
        """ErrorPayload can include failed lane info."""
        error = ErrorPayload(
            error_type=ErrorType.TFDV_FAILURE,
            message="Schema mismatch",
            retryable=False,
            failed_lane="lane_a",
        )
        assert error.failed_lane == "lane_a"

    def test_from_error_type_factory(self) -> None:
        """ErrorPayload.from_error_type should set retryability correctly."""
        # Always retryable
        error = ErrorPayload.from_error_type(ErrorType.CACHE_FAILURE, "Cache down")
        assert error.retryable

        # Never retryable
        error = ErrorPayload.from_error_type(ErrorType.POLICY_FAILURE, "Bad policy")
        assert not error.retryable

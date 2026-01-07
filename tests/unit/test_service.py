"""Unit tests for DQV Service implementation."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.contracts.common_models import (
    ErrorPayload,
    ErrorType,
    GateDecision,
    LaneStatus,
)
from src.contracts.dqv_models import (
    DatasetFormat,
    DatasetRef,
    DQVArtifacts,
    DQVErrorResponse,
    DQVRequest,
    DQVSuccessResponse,
    LaneResult,
    TableRef,
)
from src.dqv_api_interface_layer.service import DQVServiceImpl


class TestDQVServiceImpl:
    """Tests for DQVServiceImpl."""

    def _make_request(
        self,
        trace_id: str = "test-trace",
        table_uri: str = "/path/to/file.csv",
    ) -> DQVRequest:
        """Create a test request."""
        return DQVRequest(
            trace_id=trace_id,
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(
                        name="test",
                        uri=table_uri,
                        format=DatasetFormat.CSV,
                    )
                ]
            ),
        )

    def test_init_default(self) -> None:
        """Test default initialization."""
        service = DQVServiceImpl()
        assert service._cache is None
        assert service._telemetry is None

    def test_init_with_components(self) -> None:
        """Test initialization with components."""
        mock_cache = MagicMock()
        mock_telemetry = MagicMock()

        service = DQVServiceImpl(
            cache_registry=mock_cache,
            telemetry=mock_telemetry,
        )

        assert service._cache == mock_cache
        assert service._telemetry == mock_telemetry

    def test_validate_invalid_request_empty_trace(self) -> None:
        """Test validation rejects empty trace_id."""
        service = DQVServiceImpl()

        # Use a request with whitespace trace_id
        request = DQVRequest(
            trace_id="  ",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(
                        name="test",
                        uri="/path/file.csv",
                        format=DatasetFormat.CSV,
                    )
                ]
            ),
        )

        response = service.validate(request)
        assert isinstance(response, DQVErrorResponse)
        assert response.error.error_type == ErrorType.INVALID_REQUEST
        assert "trace_id" in response.error.message

    def test_validate_returns_response(self) -> None:
        """Test validate returns response."""
        # Mock the core engine
        mock_response = DQVSuccessResponse(
            trace_id="test-trace",
            run_id="run-123",
            idempotency_key="idem-123",
            gate=GateDecision.PASS,
            quality_score=1.0,
            lane_a_result=None,
            lane_b_result=None,
            artifacts=DQVArtifacts(),
            total_latency_ms=100,
            cached=False,
        )

        service = DQVServiceImpl()
        service._core_engine = MagicMock()
        service._core_engine.run.return_value = mock_response

        request = self._make_request()
        response = service.validate(request)

        assert isinstance(response, DQVSuccessResponse)
        service._core_engine.run.assert_called_once()

    def test_validate_cache_hit(self) -> None:
        """Test validate returns cached response."""
        cached_response = DQVSuccessResponse(
            trace_id="test-trace",
            run_id="cached-run",
            idempotency_key="idem-123",
            gate=GateDecision.PASS,
            quality_score=0.95,
            lane_a_result=None,
            lane_b_result=None,
            artifacts=DQVArtifacts(),
            total_latency_ms=50,
            cached=False,
        )

        mock_cache = MagicMock()
        mock_cache.get.return_value = cached_response

        mock_telemetry = MagicMock()

        service = DQVServiceImpl(
            cache_registry=mock_cache,
            telemetry=mock_telemetry,
        )

        request = self._make_request()
        response = service.validate(request)

        assert isinstance(response, DQVSuccessResponse)
        assert response.cached is True
        mock_cache.get.assert_called()

    def test_validate_cache_lock_acquired(self) -> None:
        """Test validate acquires lock and runs engine."""
        mock_cache = MagicMock()
        mock_cache.get.return_value = None  # No cached result
        mock_cache.set_in_progress.return_value = True  # Lock acquired

        mock_response = DQVSuccessResponse(
            trace_id="test-trace",
            run_id="new-run",
            idempotency_key="idem-123",
            gate=GateDecision.PASS,
            quality_score=1.0,
            lane_a_result=None,
            lane_b_result=None,
            artifacts=DQVArtifacts(),
            total_latency_ms=100,
            cached=False,
        )

        service = DQVServiceImpl(cache_registry=mock_cache)
        service._core_engine = MagicMock()
        service._core_engine.run.return_value = mock_response

        request = self._make_request()
        response = service.validate(request)

        assert isinstance(response, DQVSuccessResponse)
        mock_cache.set.assert_called()  # Result cached

    def test_validate_cache_lock_wait(self) -> None:
        """Test validate waits and returns cached result."""
        cached_response = DQVSuccessResponse(
            trace_id="test-trace",
            run_id="other-run",
            idempotency_key="idem-123",
            gate=GateDecision.WARN,
            quality_score=0.7,
            lane_a_result=None,
            lane_b_result=None,
            artifacts=DQVArtifacts(),
            total_latency_ms=200,
            cached=False,
        )

        mock_cache = MagicMock()
        mock_cache.get.side_effect = [None, cached_response]  # None then cached
        mock_cache.set_in_progress.return_value = False  # Lock not acquired

        service = DQVServiceImpl(cache_registry=mock_cache)

        request = self._make_request()
        response = service.validate(request)

        assert isinstance(response, DQVSuccessResponse)
        assert response.cached is True

    def test_validate_exception_handling(self) -> None:
        """Test validate handles unexpected exceptions."""
        service = DQVServiceImpl()
        service._core_engine = MagicMock()
        service._core_engine.run.side_effect = RuntimeError("Unexpected error")

        request = self._make_request()
        response = service.validate(request)

        assert isinstance(response, DQVErrorResponse)
        assert response.error.error_type == ErrorType.POLICY_FAILURE
        assert "Unexpected" in response.error.message

    def test_validate_emits_start_event(self) -> None:
        """Test validate emits start event."""
        mock_telemetry = MagicMock()

        mock_response = DQVSuccessResponse(
            trace_id="test-trace",
            run_id="run-123",
            idempotency_key="idem-123",
            gate=GateDecision.PASS,
            quality_score=1.0,
            lane_a_result=None,
            lane_b_result=None,
            artifacts=DQVArtifacts(),
            total_latency_ms=100,
            cached=False,
        )

        service = DQVServiceImpl(telemetry=mock_telemetry)
        service._core_engine = MagicMock()
        service._core_engine.run.return_value = mock_response

        request = self._make_request()
        service.validate(request)

        # Check emit_simple was called with dqv.started
        calls = mock_telemetry.emit_simple.call_args_list
        event_names = [call.args[0] for call in calls]
        assert "dqv.started" in event_names

    def test_validate_emits_gate_fail_event(self) -> None:
        """Test validate emits gate_fail event on failure."""
        mock_telemetry = MagicMock()

        mock_response = DQVSuccessResponse(
            trace_id="test-trace",
            run_id="run-123",
            idempotency_key="idem-123",
            gate=GateDecision.FAIL,
            quality_score=0.3,
            lane_a_result=None,
            lane_b_result=None,
            artifacts=DQVArtifacts(),
            total_latency_ms=100,
            cached=False,
        )

        service = DQVServiceImpl(telemetry=mock_telemetry)
        service._core_engine = MagicMock()
        service._core_engine.run.return_value = mock_response

        request = self._make_request()
        service.validate(request)

        calls = mock_telemetry.emit_simple.call_args_list
        event_names = [call.args[0] for call in calls]
        assert "dqv.gate_fail" in event_names

    def test_validate_emits_completed_event(self) -> None:
        """Test validate emits completed event on success."""
        mock_telemetry = MagicMock()

        mock_response = DQVSuccessResponse(
            trace_id="test-trace",
            run_id="run-123",
            idempotency_key="idem-123",
            gate=GateDecision.PASS,
            quality_score=1.0,
            lane_a_result=None,
            lane_b_result=None,
            artifacts=DQVArtifacts(),
            total_latency_ms=100,
            cached=False,
        )

        service = DQVServiceImpl(telemetry=mock_telemetry)
        service._core_engine = MagicMock()
        service._core_engine.run.return_value = mock_response

        request = self._make_request()
        service.validate(request)

        calls = mock_telemetry.emit_simple.call_args_list
        event_names = [call.args[0] for call in calls]
        assert "dqv.completed" in event_names

    def test_create_error_response(self) -> None:
        """Test _create_error_response."""
        service = DQVServiceImpl()

        error = ErrorPayload(
            error_type=ErrorType.INVALID_REQUEST,
            message="Invalid input",
            retryable=False,
        )

        import time
        response = service._create_error_response(
            trace_id="trace-1",
            run_id="run-1",
            error=error,
            start_time=time.time() - 0.1,
        )

        assert isinstance(response, DQVErrorResponse)
        assert response.trace_id == "trace-1"
        assert response.run_id == "run-1"
        assert response.error.error_type == ErrorType.INVALID_REQUEST

    def test_emit_event_no_telemetry(self) -> None:
        """Test _emit_event does nothing when no telemetry."""
        service = DQVServiceImpl()  # No telemetry

        from src.contracts.common_models import TelemetryStatus
        # Should not raise
        service._emit_event(
            "test.event",
            trace_id="t1",
            run_id="r1",
            status=TelemetryStatus.OK,
        )


"""Extended unit tests for core engine."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.contracts.common_models import (
    ArtifactURI,
    GateDecision,
    LaneStatus,
)
from src.contracts.dqv_models import (
    DatasetFormat,
    DatasetRef,
    DQVArtifacts,
    DQVRequest,
    LaneResult,
    TableRef,
)
from src.contracts.tfdv_models import (
    TFDVArtifacts,
    TFDVAnomaliesRef,
    TFDVOutcome,
    TFDVSchemaRef,
    TFDVStatisticsRef,
)
from src.contracts.mdpt_models import MDPTArtifacts, MDPTOutcome
from src.dqv_core_engine.engine import CoreEngine


class TestCoreEngineInit:
    """Tests for CoreEngine initialization."""

    def test_init_defaults(self) -> None:
        """Test default initialization."""
        engine = CoreEngine()
        assert engine._tfdv_runner is None
        assert engine._mdpt_runner is None
        assert engine._artifact_store is None
        assert engine._telemetry is None
        assert engine._artifact_base_path == "artifacts"

    def test_init_with_components(self) -> None:
        """Test initialization with components."""
        mock_tfdv = MagicMock()
        mock_mdpt = MagicMock()
        mock_store = MagicMock()
        mock_telemetry = MagicMock()

        engine = CoreEngine(
            tfdv_runner=mock_tfdv,
            mdpt_runner=mock_mdpt,
            artifact_store=mock_store,
            telemetry=mock_telemetry,
            artifact_base_path="custom/artifacts",
        )

        assert engine._tfdv_runner == mock_tfdv
        assert engine._mdpt_runner == mock_mdpt
        assert engine._artifact_store == mock_store
        assert engine._telemetry == mock_telemetry
        assert engine._artifact_base_path == "custom/artifacts"


class TestCoreEngineRun:
    """Tests for CoreEngine.run method."""

    def _make_request(
        self,
        trace_id: str = "test-trace",
        tfdv_enabled: bool = True,
        mdpt_enabled: bool = True,
    ) -> DQVRequest:
        """Create a test request."""
        from src.contracts.dqv_models import MDPTConfig, TFDVConfig

        return DQVRequest(
            trace_id=trace_id,
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(
                        name="test",
                        uri="/path/to/file.csv",
                        format=DatasetFormat.CSV,
                    )
                ]
            ),
            tfdv_config=TFDVConfig(enabled=tfdv_enabled),
            mdpt_config=MDPTConfig(enabled=mdpt_enabled),
        )

    def test_run_generates_run_id(self) -> None:
        """Test run generates run_id if not provided."""
        engine = CoreEngine()

        request = self._make_request(tfdv_enabled=False, mdpt_enabled=False)
        response = engine.run(request)

        assert response.run_id is not None
        assert len(response.run_id) == 8  # UUID[:8]

    def test_run_uses_provided_run_id(self) -> None:
        """Test run uses provided run_id."""
        engine = CoreEngine()

        request = self._make_request(tfdv_enabled=False, mdpt_enabled=False)
        response = engine.run(request, run_id="custom-id")

        assert response.run_id == "custom-id"

    def test_run_computes_idempotency_key(self) -> None:
        """Test run computes idempotency key."""
        engine = CoreEngine()

        request = self._make_request(tfdv_enabled=False, mdpt_enabled=False)
        response = engine.run(request)

        assert response.idempotency_key is not None
        assert len(response.idempotency_key) == 32  # SHA-256[:32]

    def test_run_emits_start_event(self) -> None:
        """Test run emits start event."""
        mock_telemetry = MagicMock()
        engine = CoreEngine(telemetry=mock_telemetry)

        request = self._make_request(tfdv_enabled=False, mdpt_enabled=False)
        engine.run(request)

        calls = mock_telemetry.emit_simple.call_args_list
        event_names = [call.args[0] for call in calls]
        assert "dqv.engine.started" in event_names

    def test_run_emits_completion_event(self) -> None:
        """Test run emits completion event."""
        mock_telemetry = MagicMock()
        engine = CoreEngine(telemetry=mock_telemetry)

        request = self._make_request(tfdv_enabled=False, mdpt_enabled=False)
        engine.run(request)

        calls = mock_telemetry.emit_simple.call_args_list
        event_names = [call.args[0] for call in calls]
        assert "dqv.engine.completed" in event_names

    def test_run_lane_a_disabled(self) -> None:
        """Test run skips Lane A when disabled."""
        engine = CoreEngine()

        request = self._make_request(tfdv_enabled=False, mdpt_enabled=False)
        response = engine.run(request)

        assert response.lane_a_result is None

    def test_run_lane_b_disabled(self) -> None:
        """Test run skips Lane B when disabled."""
        engine = CoreEngine()

        request = self._make_request(tfdv_enabled=False, mdpt_enabled=False)
        response = engine.run(request)

        assert response.lane_b_result is None

    def test_run_lane_a_no_runner(self) -> None:
        """Test run returns SKIPPED when no TFDV runner."""
        engine = CoreEngine()  # No tfdv_runner

        request = self._make_request(tfdv_enabled=True, mdpt_enabled=False)
        response = engine.run(request)

        assert response.lane_a_result is not None
        assert response.lane_a_result.status == LaneStatus.SKIPPED
        assert "not configured" in response.lane_a_result.message

    def test_run_lane_b_no_runner(self) -> None:
        """Test run returns SKIPPED when no MDPT runner."""
        engine = CoreEngine()  # No mdpt_runner

        request = self._make_request(tfdv_enabled=False, mdpt_enabled=True)
        response = engine.run(request)

        assert response.lane_b_result is not None
        assert response.lane_b_result.status == LaneStatus.SKIPPED
        assert "not configured" in response.lane_b_result.message

    def test_run_lane_a_success(self) -> None:
        """Test run processes Lane A success."""
        mock_tfdv = MagicMock()
        mock_tfdv.run.return_value = TFDVOutcome(
            status=LaneStatus.PASS,
            score=0.95,
            message="All checks passed",
            artifacts=TFDVArtifacts(
                statistics=TFDVStatisticsRef(uri=ArtifactURI(uri="file:///stats.pb")),
                schema_ref=TFDVSchemaRef(uri=ArtifactURI(uri="file:///schema.pbtxt")),
                anomalies=TFDVAnomaliesRef(uri=ArtifactURI(uri="file:///anomalies.pb")),
            ),
        )

        engine = CoreEngine(tfdv_runner=mock_tfdv)

        request = self._make_request(tfdv_enabled=True, mdpt_enabled=False)
        response = engine.run(request)

        assert response.lane_a_result is not None
        assert response.lane_a_result.status == LaneStatus.PASS
        assert response.lane_a_result.score == 0.95

    def test_run_lane_a_error(self) -> None:
        """Test run handles Lane A exception."""
        mock_tfdv = MagicMock()
        mock_tfdv.run.side_effect = RuntimeError("TFDV crashed")

        engine = CoreEngine(tfdv_runner=mock_tfdv)

        request = self._make_request(tfdv_enabled=True, mdpt_enabled=False)
        response = engine.run(request)

        assert response.lane_a_result is not None
        assert response.lane_a_result.status == LaneStatus.ERROR
        assert "TFDV error" in response.lane_a_result.message

    def test_run_lane_b_success(self) -> None:
        """Test run processes Lane B success."""
        mock_mdpt = MagicMock()
        mock_mdpt.check_prerequisites.return_value = (True, None)
        mock_mdpt.run.return_value = MDPTOutcome(
            status=LaneStatus.PASS,
            score=0.9,
            message="Tests passed",
            test_results=[],
            artifacts=MDPTArtifacts(
                diagnoses_results=ArtifactURI(uri="file:///diagnoses.json"),
                measurements_results=ArtifactURI(uri="file:///measurements.json"),
                drugs_results=ArtifactURI(uri="file:///drugs.json"),
            ),
        )

        engine = CoreEngine(mdpt_runner=mock_mdpt)

        request = self._make_request(tfdv_enabled=False, mdpt_enabled=True)
        response = engine.run(request)

        assert response.lane_b_result is not None
        assert response.lane_b_result.status == LaneStatus.PASS

    def test_run_lane_b_prerequisites_not_met(self) -> None:
        """Test run skips Lane B when prerequisites not met."""
        mock_mdpt = MagicMock()
        mock_mdpt.check_prerequisites.return_value = (False, "Missing API keys")

        engine = CoreEngine(mdpt_runner=mock_mdpt)

        request = self._make_request(tfdv_enabled=False, mdpt_enabled=True)
        response = engine.run(request)

        assert response.lane_b_result is not None
        assert response.lane_b_result.status == LaneStatus.SKIPPED
        assert "prerequisites" in response.lane_b_result.message.lower()

    def test_run_lane_b_error(self) -> None:
        """Test run handles Lane B exception."""
        mock_mdpt = MagicMock()
        mock_mdpt.check_prerequisites.return_value = (True, None)
        mock_mdpt.run.side_effect = RuntimeError("MDPT crashed")

        engine = CoreEngine(mdpt_runner=mock_mdpt)

        request = self._make_request(tfdv_enabled=False, mdpt_enabled=True)
        response = engine.run(request)

        assert response.lane_b_result is not None
        assert response.lane_b_result.status == LaneStatus.ERROR
        assert "MDPT error" in response.lane_b_result.message


class TestCoreEngineBuildArtifacts:
    """Tests for CoreEngine._build_artifacts method."""

    def test_build_artifacts_empty(self) -> None:
        """Test building artifacts with no results."""
        engine = CoreEngine()

        artifacts = engine._build_artifacts(None, None, "artifacts/test")
        assert artifacts.tfdv_schema is None
        assert artifacts.tfdv_stats is None
        assert artifacts.tfdv_anomalies is None
        assert artifacts.mdpt_results == []

    def test_build_artifacts_lane_a_only(self) -> None:
        """Test building artifacts with Lane A only."""
        engine = CoreEngine()

        lane_a = LaneResult(
            lane_name="lane_a",
            status=LaneStatus.PASS,
            artifact_uris={
                "schema": ArtifactURI(uri="file:///schema.pbtxt"),
                "statistics": ArtifactURI(uri="file:///stats.pb"),
                "anomalies": ArtifactURI(uri="file:///anomalies.pb"),
            },
        )

        artifacts = engine._build_artifacts(lane_a, None, "artifacts/test")
        assert artifacts.tfdv_schema.uri == "file:///schema.pbtxt"
        assert artifacts.tfdv_stats.uri == "file:///stats.pb"
        assert artifacts.tfdv_anomalies.uri == "file:///anomalies.pb"

    def test_build_artifacts_lane_b_only(self) -> None:
        """Test building artifacts with Lane B only."""
        engine = CoreEngine()

        lane_b = LaneResult(
            lane_name="lane_b",
            status=LaneStatus.PASS,
            artifact_uris={
                "diagnoses": ArtifactURI(uri="file:///diagnoses.json"),
                "measurements": ArtifactURI(uri="file:///measurements.json"),
            },
        )

        artifacts = engine._build_artifacts(None, lane_b, "artifacts/test")
        assert len(artifacts.mdpt_results) == 2


class TestCoreEnginePersistGateDecision:
    """Tests for CoreEngine._persist_gate_decision method."""

    def test_persist_no_store(self) -> None:
        """Test persist does nothing without artifact store."""
        engine = CoreEngine()  # No artifact_store

        # Should not raise
        engine._persist_gate_decision(
            artifact_root="artifacts/test",
            gate=GateDecision.PASS,
            rationale="All good",
            quality_score=1.0,
        )

    def test_persist_with_store(self) -> None:
        """Test persist saves gate decision."""
        mock_store = MagicMock()
        engine = CoreEngine(artifact_store=mock_store)

        engine._persist_gate_decision(
            artifact_root="artifacts/test",
            gate=GateDecision.FAIL,
            rationale="Critical anomaly",
            quality_score=0.3,
        )

        mock_store.put_json.assert_called_once()
        call_args = mock_store.put_json.call_args
        assert "dqv_gate.json" in call_args[0][0]
        assert call_args[0][1]["gate"] == "FAIL"


class TestCoreEngineEmitEvent:
    """Tests for CoreEngine._emit_event method."""

    def test_emit_no_telemetry(self) -> None:
        """Test emit does nothing without telemetry."""
        engine = CoreEngine()  # No telemetry

        # Should not raise
        engine._emit_event(
            "test.event",
            trace_id="t1",
            run_id="r1",
        )

    def test_emit_with_telemetry(self) -> None:
        """Test emit sends event to telemetry."""
        mock_telemetry = MagicMock()
        engine = CoreEngine(telemetry=mock_telemetry)

        engine._emit_event(
            "dqv.test",
            trace_id="trace-1",
            run_id="run-1",
            idempotency_key="idem-1",
            latency_ms=100,
            metadata={"key": "value"},
        )

        mock_telemetry.emit_simple.assert_called_once()
        call_kwargs = mock_telemetry.emit_simple.call_args.kwargs
        assert call_kwargs["trace_id"] == "trace-1"
        assert call_kwargs["run_id"] == "run-1"


class TestCoreEngineIntegration:
    """Integration tests for CoreEngine."""

    def test_full_run_both_lanes(self) -> None:
        """Test full run with both lanes."""
        mock_tfdv = MagicMock()
        mock_tfdv.run.return_value = TFDVOutcome(
            status=LaneStatus.PASS,
            score=0.95,
            message="OK",
            artifacts=TFDVArtifacts(),
        )

        mock_mdpt = MagicMock()
        mock_mdpt.check_prerequisites.return_value = (True, None)
        mock_mdpt.run.return_value = MDPTOutcome(
            status=LaneStatus.PASS,
            score=0.9,
            message="OK",
            test_results=[],
            artifacts=MDPTArtifacts(),
        )

        mock_store = MagicMock()
        mock_telemetry = MagicMock()

        engine = CoreEngine(
            tfdv_runner=mock_tfdv,
            mdpt_runner=mock_mdpt,
            artifact_store=mock_store,
            telemetry=mock_telemetry,
        )

        from src.contracts.dqv_models import MDPTConfig, TFDVConfig

        request = DQVRequest(
            trace_id="integration-test",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(
                        name="test",
                        uri="/test.csv",
                        format=DatasetFormat.CSV,
                    )
                ]
            ),
            tfdv_config=TFDVConfig(enabled=True),
            mdpt_config=MDPTConfig(enabled=True),
        )

        response = engine.run(request)

        assert response.gate == GateDecision.PASS
        assert response.lane_a_result is not None
        assert response.lane_b_result is not None
        mock_store.put_json.assert_called()


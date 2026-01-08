"""Targeted tests to improve coverage on OUR code branches.

This module tests:
- Policy edge cases (Lane B ERROR + elevate, Lane B WARN, lane_b_skip_is_warn=False)
- Cache registry atomic locking and FAILED retry
- Telemetry fallback paths (emit exception, span completion)
- Evaluation harness negative assertion branches
- Artifact store edge cases
"""

from __future__ import annotations

import tempfile
import threading
import time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest


# =============================================================================
# Policy Engine Edge Cases (Lines 109, 114->119, 124, 131)
# =============================================================================


class TestPolicyEngineEdgeCases:
    """Test policy engine edge cases for full coverage."""

    def test_lane_b_error_elevated_to_fail(self) -> None:
        """Test Lane B ERROR with elevate_lane_b_to_fail=True."""
        from src.contracts.common_models import GateDecision, LaneStatus
        from src.contracts.dqv_models import LaneResult
        from src.dqv_core_engine.policy import GatingPolicy, PolicyEngine

        policy = GatingPolicy(elevate_lane_b_to_fail=True)
        engine = PolicyEngine(policy)

        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.PASS, message="OK")
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.ERROR, message="MDPT error")

        gate, rationale = engine.compute_gate(lane_a, lane_b)

        assert gate == GateDecision.FAIL
        assert "elevated to FAIL" in rationale

    def test_lane_b_warn(self) -> None:
        """Test Lane B WARN results in overall WARN."""
        from src.contracts.common_models import GateDecision, LaneStatus
        from src.contracts.dqv_models import LaneResult
        from src.dqv_core_engine.policy import PolicyEngine

        engine = PolicyEngine()

        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.PASS, message="OK")
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.WARN, message="Some warnings")

        gate, rationale = engine.compute_gate(lane_a, lane_b)

        assert gate == GateDecision.WARN
        assert "Lane B (MDPT) detected warnings" in rationale

    def test_lane_b_skip_not_warn(self) -> None:
        """Test Lane B SKIPPED with lane_b_skip_is_warn=False."""
        from src.contracts.common_models import GateDecision, LaneStatus
        from src.contracts.dqv_models import LaneResult
        from src.dqv_core_engine.policy import GatingPolicy, PolicyEngine

        policy = GatingPolicy(lane_b_skip_is_warn=False)
        engine = PolicyEngine(policy)

        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.PASS, message="OK")
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.SKIPPED, message="Skipped by config")

        gate, rationale = engine.compute_gate(lane_a, lane_b)

        # When lane_b_skip_is_warn=False and Lane A PASS, should PASS
        assert gate == GateDecision.PASS

    def test_lane_a_pass_lane_b_not_applicable(self) -> None:
        """Test Lane A PASS with Lane B status that falls through to 'not applicable'."""
        from src.contracts.common_models import GateDecision, LaneStatus
        from src.contracts.dqv_models import LaneResult
        from src.dqv_core_engine.policy import GatingPolicy, PolicyEngine

        # Use lane_b_skip_is_warn=False so SKIPPED doesn't return WARN
        policy = GatingPolicy(lane_b_skip_is_warn=False)
        engine = PolicyEngine(policy)

        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.PASS, message="OK")
        # Lane B is SKIPPED but we configured not to warn
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.SKIPPED, message="Disabled")

        gate, rationale = engine.compute_gate(lane_a, lane_b)

        assert gate == GateDecision.PASS
        assert "Lane B not applicable" in rationale


# =============================================================================
# Cache Registry Atomic Locking and FAILED Retry (Lines 97->100, 208, 244->258)
# =============================================================================


class TestCacheRegistryEdgeCases:
    """Test cache registry edge cases for full coverage."""

    def test_inmemory_retry_failed_entry(self) -> None:
        """Test that FAILED entries can be retried with set_in_progress."""
        from src.cache_result_registry.registry import (
            CacheStatus,
            InMemoryCacheRegistry,
        )

        registry = InMemoryCacheRegistry()
        key = "test-key"

        # First, set in progress
        assert registry.set_in_progress(key, "run-1") is True

        # Mark as failed
        registry.set_failed(key, "Something went wrong")
        assert registry.get_status(key) == CacheStatus.FAILED

        # Retry should succeed on FAILED entries
        assert registry.set_in_progress(key, "run-2") is True
        assert registry.get_status(key) == CacheStatus.IN_PROGRESS

    def test_sqlite_retry_failed_entry(self, tmp_path: Path) -> None:
        """Test SQLite registry allows retry of FAILED entries."""
        from src.cache_result_registry.registry import (
            CacheStatus,
            SqliteCacheRegistry,
        )

        db_path = str(tmp_path / "test.db")
        with SqliteCacheRegistry(db_path) as registry:
            key = "test-key"

            # First, set in progress
            assert registry.set_in_progress(key, "run-1") is True

            # Mark as failed
            registry.set_failed(key, "Error occurred")
            assert registry.get_status(key) == CacheStatus.FAILED

            # Retry should succeed
            assert registry.set_in_progress(key, "run-2") is True
            assert registry.get_status(key) == CacheStatus.IN_PROGRESS

    def test_sqlite_get_returns_none_without_response_json(
        self, tmp_path: Path
    ) -> None:
        """Test SQLite get returns None when entry exists but has no response_json."""
        from src.cache_result_registry.registry import (
            CacheStatus,
            SqliteCacheRegistry,
        )

        db_path = str(tmp_path / "test.db")
        with SqliteCacheRegistry(db_path) as registry:
            key = "test-key"

            # Set in progress (no response_json yet)
            registry.set_in_progress(key, "run-1")

            # Manually update to COMPLETED but without response_json
            conn = registry._get_connection()
            conn.execute(
                "UPDATE cache_entries SET status = ? WHERE idempotency_key = ?",
                (CacheStatus.COMPLETED.value, key),
            )
            conn.commit()

            # Get should return None because response_json is NULL
            result = registry.get(key)
            assert result is None

    def test_inmemory_concurrent_set_in_progress(self) -> None:
        """Test concurrent set_in_progress only allows one winner."""
        from src.cache_result_registry.registry import InMemoryCacheRegistry

        registry = InMemoryCacheRegistry()
        key = "concurrent-key"
        results: list[bool] = []

        def try_lock(run_id: str) -> None:
            result = registry.set_in_progress(key, run_id)
            results.append(result)

        threads = [
            threading.Thread(target=try_lock, args=(f"run-{i}",))
            for i in range(5)
        ]

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Exactly one thread should succeed
        assert sum(results) == 1


# =============================================================================
# Telemetry Fallback Paths (Lines 118-120, 236-237)
# =============================================================================


class TestTelemetryFallbackPaths:
    """Test telemetry fallback paths for full coverage."""

    def test_emit_handles_exception_gracefully(self) -> None:
        """Test that emit catches and logs exceptions without crashing."""
        from src.contracts.common_models import ComponentName, TelemetryEvent, TelemetryEventType, TelemetryStatus
        from src.observability.telemetry import TelemetryImpl

        telemetry = TelemetryImpl(enable_otel=False)

        # Create event with valid enum types
        event = TelemetryEvent(
            event_type=TelemetryEventType.DQV_STARTED,
            trace_id="trace-123",
            run_id="run-1",
            component=ComponentName.DQV_CORE_ENGINE,
            status=TelemetryStatus.OK,
            idempotency_key="key-123",
        )

        # Patch logger.info to raise an exception
        with patch("src.observability.telemetry.logger") as mock_logger:
            mock_logger.info.side_effect = RuntimeError("Logging failed")

            # Should not raise - catches and logs warning
            telemetry.emit(event)

            # Warning should have been logged
            mock_logger.warning.assert_called_once()

    def test_test_sink_span_yields_context(self) -> None:
        """Test TelemetrySinkForTests span context manager yields SpanContextImpl."""
        from src.contracts.common_models import ComponentName
        from src.observability.telemetry import SpanContextImpl, TelemetrySinkForTests

        sink = TelemetrySinkForTests()

        with sink.span(
            "test-span",
            trace_id="trace-123",
            component=ComponentName.DQV_CORE_ENGINE,
        ) as ctx:
            assert isinstance(ctx, SpanContextImpl)
            assert ctx.name == "test-span"
            assert ctx.trace_id == "trace-123"


# =============================================================================
# Evaluation Harness Negative Assertion Branches (Lines 77, 182, 188)
# =============================================================================


class TestChecksNegativeBranches:
    """Test evaluation harness check negative branches."""

    def test_idempotency_check_artifact_mismatch(self) -> None:
        """Test IdempotencyCheck fails when artifacts differ."""
        from src.contracts.common_models import ArtifactURI, GateDecision, LaneStatus
        from src.contracts.dqv_models import DQVArtifacts, DQVSuccessResponse, LaneResult
        from src.evaluation_harness.checks import IdempotencyCheck

        check = IdempotencyCheck()

        response1 = DQVSuccessResponse(
            run_id="run-1",
            trace_id="trace-1",
            idempotency_key="key-1",
            gate=GateDecision.PASS,
            artifacts=DQVArtifacts(tfdv_stats=ArtifactURI(uri="file:///uri-1")),
            lane_a_result=LaneResult(lane_name="lane_a", status=LaneStatus.PASS, message="OK"),
            cached=False,
        )
        response2 = DQVSuccessResponse(
            run_id="run-1",
            trace_id="trace-1",
            idempotency_key="key-1",
            gate=GateDecision.PASS,
            artifacts=DQVArtifacts(tfdv_stats=ArtifactURI(uri="file:///uri-2")),  # Different!
            lane_a_result=LaneResult(lane_name="lane_a", status=LaneStatus.PASS, message="OK"),
            cached=True,
        )

        passed, msg = check.check({"response1": response1, "response2": response2})

        assert passed is False
        assert "Artifact URIs differ" in msg

    def test_lane_b_visibility_status_mismatch(self) -> None:
        """Test LaneBSkippedVisibilityCheck fails on status mismatch."""
        from src.contracts.common_models import GateDecision, LaneStatus
        from src.contracts.dqv_models import DQVSuccessResponse, LaneResult
        from src.evaluation_harness.checks import LaneBSkippedVisibilityCheck

        check = LaneBSkippedVisibilityCheck()

        response = DQVSuccessResponse(
            run_id="run-1",
            trace_id="trace-1",
            idempotency_key="key-1",
            gate=GateDecision.PASS,
            lane_a_result=LaneResult(lane_name="lane_a", status=LaneStatus.PASS, message="OK"),
            lane_b_result=LaneResult(lane_name="lane_b", status=LaneStatus.PASS, message="OK"),
            cached=False,
        )

        # Expect SKIPPED but got PASS
        passed, msg = check.check({
            "response": response,
            "lane_b_should_be_skipped": True,
        })

        assert passed is False
        assert "Expected SKIPPED" in msg

    def test_lane_b_visibility_unexpected_skip(self) -> None:
        """Test LaneBSkippedVisibilityCheck fails on unexpected skip."""
        from src.contracts.common_models import GateDecision, LaneStatus
        from src.contracts.dqv_models import DQVSuccessResponse, LaneResult
        from src.evaluation_harness.checks import LaneBSkippedVisibilityCheck

        check = LaneBSkippedVisibilityCheck()

        response = DQVSuccessResponse(
            run_id="run-1",
            trace_id="trace-1",
            idempotency_key="key-1",
            gate=GateDecision.PASS,
            lane_a_result=LaneResult(lane_name="lane_a", status=LaneStatus.PASS, message="OK"),
            lane_b_result=LaneResult(lane_name="lane_b", status=LaneStatus.SKIPPED, message="Skipped"),
            cached=False,
        )

        # Should NOT be skipped but is
        passed, msg = check.check({
            "response": response,
            "lane_b_should_be_skipped": False,
        })

        assert passed is False
        assert "should_skip was False" in msg


# =============================================================================
# Artifact Store Edge Cases (Lines 137-138, 197-198)
# =============================================================================


class TestArtifactStoreEdgeCases:
    """Test artifact store edge cases."""

    def test_get_oserror(self, tmp_path: Path) -> None:
        """Test get handles OSError (not FileNotFoundError)."""
        from src.artifact_store_adapter.store import ArtifactStoreError, LocalArtifactStore

        store = LocalArtifactStore(tmp_path)

        # Create a file
        test_file = tmp_path / "test.txt"
        test_file.write_text("content")

        # Mock read_bytes to raise OSError
        with patch.object(Path, "read_bytes", side_effect=OSError("I/O error")):
            with pytest.raises(ArtifactStoreError) as exc_info:
                store.get("test.txt")

            assert exc_info.value.retryable is True
            assert "Failed to read" in str(exc_info.value)

    def test_delete_oserror_returns_false(self, tmp_path: Path) -> None:
        """Test delete returns False when OSError occurs."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        store = LocalArtifactStore(tmp_path)

        # Create a file
        test_file = tmp_path / "test.txt"
        test_file.write_text("content")

        # Mock unlink to raise OSError
        with patch.object(Path, "unlink", side_effect=OSError("Permission denied")):
            result = store.delete("test.txt")

        assert result is False


# =============================================================================
# Scenarios Edge Cases (Lines 188, 193, 257, 267)
# =============================================================================


class TestScenariosEdgeCases:
    """Test scenarios edge cases."""

    def test_clean_fixture_scenario_factories(self) -> None:
        """Test scenario factory functions create valid scenarios."""
        from src.evaluation_harness.scenarios import (
            E2EScenario,
            create_clean_fixture_scenario,
        )

        def mock_service_factory() -> MagicMock:
            return MagicMock()

        scenario = create_clean_fixture_scenario(
            service_factory=mock_service_factory,
            fixture_path="/tmp/fixtures",
        )

        assert isinstance(scenario, E2EScenario)
        assert scenario.name == "E2E_CleanFixtures_ExpectPass"

    def test_failure_injection_scenario_factories(self) -> None:
        """Test failure injection scenario factory."""
        from src.evaluation_harness.scenarios import (
            E2EScenario,
            create_failure_injection_scenario,
        )

        def mock_service_factory() -> MagicMock:
            return MagicMock()

        scenario = create_failure_injection_scenario(
            service_factory=mock_service_factory,
            corrupt_fixture_path="/tmp/corrupt",
            expected_error_retryable=True,
        )

        assert isinstance(scenario, E2EScenario)
        assert scenario.name == "E2E_CorruptFixtures_ExpectError"


# =============================================================================
# Additional Coverage for Mapper (Lines 61, 65, 167)
# =============================================================================


class TestMapperAdditionalCoverage:
    """Test mapper additional branches."""

    def test_map_to_data_df_with_race_and_ethnicity(self) -> None:
        """Test mapping with RACE and ETHNICITY columns."""
        import pandas as pd

        from src.lane_b_mdpt_dftest_runner.mapper import SyntheaToMDPTMapper

        mapper = SyntheaToMDPTMapper()

        patients_df = pd.DataFrame({
            "Id": ["P1"],
            "GENDER": ["M"],
            "BIRTHDATE": ["1990-01-01"],
            "RACE": ["white"],
            "ETHNICITY": ["nonhispanic"],
        })

        result = mapper.map_to_data_df(patients_df)

        assert "race_source_value" in result.columns
        assert "ethnicity_source_value" in result.columns

    def test_map_dataset_raises_on_missing_patients(self) -> None:
        """Test map_dataset raises MapperError when patients table missing."""
        from src.lane_b_mdpt_dftest_runner.mapper import MapperError, SyntheaToMDPTMapper

        mapper = SyntheaToMDPTMapper()

        with pytest.raises(MapperError) as exc_info:
            mapper.map_dataset({})

        assert "Missing 'patients' table" in str(exc_info.value)


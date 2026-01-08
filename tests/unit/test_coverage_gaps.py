"""Tests to close coverage gaps identified by the tier script.

This module covers missing lines in:
- lane_b_mdpt_dftest_runner/mapper.py (alternative column mappings)
- observability/telemetry.py (assertion helpers)
- data_access_adapters/readers.py (Windows paths, error handling)
- artifact_store_adapter/store.py (Windows paths, edge cases)
- evaluation_harness (checks, scenarios)
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest


# =============================================================================
# lane_b_mdpt_dftest_runner/mapper.py - Missing alternative column mappings
# =============================================================================


class TestMapperGaps:
    """Tests for mapper.py coverage gaps."""

    def test_map_to_data_df_patient_id_column(self) -> None:
        """Test mapping with PATIENT_ID column instead of Id."""
        from src.lane_b_mdpt_dftest_runner.mapper import SyntheaToMDPTMapper

        mapper = SyntheaToMDPTMapper()

        # Use PATIENT_ID instead of Id
        patients_df = pd.DataFrame({
            "PATIENT_ID": ["P1", "P2"],
            "sex": ["M", "F"],
        })

        result = mapper.map_to_data_df(patients_df)
        assert "person_id" in result.columns
        assert result["person_id"].tolist() == ["P1", "P2"]
        assert "gender_source_value" in result.columns

    def test_map_to_data_df_no_id_column(self) -> None:
        """Test mapping when no ID column exists (fallback to range)."""
        from src.lane_b_mdpt_dftest_runner.mapper import SyntheaToMDPTMapper

        mapper = SyntheaToMDPTMapper()

        # No ID column
        patients_df = pd.DataFrame({
            "name": ["Alice", "Bob"],
        })

        result = mapper.map_to_data_df(patients_df)
        assert "person_id" in result.columns
        assert list(result["person_id"]) == [0, 1]

    def test_map_to_measurement_df_with_date(self) -> None:
        """Test mapping observations with DATE column."""
        from src.lane_b_mdpt_dftest_runner.mapper import SyntheaToMDPTMapper

        mapper = SyntheaToMDPTMapper()

        observations_df = pd.DataFrame({
            "PATIENT": ["P1"],
            "CODE": ["123"],
            "VALUE": ["5.5"],
            "UNITS": ["mg/dL"],
            "DATE": ["2024-01-01"],
            "DESCRIPTION": ["Blood glucose"],
        })

        result = mapper.map_to_measurement_df(observations_df)
        assert "measurement_datetime" in result.columns
        assert "measurement_source_value" in result.columns

    def test_map_to_drug_df_with_stop_and_reason(self) -> None:
        """Test mapping medications with STOP and REASONDESCRIPTION columns."""
        from src.lane_b_mdpt_dftest_runner.mapper import SyntheaToMDPTMapper

        mapper = SyntheaToMDPTMapper()

        medications_df = pd.DataFrame({
            "PATIENT": ["P1"],
            "CODE": ["456"],
            "DESCRIPTION": ["Aspirin"],
            "START": ["2024-01-01"],
            "STOP": ["2024-02-01"],
            "REASONDESCRIPTION": ["Pain relief"],
        })

        result = mapper.map_to_drug_df(medications_df)
        assert "drug_exposure_end_datetime" in result.columns
        assert "drug_type_source_value" in result.columns

    def test_map_dataset_optional_tables_missing(self) -> None:
        """Test map_dataset when observations and medications are missing."""
        from src.lane_b_mdpt_dftest_runner.mapper import SyntheaToMDPTMapper

        mapper = SyntheaToMDPTMapper()

        tables = {
            "patients": pd.DataFrame({
                "Id": ["P1"],
                "GENDER": ["M"],
            }),
            # observations and medications missing
        }

        data_df, measurement_df, drug_df = mapper.map_dataset(tables)
        assert len(data_df) == 1
        assert len(measurement_df) == 0
        assert len(drug_df) == 0


# =============================================================================
# observability/telemetry.py - Assertion helpers
# =============================================================================


class TestTelemetryGaps:
    """Tests for telemetry.py coverage gaps."""

    def test_span_context_methods(self) -> None:
        """Test SpanContextImpl methods."""
        from src.contracts.common_models import ComponentName
        from src.observability.telemetry import SpanContextImpl

        ctx = SpanContextImpl("test-span", "trace-123", ComponentName.DQV_API_INTERFACE_LAYER)
        ctx.set_attribute("key", "value")
        ctx.set_status("OK", "All good")

        assert ctx._attributes == {"key": "value"}
        assert ctx._status == "OK"

    def test_span_context_record_exception(self) -> None:
        """Test SpanContextImpl exception recording."""
        from src.contracts.common_models import ComponentName
        from src.observability.telemetry import SpanContextImpl

        ctx = SpanContextImpl("test-span", "trace-123", ComponentName.DQV_API_INTERFACE_LAYER)
        ctx.record_exception(ValueError("Test error"))

        assert ctx._status == "ERROR"
        assert ctx._exception is not None

    def test_telemetry_impl_emit_with_metadata(self) -> None:
        """Test TelemetryImpl emit with optional fields."""
        from src.contracts.common_models import ComponentName, TelemetryEventType, TelemetryStatus
        from src.observability.telemetry import TelemetryImpl

        telemetry = TelemetryImpl(enable_otel=False)
        telemetry.emit_simple(
            TelemetryEventType.DQV_STARTED,
            trace_id="trace-123",
            run_id="run-1",
            component=ComponentName.DQV_API_INTERFACE_LAYER,
            status=TelemetryStatus.OK,
            idempotency_key="key-123",
            message="Test message",
            metadata={"custom": "data"},
        )
        # Should not raise

    def test_telemetry_impl_span_exception(self) -> None:
        """Test TelemetryImpl span with exception."""
        from src.contracts.common_models import ComponentName
        from src.observability.telemetry import TelemetryImpl

        telemetry = TelemetryImpl(enable_otel=False)

        with pytest.raises(ValueError):
            with telemetry.span("test-span", trace_id="trace-123", component=ComponentName.DQV_API_INTERFACE_LAYER):
                raise ValueError("Test error")

    def test_test_sink_get_events_by_type(self) -> None:
        """Test TelemetrySinkForTests get_events_by_type."""
        from src.contracts.common_models import ComponentName, TelemetryEventType, TelemetryStatus
        from src.observability.telemetry import TelemetrySinkForTests

        sink = TelemetrySinkForTests()
        sink.emit_simple(
            TelemetryEventType.DQV_STARTED,
            trace_id="trace-1",
            run_id="run-1",
            component=ComponentName.DQV_API_INTERFACE_LAYER,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )
        sink.emit_simple(
            TelemetryEventType.DQV_COMPLETED,
            trace_id="trace-1",
            run_id="run-1",
            component=ComponentName.LANE_A_TFDV_RUNNER,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )

        events_a = sink.get_events_by_type(TelemetryEventType.DQV_STARTED)
        assert len(events_a) == 1

    def test_test_sink_get_events_by_component(self) -> None:
        """Test TelemetrySinkForTests get_events_by_component."""
        from src.contracts.common_models import ComponentName, TelemetryEventType, TelemetryStatus
        from src.observability.telemetry import TelemetrySinkForTests

        sink = TelemetrySinkForTests()
        sink.emit_simple(
            TelemetryEventType.DQV_STARTED,
            trace_id="trace-1",
            run_id="run-1",
            component=ComponentName.LANE_A_TFDV_RUNNER,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )
        sink.emit_simple(
            TelemetryEventType.DQV_COMPLETED,
            trace_id="trace-1",
            run_id="run-1",
            component=ComponentName.LANE_B_MDPT_DFTEST_RUNNER,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )

        events = sink.get_events_by_component(ComponentName.LANE_A_TFDV_RUNNER)
        assert len(events) == 1

    def test_test_sink_assert_trace_propagated(self) -> None:
        """Test TelemetrySinkForTests assert_trace_id_propagated success."""
        from src.contracts.common_models import ComponentName, TelemetryEventType, TelemetryStatus
        from src.observability.telemetry import TelemetrySinkForTests

        sink = TelemetrySinkForTests()
        sink.emit_simple(
            TelemetryEventType.DQV_STARTED,
            trace_id="trace-123",
            run_id="run-1",
            component=ComponentName.DQV_API_INTERFACE_LAYER,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )
        sink.emit_simple(
            TelemetryEventType.DQV_COMPLETED,
            trace_id="trace-123",
            run_id="run-1",
            component=ComponentName.LANE_A_TFDV_RUNNER,
            status=TelemetryStatus.OK,
            idempotency_key="k1",
        )

        # Should not raise
        sink.assert_trace_id_propagated("trace-123")


# =============================================================================
# data_access_adapters/readers.py - Missing paths
# =============================================================================


class TestReadersGaps:
    """Tests for readers.py coverage gaps."""

    def test_csv_reader_file_not_found(self) -> None:
        """Test CSVReader handles missing file."""
        from src.data_access_adapters.readers import CSVReader, DatasetReaderError

        reader = CSVReader()
        with pytest.raises(DatasetReaderError) as exc_info:
            reader.read("/nonexistent/file.csv")

        assert exc_info.value.retryable is True

    def test_parquet_reader_file_not_found(self) -> None:
        """Test ParquetReader handles missing file."""
        from src.data_access_adapters.readers import DatasetReaderError, ParquetReader

        reader = ParquetReader()
        with pytest.raises(DatasetReaderError) as exc_info:
            reader.read("/nonexistent/file.parquet")

        assert exc_info.value.retryable is True

    def test_xlsx_reader_file_not_found(self) -> None:
        """Test XLSXReader handles missing file."""
        from src.data_access_adapters.readers import DatasetReaderError, XLSXReader

        reader = XLSXReader()
        with pytest.raises(DatasetReaderError) as exc_info:
            reader.read("/nonexistent/file.xlsx")

        assert exc_info.value.retryable is True

    def test_jsonl_reader_file_not_found(self) -> None:
        """Test JSONLReader handles missing file."""
        from src.data_access_adapters.readers import DatasetReaderError, JSONLReader

        reader = JSONLReader()
        with pytest.raises(DatasetReaderError) as exc_info:
            reader.read("/nonexistent/file.jsonl")

        assert exc_info.value.retryable is True


# =============================================================================
# artifact_store_adapter/store.py - Missing paths
# =============================================================================


class TestArtifactStoreGaps:
    """Tests for store.py coverage gaps."""

    def test_get_file_not_found(self, tmp_path: Path) -> None:
        """Test get raises ArtifactStoreError for missing file."""
        from src.artifact_store_adapter.store import ArtifactStoreError, LocalArtifactStore

        store = LocalArtifactStore(tmp_path)

        with pytest.raises(ArtifactStoreError) as exc_info:
            store.get("nonexistent.txt")

        assert exc_info.value.retryable is False
        assert "not found" in str(exc_info.value)

    def test_get_json_invalid_type(self, tmp_path: Path) -> None:
        """Test get_json raises error for non-dict/list JSON."""
        from src.artifact_store_adapter.store import ArtifactStoreError, LocalArtifactStore

        store = LocalArtifactStore(tmp_path)

        # Write a JSON file with a scalar value
        json_path = tmp_path / "scalar.json"
        json_path.write_text('"just a string"')

        with pytest.raises(ArtifactStoreError) as exc_info:
            store.get_json("scalar.json")

        assert "Expected dict or list" in str(exc_info.value)
        assert exc_info.value.retryable is False

    def test_delete_nonexistent(self, tmp_path: Path) -> None:
        """Test delete returns False for nonexistent file."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        store = LocalArtifactStore(tmp_path)
        result = store.delete("nonexistent.txt")
        assert result is False

    def test_list_dir_not_a_directory(self, tmp_path: Path) -> None:
        """Test list_dir returns empty for non-directory."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        store = LocalArtifactStore(tmp_path)

        # Create a file, not a directory
        test_file = tmp_path / "file.txt"
        test_file.write_text("content")

        result = store.list_dir("file.txt")
        assert result == []


# =============================================================================
# evaluation_harness gaps
# =============================================================================


class TestEvaluationHarnessGaps:
    """Tests for evaluation_harness coverage gaps."""

    def test_idempotency_check_missing_responses(self) -> None:
        """Test IdempotencyCheck with missing responses."""
        from src.evaluation_harness.checks import IdempotencyCheck

        check = IdempotencyCheck()
        passed, msg = check.check({})
        assert passed is False
        assert "Missing" in msg

    def test_trace_propagation_check_missing_trace_id(self) -> None:
        """Test TracePropagationCheck with missing trace_id."""
        from src.evaluation_harness.checks import TracePropagationCheck

        check = TracePropagationCheck()
        passed, msg = check.check({})
        assert passed is False
        assert "expected_trace_id" in msg

    def test_trace_propagation_check_no_events(self) -> None:
        """Test TracePropagationCheck with no events."""
        from src.evaluation_harness.checks import TracePropagationCheck

        check = TracePropagationCheck()
        passed, msg = check.check({"expected_trace_id": "trace-123", "events": []})
        assert passed is False
        assert "No events" in msg

    def test_artifact_stability_check_missing_key(self) -> None:
        """Test ArtifactStabilityCheck with missing key."""
        from src.evaluation_harness.checks import ArtifactStabilityCheck

        check = ArtifactStabilityCheck()
        passed, msg = check.check({})
        assert passed is False
        assert "idempotency_key" in msg

    def test_lane_b_skipped_visibility_missing_response(self) -> None:
        """Test LaneBSkippedVisibilityCheck with missing response."""
        from src.evaluation_harness.checks import LaneBSkippedVisibilityCheck

        check = LaneBSkippedVisibilityCheck()
        passed, msg = check.check({})
        assert passed is False
        assert "Missing response" in msg

    def test_gating_policy_check_missing_gate(self) -> None:
        """Test GatingPolicyCheck with missing expected_gate."""
        from src.evaluation_harness.checks import GatingPolicyCheck

        check = GatingPolicyCheck()
        mock_response = MagicMock()
        passed, msg = check.check({"response": mock_response})
        assert passed is False
        assert "expected_gate" in msg


class TestScenariosGaps:
    """Tests for scenarios.py coverage gaps."""

    def test_scenario_step_with_assertions(self) -> None:
        """Test ScenarioStep with assertion functions."""
        from src.evaluation_harness.scenarios import ScenarioStep

        def test_action() -> str:
            return "result"

        def test_assertion(result: str) -> tuple[bool, str]:
            return result == "result", "Check passed"

        step = ScenarioStep(
            name="test-step",
            description="A test step",
            action=test_action,
            assertions=[test_assertion],
        )

        assert step.name == "test-step"
        assert len(step.assertions) == 1

    def test_e2e_scenario_run_with_exception(self) -> None:
        """Test E2EScenario handles step exceptions."""
        from src.evaluation_harness.scenarios import E2EScenario, ScenarioStep

        def failing_action(**kwargs: Any) -> None:
            raise ValueError("Step failed!")

        scenario = E2EScenario(
            name="test-scenario",
            description="Test scenario",
            setup_fn=lambda: {},
            steps=[
                ScenarioStep(
                    name="failing-step",
                    description="This step fails",
                    action=failing_action,
                    assertions=[],
                )
            ],
        )

        passed, results = scenario.run()
        assert passed is False
        assert "exception" in results[0][2].lower()

    def test_e2e_scenario_run_assertion_failure(self) -> None:
        """Test E2EScenario handles assertion failures."""
        from src.evaluation_harness.scenarios import E2EScenario, ScenarioStep

        def ok_action(**kwargs: Any) -> str:
            return "result"

        def failing_assertion(result: str) -> tuple[bool, str]:
            return False, "Assertion failed"

        scenario = E2EScenario(
            name="test-scenario",
            description="Test scenario",
            setup_fn=lambda: {},
            steps=[
                ScenarioStep(
                    name="ok-step",
                    description="Step with failing assertion",
                    action=ok_action,
                    assertions=[failing_assertion],
                )
            ],
        )

        passed, results = scenario.run()
        assert passed is False
        assert results[0][1] is False

    def test_e2e_scenario_with_teardown(self) -> None:
        """Test E2EScenario calls teardown."""
        from src.evaluation_harness.scenarios import E2EScenario, ScenarioStep

        teardown_called = []

        def teardown_fn(context: dict[str, Any]) -> None:
            teardown_called.append(True)

        scenario = E2EScenario(
            name="test-scenario",
            description="Test scenario",
            setup_fn=lambda: {},
            steps=[
                ScenarioStep(
                    name="noop-step",
                    description="No-op step",
                    action=lambda **kwargs: None,
                    assertions=[],
                )
            ],
            teardown_fn=teardown_fn,
        )

        scenario.run()
        assert len(teardown_called) == 1

    def test_e2e_scenario_all_pass(self) -> None:
        """Test E2EScenario with all passing assertions."""
        from src.evaluation_harness.scenarios import E2EScenario, ScenarioStep

        def good_action(**kwargs: Any) -> str:
            return "success"

        def good_assertion(result: str) -> tuple[bool, str]:
            return True, "Passed"

        scenario = E2EScenario(
            name="test-scenario",
            description="Test scenario",
            setup_fn=lambda: {"initial": "value"},
            steps=[
                ScenarioStep(
                    name="good-step",
                    description="Step that passes",
                    action=good_action,
                    assertions=[good_assertion],
                )
            ],
        )

        passed, results = scenario.run()
        assert passed is True
        assert results[0][1] is True

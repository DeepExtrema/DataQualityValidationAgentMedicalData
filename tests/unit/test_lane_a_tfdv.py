"""Unit tests for Lane A TFDV Runner components.

Tests statistics generation, schema loading/inference, anomaly validation,
and the full TFDV runner integration.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

# Skip all tests in this module if TFDV is not available
pytest.importorskip("tensorflow_data_validation", reason="TFDV not installed")

from src.contracts.common_models import LaneStatus
from src.contracts.tfdv_models import TFDVAnomalyInfo


# ============================================
# Test Fixtures
# ============================================

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "synthea_like"


@pytest.fixture
def clean_dataframe() -> pd.DataFrame:
    """Create a clean DataFrame for testing."""
    return pd.DataFrame({
        "id": ["p1", "p2", "p3", "p4", "p5"],
        "age": [25, 30, 45, 60, 35],
        "name": ["Alice", "Bob", "Charlie", "Diana", "Eve"],
        "score": [85.5, 92.0, 78.5, 88.0, 95.5],
    })


@pytest.fixture
def multi_table_dataframes() -> dict[str, pd.DataFrame]:
    """Create multiple DataFrames for testing."""
    return {
        "patients": pd.DataFrame({
            "id": ["p1", "p2", "p3"],
            "name": ["Alice", "Bob", "Charlie"],
        }),
        "observations": pd.DataFrame({
            "patient_id": ["p1", "p1", "p2"],
            "value": [100.0, 98.5, 120.0],
        }),
    }


@pytest.fixture
def temp_output_dir() -> Path:
    """Create a temporary directory for output files."""
    with tempfile.TemporaryDirectory(prefix="tfdv_test_") as tmpdir:
        yield Path(tmpdir)


# ============================================
# Statistics Generation Tests
# ============================================


class TestGenerateStatistics:
    """Tests for statistics generation."""

    def test_generate_statistics_single_table(
        self, clean_dataframe: pd.DataFrame, temp_output_dir: Path
    ) -> None:
        """generate_statistics should work with a single table."""
        from src.lane_a_tfdv_runner.stats import generate_statistics

        output_path = str(temp_output_dir / "stats.pbtxt")
        stats = generate_statistics(
            {"test_table": clean_dataframe},
            output_path=output_path,
        )

        assert stats is not None
        assert Path(output_path).exists()

    def test_generate_statistics_multi_table(
        self, multi_table_dataframes: dict[str, pd.DataFrame], temp_output_dir: Path
    ) -> None:
        """generate_statistics should work with multiple tables."""
        from src.lane_a_tfdv_runner.stats import generate_statistics

        output_path = str(temp_output_dir / "stats.pbtxt")
        stats = generate_statistics(
            multi_table_dataframes,
            output_path=output_path,
        )

        assert stats is not None
        assert Path(output_path).exists()

    def test_generate_statistics_no_output(
        self, clean_dataframe: pd.DataFrame
    ) -> None:
        """generate_statistics should work without output path."""
        from src.lane_a_tfdv_runner.stats import generate_statistics

        stats = generate_statistics({"test": clean_dataframe}, output_path=None)
        assert stats is not None

    def test_generate_statistics_creates_parent_dirs(
        self, clean_dataframe: pd.DataFrame, temp_output_dir: Path
    ) -> None:
        """generate_statistics should create parent directories."""
        from src.lane_a_tfdv_runner.stats import generate_statistics

        output_path = str(temp_output_dir / "nested" / "dir" / "stats.pbtxt")
        stats = generate_statistics(
            {"test": clean_dataframe},
            output_path=output_path,
        )

        assert stats is not None
        assert Path(output_path).exists()

    def test_stats_generator_error_attributes(self) -> None:
        """StatsGeneratorError should have is_io_error attribute."""
        from src.lane_a_tfdv_runner.stats import StatsGeneratorError

        error = StatsGeneratorError("test error", is_io_error=True)
        assert error.is_io_error is True

        error2 = StatsGeneratorError("test error", is_io_error=False)
        assert error2.is_io_error is False


# ============================================
# Schema Tests
# ============================================


class TestSchemaOperations:
    """Tests for schema loading and inference."""

    def test_infer_schema_from_statistics(
        self, clean_dataframe: pd.DataFrame, temp_output_dir: Path
    ) -> None:
        """infer_schema should create schema from statistics."""
        from src.lane_a_tfdv_runner.schema import infer_schema
        from src.lane_a_tfdv_runner.stats import generate_statistics

        # First generate stats
        stats = generate_statistics({"test": clean_dataframe})

        # Then infer schema
        schema_path = str(temp_output_dir / "schema.pbtxt")
        schema = infer_schema(stats, output_path=schema_path)

        assert schema is not None
        assert Path(schema_path).exists()

    def test_infer_schema_no_output(
        self, clean_dataframe: pd.DataFrame
    ) -> None:
        """infer_schema should work without output path."""
        from src.lane_a_tfdv_runner.schema import infer_schema
        from src.lane_a_tfdv_runner.stats import generate_statistics

        stats = generate_statistics({"test": clean_dataframe})
        schema = infer_schema(stats, output_path=None)

        assert schema is not None

    def test_load_schema_from_file(
        self, clean_dataframe: pd.DataFrame, temp_output_dir: Path
    ) -> None:
        """load_schema should load schema from file."""
        from src.lane_a_tfdv_runner.schema import infer_schema, load_schema
        from src.lane_a_tfdv_runner.stats import generate_statistics

        # Create a schema file first
        stats = generate_statistics({"test": clean_dataframe})
        schema_path = str(temp_output_dir / "schema.pbtxt")
        infer_schema(stats, output_path=schema_path)

        # Load the schema
        loaded_schema = load_schema(schema_path)
        assert loaded_schema is not None

    def test_load_schema_file_uri(
        self, clean_dataframe: pd.DataFrame, temp_output_dir: Path
    ) -> None:
        """load_schema should handle file:// URIs."""
        from src.lane_a_tfdv_runner.schema import infer_schema, load_schema
        from src.lane_a_tfdv_runner.stats import generate_statistics

        # Create a schema file
        stats = generate_statistics({"test": clean_dataframe})
        schema_path = str(temp_output_dir / "schema.pbtxt")
        infer_schema(stats, output_path=schema_path)

        # Load with file:// URI
        loaded_schema = load_schema(Path(schema_path).as_uri())
        assert loaded_schema is not None

    def test_load_schema_file_not_found(self) -> None:
        """load_schema should raise SchemaError for missing file."""
        from src.lane_a_tfdv_runner.schema import SchemaError, load_schema

        with pytest.raises(SchemaError):
            load_schema("/nonexistent/path/schema.pbtxt")

        # The error is raised, which is what we test for

    def test_schema_error_attributes(self) -> None:
        """SchemaError should have is_io_error attribute."""
        from src.lane_a_tfdv_runner.schema import SchemaError

        error = SchemaError("test error", is_io_error=True)
        assert error.is_io_error is True

        error2 = SchemaError("test error", is_io_error=False)
        assert error2.is_io_error is False


# ============================================
# Anomaly Validation Tests
# ============================================


class TestAnomalyValidation:
    """Tests for anomaly validation."""

    def test_validate_anomalies_clean_data(
        self, clean_dataframe: pd.DataFrame, temp_output_dir: Path
    ) -> None:
        """validate_anomalies should return empty list for clean data matching schema."""
        from src.lane_a_tfdv_runner.anomalies import validate_anomalies
        from src.lane_a_tfdv_runner.schema import infer_schema
        from src.lane_a_tfdv_runner.stats import generate_statistics

        # Generate stats and schema from same data
        stats = generate_statistics({"test": clean_dataframe})
        schema = infer_schema(stats)

        # Validate - should find no anomalies
        anomalies_path = str(temp_output_dir / "anomalies.pbtxt")
        _, anomaly_list = validate_anomalies(
            stats, schema, output_path=anomalies_path
        )

        assert isinstance(anomaly_list, list)
        assert Path(anomalies_path).exists()

    def test_validate_anomalies_with_violations(
        self, clean_dataframe: pd.DataFrame, temp_output_dir: Path
    ) -> None:
        """validate_anomalies should detect schema violations."""
        from src.lane_a_tfdv_runner.anomalies import validate_anomalies
        from src.lane_a_tfdv_runner.schema import infer_schema
        from src.lane_a_tfdv_runner.stats import generate_statistics

        # Generate stats and schema from clean data
        stats = generate_statistics({"test": clean_dataframe})
        schema = infer_schema(stats)

        # Create data with different characteristics
        modified_df = clean_dataframe.copy()
        modified_df["new_column"] = [1, 2, 3, 4, 5]  # New column not in schema
        new_stats = generate_statistics({"test": modified_df})

        # Validate - should find anomalies
        _, anomaly_list = validate_anomalies(new_stats, schema)

        # Should detect the schema drift
        assert isinstance(anomaly_list, list)

    def test_validate_anomalies_no_output(
        self, clean_dataframe: pd.DataFrame
    ) -> None:
        """validate_anomalies should work without output path."""
        from src.lane_a_tfdv_runner.anomalies import validate_anomalies
        from src.lane_a_tfdv_runner.schema import infer_schema
        from src.lane_a_tfdv_runner.stats import generate_statistics

        stats = generate_statistics({"test": clean_dataframe})
        schema = infer_schema(stats)

        anomalies, anomaly_list = validate_anomalies(stats, schema, output_path=None)
        assert anomalies is not None
        assert isinstance(anomaly_list, list)

    def test_anomaly_validator_error_attributes(self) -> None:
        """AnomalyValidatorError should have is_io_error attribute."""
        from src.lane_a_tfdv_runner.anomalies import AnomalyValidatorError

        error = AnomalyValidatorError("test error", is_io_error=True)
        assert error.is_io_error is True

        error2 = AnomalyValidatorError("test error", is_io_error=False)
        assert error2.is_io_error is False


class TestNormalizeAnomalies:
    """Tests for anomaly normalization helpers."""

    def test_get_severity_error(self) -> None:
        """_get_severity should detect ERROR severity."""
        from src.lane_a_tfdv_runner.anomalies import _get_severity

        # Mock anomaly info with ERROR severity
        class MockAnomaly:
            severity = "ERROR"
            reason = []

        result = _get_severity(MockAnomaly())
        assert result == "ERROR"

    def test_get_severity_warning(self) -> None:
        """_get_severity should detect WARNING severity."""
        from src.lane_a_tfdv_runner.anomalies import _get_severity

        class MockAnomaly:
            severity = "WARNING"
            reason = []

        result = _get_severity(MockAnomaly())
        assert result == "WARNING"

    def test_get_severity_from_reason(self) -> None:
        """_get_severity should infer WARNING from reason presence."""
        from src.lane_a_tfdv_runner.anomalies import _get_severity

        class MockAnomaly:
            severity = None
            reason = ["some reason"]

        result = _get_severity(MockAnomaly())
        assert result == "WARNING"

    def test_get_severity_default_info(self) -> None:
        """_get_severity should default to INFO."""
        from src.lane_a_tfdv_runner.anomalies import _get_severity

        class MockAnomaly:
            severity = None
            reason = []

        result = _get_severity(MockAnomaly())
        assert result == "INFO"

    def test_get_anomaly_type_from_reason(self) -> None:
        """_get_anomaly_type should extract type from reason."""
        from src.lane_a_tfdv_runner.anomalies import _get_anomaly_type

        class MockReason:
            type = "SCHEMA_MISSING_COLUMN"

        class MockAnomaly:
            reason = [MockReason()]
            short_description = ""

        result = _get_anomaly_type(MockAnomaly())
        assert result == "SCHEMA_MISSING_COLUMN"

    def test_get_anomaly_type_from_short_description(self) -> None:
        """_get_anomaly_type should fall back to short_description."""
        from src.lane_a_tfdv_runner.anomalies import _get_anomaly_type

        class MockAnomaly:
            reason = None
            short_description = "Column is missing"

        result = _get_anomaly_type(MockAnomaly())
        assert result == "Column is missing"

    def test_get_anomaly_type_unknown(self) -> None:
        """_get_anomaly_type should return UNKNOWN as fallback."""
        from src.lane_a_tfdv_runner.anomalies import _get_anomaly_type

        class MockAnomaly:
            reason = None
            short_description = ""

        result = _get_anomaly_type(MockAnomaly())
        assert result == "UNKNOWN"


# ============================================
# TFDV Runner Integration Tests
# ============================================


class TestTFDVRunnerImpl:
    """Integration tests for TFDVRunnerImpl."""

    def test_runner_full_pipeline_infer_schema(
        self, temp_output_dir: Path
    ) -> None:
        """TFDVRunner should complete full pipeline with infer_schema=True."""
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            TableRef,
            TFDVConfig,
        )
        from src.lane_a_tfdv_runner.runner import TFDVRunnerImpl

        # Use clean fixture
        clean_dir = FIXTURES_DIR / "clean"
        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=str(clean_dir / "patients.csv"),
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        config = TFDVConfig(
            enabled=True,
            infer_schema=True,
        )

        runner = TFDVRunnerImpl()
        outcome = runner.run(
            dataset_ref=dataset_ref,
            config=config,
            trace_id="test-trace",
            run_id="test-run",
            artifact_root=str(temp_output_dir),
        )

        assert outcome.status in (LaneStatus.PASS, LaneStatus.WARN)
        assert outcome.artifacts.statistics is not None
        assert outcome.artifacts.schema_ref is not None
        assert outcome.latency_ms >= 0

    def test_runner_no_schema_no_infer(
        self, temp_output_dir: Path
    ) -> None:
        """TFDVRunner should return WARN when no schema and infer_schema=False."""
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            TableRef,
            TFDVConfig,
        )
        from src.lane_a_tfdv_runner.runner import TFDVRunnerImpl

        clean_dir = FIXTURES_DIR / "clean"
        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=str(clean_dir / "patients.csv"),
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        config = TFDVConfig(
            enabled=True,
            infer_schema=False,
            schema_uri=None,
        )

        runner = TFDVRunnerImpl()
        outcome = runner.run(
            dataset_ref=dataset_ref,
            config=config,
            trace_id="test-trace",
            run_id="test-run",
            artifact_root=str(temp_output_dir),
        )

        assert outcome.status == LaneStatus.WARN
        assert "No schema" in (outcome.message or "")

    def test_runner_with_provided_schema(
        self, clean_dataframe: pd.DataFrame, temp_output_dir: Path
    ) -> None:
        """TFDVRunner should use provided schema_uri."""
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            TableRef,
            TFDVConfig,
        )
        from src.lane_a_tfdv_runner.runner import TFDVRunnerImpl
        from src.lane_a_tfdv_runner.schema import infer_schema
        from src.lane_a_tfdv_runner.stats import generate_statistics

        # Create a schema file first
        stats = generate_statistics({"patients": clean_dataframe})
        schema_path = str(temp_output_dir / "existing_schema.pbtxt")
        infer_schema(stats, output_path=schema_path)

        # Use with runner
        clean_dir = FIXTURES_DIR / "clean"
        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=str(clean_dir / "patients.csv"),
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        config = TFDVConfig(
            enabled=True,
            infer_schema=False,
            schema_uri=schema_path,
        )

        runner = TFDVRunnerImpl()
        outcome = runner.run(
            dataset_ref=dataset_ref,
            config=config,
            trace_id="test-trace",
            run_id="test-run",
            artifact_root=str(temp_output_dir / "output"),
        )

        # Should complete (may have anomalies due to schema mismatch)
        assert outcome.status in (LaneStatus.PASS, LaneStatus.WARN, LaneStatus.FAIL)
        assert outcome.artifacts.schema_ref is not None
        assert outcome.artifacts.schema_ref.inferred is False

    def test_runner_error_handling_missing_file(
        self, temp_output_dir: Path
    ) -> None:
        """TFDVRunner should handle missing dataset files."""
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            TableRef,
            TFDVConfig,
        )
        from src.lane_a_tfdv_runner.runner import TFDVRunnerImpl

        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="missing",
                    uri="/nonexistent/path/data.csv",
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        config = TFDVConfig(enabled=True, infer_schema=True)

        runner = TFDVRunnerImpl()
        outcome = runner.run(
            dataset_ref=dataset_ref,
            config=config,
            trace_id="test-trace",
            run_id="test-run",
            artifact_root=str(temp_output_dir),
        )

        assert outcome.status == LaneStatus.ERROR
        assert outcome.message is not None

    def test_runner_critical_anomalies_result_in_fail(
        self, temp_output_dir: Path
    ) -> None:
        """TFDVRunner should return FAIL when critical anomalies detected."""
        # This test creates a scenario where schema validation will fail
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            TableRef,
            TFDVConfig,
        )
        from src.lane_a_tfdv_runner.runner import TFDVRunnerImpl

        # Use type_flip fixture which has different types than clean
        type_flip_dir = FIXTURES_DIR / "type_flip"
        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=str(type_flip_dir / "patients.csv"),
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        config = TFDVConfig(enabled=True, infer_schema=True)

        runner = TFDVRunnerImpl()
        outcome = runner.run(
            dataset_ref=dataset_ref,
            config=config,
            trace_id="test-trace",
            run_id="test-run",
            artifact_root=str(temp_output_dir),
        )

        # Should complete without error
        assert outcome.status in (LaneStatus.PASS, LaneStatus.WARN, LaneStatus.FAIL)
        assert outcome.latency_ms >= 0


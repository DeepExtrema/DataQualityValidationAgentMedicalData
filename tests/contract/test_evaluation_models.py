"""Contract tests for EvaluationReport and related models.

Tests strictness: extra fields rejected, frozen models.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError


class TestRunMetadata:
    """Test RunMetadata model strictness."""

    def test_valid_metadata(self) -> None:
        """Valid RunMetadata should be created."""
        from src.contracts.evaluation_models import RunMetadata

        metadata = RunMetadata(
            timestamp="2024-01-15T10:30:00Z",
            python_version="3.11.9",
            agent_version="0.1.1",
            commit_hash="abc123def",
        )
        assert metadata.timestamp == "2024-01-15T10:30:00Z"
        assert metadata.python_version == "3.11.9"

    def test_extra_fields_rejected(self) -> None:
        """Extra fields should be rejected."""
        from src.contracts.evaluation_models import RunMetadata

        with pytest.raises(ValidationError) as exc_info:
            RunMetadata(
                timestamp="2024-01-15T10:30:00Z",
                python_version="3.11.9",
                agent_version="0.1.1",
                commit_hash=None,
                extra="bad",  # type: ignore[call-arg]
            )
        assert "extra_forbidden" in str(exc_info.value)


class TestLaneOutcome:
    """Test LaneOutcome model."""

    def test_ran_outcome(self) -> None:
        """LaneOutcome for a lane that ran."""
        from src.contracts.evaluation_models import LaneOutcome

        outcome = LaneOutcome(
            lane_name="lane_a",
            ran=True,
            skipped_reason=None,
            duration_seconds=1.5,
        )
        assert outcome.ran is True
        assert outcome.skipped_reason is None

    def test_skipped_outcome(self) -> None:
        """LaneOutcome for a lane that was skipped."""
        from src.contracts.evaluation_models import LaneOutcome

        outcome = LaneOutcome(
            lane_name="lane_b",
            ran=False,
            skipped_reason="Missing required tables",
            duration_seconds=None,
        )
        assert outcome.ran is False
        assert outcome.skipped_reason == "Missing required tables"

    def test_extra_fields_rejected(self) -> None:
        """Extra fields should be rejected."""
        from src.contracts.evaluation_models import LaneOutcome

        with pytest.raises(ValidationError):
            LaneOutcome(
                lane_name="lane_a",
                ran=True,
                skipped_reason=None,
                duration_seconds=1.0,
                unknown="bad",  # type: ignore[call-arg]
            )


class TestEvaluationConfig:
    """Test EvaluationConfig model."""

    def test_valid_config(self) -> None:
        """Valid EvaluationConfig should be created."""
        from src.contracts.evaluation_models import EvaluationConfig

        config = EvaluationConfig(
            dataset_id="test_dataset",
            run_mode="full",
            timeout_seconds=300,
            seed=42,
        )
        assert config.dataset_id == "test_dataset"
        assert config.seed == 42

    def test_defaults(self) -> None:
        """EvaluationConfig should have defaults."""
        from src.contracts.evaluation_models import EvaluationConfig

        config = EvaluationConfig(dataset_id="test")
        assert config.run_mode == "full"
        assert config.timeout_seconds == 300
        assert config.seed == 42

    def test_extra_fields_rejected(self) -> None:
        """Extra fields should be rejected."""
        from src.contracts.evaluation_models import EvaluationConfig

        with pytest.raises(ValidationError):
            EvaluationConfig(
                dataset_id="test",
                secret="bad",  # type: ignore[call-arg]
            )


class TestEvaluationMetrics:
    """Test EvaluationMetrics model."""

    def test_valid_metrics(self) -> None:
        """Valid EvaluationMetrics should be created."""
        from src.contracts.evaluation_models import (
            DataQualityMetrics,
            EvaluationMetrics,
            ObservabilityMetrics,
            QualityMetrics,
            ReliabilityMetrics,
        )

        metrics = EvaluationMetrics(
            quality=QualityMetrics(
                gate_decision="PASS",
                anomaly_count=0,
                test_failure_count=0,
            ),
            reliability=ReliabilityMetrics(
                total_duration_seconds=5.0,
                timeout_occurred=False,
                error_count=0,
            ),
            data_quality=DataQualityMetrics(
                overall_missingness_rate=0.02,
                duplicate_row_rate=0.0,
                schema_drift_detected=False,
            ),
            observability=ObservabilityMetrics(
                trace_id_present=True,
                execution_log_present=True,
                telemetry_events_count=10,
            ),
        )
        assert metrics.quality.gate_decision == "PASS"

    def test_extra_fields_rejected(self) -> None:
        """Extra fields should be rejected."""
        from src.contracts.evaluation_models import (
            DataQualityMetrics,
            EvaluationMetrics,
            ObservabilityMetrics,
            QualityMetrics,
            ReliabilityMetrics,
        )

        with pytest.raises(ValidationError):
            EvaluationMetrics(
                quality=QualityMetrics(
                    gate_decision="PASS",
                    anomaly_count=0,
                    test_failure_count=0,
                ),
                reliability=ReliabilityMetrics(
                    total_duration_seconds=5.0,
                    timeout_occurred=False,
                    error_count=0,
                ),
                data_quality=DataQualityMetrics(
                    overall_missingness_rate=0.0,
                    duplicate_row_rate=0.0,
                    schema_drift_detected=False,
                ),
                observability=ObservabilityMetrics(
                    trace_id_present=True,
                    execution_log_present=True,
                    telemetry_events_count=10,
                ),
                secret="bad",  # type: ignore[call-arg]
            )


class TestEvaluationReport:
    """Test EvaluationReport model strictness."""

    def test_valid_report(self) -> None:
        """Valid EvaluationReport should be created."""
        from src.contracts.evaluation_models import (
            DataQualityMetrics,
            EvaluationConfig,
            EvaluationMetrics,
            EvaluationReport,
            LaneOutcome,
            ObservabilityMetrics,
            QualityMetrics,
            ReliabilityMetrics,
            RunMetadata,
        )

        report = EvaluationReport(
            metadata=RunMetadata(
                timestamp="2024-01-15T10:30:00Z",
                python_version="3.11.9",
                agent_version="0.1.1",
                commit_hash=None,
            ),
            config=EvaluationConfig(dataset_id="test"),
            dataset_fingerprint="abc123",
            lane_outcomes=[
                LaneOutcome(
                    lane_name="lane_a",
                    ran=True,
                    skipped_reason=None,
                    duration_seconds=1.0,
                ),
            ],
            metrics=EvaluationMetrics(
                quality=QualityMetrics(
                    gate_decision="PASS",
                    anomaly_count=0,
                    test_failure_count=0,
                ),
                reliability=ReliabilityMetrics(
                    total_duration_seconds=5.0,
                    timeout_occurred=False,
                    error_count=0,
                ),
                data_quality=DataQualityMetrics(
                    overall_missingness_rate=0.0,
                    duplicate_row_rate=0.0,
                    schema_drift_detected=False,
                ),
                observability=ObservabilityMetrics(
                    trace_id_present=True,
                    execution_log_present=True,
                    telemetry_events_count=5,
                ),
            ),
        )
        assert report.dataset_fingerprint == "abc123"
        assert len(report.lane_outcomes) == 1

    def test_frozen_model(self) -> None:
        """EvaluationReport should be frozen."""
        from src.contracts.evaluation_models import (
            DataQualityMetrics,
            EvaluationConfig,
            EvaluationMetrics,
            EvaluationReport,
            LaneOutcome,
            ObservabilityMetrics,
            QualityMetrics,
            ReliabilityMetrics,
            RunMetadata,
        )

        report = EvaluationReport(
            metadata=RunMetadata(
                timestamp="2024-01-15T10:30:00Z",
                python_version="3.11.9",
                agent_version="0.1.1",
                commit_hash=None,
            ),
            config=EvaluationConfig(dataset_id="test"),
            dataset_fingerprint="abc123",
            lane_outcomes=[
                LaneOutcome(
                    lane_name="lane_a",
                    ran=True,
                    skipped_reason=None,
                    duration_seconds=1.0,
                ),
            ],
            metrics=EvaluationMetrics(
                quality=QualityMetrics(
                    gate_decision="PASS",
                    anomaly_count=0,
                    test_failure_count=0,
                ),
                reliability=ReliabilityMetrics(
                    total_duration_seconds=5.0,
                    timeout_occurred=False,
                    error_count=0,
                ),
                data_quality=DataQualityMetrics(
                    overall_missingness_rate=0.0,
                    duplicate_row_rate=0.0,
                    schema_drift_detected=False,
                ),
                observability=ObservabilityMetrics(
                    trace_id_present=True,
                    execution_log_present=True,
                    telemetry_events_count=5,
                ),
            ),
        )
        with pytest.raises(ValidationError):
            report.dataset_fingerprint = "modified"  # type: ignore[misc]

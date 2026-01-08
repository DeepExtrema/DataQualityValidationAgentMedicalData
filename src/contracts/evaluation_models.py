"""Strict Pydantic v2 models for evaluation configuration and reports.

All models use:
- extra="forbid" to reject unknown fields
- frozen=True to ensure immutability
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class RunMetadata(BaseModel):
    """Metadata about the evaluation run environment."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    timestamp: str
    python_version: str
    agent_version: str | None = None
    commit_hash: str | None = None


class LaneOutcome(BaseModel):
    """Outcome of a single lane (A or B) execution."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    lane_name: str
    ran: bool
    skipped_reason: str | None = None
    duration_seconds: float | None = None


class EvaluationConfig(BaseModel):
    """Configuration for an evaluation run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str
    run_mode: str = "full"
    timeout_seconds: int = 300
    seed: int = 42


class QualityMetrics(BaseModel):
    """Quality/correctness metrics from agent outputs."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    gate_decision: str
    anomaly_count: int
    test_failure_count: int


class ReliabilityMetrics(BaseModel):
    """Reliability metrics (timing, errors)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    total_duration_seconds: float
    timeout_occurred: bool
    error_count: int


class DataQualityMetrics(BaseModel):
    """Data quality metrics computed from dataset."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    overall_missingness_rate: float
    duplicate_row_rate: float
    schema_drift_detected: bool


class ObservabilityMetrics(BaseModel):
    """Observability/logging completeness metrics."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    trace_id_present: bool
    execution_log_present: bool
    telemetry_events_count: int


class EvaluationMetrics(BaseModel):
    """Complete metrics for an evaluation run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    quality: QualityMetrics
    reliability: ReliabilityMetrics
    data_quality: DataQualityMetrics
    observability: ObservabilityMetrics


class EvaluationReport(BaseModel):
    """Complete evaluation report written to reports/ folder."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    metadata: RunMetadata
    config: EvaluationConfig
    dataset_fingerprint: str
    lane_outcomes: list[LaneOutcome]
    metrics: EvaluationMetrics

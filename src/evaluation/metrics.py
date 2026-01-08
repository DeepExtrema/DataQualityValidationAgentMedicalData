"""Evaluation metrics computation.

Computes quality, reliability, data quality, and observability metrics.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

from src.contracts.evaluation_models import (
    DataQualityMetrics,
    EvaluationMetrics,
    LaneOutcome,
    ObservabilityMetrics,
    QualityMetrics,
    ReliabilityMetrics,
)

if TYPE_CHECKING:
    from src.contracts.dqv_models import DQVSuccessResponse


def compute_data_quality_metrics(
    tables: dict[str, pd.DataFrame],
) -> DataQualityMetrics:
    """Compute data quality metrics from loaded tables.

    Args:
        tables: Dict mapping table name to DataFrame

    Returns:
        DataQualityMetrics with computed values
    """
    if not tables:
        return DataQualityMetrics(
            overall_missingness_rate=0.0,
            duplicate_row_rate=0.0,
            schema_drift_detected=False,
        )

    total_cells = 0
    missing_cells = 0
    total_rows = 0
    duplicate_rows = 0

    for df in tables.values():
        total_cells += df.size
        missing_cells += df.isna().sum().sum()
        total_rows += len(df)
        duplicate_rows += len(df) - len(df.drop_duplicates())

    missingness_rate = missing_cells / total_cells if total_cells > 0 else 0.0
    duplicate_rate = duplicate_rows / total_rows if total_rows > 0 else 0.0

    return DataQualityMetrics(
        overall_missingness_rate=float(missingness_rate),
        duplicate_row_rate=float(duplicate_rate),
        schema_drift_detected=False,
    )


def compute_quality_metrics(
    lane_outcomes: list[LaneOutcome],
    dqv_response: "DQVSuccessResponse | None" = None,
) -> QualityMetrics:
    """Compute quality metrics from lane outcomes.

    Args:
        lane_outcomes: List of lane execution outcomes
        dqv_response: Optional DQV response for additional metrics

    Returns:
        QualityMetrics with computed values
    """
    # Count lanes that ran and any failures
    lanes_ran = sum(1 for o in lane_outcomes if o.ran)
    lanes_total = len(lane_outcomes)

    # Determine gate decision
    if lanes_ran == lanes_total:
        gate_decision = "PASS"
    elif lanes_ran > 0:
        gate_decision = "WARN"
    else:
        gate_decision = "FAIL"

    # Get anomaly/failure counts from DQV response if available
    anomaly_count = 0
    test_failure_count = 0

    if dqv_response is not None:
        if dqv_response.lane_a_result:
            anomaly_count = len(dqv_response.lane_a_result.findings)
        if dqv_response.lane_b_result:
            test_failure_count = len(dqv_response.lane_b_result.findings)

    return QualityMetrics(
        gate_decision=gate_decision,
        anomaly_count=anomaly_count,
        test_failure_count=test_failure_count,
    )


def compute_reliability_metrics(
    lane_outcomes: list[LaneOutcome],
    total_duration: float,
    timeout_occurred: bool = False,
) -> ReliabilityMetrics:
    """Compute reliability metrics.

    Args:
        lane_outcomes: List of lane execution outcomes
        total_duration: Total duration in seconds
        timeout_occurred: Whether a timeout occurred

    Returns:
        ReliabilityMetrics with computed values
    """
    # Count errors (lanes that didn't run due to errors)
    error_count = sum(
        1 for o in lane_outcomes
        if not o.ran and o.skipped_reason and "error" in o.skipped_reason.lower()
    )

    return ReliabilityMetrics(
        total_duration_seconds=total_duration,
        timeout_occurred=timeout_occurred,
        error_count=error_count,
    )


def aggregate_metrics(
    tables: dict[str, pd.DataFrame],
    lane_outcomes: list[LaneOutcome],
    total_duration: float,
    dqv_response: "DQVSuccessResponse | None" = None,
    timeout_occurred: bool = False,
) -> EvaluationMetrics:
    """Aggregate all metrics into EvaluationMetrics.

    Args:
        tables: Loaded tables
        lane_outcomes: Lane execution outcomes
        total_duration: Total duration in seconds
        dqv_response: Optional DQV response
        timeout_occurred: Whether a timeout occurred

    Returns:
        Complete EvaluationMetrics
    """
    return EvaluationMetrics(
        quality=compute_quality_metrics(lane_outcomes, dqv_response),
        reliability=compute_reliability_metrics(lane_outcomes, total_duration, timeout_occurred),
        data_quality=compute_data_quality_metrics(tables),
        observability=ObservabilityMetrics(
            trace_id_present=True,
            execution_log_present=True,
            telemetry_events_count=len(lane_outcomes),
        ),
    )

"""Observability checks for trace/log completeness.

Validates that required observability artifacts are present.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple


class ObservabilityCheckResult(NamedTuple):
    """Result of an observability check."""

    trace_id_present: bool
    execution_log_present: bool
    telemetry_events_count: int
    issues: list[str]


def check_trace_presence(trace_id: str | None) -> bool:
    """Check if a valid trace ID is present.

    Args:
        trace_id: The trace ID to check

    Returns:
        True if trace ID is valid
    """
    if trace_id is None:
        return False
    return len(trace_id) > 0


def check_execution_log(artifacts_dir: Path | None) -> bool:
    """Check if execution log is present in artifacts.

    Args:
        artifacts_dir: Directory containing artifacts

    Returns:
        True if execution log exists
    """
    if artifacts_dir is None:
        return False

    # Look for common execution log files
    log_patterns = [
        "execution_log.json",
        "execution.log",
        "dqv_report.json",
    ]

    for pattern in log_patterns:
        if (artifacts_dir / pattern).exists():
            return True

    return False


def check_telemetry_events(events_file: Path | None) -> int:
    """Count telemetry events from events file.

    Args:
        events_file: Path to telemetry events file

    Returns:
        Number of telemetry events
    """
    if events_file is None or not events_file.exists():
        return 0

    try:
        import json
        with open(events_file, encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return len(data)
            return 1
    except Exception:
        return 0


def run_observability_checks(
    trace_id: str | None,
    artifacts_dir: Path | None = None,
    events_file: Path | None = None,
) -> ObservabilityCheckResult:
    """Run all observability checks.

    Args:
        trace_id: Trace ID from the run
        artifacts_dir: Directory containing artifacts
        events_file: Path to telemetry events file

    Returns:
        ObservabilityCheckResult with all checks
    """
    issues: list[str] = []

    trace_present = check_trace_presence(trace_id)
    if not trace_present:
        issues.append("Missing or empty trace_id")

    log_present = check_execution_log(artifacts_dir)
    if not log_present:
        issues.append("Execution log not found")

    events_count = check_telemetry_events(events_file)
    if events_count == 0:
        issues.append("No telemetry events recorded")

    return ObservabilityCheckResult(
        trace_id_present=trace_present,
        execution_log_present=log_present,
        telemetry_events_count=events_count,
        issues=issues,
    )

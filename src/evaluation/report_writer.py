"""Report artifact writer (JSON + Markdown).

Writes evaluation reports to the reports directory.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.contracts.dataset_models import DatasetManifest
    from src.contracts.evaluation_models import EvaluationConfig, EvaluationReport
    from src.datasets.fingerprint import DatasetFingerprint


class ReportWriter:
    """Writes evaluation reports to disk."""

    def __init__(self, reports_root: Path | str = Path("reports")) -> None:
        """Initialize the report writer.

        Args:
            reports_root: Root directory for reports
        """
        self._reports_root = Path(reports_root)

    def write_report(
        self,
        report: "EvaluationReport",
        manifest: "DatasetManifest",
        fingerprint: "DatasetFingerprint",
        config: "EvaluationConfig",
    ) -> Path:
        """Write a complete evaluation report.

        Creates:
        - report.json
        - report.md
        - run_config.json
        - dataset_manifest.json
        - dataset_fingerprint.json
        - pointers.json

        Args:
            report: The evaluation report
            manifest: Dataset manifest
            fingerprint: Dataset fingerprint
            config: Evaluation config

        Returns:
            Path to the report directory
        """
        # Create report directory
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        fp_prefix = fingerprint.combined_hash[:8]
        report_dir = self._reports_root / manifest.dataset_id / f"{timestamp}__{fp_prefix}"
        report_dir.mkdir(parents=True, exist_ok=True)

        # Write report.json
        self._write_json(report_dir / "report.json", report.model_dump())

        # Write report.md
        self._write_markdown(report_dir / "report.md", report, manifest)

        # Write run_config.json
        self._write_json(report_dir / "run_config.json", config.model_dump())

        # Write dataset_manifest.json
        self._write_json(report_dir / "dataset_manifest.json", manifest.model_dump())

        # Write dataset_fingerprint.json
        self._write_json(report_dir / "dataset_fingerprint.json", fingerprint.model_dump())

        # Write pointers.json (URIs to all artifacts)
        pointers = {
            "report": str(report_dir / "report.json"),
            "report_md": str(report_dir / "report.md"),
            "config": str(report_dir / "run_config.json"),
            "manifest": str(report_dir / "dataset_manifest.json"),
            "fingerprint": str(report_dir / "dataset_fingerprint.json"),
        }
        self._write_json(report_dir / "pointers.json", pointers)

        return report_dir

    def _write_json(self, path: Path, data: dict) -> None:
        """Write data as JSON."""
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str)

    def _write_markdown(
        self,
        path: Path,
        report: "EvaluationReport",
        manifest: "DatasetManifest",
    ) -> None:
        """Write report as Markdown."""
        lines = [
            f"# Evaluation Report: {manifest.display_name}",
            "",
            f"**Dataset ID:** {manifest.dataset_id}",
            f"**Timestamp:** {report.metadata.timestamp}",
            f"**Fingerprint:** {report.dataset_fingerprint}",
            "",
            "## Summary",
            "",
            f"- **Gate Decision:** {report.metrics.quality.gate_decision}",
            f"- **Anomalies:** {report.metrics.quality.anomaly_count}",
            f"- **Test Failures:** {report.metrics.quality.test_failure_count}",
            f"- **Duration:** {report.metrics.reliability.total_duration_seconds:.2f}s",
            "",
            "## Lane Outcomes",
            "",
        ]

        for outcome in report.lane_outcomes:
            status = "Ran" if outcome.ran else "Skipped"
            reason = f" ({outcome.skipped_reason})" if outcome.skipped_reason else ""
            duration = f" - {outcome.duration_seconds:.3f}s" if outcome.duration_seconds else ""
            lines.append(f"- **{outcome.lane_name}:** {status}{reason}{duration}")

        lines.extend([
            "",
            "## Data Quality",
            "",
            f"- **Missingness Rate:** {report.metrics.data_quality.overall_missingness_rate:.2%}",
            f"- **Duplicate Rate:** {report.metrics.data_quality.duplicate_row_rate:.2%}",
            f"- **Schema Drift:** {'Yes' if report.metrics.data_quality.schema_drift_detected else 'No'}",
            "",
            "## Observability",
            "",
            f"- **Trace ID Present:** {'Yes' if report.metrics.observability.trace_id_present else 'No'}",
            f"- **Execution Log Present:** {'Yes' if report.metrics.observability.execution_log_present else 'No'}",
            f"- **Telemetry Events:** {report.metrics.observability.telemetry_events_count}",
        ])

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

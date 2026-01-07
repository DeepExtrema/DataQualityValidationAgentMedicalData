"""Artifact path building utilities.

Provides deterministic path generation based on idempotency_key.
"""

from __future__ import annotations

from pathlib import Path


class ArtifactPathBuilder:
    """Builds deterministic artifact paths based on trace_id and idempotency_key.

    Path structure: {base}/{trace_id}/{idempotency_key}/{artifact_name}

    This ensures:
    - Same idempotency_key -> same artifact paths
    - Artifacts are organized by trace for debugging
    """

    def __init__(
        self,
        base_path: str | Path = "artifacts",
        *,
        use_file_uri: bool = True,
    ) -> None:
        """Initialize the path builder.

        Args:
            base_path: Base directory for artifacts
            use_file_uri: Whether to prefix paths with file://
        """
        self._base_path = Path(base_path)
        self._use_file_uri = use_file_uri

    def get_run_dir(self, trace_id: str, idempotency_key: str) -> str:
        """Get the directory for a specific run.

        Args:
            trace_id: Trace ID
            idempotency_key: Idempotency key

        Returns:
            Path to run directory
        """
        path = self._base_path / trace_id / idempotency_key
        return self._format_path(path)

    def get_artifact_path(
        self,
        trace_id: str,
        idempotency_key: str,
        artifact_name: str,
    ) -> str:
        """Get the path for a specific artifact.

        Args:
            trace_id: Trace ID
            idempotency_key: Idempotency key
            artifact_name: Name of the artifact file

        Returns:
            Full path to artifact
        """
        path = self._base_path / trace_id / idempotency_key / artifact_name
        return self._format_path(path)

    def _format_path(self, path: Path) -> str:
        """Format path, optionally adding file:// prefix."""
        path_str = str(path.resolve())
        if self._use_file_uri:
            return f"file://{path_str}"
        return path_str

    # Standard artifact names
    DQV_GATE = "dqv_gate.json"
    DQV_REPORT_JSON = "dqv_report.json"
    DQV_REPORT_MD = "dqv_report.md"

    # Lane A artifacts
    TFDV_SCHEMA = "tfdv_schema.pbtxt"
    TFDV_STATS = "tfdv_stats.pbtxt"
    TFDV_ANOMALIES = "tfdv_anomalies.pbtxt"

    # Lane B artifacts (with placeholders for diagnosis/region)
    @staticmethod
    def mdpt_diagnoses_results(diagnosis: str, region: str) -> str:
        """Get filename for MDPT diagnoses results."""
        clean_diagnosis = diagnosis.replace(" ", "_")
        clean_region = region.replace(" ", "_")
        return f"test_results_diagnoses_{clean_diagnosis}_{clean_region}.json"

    @staticmethod
    def mdpt_measurements_results(diagnosis: str, region: str) -> str:
        """Get filename for MDPT measurements results."""
        clean_diagnosis = diagnosis.replace(" ", "_")
        clean_region = region.replace(" ", "_")
        return f"test_results_measurements_{clean_diagnosis}_{clean_region}.json"

    @staticmethod
    def mdpt_drugs_results(diagnosis: str, region: str) -> str:
        """Get filename for MDPT drugs results."""
        clean_diagnosis = diagnosis.replace(" ", "_")
        clean_region = region.replace(" ", "_")
        return f"test_results_drugs_{clean_diagnosis}_{clean_region}.json"


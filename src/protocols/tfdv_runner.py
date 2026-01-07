"""Protocol for Lane A: TFDV Runner."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol


if TYPE_CHECKING:
    from src.contracts.dqv_models import DatasetRef, TFDVConfig
    from src.contracts.tfdv_models import TFDVOutcome


class TFDVRunner(Protocol):
    """Protocol for Lane A: TFDV Runner.

    Runs TFDV: statistics generation, schema load/infer, anomaly validation.
    Uses tensorflow-data-validation APIs - does not reimplement.
    """

    def run(
        self,
        dataset_ref: "DatasetRef",
        config: "TFDVConfig",
        *,
        trace_id: str,
        run_id: str,
        artifact_root: str,
    ) -> "TFDVOutcome":
        """Run TFDV validation on the dataset.

        Args:
            dataset_ref: Reference to dataset tables
            config: TFDV configuration
            trace_id: Trace ID for telemetry
            run_id: Run ID for this invocation
            artifact_root: Root directory for artifacts

        Returns:
            TFDVOutcome with status, artifacts, and findings

        Raises:
            TFDVError: On TFDV failures (wrapped appropriately)
        """
        ...  # pragma: no cover


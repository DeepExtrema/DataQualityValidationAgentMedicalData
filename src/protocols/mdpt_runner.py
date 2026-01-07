"""Protocol for Lane B: MDPT/DFtest Runner."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol


if TYPE_CHECKING:
    from src.contracts.dqv_models import DatasetRef, MDPTConfig
    from src.contracts.mdpt_models import MDPTOutcome


class MDPTRunner(Protocol):
    """Protocol for Lane B: MDPT/DFtest Runner.

    Runs MDPT reference test packs (curated or generated).
    Uses the mdpt package from ./mdpt-main - does not reimplement.
    """

    def run(
        self,
        dataset_ref: "DatasetRef",
        config: "MDPTConfig",
        *,
        trace_id: str,
        run_id: str,
        artifact_root: str,
    ) -> "MDPTOutcome":
        """Run MDPT validation on the dataset.

        Args:
            dataset_ref: Reference to dataset tables
            config: MDPT configuration
            trace_id: Trace ID for telemetry
            run_id: Run ID for this invocation
            artifact_root: Root directory for artifacts

        Returns:
            MDPTOutcome with status, artifacts, and test results

        Raises:
            MDPTError: On MDPT failures (wrapped appropriately)
        """
        ...  # pragma: no cover

    def check_prerequisites(self, config: "MDPTConfig") -> tuple[bool, str | None]:
        """Check if prerequisites for running are met.

        For generated_pack mode, checks for required env vars.
        For curated_pack mode, checks for pack availability.

        Args:
            config: MDPT configuration

        Returns:
            Tuple of (prerequisites_met, reason_if_not)
        """
        ...  # pragma: no cover


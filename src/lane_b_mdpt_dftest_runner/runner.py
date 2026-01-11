"""Lane B: MDPT/DFtest Runner implementation.

Orchestrates reference test pack execution with proper isolation via subprocess.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import TYPE_CHECKING

from src.artifact_store_adapter.store import LocalArtifactStore
from src.contracts.common_models import ArtifactURI, LaneStatus
from src.contracts.dqv_models import MDPTMode
from src.contracts.mdpt_models import (
    MDPTArtifacts,
    MDPTOutcome,
    ReferencePackRef,
)
from src.data_access_adapters.readers import read_dataset
from src.lane_b_mdpt_dftest_runner.mapper import MapperError, SyntheaToMDPTMapper
from src.lane_b_mdpt_dftest_runner.generated_pack_executor import (
    GeneratedPackExecutor,
)
from src.lane_b_mdpt_dftest_runner.pack_validator import (
    PackValidationError,
    PackValidator,
)
from src.lane_b_mdpt_dftest_runner.reference_pack import ReferencePackManager
from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector
from src.lane_b_mdpt_dftest_runner.subprocess_executor import SubprocessExecutor


if TYPE_CHECKING:
    from src.contracts.dqv_models import DatasetRef, MDPTConfig


class MDPTRunnerImpl:
    """MDPT/DFtest Runner implementation.

    Supports both curated_pack and generated_pack modes.
    Uses SubprocessExecutor for isolated pack execution.
    """

    def __init__(
        self,
        curated_packs_dir: str | Path | None = None,
        mdpt_repo_path: str | Path | None = None,
        artifact_store: LocalArtifactStore | None = None,
        timeout_seconds: int = 1200,  # Increased to 1200 (20 minutes) for LLM calls
    ) -> None:
        """Initialize the runner.

        Args:
            curated_packs_dir: Directory containing curated packs
            mdpt_repo_path: Path to mdpt-main repository
            artifact_store: Artifact store for persisting outputs
            timeout_seconds: Subprocess timeout in seconds
        """
        # Set default packs directory if not provided
        if curated_packs_dir is None:
            curated_packs_dir = Path(__file__).parent / "packs"

        self._packs_root = Path(curated_packs_dir)
        self._pack_manager = ReferencePackManager(
            curated_packs_dir=curated_packs_dir,
            mdpt_repo_path=mdpt_repo_path,
        )
        self._mapper = SyntheaToMDPTMapper()
        self._results_collector = MDPTResultsCollector()
        self._validator = PackValidator()

        # Create artifact store if not provided
        self._artifact_store = artifact_store or LocalArtifactStore()
        self._executor = SubprocessExecutor(
            artifact_store=self._artifact_store,
            timeout_seconds=timeout_seconds,
        )

        # Create generated pack executor if mdpt_repo_path is provided
        if mdpt_repo_path:
            self._generated_pack_executor = GeneratedPackExecutor(
                mdpt_repo_path=Path(mdpt_repo_path),
                artifact_store=self._artifact_store,
                timeout_seconds=timeout_seconds,
            )
        else:
            self._generated_pack_executor = None

    def check_prerequisites(self, config: "MDPTConfig") -> tuple[bool, str | None]:
        """Check if prerequisites for running are met.

        Args:
            config: MDPT configuration

        Returns:
            Tuple of (prerequisites_met, reason_if_not)
        """
        if config.mode == MDPTMode.GENERATED_PACK:
            return self._pack_manager.check_generated_pack_prerequisites()

        # For curated_pack mode, check if pack exists
        pack_id = config.pack_id or "default"
        pack_path = self._packs_root / pack_id
        if not pack_path.is_dir():
            return False, f"Curated pack not found: {pack_id}"

        return True, None

    def run(
        self,
        dataset_ref: "DatasetRef",
        config: "MDPTConfig",
        *,
        trace_id: str,
        run_id: str,
        artifact_root: str,
    ) -> MDPTOutcome:
        """Run MDPT validation.

        Args:
            dataset_ref: Reference to dataset tables
            config: MDPT configuration
            trace_id: Trace ID for telemetry
            run_id: Run ID for this invocation
            artifact_root: Root directory for artifacts

        Returns:
            MDPTOutcome with status, artifacts, and test results
        """
        start_time = time.time()

        try:
            # 1. Load and map dataset
            tables = read_dataset(dataset_ref)
            data_df, measurement_df, drug_df = self._mapper.map_dataset(tables)

            # 2. Get pack reference based on mode
            if config.mode == MDPTMode.CURATED_PACK:
                outcome = self._run_curated_pack(
                    config=config,
                    data_df=data_df,
                    measurement_df=measurement_df,
                    drug_df=drug_df,
                    artifact_root=artifact_root,
                    start_time=start_time,
                )
            else:
                outcome = self._run_generated_pack(
                    config=config,
                    data_df=data_df,
                    measurement_df=measurement_df,
                    drug_df=drug_df,
                    artifact_root=artifact_root,
                    start_time=start_time,
                )

            return outcome

        except MapperError as e:
            # Mapper failure due to dataset shape - return SKIPPED/WARN
            latency_ms = int((time.time() - start_time) * 1000)
            return MDPTOutcome(
                status=LaneStatus.SKIPPED,
                message=f"Dataset mapping failed: {e}",
                latency_ms=latency_ms,
            )

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            return MDPTOutcome(
                status=LaneStatus.ERROR,
                message=f"MDPT error: {e}",
                latency_ms=latency_ms,
            )

    def _run_curated_pack(
        self,
        config: "MDPTConfig",
        data_df: "pd.DataFrame",  # type: ignore[name-defined]
        measurement_df: "pd.DataFrame",  # type: ignore[name-defined]
        drug_df: "pd.DataFrame",  # type: ignore[name-defined]
        artifact_root: str,
        start_time: float,
    ) -> MDPTOutcome:
        """Run validation with a curated pack using subprocess execution."""
        import pandas as pd

        pack_id = config.pack_id or "default"
        pack_path = self._packs_root / pack_id

        # 1. Validate pack
        try:
            manifest = self._validator.validate(pack_path, self._packs_root)
        except PackValidationError as e:
            latency_ms = int((time.time() - start_time) * 1000)
            return MDPTOutcome(
                status=LaneStatus.ERROR,
                message=f"Invalid pack '{pack_id}': {e}",
                latency_ms=latency_ms,
            )

        # 2. Create reference pack ref
        pack_ref = ReferencePackRef(
            pack_id=manifest.pack_id,
            pack_version=manifest.pack_version,
            mode=MDPTMode.CURATED_PACK,
            diagnosis=manifest.diagnosis,
            region=manifest.region,
        )

        # 3. Execute via subprocess
        exec_result = self._executor.execute(
            pack_path=pack_path,
            packs_root=self._packs_root,
            manifest=manifest,
            data_df=data_df,
            measurement_df=measurement_df,
            drug_df=drug_df,
            artifact_root=artifact_root,
        )

        latency_ms = int((time.time() - start_time) * 1000)

        # 4. Handle execution errors
        if exec_result.status == "TIMEOUT":
            return MDPTOutcome(
                status=LaneStatus.ERROR,
                message="Pack execution timed out",
                reference_pack=pack_ref,
                latency_ms=latency_ms,
            )

        if exec_result.status == "ERROR":
            return MDPTOutcome(
                status=LaneStatus.ERROR,
                message=exec_result.error_message or "Pack execution failed",
                reference_pack=pack_ref,
                latency_ms=latency_ms,
            )

        # 5. Collect results from output files
        test_results = self._results_collector.collect_from_directory(
            Path(artifact_root)
        )
        summary = self._results_collector.compute_summary(test_results)
        status = self._results_collector.determine_status(summary)

        # 6. Build artifacts
        artifacts = MDPTArtifacts(
            diagnoses_results=ArtifactURI(
                uri=f"file://{artifact_root}/test_results_diagnoses.json"
            ),
            measurements_results=ArtifactURI(
                uri=f"file://{artifact_root}/test_results_measurements.json"
            ),
            drugs_results=ArtifactURI(
                uri=f"file://{artifact_root}/test_results_drugs.json"
            ),
        )

        return MDPTOutcome(
            status=status,
            artifacts=artifacts,
            summary=summary,
            test_results=test_results,
            reference_pack=pack_ref,
            score=summary.pass_rate,
            latency_ms=latency_ms,
            message=f"Ran {summary.total_tests} tests from pack {pack_id}",
        )

    def _run_generated_pack(
        self,
        config: "MDPTConfig",
        data_df: "pd.DataFrame",  # type: ignore[name-defined]
        measurement_df: "pd.DataFrame",  # type: ignore[name-defined]
        drug_df: "pd.DataFrame",  # type: ignore[name-defined]
        artifact_root: str,
        start_time: float,
    ) -> MDPTOutcome:
        """Run validation with a generated pack.

        This mode requires external API keys and should only be used
        in external test runs.
        """
        latency_ms = int((time.time() - start_time) * 1000)

        # Check if we should actually run
        if not os.environ.get("DQV_ALLOW_GENERATED_PACK"):
            return MDPTOutcome(
                status=LaneStatus.SKIPPED,
                message="generated_pack mode requires DQV_ALLOW_GENERATED_PACK=1",
                latency_ms=latency_ms,
            )

        # Check if executor is available
        if not self._generated_pack_executor:
            return MDPTOutcome(
                status=LaneStatus.ERROR,
                message="Generated pack executor not initialized (mdpt_repo_path not provided)",
                latency_ms=latency_ms,
            )

        # Create pack reference
        pack_ref = ReferencePackRef(
            pack_id=f"generated_{config.diagnosis}_{config.region}",
            pack_version="generated",
            mode=MDPTMode.GENERATED_PACK,
            diagnosis=config.diagnosis,
            region=config.region,
        )

        # Execute generated pack
        result = self._generated_pack_executor.execute(
            data_df=data_df,
            measurement_df=measurement_df,
            drug_df=drug_df,
            artifact_root=artifact_root,
        )

        latency_ms = int((time.time() - start_time) * 1000)

        # Handle preflight failure
        if result.status == "PREFLIGHT_FAILED":
            return MDPTOutcome(
                status=LaneStatus.ERROR,
                message=f"Preflight check failed: {result.error_message}",
                reference_pack=pack_ref,
                latency_ms=latency_ms,
            )

        # Handle execution error
        if result.status == "ERROR":
            return MDPTOutcome(
                status=LaneStatus.ERROR,
                message=f"MDPT execution failed: {result.error_message}",
                reference_pack=pack_ref,
                latency_ms=latency_ms,
            )

        # Success - collect results
        test_results = self._results_collector.collect_from_directory(
            Path(artifact_root)
        )
        summary = self._results_collector.compute_summary(test_results)
        status = self._results_collector.determine_status(summary)

        # Build artifacts
        artifacts = MDPTArtifacts(
            diagnoses_results=ArtifactURI(
                uri=f"file://{artifact_root}/test_results_diagnoses.json"
            ),
            measurements_results=ArtifactURI(
                uri=f"file://{artifact_root}/test_results_measurements.json"
            ),
            drugs_results=ArtifactURI(
                uri=f"file://{artifact_root}/test_results_drugs.json"
            ),
        )

        return MDPTOutcome(
            status=status,
            artifacts=artifacts,
            summary=summary,
            test_results=test_results,
            reference_pack=pack_ref,
            score=summary.pass_rate,
            latency_ms=latency_ms,
            message=f"Generated pack executed: {summary.total_tests} tests",
        )

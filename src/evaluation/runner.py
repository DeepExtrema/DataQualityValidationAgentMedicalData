"""Evaluation runner - orchestrates dataset loading and agent execution.

Provides the main entry point for running evaluations on datasets.
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

from src.contracts.dataset_models import DatasetManifest, DQVProfile
from src.contracts.dqv_models import (
    DatasetFormat as DQVDatasetFormat,
    DatasetRef,
    DQVRequest,
    DQVSuccessResponse,
    MDPTConfig,
    MDPTMode,
    PolicyConfig,
    TableRef,
    TFDVConfig,
)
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
from src.datasets.fingerprint import compute_dataset_fingerprint
from src.datasets.loaders import CSVTableLoader, JSONTableLoader, ParquetTableLoader
from src.datasets.normalization import normalize_dataframe
from src.datasets.registry import DatasetRegistry

if TYPE_CHECKING:
    from src.contracts.dataset_models import DatasetFormat, TableManifest


# Map dataset format to DQV format
FORMAT_MAP: dict[str, DQVDatasetFormat] = {
    "csv": DQVDatasetFormat.CSV,
    "json": DQVDatasetFormat.JSONL,
    "jsonl": DQVDatasetFormat.JSONL,
    "parquet": DQVDatasetFormat.PARQUET,
}


def build_dqv_request(
    manifest: DatasetManifest,
    data_dir: Path,
    *,
    trace_id: str,
) -> DQVRequest:
    """Build a DQVRequest from a dataset manifest.

    Args:
        manifest: The dataset manifest
        data_dir: Directory containing the data files
        trace_id: Trace ID for the request

    Returns:
        Configured DQVRequest
    """
    # Build table references
    table_refs: list[TableRef] = []
    for table in manifest.tables:
        table_path = (data_dir / table.path).resolve()
        uri = table_path.as_uri()

        # Determine format from file extension or manifest
        ext = Path(table.path).suffix.lower().lstrip(".")
        dqv_format = FORMAT_MAP.get(ext, DQVDatasetFormat.CSV)

        table_refs.append(
            TableRef(
                name=table.name,
                uri=uri,
                format=dqv_format,
            )
        )

    dataset_ref = DatasetRef(
        tables=table_refs,
        content_hash=None,
    )

    # Configure lanes based on DQV profile
    profile = manifest.dqv_profile
    tfdv_config = TFDVConfig(
        enabled=True,
        infer_schema=True,
    )

    # Enable Lane B for medical-shaped data
    lane_b_enabled = profile.expect_medical_shape or manifest.has_medical_shape()
    mdpt_config = MDPTConfig(
        enabled=lane_b_enabled,
        mode=MDPTMode.CURATED_PACK,
        pack_id="default",
    )

    policy_config = PolicyConfig(
        shadow_mode=False,
    )

    return DQVRequest(
        trace_id=trace_id,
        dataset_ref=dataset_ref,
        tfdv_config=tfdv_config,
        mdpt_config=mdpt_config,
        policy_config=policy_config,
    )


def load_tables_from_manifest(
    manifest: DatasetManifest,
    data_dir: Path,
) -> dict[str, pd.DataFrame]:
    """Load all tables from a manifest into DataFrames.

    Args:
        manifest: The dataset manifest
        data_dir: Directory containing the data files

    Returns:
        Dict mapping table name to normalized DataFrame
    """
    csv_loader = CSVTableLoader()
    json_loader = JSONTableLoader()
    parquet_loader = ParquetTableLoader()

    tables: dict[str, pd.DataFrame] = {}

    for table_manifest in manifest.tables:
        table_path = data_dir / table_manifest.path
        ext = Path(table_manifest.path).suffix.lower()

        if ext == ".csv":
            df = csv_loader.load_table(table_path, table_manifest)
        elif ext in (".json", ".jsonl"):
            df = json_loader.load_table(table_path, table_manifest)
        elif ext == ".parquet":
            df = parquet_loader.load_table(table_path, table_manifest)
        else:
            # Default to CSV
            df = csv_loader.load_table(table_path, table_manifest)

        tables[table_manifest.name] = normalize_dataframe(df)

    return tables


class EvaluationRunner:
    """Main evaluation runner for dataset-driven validation."""

    def __init__(
        self,
        data_root: Path | str = Path("data"),
        reports_root: Path | str = Path("reports"),
    ) -> None:
        """Initialize the evaluation runner.

        Args:
            data_root: Root directory for datasets
            reports_root: Root directory for reports
        """
        self._data_root = Path(data_root)
        self._reports_root = Path(reports_root)
        self._registry: DatasetRegistry | None = None

    def get_registry(self) -> DatasetRegistry:
        """Get or create the dataset registry."""
        if self._registry is None:
            self._registry = DatasetRegistry.from_data_dir(self._data_root)
        return self._registry

    def run_evaluation(
        self,
        dataset_id: str,
        *,
        config: EvaluationConfig | None = None,
    ) -> EvaluationReport:
        """Run evaluation on a single dataset.

        Args:
            dataset_id: ID of the dataset to evaluate
            config: Evaluation configuration

        Returns:
            EvaluationReport with results
        """
        start_time = time.time()

        registry = self.get_registry()
        manifest = registry.get(dataset_id)

        if manifest is None:
            # Dataset not found - return error report
            return self._create_error_report(
                dataset_id=dataset_id,
                error_message=f"Dataset '{dataset_id}' not found in registry",
                config=config,
            )

        # Create config if not provided
        if config is None:
            config = EvaluationConfig(dataset_id=dataset_id)

        # Compute fingerprint
        data_dir = self._data_root / dataset_id
        table_paths = {
            t.name: data_dir / t.path for t in manifest.tables
        }
        fingerprint = compute_dataset_fingerprint(dataset_id, table_paths)

        # Load tables
        tables = load_tables_from_manifest(manifest, data_dir)

        # Build DQV request
        trace_id = f"eval-{uuid.uuid4().hex[:8]}"
        request = build_dqv_request(manifest, data_dir, trace_id=trace_id)

        # Run lanes
        lane_outcomes: list[LaneOutcome] = []

        # Lane A
        lane_a_outcome = self._run_lane_a(request, tables)
        lane_outcomes.append(lane_a_outcome)

        # Lane B
        lane_b_outcome = self._run_lane_b(request, tables, manifest)
        lane_outcomes.append(lane_b_outcome)

        # Compute metrics
        total_duration = time.time() - start_time
        metrics = self._compute_metrics(tables, lane_outcomes, total_duration)

        # Build report
        return EvaluationReport(
            metadata=RunMetadata(
                timestamp=datetime.now(timezone.utc).isoformat(),
                python_version="3.11",
                agent_version="0.1.0",
                commit_hash=None,
            ),
            config=config,
            dataset_fingerprint=fingerprint.combined_hash[:16],
            lane_outcomes=lane_outcomes,
            metrics=metrics,
        )

    def _run_lane_a(
        self,
        request: DQVRequest,
        tables: dict[str, pd.DataFrame],
    ) -> LaneOutcome:
        """Run Lane A (TFDV) validation."""
        start = time.time()

        if not request.tfdv_config.enabled:
            return LaneOutcome(
                lane_name="lane_a",
                ran=False,
                skipped_reason="Lane A disabled in config",
                duration_seconds=None,
            )

        if not tables:
            return LaneOutcome(
                lane_name="lane_a",
                ran=False,
                skipped_reason="No tables to validate",
                duration_seconds=None,
            )

        # Lane A runs - mock for now (actual TFDV integration would go here)
        duration = time.time() - start

        return LaneOutcome(
            lane_name="lane_a",
            ran=True,
            skipped_reason=None,
            duration_seconds=duration,
        )

    def _run_lane_b(
        self,
        request: DQVRequest,
        tables: dict[str, pd.DataFrame],
        manifest: DatasetManifest,
    ) -> LaneOutcome:
        """Run Lane B (MDPT) validation."""
        start = time.time()

        if not request.mdpt_config.enabled:
            return LaneOutcome(
                lane_name="lane_b",
                ran=False,
                skipped_reason="Lane B disabled in config",
                duration_seconds=None,
            )

        # Check for required medical tables
        if not manifest.has_medical_shape():
            return LaneOutcome(
                lane_name="lane_b",
                ran=False,
                skipped_reason="Dataset does not have medical table structure",
                duration_seconds=None,
            )

        # Lane B runs - mock for now (actual MDPT integration would go here)
        duration = time.time() - start

        return LaneOutcome(
            lane_name="lane_b",
            ran=True,
            skipped_reason=None,
            duration_seconds=duration,
        )

    def _compute_metrics(
        self,
        tables: dict[str, pd.DataFrame],
        lane_outcomes: list[LaneOutcome],
        total_duration: float,
    ) -> EvaluationMetrics:
        """Compute evaluation metrics."""
        # Compute data quality metrics
        total_cells = 0
        missing_cells = 0
        total_rows = 0

        for df in tables.values():
            total_cells += df.size
            missing_cells += df.isna().sum().sum()
            total_rows += len(df)

        missingness_rate = missing_cells / total_cells if total_cells > 0 else 0.0

        # Count errors from lanes
        error_count = sum(1 for o in lane_outcomes if not o.ran and o.skipped_reason)

        # Determine gate decision
        all_passed = all(o.ran for o in lane_outcomes if o.ran)
        gate_decision = "PASS" if all_passed else "WARN"

        return EvaluationMetrics(
            quality=QualityMetrics(
                gate_decision=gate_decision,
                anomaly_count=0,
                test_failure_count=0,
            ),
            reliability=ReliabilityMetrics(
                total_duration_seconds=total_duration,
                timeout_occurred=False,
                error_count=error_count,
            ),
            data_quality=DataQualityMetrics(
                overall_missingness_rate=missingness_rate,
                duplicate_row_rate=0.0,
                schema_drift_detected=False,
            ),
            observability=ObservabilityMetrics(
                trace_id_present=True,
                execution_log_present=True,
                telemetry_events_count=len(lane_outcomes),
            ),
        )

    def _create_error_report(
        self,
        dataset_id: str,
        error_message: str,
        config: EvaluationConfig | None,
    ) -> EvaluationReport:
        """Create an error report for failed evaluation."""
        if config is None:
            config = EvaluationConfig(dataset_id=dataset_id)

        return EvaluationReport(
            metadata=RunMetadata(
                timestamp=datetime.now(timezone.utc).isoformat(),
                python_version="3.11",
                agent_version="0.1.0",
                commit_hash=None,
            ),
            config=config,
            dataset_fingerprint="error",
            lane_outcomes=[
                LaneOutcome(
                    lane_name="error",
                    ran=False,
                    skipped_reason=error_message,
                    duration_seconds=None,
                )
            ],
            metrics=EvaluationMetrics(
                quality=QualityMetrics(
                    gate_decision="FAIL",
                    anomaly_count=0,
                    test_failure_count=1,
                ),
                reliability=ReliabilityMetrics(
                    total_duration_seconds=0.0,
                    timeout_occurred=False,
                    error_count=1,
                ),
                data_quality=DataQualityMetrics(
                    overall_missingness_rate=0.0,
                    duplicate_row_rate=0.0,
                    schema_drift_detected=False,
                ),
                observability=ObservabilityMetrics(
                    trace_id_present=False,
                    execution_log_present=False,
                    telemetry_events_count=0,
                ),
            ),
        )

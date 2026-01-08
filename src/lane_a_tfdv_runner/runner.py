"""Lane A: TFDV Runner implementation.

Orchestrates statistics generation, schema loading/inference, and anomaly validation.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.contracts.common_models import ArtifactURI, LaneStatus
from src.contracts.tfdv_models import (
    TFDVAnomaliesRef,
    TFDVArtifacts,
    TFDVOutcome,
    TFDVSchemaRef,
    TFDVStatisticsRef,
)
from src.data_access_adapters.normalization import normalize_dataframe
from src.data_access_adapters.readers import read_dataset
from src.lane_a_tfdv_runner.anomalies import AnomalyValidatorError, validate_anomalies
from src.lane_a_tfdv_runner.schema import SchemaError, infer_schema, load_schema
from src.lane_a_tfdv_runner.stats import StatsGeneratorError, generate_statistics


if TYPE_CHECKING:
    from src.contracts.dqv_models import DatasetRef, TFDVConfig


class TFDVRunnerImpl:
    """TFDV Runner implementation.

    Runs TFDV validation:
    1. Load dataset tables
    2. Normalize for TFDV
    3. Generate statistics
    4. Load or infer schema
    5. Validate anomalies
    """

    def run(
        self,
        dataset_ref: "DatasetRef",
        config: "TFDVConfig",
        *,
        trace_id: str,
        run_id: str,
        artifact_root: str,
    ) -> TFDVOutcome:
        """Run TFDV validation.

        Args:
            dataset_ref: Reference to dataset tables
            config: TFDV configuration
            trace_id: Trace ID for telemetry
            run_id: Run ID for this invocation
            artifact_root: Root directory for artifacts

        Returns:
            TFDVOutcome with status, artifacts, and findings
        """
        import time

        start_time = time.time()

        try:
            # 1. Load dataset
            tables = read_dataset(dataset_ref)

            # 2. Normalize for TFDV
            normalized_tables = {
                name: normalize_dataframe(df)
                for name, df in tables.items()
            }

            # 3. Generate statistics
            stats_path = f"{artifact_root}/tfdv_stats.pbtxt"
            statistics = generate_statistics(normalized_tables, output_path=stats_path)

            # Create stats reference
            total_rows = sum(len(df) for df in normalized_tables.values())
            total_cols = sum(len(df.columns) for df in normalized_tables.values())

            stats_ref = TFDVStatisticsRef(
                uri=ArtifactURI(uri=f"file://{stats_path}"),
                num_examples=total_rows,
                num_features=total_cols,
            )

            # 4. Load or infer schema
            schema_path = f"{artifact_root}/tfdv_schema.pbtxt"

            if config.schema_uri:
                # Load existing schema
                schema = load_schema(config.schema_uri)
                schema_inferred = False
            elif config.infer_schema:
                # Infer schema
                schema = infer_schema(statistics, output_path=schema_path)
                schema_inferred = True
            else:
                # No schema - skip anomaly detection
                latency_ms = int((time.time() - start_time) * 1000)
                return TFDVOutcome(
                    status=LaneStatus.WARN,
                    artifacts=TFDVArtifacts(statistics=stats_ref),
                    message="No schema provided and infer_schema=False",
                    latency_ms=latency_ms,
                )

            schema_ref = TFDVSchemaRef(
                uri=ArtifactURI(uri=f"file://{schema_path}"),
                version=config.schema_version,
                inferred=schema_inferred,
            )

            # 5. Validate anomalies
            anomalies_path = f"{artifact_root}/tfdv_anomalies.pbtxt"
            _, anomaly_list = validate_anomalies(
                statistics, schema, output_path=anomalies_path
            )

            anomalies_ref = TFDVAnomaliesRef(
                uri=ArtifactURI(uri=f"file://{anomalies_path}"),
                anomaly_count=len(anomaly_list),
                anomalies=anomaly_list,
            )

            # Determine status based on anomalies
            critical_count = sum(1 for a in anomaly_list if a.severity == "ERROR")
            warning_count = sum(1 for a in anomaly_list if a.severity == "WARNING")

            if critical_count > 0:
                status = LaneStatus.FAIL
                message = f"Found {critical_count} critical anomalies"
            elif warning_count > 0:
                status = LaneStatus.WARN
                message = f"Found {warning_count} warnings"
            else:
                status = LaneStatus.PASS
                message = "No anomalies detected"

            # Calculate quality score (1.0 - anomaly_rate)
            anomaly_rate = len(anomaly_list) / max(total_cols, 1)
            score = max(0.0, 1.0 - anomaly_rate)

            latency_ms = int((time.time() - start_time) * 1000)

            return TFDVOutcome(
                status=status,
                artifacts=TFDVArtifacts(
                    statistics=stats_ref,
                    schema_ref=schema_ref,
                    anomalies=anomalies_ref,
                ),
                score=score,
                critical_anomalies=critical_count,
                warning_anomalies=warning_count,
                latency_ms=latency_ms,
                message=message,
            )

        except StatsGeneratorError as e:
            latency_ms = int((time.time() - start_time) * 1000)
            return TFDVOutcome(
                status=LaneStatus.ERROR,
                message=f"Statistics generation failed: {e}",
                latency_ms=latency_ms,
            )

        except SchemaError as e:
            latency_ms = int((time.time() - start_time) * 1000)
            return TFDVOutcome(
                status=LaneStatus.ERROR,
                message=f"Schema error: {e}",
                latency_ms=latency_ms,
            )

        except AnomalyValidatorError as e:
            latency_ms = int((time.time() - start_time) * 1000)
            return TFDVOutcome(
                status=LaneStatus.ERROR,
                message=f"Anomaly validation failed: {e}",
                latency_ms=latency_ms,
            )

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            return TFDVOutcome(
                status=LaneStatus.ERROR,
                message=f"TFDV error: {e}",
                latency_ms=latency_ms,
            )


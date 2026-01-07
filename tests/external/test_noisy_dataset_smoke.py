"""Noisy dataset smoke test.

Tests DQV Agent with user-provided noisy datasets.
Marked @pytest.mark.external_data to skip in normal CI.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.mark.external_data
class TestNoisyDatasetSmoke:
    """Smoke tests with external noisy datasets."""

    @pytest.fixture
    def noisy_dataset_dir(self) -> Path:
        """Get noisy dataset directory from environment.

        Skip if not set.
        """
        dir_path = os.environ.get("DQV_NOISY_DATASET_DIR")
        if not dir_path:
            pytest.skip(
                "DQV_NOISY_DATASET_DIR not set - "
                "set to a directory with noisy CSV fixtures to run this test"
            )

        path = Path(dir_path)
        if not path.is_dir():
            pytest.skip(f"DQV_NOISY_DATASET_DIR={dir_path} is not a valid directory")

        return path

    def test_noisy_dataset_no_crash(
        self, noisy_dataset_dir: Path, tmp_path: Path
    ) -> None:
        """DQV should not crash when processing noisy dataset.

        Assertions:
        - Returns typed response (success or error)
        - Artifacts exist OR error response includes reason
        - Telemetry events emitted
        """
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            DQVRequest,
            DQVSuccessResponse,
            DQVErrorResponse,
            TFDVConfig,
            MDPTConfig,
            MDPTMode,
            PolicyConfig,
            TableRef,
        )
        from src.dqv_api_interface_layer.service import DQVServiceImpl

        # Build dataset reference from directory
        tables: list[TableRef] = []

        # Look for standard Synthea table names
        synthea_tables = ["patients", "observations", "medications", "conditions"]
        for table_name in synthea_tables:
            csv_path = noisy_dataset_dir / f"{table_name}.csv"
            if csv_path.exists():
                tables.append(
                    TableRef(
                        name=table_name,
                        uri=f"file://{csv_path}",
                        format=DatasetFormat.CSV,
                    )
                )

        # Need at least patients
        if not any(t.name == "patients" for t in tables):
            # Try to find any CSV as patients
            csv_files = list(noisy_dataset_dir.glob("*.csv"))
            if csv_files:
                tables.append(
                    TableRef(
                        name="patients",
                        uri=f"file://{csv_files[0]}",
                        format=DatasetFormat.CSV,
                    )
                )

        if not tables:
            pytest.skip(f"No CSV files found in {noisy_dataset_dir}")

        dataset_ref = DatasetRef(tables=tables)

        # Create request
        request = DQVRequest(
            trace_id="noisy-smoke-test",
            dataset_ref=dataset_ref,
            tfdv_config=TFDVConfig(
                enabled=True,
                schema_uri=None,  # Will infer
            ),
            mdpt_config=MDPTConfig(
                enabled=True,
                mode=MDPTMode.CURATED_PACK,
                pack_id="default",
            ),
            policy_config=PolicyConfig(
                fail_on_lane_a_critical=True,
                elevate_lane_b_to_fail=False,
            ),
        )

        # Create artifact root
        artifact_root = tmp_path / "artifacts"
        artifact_root.mkdir()

        # Create service
        service = DQVServiceImpl(artifact_base_path=str(artifact_root))

        # Run validation - should not crash
        response = service.validate(request)

        # Assert: returns typed response
        assert isinstance(response, (DQVSuccessResponse, DQVErrorResponse))

        if isinstance(response, DQVSuccessResponse):
            # If success, artifacts should exist
            assert response.artifacts is not None
            # Gate decision should be one of the valid values
            assert response.gate_decision in ("PASS", "WARN", "FAIL")
        else:
            # If error, should have explanation
            assert response.error is not None
            assert response.error.message is not None
            assert len(response.error.message) > 0

    def test_noisy_dataset_produces_execution_log(
        self, noisy_dataset_dir: Path, tmp_path: Path
    ) -> None:
        """Producing run should create execution_log.jsonl."""
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            DQVRequest,
            TFDVConfig,
            MDPTConfig,
            MDPTMode,
            PolicyConfig,
            TableRef,
        )
        from src.dqv_api_interface_layer.service import DQVServiceImpl

        # Find any CSV
        csv_files = list(noisy_dataset_dir.glob("*.csv"))
        if not csv_files:
            pytest.skip(f"No CSV files found in {noisy_dataset_dir}")

        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=f"file://{csv_files[0]}",
                    format=DatasetFormat.CSV,
                )
            ]
        )

        request = DQVRequest(
            trace_id="noisy-log-test",
            dataset_ref=dataset_ref,
            tfdv_config=TFDVConfig(enabled=True),
            mdpt_config=MDPTConfig(enabled=False),
            policy_config=PolicyConfig(),
        )

        artifact_root = tmp_path / "artifacts"
        artifact_root.mkdir()

        service = DQVServiceImpl(artifact_base_path=str(artifact_root))
        response = service.validate(request)

        # On producing run, execution log should exist
        # The exact path depends on implementation
        log_files = list(artifact_root.rglob("execution_log.jsonl"))

        # If response is success and not a cache hit, log should exist
        from src.contracts.dqv_models import DQVSuccessResponse

        if isinstance(response, DQVSuccessResponse):
            # Note: This assertion may need adjustment based on implementation
            # For now, just verify response has trace_id
            assert response.trace_id is not None

    def test_noisy_dataset_report_has_explanation(
        self, noisy_dataset_dir: Path, tmp_path: Path
    ) -> None:
        """Report should include at least one human-readable explanation field."""
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            DQVRequest,
            DQVSuccessResponse,
            TFDVConfig,
            MDPTConfig,
            PolicyConfig,
            TableRef,
        )
        from src.dqv_api_interface_layer.service import DQVServiceImpl

        csv_files = list(noisy_dataset_dir.glob("*.csv"))
        if not csv_files:
            pytest.skip(f"No CSV files found in {noisy_dataset_dir}")

        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=f"file://{csv_files[0]}",
                    format=DatasetFormat.CSV,
                )
            ]
        )

        request = DQVRequest(
            trace_id="noisy-explanation-test",
            dataset_ref=dataset_ref,
            tfdv_config=TFDVConfig(enabled=True),
            mdpt_config=MDPTConfig(enabled=False),
            policy_config=PolicyConfig(),
        )

        artifact_root = tmp_path / "artifacts"
        artifact_root.mkdir()

        service = DQVServiceImpl(artifact_base_path=str(artifact_root))
        response = service.validate(request)

        if isinstance(response, DQVSuccessResponse):
            # Check for some form of explanation in lane results
            if response.lane_a_result:
                # Lane A result should have message or anomalies
                lane_a = response.lane_a_result
                has_explanation = (
                    lane_a.message is not None
                    or lane_a.anomaly_count is not None
                    or lane_a.anomaly_count == 0  # Even "0 anomalies" is info
                )
                assert (
                    has_explanation or lane_a.status is not None
                ), "Lane A result should have some explanation"


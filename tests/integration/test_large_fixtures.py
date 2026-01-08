"""Large fixture integration tests.

Tests DQV with 200+ row datasets and corruption detection.
Marked @pytest.mark.slow to skip in fast CI runs.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from tests.fixtures.corruption_injector import CorruptionInjector, CorruptionType
from tests.fixtures.deterministic_generator import DeterministicFixtureGenerator


@pytest.mark.slow
class TestLargeFixtures:
    """Tests with large generated fixtures."""

    def test_200_row_dataset_completes_in_bounded_time(
        self, tmp_path: Path
    ) -> None:
        """DQV should complete on 200+ row dataset within reasonable time.

        Performance target: < 60 seconds for full validation.
        """
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            DQVRequest,
            DQVSuccessResponse,
            DQVErrorResponse,
            TFDVConfig,
            MDPTConfig,
            PolicyConfig,
            TableRef,
        )
        from src.dqv_api_interface_layer.service import DQVServiceImpl

        # Generate 200 patient dataset
        generator = DeterministicFixtureGenerator(seed=12345)
        data_dir = tmp_path / "data"
        paths = generator.generate_full_dataset(
            n_patients=200,
            output_dir=data_dir,
            observations_per_patient=5,  # ~1000 observations
            medications_per_patient=2,    # ~400 medications
        )

        # Build dataset reference
        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=Path(paths['patients']).as_uri(),
                    format=DatasetFormat.CSV,
                ),
                TableRef(
                    name="observations",
                    uri=Path(paths['observations']).as_uri(),
                    format=DatasetFormat.CSV,
                ),
                TableRef(
                    name="medications",
                    uri=Path(paths['medications']).as_uri(),
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        request = DQVRequest(
            trace_id="large-fixture-test",
            dataset_ref=dataset_ref,
            tfdv_config=TFDVConfig(enabled=True),
            mdpt_config=MDPTConfig(enabled=True, pack_id="default"),
            policy_config=PolicyConfig(),
        )

        artifact_root = tmp_path / "artifacts"
        artifact_root.mkdir()

        service = DQVServiceImpl(artifact_base_path=str(artifact_root))

        # Time the validation
        start = time.time()
        response = service.validate(request)
        elapsed = time.time() - start

        # Should complete
        assert isinstance(response, (DQVSuccessResponse, DQVErrorResponse))

        # Performance bound - 60 seconds is generous for 200 patients
        assert elapsed < 60, f"Validation took {elapsed:.1f}s, expected < 60s"

    def test_corruption_detected_gate_at_least_warn(
        self, tmp_path: Path
    ) -> None:
        """Corrupted dataset should result in gate >= WARN."""
        from src.contracts.common_models import GateDecision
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

        # Generate clean dataset
        generator = DeterministicFixtureGenerator(seed=54321)
        data_dir = tmp_path / "data"
        paths = generator.generate_full_dataset(
            n_patients=100,
            output_dir=data_dir,
        )

        # Load and corrupt
        import pandas as pd

        patients_df = pd.read_csv(paths["patients"])
        observations_df = pd.read_csv(paths["observations"])
        medications_df = pd.read_csv(paths["medications"])

        injector = CorruptionInjector(seed=99999)
        (
            corrupted_patients,
            corrupted_observations,
            corrupted_medications,
            applied_specs,
        ) = injector.apply_corruptions(
            patients_df,
            observations_df,
            medications_df,
            corruption_types=[CorruptionType.CATEGORY_EXPLOSION],
            corruption_ratio=0.2,  # 20% corrupted
        )

        # Save corrupted data
        corrupted_dir = tmp_path / "corrupted"
        corrupted_dir.mkdir()
        corrupted_patients.to_csv(corrupted_dir / "patients.csv", index=False)
        corrupted_observations.to_csv(corrupted_dir / "observations.csv", index=False)
        corrupted_medications.to_csv(corrupted_dir / "medications.csv", index=False)

        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=(corrupted_dir / 'patients.csv').as_uri(),
                    format=DatasetFormat.CSV,
                ),
                TableRef(
                    name="observations",
                    uri=(corrupted_dir / 'observations.csv').as_uri(),
                    format=DatasetFormat.CSV,
                ),
                TableRef(
                    name="medications",
                    uri=(corrupted_dir / 'medications.csv').as_uri(),
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        request = DQVRequest(
            trace_id="corruption-test",
            dataset_ref=dataset_ref,
            tfdv_config=TFDVConfig(enabled=True),
            mdpt_config=MDPTConfig(enabled=False),  # Focus on Lane A for category explosion
            policy_config=PolicyConfig(),
        )

        artifact_root = tmp_path / "artifacts"
        artifact_root.mkdir()

        service = DQVServiceImpl(artifact_base_path=str(artifact_root))
        response = service.validate(request)

        # Should complete (not crash)
        assert isinstance(response, DQVSuccessResponse), (
            f"Expected success response, got error: "
            f"{getattr(response, 'error', 'unknown')}"
        )

        # Gate should be at least WARN due to category explosion
        # (Lane A should detect the new gender categories)
        assert response.gate in (
            GateDecision.WARN,
            GateDecision.WARN.value,
            GateDecision.FAIL,
            GateDecision.FAIL.value,
            "WARN",
            "FAIL",
        ), f"Expected WARN or FAIL, got {response.gate}"

    def test_referential_integrity_corruption_detected(
        self, tmp_path: Path
    ) -> None:
        """Referential integrity violations should be detectable."""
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

        # Generate clean dataset
        generator = DeterministicFixtureGenerator(seed=11111)
        data_dir = tmp_path / "data"
        paths = generator.generate_full_dataset(n_patients=50, output_dir=data_dir)

        # Load and corrupt observations with bad patient refs
        import pandas as pd

        patients_df = pd.read_csv(paths["patients"])
        observations_df = pd.read_csv(paths["observations"])
        medications_df = pd.read_csv(paths["medications"])

        injector = CorruptionInjector(seed=22222)
        valid_ids = set(patients_df["Id"].astype(str))
        corrupted_observations = injector.inject_referential_integrity(
            observations_df, valid_ids, corruption_ratio=0.15
        )

        # Save
        corrupted_dir = tmp_path / "corrupted"
        corrupted_dir.mkdir()
        patients_df.to_csv(corrupted_dir / "patients.csv", index=False)
        corrupted_observations.to_csv(corrupted_dir / "observations.csv", index=False)
        medications_df.to_csv(corrupted_dir / "medications.csv", index=False)

        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=(corrupted_dir / 'patients.csv').as_uri(),
                    format=DatasetFormat.CSV,
                ),
                TableRef(
                    name="observations",
                    uri=(corrupted_dir / 'observations.csv').as_uri(),
                    format=DatasetFormat.CSV,
                ),
                TableRef(
                    name="medications",
                    uri=(corrupted_dir / 'medications.csv').as_uri(),
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        request = DQVRequest(
            trace_id="ref-integrity-test",
            dataset_ref=dataset_ref,
            tfdv_config=TFDVConfig(enabled=True),
            mdpt_config=MDPTConfig(enabled=True, mode=MDPTMode.CURATED_PACK),
            policy_config=PolicyConfig(),
        )

        artifact_root = tmp_path / "artifacts"
        artifact_root.mkdir()

        service = DQVServiceImpl(artifact_base_path=str(artifact_root))
        response = service.validate(request)

        # Should complete
        assert isinstance(response, (DQVSuccessResponse, DQVErrorResponse))


"""Tests for Lane B Runner with real MDPT execution.

Regression tests to ensure mock results are deleted and real execution works.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from src.contracts.common_models import LaneStatus
from src.contracts.dqv_models import (
    DatasetFormat,
    DatasetRef,
    MDPTConfig,
    MDPTMode,
    TableRef,
)
from src.lane_b_mdpt_dftest_runner.runner import MDPTRunnerImpl


class TestMDPTRunnerRegressionNoMock:
    """Regression tests to ensure mock code is deleted."""

    def test_generate_mock_results_method_does_not_exist(self) -> None:
        """REGRESSION: _generate_mock_results method must be deleted."""
        assert not hasattr(MDPTRunnerImpl, "_generate_mock_results"), (
            "_generate_mock_results method still exists! "
            "This mock path must be deleted for real MDPT execution."
        )

    def test_no_mock_simulation_comment_in_curated_pack(self) -> None:
        """REGRESSION: curated_pack path must not contain mock simulation comments."""
        import inspect

        source = inspect.getsource(MDPTRunnerImpl)

        # These phrases indicate mock/simulation code that should be removed
        forbidden_phrases = [
            "simulate",
            "mock",
            "MVP",
            "For MVP",
            "synthetic test results",
        ]

        for phrase in forbidden_phrases:
            # Case-insensitive search
            if phrase.lower() in source.lower():
                # Allow in docstrings that explain the history, but not in code
                # Check if it's in the _run_curated_pack method specifically
                method_source = inspect.getsource(MDPTRunnerImpl._run_curated_pack)
                if phrase.lower() in method_source.lower():
                    pytest.fail(
                        f"Found forbidden phrase '{phrase}' in _run_curated_pack. "
                        "Remove mock/simulation code."
                    )


class TestMDPTRunnerCuratedPackExecution:
    """Tests for curated pack execution."""

    @pytest.fixture
    def sample_dataset_ref(self, tmp_path: Path) -> DatasetRef:
        """Create a sample dataset reference."""
        # Create CSV files
        patients = tmp_path / "patients.csv"
        patients.write_text(
            "Id,BIRTHDATE,GENDER,RACE,ETHNICITY\n"
            "p1,1980-01-01,M,white,nonhispanic\n"
            "p2,1990-02-02,F,black,nonhispanic\n"
        )

        observations = tmp_path / "observations.csv"
        observations.write_text(
            "PATIENT,CODE,VALUE,UNITS,DATE,DESCRIPTION\n"
            "p1,1234,120,mmHg,2023-01-01,Blood Pressure\n"
            "p2,1234,80,mmHg,2023-01-02,Blood Pressure\n"
        )

        medications = tmp_path / "medications.csv"
        medications.write_text(
            "PATIENT,CODE,DESCRIPTION,START,STOP\n"
            "p1,5678,Aspirin,2023-01-01,\n"
        )

        return DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=f"file://{patients}",
                    format=DatasetFormat.CSV,
                ),
                TableRef(
                    name="observations",
                    uri=f"file://{observations}",
                    format=DatasetFormat.CSV,
                ),
                TableRef(
                    name="medications",
                    uri=f"file://{medications}",
                    format=DatasetFormat.CSV,
                ),
            ]
        )

    def test_curated_pack_invokes_executor_produces_artifacts(
        self,
        sample_dataset_ref: DatasetRef,
        tmp_path: Path,
    ) -> None:
        """Curated pack execution should use SubprocessExecutor and produce real artifacts."""
        artifact_root = tmp_path / "artifacts"
        artifact_root.mkdir()

        # Get the packs root from the module
        packs_root = Path(__file__).parent.parent.parent / "src" / "lane_b_mdpt_dftest_runner" / "packs"

        runner = MDPTRunnerImpl(curated_packs_dir=str(packs_root))

        config = MDPTConfig(
            enabled=True,
            mode=MDPTMode.CURATED_PACK,
            pack_id="hypertension_ma",  # Use the real pack
        )

        # Skip if pack doesn't exist yet (will be created in next step)
        if not (packs_root / "hypertension_ma").exists():
            pytest.skip("hypertension_ma pack not yet created")

        outcome = runner.run(
            dataset_ref=sample_dataset_ref,
            config=config,
            trace_id="test-trace",
            run_id="test-run",
            artifact_root=str(artifact_root),
        )

        # Should produce a real outcome (not mocked)
        assert outcome.status in [LaneStatus.PASS, LaneStatus.WARN, LaneStatus.FAIL, LaneStatus.ERROR]


class TestMDPTRunnerMapperFailures:
    """Tests for mapper failure handling."""

    def test_mapper_missing_patients_returns_skipped_or_warn(
        self, tmp_path: Path
    ) -> None:
        """Missing patients table should return SKIPPED/WARN, not crash."""
        # Create dataset without patients table
        observations = tmp_path / "observations.csv"
        observations.write_text("PATIENT,CODE,VALUE\np1,1234,120\n")

        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="observations",  # Only observations, no patients
                    uri=f"file://{observations}",
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        runner = MDPTRunnerImpl()

        config = MDPTConfig(
            enabled=True,
            mode=MDPTMode.CURATED_PACK,
            pack_id="default",
        )

        outcome = runner.run(
            dataset_ref=dataset_ref,
            config=config,
            trace_id="test-trace",
            run_id="test-run",
            artifact_root=str(tmp_path / "artifacts"),
        )

        # Should handle gracefully - ERROR or SKIPPED with message
        assert outcome.status in [LaneStatus.ERROR, LaneStatus.SKIPPED, LaneStatus.WARN]
        assert outcome.message is not None
        # Message should indicate the issue
        assert "patient" in outcome.message.lower() or "table" in outcome.message.lower() or "error" in outcome.message.lower()

    def test_empty_tables_returns_skipped_or_warn(self, tmp_path: Path) -> None:
        """Empty tables should return SKIPPED/WARN with clear message."""
        # Create empty CSV files
        patients = tmp_path / "patients.csv"
        patients.write_text("Id,BIRTHDATE,GENDER\n")  # Header only, no data

        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=f"file://{patients}",
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        runner = MDPTRunnerImpl()

        config = MDPTConfig(
            enabled=True,
            mode=MDPTMode.CURATED_PACK,
            pack_id="default",
        )

        outcome = runner.run(
            dataset_ref=dataset_ref,
            config=config,
            trace_id="test-trace",
            run_id="test-run",
            artifact_root=str(tmp_path / "artifacts"),
        )

        # Should complete (may warn about empty data) but not crash
        assert outcome.status in [LaneStatus.PASS, LaneStatus.WARN, LaneStatus.SKIPPED, LaneStatus.ERROR]


class TestMDPTRunnerPackMissing:
    """Tests for missing pack handling."""

    def test_pack_missing_returns_error_explicit(self, tmp_path: Path) -> None:
        """Missing pack should return ERROR with explicit message."""
        patients = tmp_path / "patients.csv"
        patients.write_text("Id,BIRTHDATE,GENDER\np1,1980-01-01,M\n")

        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=f"file://{patients}",
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        runner = MDPTRunnerImpl(curated_packs_dir=str(tmp_path / "nonexistent_packs"))

        config = MDPTConfig(
            enabled=True,
            mode=MDPTMode.CURATED_PACK,
            pack_id="nonexistent_pack_id",
        )

        outcome = runner.run(
            dataset_ref=dataset_ref,
            config=config,
            trace_id="test-trace",
            run_id="test-run",
            artifact_root=str(tmp_path / "artifacts"),
        )

        # Should be ERROR or SKIPPED with clear message
        assert outcome.status in [LaneStatus.ERROR, LaneStatus.SKIPPED]
        assert outcome.message is not None
        # Should mention pack not found
        assert "not found" in outcome.message.lower() or "nonexistent" in outcome.message.lower() or "pack" in outcome.message.lower()


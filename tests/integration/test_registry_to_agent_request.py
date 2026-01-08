"""Integration tests for manifest -> agent request mapping.

Tests that dataset manifests are correctly converted to DQVRequest
using typed models throughout.
"""

from __future__ import annotations

from pathlib import Path


class TestManifestToAgentRequest:
    """Test conversion from DatasetManifest to DQVRequest."""

    def test_builds_dqv_request_from_manifest(self, tmp_path: Path) -> None:
        """Should build valid DQVRequest from dataset manifest."""
        from src.contracts.dataset_models import (
            DatasetFormat,
            DatasetManifest,
            DQVProfile,
            TableManifest,
        )
        from src.contracts.dqv_models import DQVRequest
        from src.evaluation.runner import build_dqv_request

        # Create manifest
        manifest = DatasetManifest(
            dataset_id="test_dataset",
            display_name="Test Dataset",
            owner="Test",
            domain="healthcare",
            format=DatasetFormat.CSV,
            tables=[
                TableManifest(
                    name="patients",
                    path="patients.csv",
                    primary_key="Id",
                    required_columns=["Id", "BIRTHDATE"],
                ),
                TableManifest(
                    name="observations",
                    path="observations.csv",
                    primary_key=None,
                    required_columns=["PATIENT", "CODE"],
                ),
            ],
            dqv_profile=DQVProfile(
                expect_medical_shape=True,
                lane_b_expected_tables=["patients", "observations"],
            ),
            tags=["test"],
            notes=None,
        )

        # Create data files
        (tmp_path / "patients.csv").write_text("Id,BIRTHDATE\n1,2000-01-01\n")
        (tmp_path / "observations.csv").write_text("PATIENT,CODE\n1,A1\n")

        # Build request
        request = build_dqv_request(manifest, tmp_path, trace_id="test-trace-123")

        # Verify request is valid DQVRequest
        assert isinstance(request, DQVRequest)
        assert request.trace_id == "test-trace-123"
        assert len(request.dataset_ref.tables) == 2

        # Verify table URIs
        table_names = [t.name for t in request.dataset_ref.tables]
        assert "patients" in table_names
        assert "observations" in table_names

    def test_uses_typed_models_only(self, tmp_path: Path) -> None:
        """Should use only typed models, no raw dicts."""
        from src.contracts.dataset_models import (
            DatasetFormat,
            DatasetManifest,
            DQVProfile,
            TableManifest,
        )
        from src.contracts.dqv_models import DatasetRef, DQVRequest, TableRef
        from src.evaluation.runner import build_dqv_request

        manifest = DatasetManifest(
            dataset_id="typed_test",
            display_name="Typed Test",
            owner="Test",
            domain="test",
            format=DatasetFormat.CSV,
            tables=[
                TableManifest(
                    name="data",
                    path="data.csv",
                    primary_key=None,
                    required_columns=[],
                )
            ],
            dqv_profile=DQVProfile(),
            tags=[],
            notes=None,
        )

        (tmp_path / "data.csv").write_text("id,value\n1,100\n")

        request = build_dqv_request(manifest, tmp_path, trace_id="trace-456")

        # All parts should be typed models
        assert isinstance(request, DQVRequest)
        assert isinstance(request.dataset_ref, DatasetRef)
        for table in request.dataset_ref.tables:
            assert isinstance(table, TableRef)

    def test_respects_dqv_profile_settings(self, tmp_path: Path) -> None:
        """Should configure request based on DQV profile."""
        from src.contracts.dataset_models import (
            DatasetFormat,
            DatasetManifest,
            DQVProfile,
            TableManifest,
        )
        from src.evaluation.runner import build_dqv_request

        manifest = DatasetManifest(
            dataset_id="profile_test",
            display_name="Profile Test",
            owner="Test",
            domain="medical",
            format=DatasetFormat.CSV,
            tables=[
                TableManifest(
                    name="patients",
                    path="patients.csv",
                    primary_key=None,
                    required_columns=[],
                )
            ],
            dqv_profile=DQVProfile(
                expect_medical_shape=True,
                lane_b_expected_tables=["patients"],
            ),
            tags=[],
            notes=None,
        )

        (tmp_path / "patients.csv").write_text("Id,Name\n1,Alice\n")

        request = build_dqv_request(manifest, tmp_path, trace_id="trace-789")

        # Both lanes should be enabled for medical data
        assert request.tfdv_config.enabled is True
        assert request.mdpt_config.enabled is True


class TestLoadTablesFromManifest:
    """Test loading tables based on manifest."""

    def test_loads_all_manifest_tables(self, tmp_path: Path) -> None:
        """Should load all tables listed in manifest."""
        from src.contracts.dataset_models import (
            DatasetFormat,
            DatasetManifest,
            DQVProfile,
            TableManifest,
        )
        from src.evaluation.runner import load_tables_from_manifest

        manifest = DatasetManifest(
            dataset_id="multi_table",
            display_name="Multi Table",
            owner="Test",
            domain="test",
            format=DatasetFormat.CSV,
            tables=[
                TableManifest(
                    name="table_a",
                    path="a.csv",
                    primary_key=None,
                    required_columns=[],
                ),
                TableManifest(
                    name="table_b",
                    path="b.csv",
                    primary_key=None,
                    required_columns=[],
                ),
            ],
            dqv_profile=DQVProfile(),
            tags=[],
            notes=None,
        )

        (tmp_path / "a.csv").write_text("col1,col2\n1,2\n")
        (tmp_path / "b.csv").write_text("x,y\n3,4\n")

        tables = load_tables_from_manifest(manifest, tmp_path)

        assert "table_a" in tables
        assert "table_b" in tables
        assert len(tables["table_a"]) == 1
        assert len(tables["table_b"]) == 1

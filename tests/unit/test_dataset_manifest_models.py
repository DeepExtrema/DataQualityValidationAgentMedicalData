"""Unit tests for DatasetManifest and related Pydantic models.

Tests model strictness: extra keys rejected, missing required fields rejected,
defaults for dqv_profile applied correctly.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError


class TestDatasetFormatEnum:
    """Test DatasetFormat enum validation."""

    def test_valid_formats(self) -> None:
        """All valid format strings should be accepted."""
        from src.contracts.dataset_models import DatasetFormat

        assert DatasetFormat.CSV == "csv"
        assert DatasetFormat.JSON == "json"
        assert DatasetFormat.JSONL == "jsonl"
        assert DatasetFormat.PARQUET == "parquet"
        assert DatasetFormat.MIXED == "mixed"

    def test_invalid_format_rejected(self) -> None:
        """Invalid format string should raise ValueError."""
        from src.contracts.dataset_models import DatasetFormat

        with pytest.raises(ValueError):
            DatasetFormat("excel")


class TestTableManifest:
    """Test TableManifest model strictness."""

    def test_valid_table_manifest(self) -> None:
        """Valid TableManifest should be created."""
        from src.contracts.dataset_models import TableManifest

        table = TableManifest(
            name="patients",
            path="patients.csv",
            primary_key="Id",
            required_columns=["Id", "BIRTHDATE"],
            dtype_hints={"Id": "string"},
        )
        assert table.name == "patients"
        assert table.path == "patients.csv"
        assert table.primary_key == "Id"

    def test_extra_fields_rejected(self) -> None:
        """Extra fields should be rejected (extra='forbid')."""
        from src.contracts.dataset_models import TableManifest

        with pytest.raises(ValidationError) as exc_info:
            TableManifest(
                name="patients",
                path="patients.csv",
                primary_key=None,
                required_columns=[],
                unknown_field="should_fail",  # type: ignore[call-arg]
            )
        assert "extra_forbidden" in str(exc_info.value)

    def test_missing_required_field_rejected(self) -> None:
        """Missing required fields should be rejected."""
        from src.contracts.dataset_models import TableManifest

        with pytest.raises(ValidationError):
            TableManifest(
                name="patients",
                # path is missing
                primary_key=None,
                required_columns=[],
            )  # type: ignore[call-arg]

    def test_frozen_model(self) -> None:
        """TableManifest should be frozen (immutable)."""
        from src.contracts.dataset_models import TableManifest

        table = TableManifest(
            name="patients",
            path="patients.csv",
            primary_key=None,
            required_columns=[],
        )
        with pytest.raises(ValidationError):
            table.name = "modified"  # type: ignore[misc]


class TestDQVProfile:
    """Test DQVProfile model with defaults."""

    def test_defaults_applied(self) -> None:
        """DQVProfile should have sensible defaults."""
        from src.contracts.dataset_models import DQVProfile

        profile = DQVProfile()
        assert profile.expect_medical_shape is False
        assert profile.lane_b_expected_tables == []
        assert profile.max_rows_for_fast_tests == 200
        assert profile.enable_large_run is True

    def test_custom_values(self) -> None:
        """DQVProfile should accept custom values."""
        from src.contracts.dataset_models import DQVProfile

        profile = DQVProfile(
            expect_medical_shape=True,
            lane_b_expected_tables=["patients", "observations"],
            max_rows_for_fast_tests=500,
            enable_large_run=False,
        )
        assert profile.expect_medical_shape is True
        assert profile.lane_b_expected_tables == ["patients", "observations"]

    def test_extra_fields_rejected(self) -> None:
        """Extra fields should be rejected."""
        from src.contracts.dataset_models import DQVProfile

        with pytest.raises(ValidationError):
            DQVProfile(
                extra_field="not_allowed",  # type: ignore[call-arg]
            )


class TestDatasetManifest:
    """Test DatasetManifest model strictness."""

    def test_valid_manifest(self) -> None:
        """Valid DatasetManifest should be created."""
        from src.contracts.dataset_models import (
            DatasetFormat,
            DatasetManifest,
            DQVProfile,
            TableManifest,
        )

        manifest = DatasetManifest(
            dataset_id="test_dataset",
            display_name="Test Dataset",
            owner="Test Team",
            domain="healthcare",
            format=DatasetFormat.CSV,
            tables=[
                TableManifest(
                    name="patients",
                    path="patients.csv",
                    primary_key="Id",
                    required_columns=["Id"],
                )
            ],
            dqv_profile=DQVProfile(),
            tags=["test"],
            notes=None,
        )
        assert manifest.dataset_id == "test_dataset"
        assert len(manifest.tables) == 1

    def test_extra_fields_rejected(self) -> None:
        """Extra fields should be rejected."""
        from src.contracts.dataset_models import (
            DatasetFormat,
            DatasetManifest,
            DQVProfile,
            TableManifest,
        )

        with pytest.raises(ValidationError) as exc_info:
            DatasetManifest(
                dataset_id="test",
                display_name="Test",
                owner="Owner",
                domain="healthcare",
                format=DatasetFormat.CSV,
                tables=[
                    TableManifest(
                        name="t",
                        path="t.csv",
                        primary_key=None,
                        required_columns=[],
                    )
                ],
                dqv_profile=DQVProfile(),
                tags=[],
                notes=None,
                secret_field="bad",  # type: ignore[call-arg]
            )
        assert "extra_forbidden" in str(exc_info.value)

    def test_missing_required_fields_rejected(self) -> None:
        """Missing required fields should be rejected."""
        from src.contracts.dataset_models import DatasetManifest

        with pytest.raises(ValidationError):
            DatasetManifest(
                dataset_id="test",
                # missing other required fields
            )  # type: ignore[call-arg]

    def test_frozen_model(self) -> None:
        """DatasetManifest should be frozen."""
        from src.contracts.dataset_models import (
            DatasetFormat,
            DatasetManifest,
            DQVProfile,
            TableManifest,
        )

        manifest = DatasetManifest(
            dataset_id="test",
            display_name="Test",
            owner="Owner",
            domain="healthcare",
            format=DatasetFormat.CSV,
            tables=[
                TableManifest(
                    name="t",
                    path="t.csv",
                    primary_key=None,
                    required_columns=[],
                )
            ],
            dqv_profile=DQVProfile(),
            tags=[],
            notes=None,
        )
        with pytest.raises(ValidationError):
            manifest.dataset_id = "modified"  # type: ignore[misc]

    def test_empty_tables_allowed(self) -> None:
        """Empty tables list should be allowed (discovery may handle it)."""
        from src.contracts.dataset_models import (
            DatasetFormat,
            DatasetManifest,
            DQVProfile,
        )

        manifest = DatasetManifest(
            dataset_id="empty",
            display_name="Empty",
            owner="Owner",
            domain="test",
            format=DatasetFormat.CSV,
            tables=[],
            dqv_profile=DQVProfile(),
            tags=[],
            notes=None,
        )
        assert manifest.tables == []

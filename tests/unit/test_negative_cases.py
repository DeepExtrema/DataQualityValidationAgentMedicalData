"""Negative tests for malformed inputs.

Tests safe failure behavior for:
- Malformed YAML manifests
- Invalid JSONL
- Missing columns
- Corrupt parquet
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest


class TestMalformedYAMLManifests:
    """Test handling of malformed YAML manifests."""

    def test_extra_keys_rejected(self, tmp_path: Path) -> None:
        """Extra keys in manifest should be rejected."""
        from src.datasets.discovery import discover_datasets

        folder = tmp_path / "extra_keys"
        folder.mkdir()
        (folder / "dataset.yaml").write_text("""
dataset_id: extra_keys
display_name: Test
owner: Test
domain: test
format: csv
tables: []
dqv_profile:
  expect_medical_shape: false
secret_key: this_should_fail
tags: []
notes: null
""")

        valid, invalid = discover_datasets(tmp_path)

        assert len(valid) == 0
        assert len(invalid) == 1
        assert invalid[0].dataset_id == "extra_keys"

    def test_wrong_type_rejected(self, tmp_path: Path) -> None:
        """Wrong types in manifest should be rejected."""
        from src.datasets.discovery import discover_datasets

        folder = tmp_path / "wrong_type"
        folder.mkdir()
        (folder / "dataset.yaml").write_text("""
dataset_id: wrong_type
display_name: 12345
owner: Test
domain: test
format: not_a_valid_format
tables: "should be a list"
dqv_profile:
  expect_medical_shape: false
tags: []
""")

        valid, invalid = discover_datasets(tmp_path)

        assert len(valid) == 0
        assert len(invalid) == 1

    def test_missing_required_field(self, tmp_path: Path) -> None:
        """Missing required fields should be rejected."""
        from src.datasets.discovery import discover_datasets

        folder = tmp_path / "missing_field"
        folder.mkdir()
        (folder / "dataset.yaml").write_text("""
dataset_id: missing_field
# display_name is missing
owner: Test
domain: test
format: csv
tables: []
dqv_profile:
  expect_medical_shape: false
""")

        valid, invalid = discover_datasets(tmp_path)

        assert len(valid) == 0
        assert len(invalid) == 1


class TestMalformedJSONL:
    """Test handling of malformed JSONL files."""

    def test_invalid_jsonl_line(self, tmp_path: Path) -> None:
        """Invalid JSONL line should raise DatasetTableLoadError."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.errors import DatasetTableLoadError
        from src.datasets.loaders.json_loader import JSONTableLoader

        jsonl_path = tmp_path / "bad.jsonl"
        jsonl_path.write_text('{"id": 1, "name": "Alice"}\n{invalid json\n{"id": 2}')

        manifest = TableManifest(
            name="bad",
            path="bad.jsonl",
            primary_key=None,
            required_columns=[],
        )

        loader = JSONTableLoader()
        with pytest.raises(DatasetTableLoadError) as exc_info:
            loader.load_table(jsonl_path, manifest)

        assert "line 2" in str(exc_info.value).lower() or "invalid" in str(exc_info.value).lower()

    def test_empty_jsonl(self, tmp_path: Path) -> None:
        """Empty JSONL should produce empty DataFrame."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.loaders.json_loader import JSONTableLoader

        jsonl_path = tmp_path / "empty.jsonl"
        jsonl_path.write_text("")

        manifest = TableManifest(
            name="empty",
            path="empty.jsonl",
            primary_key=None,
            required_columns=[],
        )

        loader = JSONTableLoader()
        df = loader.load_table(jsonl_path, manifest)

        assert len(df) == 0


class TestMissingColumns:
    """Test handling of missing required columns."""

    def test_loader_does_not_validate_columns(self, tmp_path: Path) -> None:
        """Loaders load data; validation happens elsewhere."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.loaders.csv_loader import CSVTableLoader

        # CSV with columns that don't match required_columns
        csv_path = tmp_path / "data.csv"
        csv_path.write_text("a,b,c\n1,2,3\n")

        manifest = TableManifest(
            name="data",
            path="data.csv",
            primary_key=None,
            required_columns=["x", "y", "z"],  # Not in file
        )

        loader = CSVTableLoader()
        # Should load successfully - column validation is a separate concern
        df = loader.load_table(csv_path, manifest)

        assert len(df) == 1
        assert "a" in df.columns
        assert "x" not in df.columns


class TestCorruptParquet:
    """Test handling of corrupt Parquet files."""

    def test_corrupt_parquet_rejected(self, tmp_path: Path) -> None:
        """Corrupt Parquet file should raise DatasetTableLoadError."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.errors import DatasetTableLoadError
        from src.datasets.loaders.parquet_loader import ParquetTableLoader

        corrupt_path = tmp_path / "corrupt.parquet"
        corrupt_path.write_text("this is not a valid parquet file")

        manifest = TableManifest(
            name="corrupt",
            path="corrupt.parquet",
            primary_key=None,
            required_columns=[],
        )

        loader = ParquetTableLoader()
        with pytest.raises(DatasetTableLoadError):
            loader.load_table(corrupt_path, manifest)

    def test_missing_parquet_rejected(self, tmp_path: Path) -> None:
        """Missing Parquet file should raise DatasetTableLoadError."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.errors import DatasetTableLoadError
        from src.datasets.loaders.parquet_loader import ParquetTableLoader

        manifest = TableManifest(
            name="missing",
            path="missing.parquet",
            primary_key=None,
            required_columns=[],
        )

        loader = ParquetTableLoader()
        with pytest.raises(DatasetTableLoadError):
            loader.load_table(tmp_path / "missing.parquet", manifest)


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_empty_csv(self, tmp_path: Path) -> None:
        """Empty CSV (headers only) should produce empty DataFrame."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.loaders.csv_loader import CSVTableLoader

        csv_path = tmp_path / "empty.csv"
        csv_path.write_text("id,name,value\n")

        manifest = TableManifest(
            name="empty",
            path="empty.csv",
            primary_key=None,
            required_columns=[],
        )

        loader = CSVTableLoader()
        df = loader.load_table(csv_path, manifest)

        assert len(df) == 0
        assert list(df.columns) == ["id", "name", "value"]

    def test_csv_with_nulls(self, tmp_path: Path) -> None:
        """CSV with various null representations should be handled."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.loaders.csv_loader import CSVTableLoader

        csv_path = tmp_path / "nulls.csv"
        csv_path.write_text("id,value\n1,\n2,NA\n3,null\n4,N/A\n5,100\n")

        manifest = TableManifest(
            name="nulls",
            path="nulls.csv",
            primary_key=None,
            required_columns=[],
        )

        loader = CSVTableLoader()
        df = loader.load_table(csv_path, manifest)

        assert len(df) == 5
        # All null variants should be NaN
        assert df["value"].isna().sum() >= 4

    def test_json_array_of_primitives(self, tmp_path: Path) -> None:
        """JSON array of primitives (not objects) should handle gracefully."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.loaders.json_loader import JSONTableLoader

        json_path = tmp_path / "primitives.json"
        json_path.write_text(json.dumps([1, 2, 3, 4, 5]))

        manifest = TableManifest(
            name="primitives",
            path="primitives.json",
            primary_key=None,
            required_columns=[],
        )

        loader = JSONTableLoader()
        df = loader.load_table(json_path, manifest)

        # Should create a DataFrame with a single column
        assert len(df) == 5

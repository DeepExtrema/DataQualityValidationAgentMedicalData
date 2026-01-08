"""Unit tests for dataset loaders (CSV, JSON, JSONL, Parquet).

Tests dtype_hints, error handling, and format-specific behaviors.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest


class TestCSVTableLoader:
    """Test CSVTableLoader."""

    def test_loads_csv_file(self, tmp_path: Path) -> None:
        """Should load a valid CSV file."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.loaders.csv_loader import CSVTableLoader

        csv_path = tmp_path / "data.csv"
        csv_path.write_text("id,name,value\n1,Alice,100\n2,Bob,200\n")

        manifest = TableManifest(
            name="data",
            path="data.csv",
            primary_key="id",
            required_columns=["id", "name"],
        )

        loader = CSVTableLoader()
        df = loader.load_table(csv_path, manifest)

        assert len(df) == 2
        assert list(df.columns) == ["id", "name", "value"]
        assert df["name"].tolist() == ["Alice", "Bob"]

    def test_applies_dtype_hints(self, tmp_path: Path) -> None:
        """Should apply dtype_hints from manifest."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.loaders.csv_loader import CSVTableLoader

        csv_path = tmp_path / "data.csv"
        csv_path.write_text("id,code\n001,A123\n002,B456\n")

        manifest = TableManifest(
            name="data",
            path="data.csv",
            primary_key=None,
            required_columns=[],
            dtype_hints={"id": "string", "code": "string"},
        )

        loader = CSVTableLoader()
        df = loader.load_table(csv_path, manifest)

        # With dtype string, leading zeros are preserved
        assert df["id"].dtype == "object" or df["id"].dtype.name == "string"
        assert "001" in df["id"].values or df["id"].iloc[0] == "001"

    def test_raises_on_missing_file(self, tmp_path: Path) -> None:
        """Should raise DatasetTableLoadError for missing file."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.errors import DatasetTableLoadError
        from src.datasets.loaders.csv_loader import CSVTableLoader

        manifest = TableManifest(
            name="missing",
            path="missing.csv",
            primary_key=None,
            required_columns=[],
        )

        loader = CSVTableLoader()
        with pytest.raises(DatasetTableLoadError):
            loader.load_table(tmp_path / "missing.csv", manifest)


class TestJSONTableLoader:
    """Test JSONTableLoader for JSON arrays and JSONL."""

    def test_loads_json_array(self, tmp_path: Path) -> None:
        """Should load a JSON file with array of objects."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.loaders.json_loader import JSONTableLoader

        json_path = tmp_path / "data.json"
        json_path.write_text(json.dumps([
            {"id": 1, "name": "Alice"},
            {"id": 2, "name": "Bob"},
        ]))

        manifest = TableManifest(
            name="data",
            path="data.json",
            primary_key="id",
            required_columns=["id", "name"],
        )

        loader = JSONTableLoader()
        df = loader.load_table(json_path, manifest)

        assert len(df) == 2
        assert df["name"].tolist() == ["Alice", "Bob"]

    def test_loads_jsonl(self, tmp_path: Path) -> None:
        """Should load a JSONL file (one JSON object per line)."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.loaders.json_loader import JSONTableLoader

        jsonl_path = tmp_path / "data.jsonl"
        jsonl_path.write_text('{"id": 1, "name": "Alice"}\n{"id": 2, "name": "Bob"}\n')

        manifest = TableManifest(
            name="data",
            path="data.jsonl",
            primary_key=None,
            required_columns=[],
        )

        loader = JSONTableLoader()
        df = loader.load_table(jsonl_path, manifest)

        assert len(df) == 2
        assert df["name"].tolist() == ["Alice", "Bob"]

    def test_raises_on_invalid_json(self, tmp_path: Path) -> None:
        """Should raise DatasetTableLoadError for invalid JSON."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.errors import DatasetTableLoadError
        from src.datasets.loaders.json_loader import JSONTableLoader

        json_path = tmp_path / "bad.json"
        json_path.write_text("{invalid json")

        manifest = TableManifest(
            name="bad",
            path="bad.json",
            primary_key=None,
            required_columns=[],
        )

        loader = JSONTableLoader()
        with pytest.raises(DatasetTableLoadError):
            loader.load_table(json_path, manifest)

    def test_raises_on_invalid_jsonl_line(self, tmp_path: Path) -> None:
        """Should raise DatasetTableLoadError for invalid JSONL line."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.errors import DatasetTableLoadError
        from src.datasets.loaders.json_loader import JSONTableLoader

        jsonl_path = tmp_path / "bad.jsonl"
        jsonl_path.write_text('{"id": 1}\n{invalid\n')

        manifest = TableManifest(
            name="bad",
            path="bad.jsonl",
            primary_key=None,
            required_columns=[],
        )

        loader = JSONTableLoader()
        with pytest.raises(DatasetTableLoadError):
            loader.load_table(jsonl_path, manifest)


class TestParquetTableLoader:
    """Test ParquetTableLoader."""

    def test_loads_parquet_file(self, tmp_path: Path) -> None:
        """Should load a valid Parquet file."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.loaders.parquet_loader import ParquetTableLoader

        # Create a parquet file
        parquet_path = tmp_path / "data.parquet"
        df_orig = pd.DataFrame({
            "id": [1, 2, 3],
            "name": ["Alice", "Bob", "Carol"],
        })
        df_orig.to_parquet(parquet_path)

        manifest = TableManifest(
            name="data",
            path="data.parquet",
            primary_key="id",
            required_columns=["id", "name"],
        )

        loader = ParquetTableLoader()
        df = loader.load_table(parquet_path, manifest)

        assert len(df) == 3
        assert df["name"].tolist() == ["Alice", "Bob", "Carol"]

    def test_raises_on_corrupt_parquet(self, tmp_path: Path) -> None:
        """Should raise DatasetTableLoadError for corrupt Parquet."""
        from src.contracts.dataset_models import TableManifest
        from src.datasets.errors import DatasetTableLoadError
        from src.datasets.loaders.parquet_loader import ParquetTableLoader

        corrupt_path = tmp_path / "corrupt.parquet"
        corrupt_path.write_text("not a parquet file")

        manifest = TableManifest(
            name="corrupt",
            path="corrupt.parquet",
            primary_key=None,
            required_columns=[],
        )

        loader = ParquetTableLoader()
        with pytest.raises(DatasetTableLoadError):
            loader.load_table(corrupt_path, manifest)


class TestTableLoaderInterface:
    """Test the common TableLoader interface."""

    def test_loader_protocol(self) -> None:
        """Loaders should implement TableLoader protocol."""
        from src.datasets.loaders.base import TableLoader
        from src.datasets.loaders.csv_loader import CSVTableLoader
        from src.datasets.loaders.json_loader import JSONTableLoader
        from src.datasets.loaders.parquet_loader import ParquetTableLoader

        # These should all be instances of TableLoader protocol
        assert isinstance(CSVTableLoader(), TableLoader)
        assert isinstance(JSONTableLoader(), TableLoader)
        assert isinstance(ParquetTableLoader(), TableLoader)

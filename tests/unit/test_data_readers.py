"""Unit tests for data access readers.

Tests CSV loading and dataset reading functionality.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd
import pytest


# ============================================
# Test Fixtures
# ============================================


FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "synthea_like"


# ============================================
# CSV Reader Tests
# ============================================


class TestCSVReader:
    """Tests for CSV reading functionality."""

    def test_csv_reader_read(self) -> None:
        """CSVReader should load clean CSV files."""
        from src.data_access_adapters.readers import CSVReader

        reader = CSVReader()
        csv_path = FIXTURES_DIR / "clean" / "patients.csv"
        df = reader.read(str(csv_path))

        assert isinstance(df, pd.DataFrame)
        assert len(df) > 0

    def test_csv_reader_read_with_file_uri(self) -> None:
        """CSVReader should handle file:// URIs."""
        from src.data_access_adapters.readers import CSVReader

        reader = CSVReader()
        csv_path = FIXTURES_DIR / "clean" / "patients.csv"
        df = reader.read(f"file://{csv_path}")

        assert isinstance(df, pd.DataFrame)
        assert len(df) > 0

    def test_csv_reader_file_not_found(self) -> None:
        """CSVReader should raise DatasetReaderError for missing files."""
        from src.data_access_adapters.readers import CSVReader, DatasetReaderError

        reader = CSVReader()
        with pytest.raises(DatasetReaderError):
            reader.read("/nonexistent/path/data.csv")

    def test_csv_reader_can_read(self) -> None:
        """CSVReader.can_read should return True for CSV format."""
        from src.contracts.dqv_models import DatasetFormat
        from src.data_access_adapters.readers import CSVReader

        reader = CSVReader()
        assert reader.can_read(DatasetFormat.CSV) is True
        assert reader.can_read(DatasetFormat.PARQUET) is False


# ============================================
# Parquet Reader Tests
# ============================================


class TestParquetReader:
    """Tests for Parquet reading functionality."""

    def test_parquet_reader_can_read(self) -> None:
        """ParquetReader.can_read should return True for PARQUET format."""
        from src.contracts.dqv_models import DatasetFormat
        from src.data_access_adapters.readers import ParquetReader

        reader = ParquetReader()
        assert reader.can_read(DatasetFormat.PARQUET) is True
        assert reader.can_read(DatasetFormat.CSV) is False


# ============================================
# XLSX Reader Tests
# ============================================


class TestXLSXReader:
    """Tests for Excel reading functionality."""

    def test_xlsx_reader_can_read(self) -> None:
        """XLSXReader.can_read should return True for XLSX format."""
        from src.contracts.dqv_models import DatasetFormat
        from src.data_access_adapters.readers import XLSXReader

        reader = XLSXReader()
        assert reader.can_read(DatasetFormat.XLSX) is True
        assert reader.can_read(DatasetFormat.CSV) is False


# ============================================
# JSONL Reader Tests
# ============================================


class TestJSONLReader:
    """Tests for JSON Lines reading functionality."""

    def test_jsonl_reader_can_read(self) -> None:
        """JSONLReader.can_read should return True for JSONL format."""
        from src.contracts.dqv_models import DatasetFormat
        from src.data_access_adapters.readers import JSONLReader

        reader = JSONLReader()
        assert reader.can_read(DatasetFormat.JSONL) is True
        assert reader.can_read(DatasetFormat.CSV) is False


# ============================================
# Get Reader Tests
# ============================================


class TestGetReader:
    """Tests for get_reader factory function."""

    def test_get_reader_csv(self) -> None:
        """get_reader should return CSVReader for CSV format."""
        from src.contracts.dqv_models import DatasetFormat
        from src.data_access_adapters.readers import CSVReader, get_reader

        reader = get_reader(DatasetFormat.CSV)
        assert isinstance(reader, CSVReader)

    def test_get_reader_parquet(self) -> None:
        """get_reader should return ParquetReader for PARQUET format."""
        from src.contracts.dqv_models import DatasetFormat
        from src.data_access_adapters.readers import ParquetReader, get_reader

        reader = get_reader(DatasetFormat.PARQUET)
        assert isinstance(reader, ParquetReader)


# ============================================
# Dataset Reading Tests
# ============================================


class TestReadDataset:
    """Tests for dataset reading functionality."""

    def test_read_dataset_single_table(self) -> None:
        """read_dataset should load single table."""
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            TableRef,
        )
        from src.data_access_adapters.readers import read_dataset

        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=str(FIXTURES_DIR / "clean" / "patients.csv"),
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        tables = read_dataset(dataset_ref)

        assert "patients" in tables
        assert isinstance(tables["patients"], pd.DataFrame)
        assert len(tables["patients"]) > 0

    def test_read_dataset_multiple_tables(self) -> None:
        """read_dataset should load multiple tables."""
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            TableRef,
        )
        from src.data_access_adapters.readers import read_dataset

        dataset_ref = DatasetRef(
            tables=[
                TableRef(
                    name="patients",
                    uri=str(FIXTURES_DIR / "clean" / "patients.csv"),
                    format=DatasetFormat.CSV,
                ),
                TableRef(
                    name="observations",
                    uri=str(FIXTURES_DIR / "clean" / "observations.csv"),
                    format=DatasetFormat.CSV,
                ),
            ]
        )

        tables = read_dataset(dataset_ref)

        assert len(tables) == 2
        assert "patients" in tables
        assert "observations" in tables


class TestReadTable:
    """Tests for read_table function."""

    def test_read_table_csv(self) -> None:
        """read_table should load CSV table."""
        from src.contracts.dqv_models import DatasetFormat, TableRef
        from src.data_access_adapters.readers import read_table

        table_ref = TableRef(
            name="patients",
            uri=str(FIXTURES_DIR / "clean" / "patients.csv"),
            format=DatasetFormat.CSV,
        )

        df = read_table(table_ref)

        assert isinstance(df, pd.DataFrame)
        assert len(df) > 0

"""Additional tests for data readers to increase coverage."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd
import pytest


class TestParquetReaderRead:
    """Tests for ParquetReader.read()."""

    def test_parquet_reader_file_not_found(self) -> None:
        """ParquetReader should raise error for missing files."""
        from src.data_access_adapters.readers import DatasetReaderError, ParquetReader

        reader = ParquetReader()
        with pytest.raises(DatasetReaderError):
            reader.read("/nonexistent/path.parquet")

    def test_parquet_reader_valid_file(self) -> None:
        """ParquetReader should read valid parquet files."""
        from src.data_access_adapters.readers import ParquetReader

        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a parquet file
            df = pd.DataFrame({"col": [1, 2, 3]})
            path = Path(tmpdir) / "test.parquet"
            df.to_parquet(path)

            reader = ParquetReader()
            result = reader.read(str(path))

            assert len(result) == 3


class TestXLSXReaderRead:
    """Tests for XLSXReader.read()."""

    def test_xlsx_reader_file_not_found(self) -> None:
        """XLSXReader should raise error for missing files."""
        from src.data_access_adapters.readers import DatasetReaderError, XLSXReader

        reader = XLSXReader()
        with pytest.raises(DatasetReaderError):
            reader.read("/nonexistent/path.xlsx")


class TestJSONLReaderRead:
    """Tests for JSONLReader.read()."""

    def test_jsonl_reader_file_not_found(self) -> None:
        """JSONLReader should raise error for missing files."""
        from src.data_access_adapters.readers import DatasetReaderError, JSONLReader

        reader = JSONLReader()
        with pytest.raises(DatasetReaderError):
            reader.read("/nonexistent/path.jsonl")

    def test_jsonl_reader_valid_file(self) -> None:
        """JSONLReader should read valid JSONL files."""
        from src.data_access_adapters.readers import JSONLReader

        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a JSONL file
            path = Path(tmpdir) / "test.jsonl"
            path.write_text('{"a": 1}\n{"a": 2}\n{"a": 3}\n')

            reader = JSONLReader()
            result = reader.read(str(path))

            assert len(result) == 3


class TestResolveUri:
    """Tests for _resolve_uri function."""

    def test_resolve_uri_file_scheme(self) -> None:
        """_resolve_uri should handle file:// scheme."""
        from pathlib import Path
        from src.data_access_adapters.readers import _resolve_uri

        result = _resolve_uri("file:///path/to/file.csv")
        # On Windows, paths use backslashes; on Unix, forward slashes
        expected = Path("/path/to/file.csv")
        assert result == expected

    def test_resolve_uri_plain_path(self) -> None:
        """_resolve_uri should handle plain paths."""
        from pathlib import Path
        from src.data_access_adapters.readers import _resolve_uri

        result = _resolve_uri("/path/to/file.csv")
        expected = Path("/path/to/file.csv")
        assert result == expected

    def test_resolve_uri_relative_path(self) -> None:
        """_resolve_uri should handle relative paths."""
        from src.data_access_adapters.readers import _resolve_uri

        result = _resolve_uri("relative/path.csv")
        assert result.name == "path.csv"


class TestGetReaderErrors:
    """Tests for get_reader error cases."""

    def test_get_reader_all_formats(self) -> None:
        """get_reader should return readers for all supported formats."""
        from src.contracts.dqv_models import DatasetFormat
        from src.data_access_adapters.readers import (
            CSVReader,
            JSONLReader,
            ParquetReader,
            XLSXReader,
            get_reader,
        )

        csv_reader = get_reader(DatasetFormat.CSV)
        assert isinstance(csv_reader, CSVReader)

        parquet_reader = get_reader(DatasetFormat.PARQUET)
        assert isinstance(parquet_reader, ParquetReader)

        xlsx_reader = get_reader(DatasetFormat.XLSX)
        assert isinstance(xlsx_reader, XLSXReader)

        jsonl_reader = get_reader(DatasetFormat.JSONL)
        assert isinstance(jsonl_reader, JSONLReader)


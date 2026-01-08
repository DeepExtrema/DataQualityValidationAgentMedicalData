"""Data readers for CSV, Parquet, and other formats.

Provides a unified interface for loading tabular data.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlparse

import pandas as pd


if TYPE_CHECKING:
    from src.contracts.dqv_models import DatasetFormat, DatasetRef, TableRef


class DatasetReaderError(Exception):
    """Error reading dataset."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


class DatasetReader(ABC):
    """Abstract base class for dataset readers."""

    @abstractmethod
    def read(self, uri: str) -> pd.DataFrame:
        """Read a table from the given URI.

        Args:
            uri: URI to the table file

        Returns:
            DataFrame with table contents

        Raises:
            DatasetReaderError: On read failure
        """
        ...

    @abstractmethod
    def can_read(self, format_type: "DatasetFormat") -> bool:
        """Check if this reader supports the given format."""
        ...


def _resolve_uri(uri: str) -> Path:
    """Resolve a URI to a local path.

    Args:
        uri: URI (file:// or plain path)

    Returns:
        Resolved Path object
    """
    if uri.startswith("file://"):
        parsed = urlparse(uri)
        path_str = parsed.path
        # Handle Windows paths
        if path_str.startswith("/") and len(path_str) > 2 and path_str[2] == ":":
            path_str = path_str[1:]
        return Path(path_str)
    return Path(uri)


class CSVReader(DatasetReader):
    """Reader for CSV files."""

    def read(self, uri: str) -> pd.DataFrame:
        """Read a CSV file."""
        path = _resolve_uri(uri)
        try:
            return pd.read_csv(path)
        except FileNotFoundError as e:
            raise DatasetReaderError(
                f"File not found: {uri}",
                retryable=True,
            ) from e
        except pd.errors.ParserError as e:
            raise DatasetReaderError(
                f"Failed to parse CSV: {uri}: {e}",
                retryable=False,  # Corrupt file
            ) from e
        except Exception as e:
            raise DatasetReaderError(
                f"Error reading CSV {uri}: {e}",
                retryable=True,
            ) from e

    def can_read(self, format_type: "DatasetFormat") -> bool:
        from src.contracts.dqv_models import DatasetFormat

        return format_type == DatasetFormat.CSV


class ParquetReader(DatasetReader):
    """Reader for Parquet files."""

    def read(self, uri: str) -> pd.DataFrame:
        """Read a Parquet file."""
        path = _resolve_uri(uri)
        try:
            return pd.read_parquet(path)
        except FileNotFoundError as e:
            raise DatasetReaderError(
                f"File not found: {uri}",
                retryable=True,
            ) from e
        except Exception as e:
            raise DatasetReaderError(
                f"Error reading Parquet {uri}: {e}",
                retryable=True,
            ) from e

    def can_read(self, format_type: "DatasetFormat") -> bool:
        from src.contracts.dqv_models import DatasetFormat

        return format_type == DatasetFormat.PARQUET


class XLSXReader(DatasetReader):
    """Reader for Excel files."""

    def read(self, uri: str) -> pd.DataFrame:
        """Read an Excel file."""
        path = _resolve_uri(uri)
        try:
            return pd.read_excel(path)
        except FileNotFoundError as e:
            raise DatasetReaderError(
                f"File not found: {uri}",
                retryable=True,
            ) from e
        except Exception as e:
            raise DatasetReaderError(
                f"Error reading Excel {uri}: {e}",
                retryable=True,
            ) from e

    def can_read(self, format_type: "DatasetFormat") -> bool:
        from src.contracts.dqv_models import DatasetFormat

        return format_type == DatasetFormat.XLSX


class JSONLReader(DatasetReader):
    """Reader for JSON Lines files."""

    def read(self, uri: str) -> pd.DataFrame:
        """Read a JSONL file."""
        path = _resolve_uri(uri)
        file_path = Path(path)
        # Check file existence first to avoid FutureWarning from pandas
        # when it tries to parse a non-existent path as literal JSON
        if not file_path.exists():
            raise DatasetReaderError(
                f"File not found: {uri}",
                retryable=True,
            )
        try:
            return pd.read_json(file_path, lines=True)
        except Exception as e:
            raise DatasetReaderError(
                f"Error reading JSONL {uri}: {e}",
                retryable=True,
            ) from e

    def can_read(self, format_type: "DatasetFormat") -> bool:
        from src.contracts.dqv_models import DatasetFormat

        return format_type == DatasetFormat.JSONL


def get_reader(format_type: "DatasetFormat") -> DatasetReader:
    """Get the appropriate reader for a format.

    Args:
        format_type: Dataset format

    Returns:
        DatasetReader instance

    Raises:
        ValueError: If format is not supported
    """
    from src.contracts.dqv_models import DatasetFormat

    readers: dict[DatasetFormat, DatasetReader] = {
        DatasetFormat.CSV: CSVReader(),
        DatasetFormat.PARQUET: ParquetReader(),
        DatasetFormat.XLSX: XLSXReader(),
        DatasetFormat.JSONL: JSONLReader(),
    }

    reader = readers.get(format_type)
    if reader is None:
        msg = f"Unsupported format: {format_type}"
        raise ValueError(msg)
    return reader


def read_table(table_ref: "TableRef") -> pd.DataFrame:
    """Read a single table.

    Args:
        table_ref: Reference to the table

    Returns:
        DataFrame with table contents
    """
    reader = get_reader(table_ref.format)
    return reader.read(table_ref.uri)


def read_dataset(dataset_ref: "DatasetRef") -> dict[str, pd.DataFrame]:
    """Read all tables in a dataset.

    Args:
        dataset_ref: Reference to the dataset

    Returns:
        Dict mapping table name to DataFrame
    """
    result: dict[str, pd.DataFrame] = {}
    for table in dataset_ref.tables:
        result[table.name] = read_table(table)
    return result


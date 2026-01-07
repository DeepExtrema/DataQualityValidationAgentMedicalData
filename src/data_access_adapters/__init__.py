"""Data Access Adapters - readers and normalization for tabular data."""

from src.data_access_adapters.normalization import normalize_dataframe
from src.data_access_adapters.readers import (
    CSVReader,
    DatasetReader,
    ParquetReader,
    read_dataset,
)


__all__ = [
    "CSVReader",
    "DatasetReader",
    "normalize_dataframe",
    "ParquetReader",
    "read_dataset",
]


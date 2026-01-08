"""Dataset loaders for various formats."""

from src.datasets.loaders.base import TableLoader
from src.datasets.loaders.csv_loader import CSVTableLoader
from src.datasets.loaders.json_loader import JSONTableLoader
from src.datasets.loaders.parquet_loader import ParquetTableLoader

__all__ = [
    "TableLoader",
    "CSVTableLoader",
    "JSONTableLoader",
    "ParquetTableLoader",
]

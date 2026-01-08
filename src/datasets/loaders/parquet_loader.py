"""Parquet table loader."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

from src.datasets.errors import DatasetTableLoadError
from src.datasets.loaders.base import TableLoader

if TYPE_CHECKING:
    from src.contracts.dataset_models import TableManifest


class ParquetTableLoader(TableLoader):
    """Loader for Parquet files."""

    def load_table(
        self,
        path: Path,
        manifest: "TableManifest",
    ) -> pd.DataFrame:
        """Load a Parquet file into a DataFrame.

        Args:
            path: Path to the Parquet file
            manifest: Table manifest

        Returns:
            Loaded DataFrame

        Raises:
            DatasetTableLoadError: If loading fails
        """
        if not path.exists():
            raise DatasetTableLoadError(
                f"Parquet file not found: {path}",
                retryable=False,
            )

        try:
            df = pd.read_parquet(path)
            return df
        except Exception as e:
            raise DatasetTableLoadError(
                f"Failed to load Parquet {path}: {e}",
                retryable=False,
            ) from e

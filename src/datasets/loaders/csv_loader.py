"""CSV table loader."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from src.datasets.errors import DatasetTableLoadError
from src.datasets.loaders.base import TableLoader

if TYPE_CHECKING:
    from src.contracts.dataset_models import TableManifest


class CSVTableLoader(TableLoader):
    """Loader for CSV files."""

    def load_table(
        self,
        path: Path,
        manifest: "TableManifest",
    ) -> pd.DataFrame:
        """Load a CSV file into a DataFrame.

        Args:
            path: Path to the CSV file
            manifest: Table manifest with dtype hints

        Returns:
            Loaded DataFrame

        Raises:
            DatasetTableLoadError: If loading fails
        """
        if not path.exists():
            raise DatasetTableLoadError(
                f"CSV file not found: {path}",
                retryable=False,
            )

        # Build dtype dict from manifest hints
        dtype_map: dict[str, Any] | None = None
        if manifest.dtype_hints:
            dtype_map = {}
            for col, dtype_str in manifest.dtype_hints.items():
                if dtype_str == "string":
                    dtype_map[col] = "object"  # pandas string as object
                else:
                    dtype_map[col] = dtype_str

        try:
            df = pd.read_csv(
                path,
                dtype=dtype_map,
                na_values=["", "NA", "N/A", "null", "NULL"],
                keep_default_na=True,
            )
            return df
        except Exception as e:
            raise DatasetTableLoadError(
                f"Failed to load CSV {path}: {e}",
                retryable=False,
            ) from e

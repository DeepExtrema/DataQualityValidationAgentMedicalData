"""Base loader protocol/interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from src.contracts.dataset_models import TableManifest


class TableLoader(ABC):
    """Abstract base class for table loaders.

    All format-specific loaders must inherit from this class
    and implement the load_table method.
    """

    @abstractmethod
    def load_table(
        self,
        path: Path,
        manifest: "TableManifest",
    ) -> pd.DataFrame:
        """Load a table file into a DataFrame.

        Args:
            path: Path to the table file
            manifest: Table manifest with metadata

        Returns:
            Loaded DataFrame

        Raises:
            DatasetTableLoadError: If loading fails
        """
        pass

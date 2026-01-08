"""Dataset registry for discovered datasets.

Provides a central registry of all valid and invalid datasets
discovered from the data directory.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.contracts.dataset_models import DatasetManifest
from src.datasets.discovery import discover_datasets
from src.datasets.errors import DatasetLoadFailure


@dataclass
class DatasetRegistry:
    """Registry of discovered datasets.

    Attributes:
        datasets: Dict mapping dataset_id to DatasetManifest
        invalid_datasets: List of DatasetLoadFailure for failed loads
    """

    datasets: dict[str, DatasetManifest] = field(default_factory=dict)
    invalid_datasets: list[DatasetLoadFailure] = field(default_factory=list)

    @classmethod
    def from_data_dir(cls, data_root: Path | str) -> "DatasetRegistry":
        """Create registry by scanning a data directory.

        Args:
            data_root: Path to the data directory

        Returns:
            DatasetRegistry with discovered datasets
        """
        if isinstance(data_root, str):
            data_root = Path(data_root)

        valid, invalid = discover_datasets(data_root)

        datasets = {m.dataset_id: m for m in valid}

        return cls(datasets=datasets, invalid_datasets=invalid)

    def get(self, dataset_id: str) -> DatasetManifest | None:
        """Get a dataset manifest by ID.

        Args:
            dataset_id: The dataset identifier

        Returns:
            DatasetManifest if found, None otherwise
        """
        return self.datasets.get(dataset_id)

    def list_valid_ids(self) -> list[str]:
        """Get sorted list of valid dataset IDs.

        Returns:
            Sorted list of dataset IDs
        """
        return sorted(self.datasets.keys())

    def list_invalid_ids(self) -> list[str]:
        """Get sorted list of invalid dataset IDs.

        Returns:
            Sorted list of failed dataset IDs
        """
        return sorted(f.dataset_id for f in self.invalid_datasets)

    def __len__(self) -> int:
        """Return number of valid datasets."""
        return len(self.datasets)

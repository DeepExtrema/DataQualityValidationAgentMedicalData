"""Dataset discovery, loading, and registry for evaluation workflows."""

from src.datasets.discovery import discover_datasets
from src.datasets.errors import DatasetLoadError, DatasetLoadFailure
from src.datasets.fingerprint import DatasetFingerprint, compute_dataset_fingerprint
from src.datasets.normalization import normalize_dataframe
from src.datasets.registry import DatasetRegistry

__all__ = [
    "DatasetFingerprint",
    "DatasetLoadError",
    "DatasetLoadFailure",
    "DatasetRegistry",
    "compute_dataset_fingerprint",
    "discover_datasets",
    "normalize_dataframe",
]

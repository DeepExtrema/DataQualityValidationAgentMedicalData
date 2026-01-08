"""Typed error models for dataset loading and discovery."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class DatasetLoadError(Exception):
    """Base exception for dataset loading errors."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class DatasetManifestError(DatasetLoadError):
    """Error parsing or validating dataset.yaml manifest."""

    pass


class DatasetTableLoadError(DatasetLoadError):
    """Error loading a table file (CSV/JSON/Parquet)."""

    pass


class DatasetDiscoveryError(DatasetLoadError):
    """Error during dataset discovery scan."""

    pass


class DatasetLoadFailure(BaseModel):
    """Typed record of a failed dataset load (for registry tracking)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str
    folder_path: str
    error_type: str
    error_message: str

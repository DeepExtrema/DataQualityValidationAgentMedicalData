"""Dataset discovery from data/ folder.

Scans the data directory for valid dataset manifests and returns
typed results for both valid and invalid datasets.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from src.contracts.dataset_models import DatasetManifest
from src.datasets.errors import DatasetLoadFailure


def discover_datasets(
    data_root: Path,
) -> tuple[list[DatasetManifest], list[DatasetLoadFailure]]:
    """Discover all datasets in a data directory.

    Scans immediate subdirectories for dataset.yaml files,
    validates them, and returns sorted results.

    Args:
        data_root: Root directory containing dataset folders

    Returns:
        Tuple of (valid_manifests, invalid_datasets) where:
        - valid_manifests: List of DatasetManifest sorted by dataset_id
        - invalid_datasets: List of DatasetLoadFailure for failed loads
    """
    valid: list[DatasetManifest] = []
    invalid: list[DatasetLoadFailure] = []

    if not data_root.exists():
        return valid, invalid

    # Scan only immediate subdirectories
    for folder in sorted(data_root.iterdir()):
        if not folder.is_dir():
            continue

        folder_name = folder.name
        manifest_path = folder / "dataset.yaml"

        # Check for manifest file
        if not manifest_path.exists():
            invalid.append(
                DatasetLoadFailure(
                    dataset_id=folder_name,
                    folder_path=str(folder),
                    error_type="MissingManifest",
                    error_message=f"No dataset.yaml found in {folder}",
                )
            )
            continue

        # Parse YAML
        try:
            with open(manifest_path, encoding="utf-8") as f:
                data: dict[str, Any] = yaml.safe_load(f)
        except yaml.YAMLError as e:
            invalid.append(
                DatasetLoadFailure(
                    dataset_id=folder_name,
                    folder_path=str(folder),
                    error_type="YAMLParseError",
                    error_message=f"Failed to parse YAML: {e}",
                )
            )
            continue

        if data is None:
            invalid.append(
                DatasetLoadFailure(
                    dataset_id=folder_name,
                    folder_path=str(folder),
                    error_type="EmptyManifest",
                    error_message="dataset.yaml is empty",
                )
            )
            continue

        # Validate with Pydantic
        try:
            manifest = DatasetManifest.model_validate(data)
        except ValidationError as e:
            invalid.append(
                DatasetLoadFailure(
                    dataset_id=folder_name,
                    folder_path=str(folder),
                    error_type="ValidationError",
                    error_message=str(e),
                )
            )
            continue

        # Check dataset_id matches folder name
        if manifest.dataset_id != folder_name:
            invalid.append(
                DatasetLoadFailure(
                    dataset_id=folder_name,
                    folder_path=str(folder),
                    error_type="IdMismatch",
                    error_message=(
                        f"dataset_id '{manifest.dataset_id}' does not match "
                        f"folder name '{folder_name}'"
                    ),
                )
            )
            continue

        valid.append(manifest)

    # Sort by dataset_id for deterministic ordering
    valid.sort(key=lambda m: m.dataset_id)

    return valid, invalid

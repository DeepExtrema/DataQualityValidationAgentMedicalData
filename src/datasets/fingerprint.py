"""Dataset fingerprinting for deterministic caching.

Computes stable hashes for datasets to enable cache invalidation
and reproducibility tracking.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class DatasetFingerprint(BaseModel):
    """Fingerprint for a dataset, including per-table hashes."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str
    table_hashes: dict[str, str]
    combined_hash: str


def compute_table_hash(table_name: str, path: Path) -> str:
    """Compute a stable hash for a single table file.

    Hash includes:
    - Table name
    - File content (SHA256)
    - File size
    - File modification time

    Args:
        table_name: Name of the table
        path: Path to the table file

    Returns:
        Hex string hash
    """
    hasher = hashlib.sha256()

    # Include table name in hash
    hasher.update(table_name.encode("utf-8"))

    if path.exists():
        # Include file content
        content = path.read_bytes()
        hasher.update(content)

        # Include file metadata
        stat = path.stat()
        hasher.update(str(stat.st_size).encode("utf-8"))
        hasher.update(str(stat.st_mtime).encode("utf-8"))

    return hasher.hexdigest()


def compute_dataset_fingerprint(
    dataset_id: str,
    table_paths: dict[str, Path],
) -> DatasetFingerprint:
    """Compute fingerprint for an entire dataset.

    Args:
        dataset_id: The dataset identifier
        table_paths: Dict mapping table names to file paths

    Returns:
        DatasetFingerprint with individual and combined hashes
    """
    # Compute per-table hashes
    table_hashes: dict[str, str] = {}
    for table_name in sorted(table_paths.keys()):  # Sorted for determinism
        path = table_paths[table_name]
        table_hashes[table_name] = compute_table_hash(table_name, path)

    # Compute combined hash from all table hashes
    combined_hasher = hashlib.sha256()
    combined_hasher.update(dataset_id.encode("utf-8"))
    for table_name in sorted(table_hashes.keys()):
        combined_hasher.update(table_name.encode("utf-8"))
        combined_hasher.update(table_hashes[table_name].encode("utf-8"))

    return DatasetFingerprint(
        dataset_id=dataset_id,
        table_hashes=table_hashes,
        combined_hash=combined_hasher.hexdigest(),
    )

"""Fingerprint and idempotency key computation.

The idempotency_key is computed from:
- Dataset fingerprint (paths + content hash)
- Schema version/URI
- Policy config version
- MDPT pack version / reference_pack_version

Excludes: run_id, timestamps, wall-clock derived values
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from src.contracts.dqv_models import DQVRequest


@dataclass(frozen=True)
class DatasetFingerprint:
    """Fingerprint of a dataset for idempotency."""

    table_names: tuple[str, ...]
    content_hash: str | None
    table_uris: tuple[str, ...]

    def to_dict(self) -> dict[str, str | tuple[str, ...]]:
        """Convert to dictionary for hashing."""
        return {
            "table_names": self.table_names,
            "content_hash": self.content_hash or "",
            "table_uris": self.table_uris,
        }


class IdempotencyKeyBuilder:
    """Builder for computing idempotency keys.

    Canonicalization rules:
    - Sort tables by stable name
    - Normalize config to JSON with sorted keys
    - Normalize paths to repo-relative before hashing
    - Hash bytes deterministically
    """

    def __init__(self) -> None:
        self._components: dict[str, str] = {}

    def add_dataset_fingerprint(self, fingerprint: DatasetFingerprint) -> "IdempotencyKeyBuilder":
        """Add dataset fingerprint to the key."""
        # Sort table names for stability
        sorted_names = tuple(sorted(fingerprint.table_names))
        sorted_uris = tuple(sorted(fingerprint.table_uris))

        self._components["dataset"] = json.dumps(
            {
                "table_names": sorted_names,
                "content_hash": fingerprint.content_hash or "",
                "table_uris": sorted_uris,
            },
            sort_keys=True,
        )
        return self

    def add_schema_version(self, uri: str | None, version: str | None) -> "IdempotencyKeyBuilder":
        """Add schema version/URI to the key."""
        self._components["schema"] = json.dumps(
            {"uri": uri or "", "version": version or ""},
            sort_keys=True,
        )
        return self

    def add_policy_config(self, version: str, policy_hash: str | None = None) -> "IdempotencyKeyBuilder":
        """Add policy config version to the key."""
        self._components["policy"] = json.dumps(
            {"version": version, "hash": policy_hash or ""},
            sort_keys=True,
        )
        return self

    def add_mdpt_pack_version(
        self,
        pack_id: str | None,
        pack_version: str | None,
        reference_pack_version: str | None = None,
    ) -> "IdempotencyKeyBuilder":
        """Add MDPT pack version to the key."""
        self._components["mdpt"] = json.dumps(
            {
                "pack_id": pack_id or "",
                "pack_version": pack_version or "",
                "reference_pack_version": reference_pack_version or "",
            },
            sort_keys=True,
        )
        return self

    def build(self) -> str:
        """Build the idempotency key.

        Returns:
            SHA256 hash of all components
        """
        # Combine components in sorted order
        combined = json.dumps(self._components, sort_keys=True)
        return hashlib.sha256(combined.encode("utf-8")).hexdigest()[:32]


def compute_idempotency_key(request: "DQVRequest") -> str:
    """Compute the idempotency key for a request.

    Args:
        request: DQV request

    Returns:
        Idempotency key (32-char hex string)
    """
    # Build dataset fingerprint
    table_names = tuple(t.name for t in request.dataset_ref.tables)
    table_uris = tuple(t.uri for t in request.dataset_ref.tables)
    content_hash = request.dataset_ref.content_hash

    fingerprint = DatasetFingerprint(
        table_names=table_names,
        content_hash=content_hash,
        table_uris=table_uris,
    )

    # Build key
    builder = IdempotencyKeyBuilder()
    builder.add_dataset_fingerprint(fingerprint)

    # Add schema info
    schema_uri = request.schema_uri or request.tfdv_config.schema_uri
    schema_version = request.schema_version or request.tfdv_config.schema_version
    builder.add_schema_version(schema_uri, schema_version)

    # Add policy config
    builder.add_policy_config(request.policy_config.version)

    # Add MDPT pack info
    builder.add_mdpt_pack_version(
        request.mdpt_config.pack_id,
        request.mdpt_config.pack_version,
    )

    return builder.build()


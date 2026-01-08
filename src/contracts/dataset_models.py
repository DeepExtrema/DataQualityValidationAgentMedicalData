"""Strict Pydantic v2 models for dataset manifests.

All models use:
- extra="forbid" to reject unknown fields
- frozen=True to ensure immutability
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict


class DatasetFormat(str, Enum):
    """Supported dataset file formats."""

    CSV = "csv"
    JSON = "json"
    JSONL = "jsonl"
    PARQUET = "parquet"
    MIXED = "mixed"


class TableManifest(BaseModel):
    """Manifest entry for a single table within a dataset."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    path: str
    primary_key: str | None = None
    required_columns: list[str] = []
    dtype_hints: dict[str, str] = {}


class DQVProfile(BaseModel):
    """DQV-specific configuration for dataset validation behavior."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    expect_medical_shape: bool = False
    lane_b_expected_tables: list[str] = []
    max_rows_for_fast_tests: int = 200
    enable_large_run: bool = True


class DatasetManifest(BaseModel):
    """Complete manifest for a dataset folder.

    Loaded from dataset.yaml in each data/<dataset_id>/ folder.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str
    display_name: str
    owner: str
    domain: str
    format: DatasetFormat
    tables: list[TableManifest]
    dqv_profile: DQVProfile
    tags: list[str] = []
    notes: str | None = None

    def get_table(self, name: str) -> TableManifest | None:
        """Get a table manifest by name."""
        for table in self.tables:
            if table.name == name:
                return table
        return None

    def has_medical_shape(self) -> bool:
        """Check if dataset has synthea-like medical table structure."""
        if self.dqv_profile.expect_medical_shape:
            return True
        expected = {"patients", "observations", "medications"}
        table_names = {t.name for t in self.tables}
        return expected.issubset(table_names)


def parse_manifest_dict(data: dict[str, Any]) -> DatasetManifest:
    """Parse a manifest dictionary into a validated DatasetManifest.

    Args:
        data: Raw dict from YAML parsing

    Returns:
        Validated DatasetManifest

    Raises:
        ValidationError: If data is invalid
    """
    return DatasetManifest.model_validate(data)

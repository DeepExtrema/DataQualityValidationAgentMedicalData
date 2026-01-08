"""Pydantic models for dataset manifests.

Strict models with extra="forbid" and frozen=True for boundary validation.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DatasetFormat(str, Enum):
    """Supported dataset file formats."""

    CSV = "csv"
    JSON = "json"
    JSONL = "jsonl"
    PARQUET = "parquet"


class TableManifest(BaseModel):
    """Manifest for a single table within a dataset."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(..., description="Logical name for the table")
    file: str = Field(..., description="Relative path to the data file")
    format: DatasetFormat = Field(..., description="File format")
    dtype_hints: dict[str, str] = Field(
        default_factory=dict,
        description="Optional type hints for columns (column_name -> dtype)",
    )


class DQVProfile(BaseModel):
    """Data Quality Validation profile settings."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    skip_columns: list[str] = Field(
        default_factory=list,
        description="Columns to skip during validation",
    )
    expected_row_count_min: int | None = Field(
        default=None,
        description="Minimum expected row count",
    )
    expected_row_count_max: int | None = Field(
        default=None,
        description="Maximum expected row count",
    )


class DatasetManifest(BaseModel):
    """Complete manifest for a dataset folder.

    This model is used to validate dataset.yaml files and provides
    all metadata needed to load and validate a dataset.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str = Field(
        ...,
        description="Unique identifier for the dataset (must match folder name)",
    )
    description: str = Field(
        default="",
        description="Human-readable description of the dataset",
    )
    tables: list[TableManifest] = Field(
        ...,
        min_length=1,
        description="List of tables in this dataset",
    )
    dqv_profile: DQVProfile = Field(
        default_factory=DQVProfile,
        description="Data quality validation settings",
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata (source, version, etc.)",
    )

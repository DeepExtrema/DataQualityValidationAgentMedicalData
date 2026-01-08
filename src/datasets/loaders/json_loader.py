"""JSON/JSONL table loader."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from src.datasets.errors import DatasetTableLoadError
from src.datasets.loaders.base import TableLoader

if TYPE_CHECKING:
    from src.contracts.dataset_models import TableManifest


class JSONTableLoader(TableLoader):
    """Loader for JSON and JSONL files."""

    def load_table(
        self,
        path: Path,
        manifest: "TableManifest",
    ) -> pd.DataFrame:
        """Load a JSON or JSONL file into a DataFrame.

        Detects format based on file extension:
        - .jsonl: One JSON object per line
        - .json: JSON array of objects

        Args:
            path: Path to the JSON/JSONL file
            manifest: Table manifest

        Returns:
            Loaded DataFrame

        Raises:
            DatasetTableLoadError: If loading fails
        """
        if not path.exists():
            raise DatasetTableLoadError(
                f"JSON file not found: {path}",
                retryable=False,
            )

        try:
            if path.suffix.lower() == ".jsonl":
                return self._load_jsonl(path)
            else:
                return self._load_json_array(path)
        except DatasetTableLoadError:
            raise
        except Exception as e:
            raise DatasetTableLoadError(
                f"Failed to load JSON {path}: {e}",
                retryable=False,
            ) from e

    def _load_json_array(self, path: Path) -> pd.DataFrame:
        """Load JSON file containing array of objects."""
        try:
            with open(path, encoding="utf-8") as f:
                data: list[dict[str, Any]] = json.load(f)
            return pd.DataFrame(data)
        except json.JSONDecodeError as e:
            raise DatasetTableLoadError(
                f"Invalid JSON in {path}: {e}",
                retryable=False,
            ) from e

    def _load_jsonl(self, path: Path) -> pd.DataFrame:
        """Load JSONL file (one JSON object per line)."""
        records: list[dict[str, Any]] = []
        line_num = 0

        try:
            with open(path, encoding="utf-8") as f:
                for line_num, line in enumerate(f, start=1):
                    line = line.strip()
                    if not line:
                        continue
                    records.append(json.loads(line))
            return pd.DataFrame(records)
        except json.JSONDecodeError as e:
            raise DatasetTableLoadError(
                f"Invalid JSON at line {line_num} in {path}: {e}",
                retryable=False,
            ) from e

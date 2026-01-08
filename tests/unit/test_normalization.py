"""Unit tests for DataFrame normalization.

Tests stable column ordering and NA handling.
"""

from __future__ import annotations

import pandas as pd


class TestNormalizeDataFrame:
    """Test normalize_dataframe function."""

    def test_stable_column_ordering(self) -> None:
        """Should produce stable column order (sorted)."""
        from src.datasets.normalization import normalize_dataframe

        # Create DataFrame with columns in random order
        df = pd.DataFrame({
            "zebra": [1, 2],
            "alpha": [3, 4],
            "middle": [5, 6],
        })

        normalized = normalize_dataframe(df)

        assert list(normalized.columns) == ["alpha", "middle", "zebra"]

    def test_consistent_na_handling(self) -> None:
        """Should standardize NA values."""
        from src.datasets.normalization import normalize_dataframe

        df = pd.DataFrame({
            "a": [1, None, 3],
            "b": ["x", "", "z"],
        })

        normalized = normalize_dataframe(df)

        # NA values should be consistent (pd.isna)
        assert pd.isna(normalized["a"].iloc[1])

    def test_preserves_data_content(self) -> None:
        """Should preserve actual data values."""
        from src.datasets.normalization import normalize_dataframe

        df = pd.DataFrame({
            "id": [1, 2, 3],
            "name": ["Alice", "Bob", "Carol"],
        })

        normalized = normalize_dataframe(df)

        assert normalized["name"].tolist() == ["Alice", "Bob", "Carol"]
        assert normalized["id"].tolist() == [1, 2, 3]

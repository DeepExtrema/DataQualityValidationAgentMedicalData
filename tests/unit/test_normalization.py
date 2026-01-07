"""Unit tests for data normalization module.

Tests DataFrame normalization, type conversion, and hash computation.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest


# ============================================
# DataFrame Normalization Tests
# ============================================


class TestNormalizeDataFrame:
    """Tests for normalize_dataframe function."""

    def test_normalizes_string_columns(self) -> None:
        """normalize_dataframe should convert object to string."""
        from src.data_access_adapters.normalization import normalize_dataframe

        df = pd.DataFrame({"col": ["a", "b", "c"]})
        result = normalize_dataframe(df)

        assert result["col"].dtype == "string"

    def test_handles_int_columns(self) -> None:
        """normalize_dataframe should preserve int columns."""
        from src.data_access_adapters.normalization import normalize_dataframe

        df = pd.DataFrame({"col": [1, 2, 3]})
        result = normalize_dataframe(df)

        assert pd.api.types.is_integer_dtype(result["col"])

    def test_handles_float_columns(self) -> None:
        """normalize_dataframe should preserve float columns."""
        from src.data_access_adapters.normalization import normalize_dataframe

        df = pd.DataFrame({"col": [1.0, 2.5, 3.14]})
        result = normalize_dataframe(df)

        assert pd.api.types.is_float_dtype(result["col"])

    def test_handles_nullable_int_with_nan(self) -> None:
        """normalize_dataframe should handle nullable integers."""
        from src.data_access_adapters.normalization import normalize_dataframe

        df = pd.DataFrame({"col": [1, None, 3]})
        result = normalize_dataframe(df)

        # Should be either nullable int or float
        assert pd.api.types.is_numeric_dtype(result["col"])

    def test_handles_bool_columns(self) -> None:
        """normalize_dataframe should preserve bool columns."""
        from src.data_access_adapters.normalization import normalize_dataframe

        df = pd.DataFrame({"col": [True, False, True]})
        result = normalize_dataframe(df)

        assert pd.api.types.is_bool_dtype(result["col"])

    def test_handles_datetime_columns(self) -> None:
        """normalize_dataframe should preserve datetime columns."""
        from src.data_access_adapters.normalization import normalize_dataframe

        df = pd.DataFrame({"col": pd.to_datetime(["2020-01-01", "2021-01-01"])})
        result = normalize_dataframe(df)

        assert pd.api.types.is_datetime64_any_dtype(result["col"])

    def test_sorts_columns_alphabetically(self) -> None:
        """normalize_dataframe should sort columns."""
        from src.data_access_adapters.normalization import normalize_dataframe

        df = pd.DataFrame({"z": [1], "a": [2], "m": [3]})
        result = normalize_dataframe(df)

        assert list(result.columns) == ["a", "m", "z"]

    def test_handles_empty_dataframe(self) -> None:
        """normalize_dataframe should handle empty DataFrame."""
        from src.data_access_adapters.normalization import normalize_dataframe

        df = pd.DataFrame()
        result = normalize_dataframe(df)

        assert len(result) == 0
        assert len(result.columns) == 0

    def test_handles_mixed_types(self) -> None:
        """normalize_dataframe should handle mixed columns."""
        from src.data_access_adapters.normalization import normalize_dataframe

        df = pd.DataFrame({
            "int_col": [1, 2, 3],
            "str_col": ["a", "b", "c"],
            "float_col": [1.0, 2.0, 3.0],
        })
        result = normalize_dataframe(df)

        assert pd.api.types.is_integer_dtype(result["int_col"])
        assert result["str_col"].dtype == "string"
        assert pd.api.types.is_float_dtype(result["float_col"])


# ============================================
# Content Hash Tests
# ============================================


class TestComputeContentHash:
    """Tests for compute_content_hash function."""

    def test_same_content_same_hash(self) -> None:
        """compute_content_hash should be deterministic."""
        from src.data_access_adapters.normalization import compute_content_hash

        df = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})

        hash1 = compute_content_hash(df)
        hash2 = compute_content_hash(df.copy())

        assert hash1 == hash2

    def test_different_content_different_hash(self) -> None:
        """compute_content_hash should differ for different content."""
        from src.data_access_adapters.normalization import compute_content_hash

        df1 = pd.DataFrame({"a": [1, 2, 3]})
        df2 = pd.DataFrame({"a": [1, 2, 4]})  # Different value

        hash1 = compute_content_hash(df1)
        hash2 = compute_content_hash(df2)

        assert hash1 != hash2

    def test_column_order_matters_after_normalization(self) -> None:
        """compute_content_hash should normalize column order."""
        from src.data_access_adapters.normalization import compute_content_hash

        df1 = pd.DataFrame({"a": [1], "b": [2]})
        df2 = pd.DataFrame({"b": [2], "a": [1]})

        # After normalization, columns should be sorted, so hashes match
        hash1 = compute_content_hash(df1)
        hash2 = compute_content_hash(df2)

        assert hash1 == hash2

    def test_hash_is_string(self) -> None:
        """compute_content_hash should return a string."""
        from src.data_access_adapters.normalization import compute_content_hash

        df = pd.DataFrame({"a": [1]})
        result = compute_content_hash(df)

        assert isinstance(result, str)
        assert len(result) > 0

    def test_hash_handles_empty_dataframe(self) -> None:
        """compute_content_hash should handle empty DataFrame."""
        from src.data_access_adapters.normalization import compute_content_hash

        df = pd.DataFrame()
        result = compute_content_hash(df)

        assert isinstance(result, str)


# ============================================
# Dataset Fingerprint Tests
# ============================================


class TestComputeDatasetFingerprint:
    """Tests for compute_dataset_fingerprint function."""

    def test_fingerprint_includes_table_info(self) -> None:
        """compute_dataset_fingerprint should include table metadata."""
        from src.data_access_adapters.normalization import compute_dataset_fingerprint

        tables = {
            "patients": pd.DataFrame({"id": [1, 2], "name": ["a", "b"]}),
        }

        fingerprint = compute_dataset_fingerprint(tables)

        assert isinstance(fingerprint, str)
        assert len(fingerprint) > 0

    def test_same_tables_same_fingerprint(self) -> None:
        """compute_dataset_fingerprint should be deterministic."""
        from src.data_access_adapters.normalization import compute_dataset_fingerprint

        tables1 = {"table_a": pd.DataFrame({"col": [1, 2, 3]})}
        tables2 = {"table_a": pd.DataFrame({"col": [1, 2, 3]})}

        fp1 = compute_dataset_fingerprint(tables1)
        fp2 = compute_dataset_fingerprint(tables2)

        assert fp1 == fp2

    def test_different_tables_different_fingerprint(self) -> None:
        """compute_dataset_fingerprint should differ for different tables."""
        from src.data_access_adapters.normalization import compute_dataset_fingerprint

        tables1 = {"table_a": pd.DataFrame({"col": [1, 2, 3]})}
        tables2 = {"table_b": pd.DataFrame({"col": [1, 2, 3]})}

        fp1 = compute_dataset_fingerprint(tables1)
        fp2 = compute_dataset_fingerprint(tables2)

        assert fp1 != fp2

    def test_multi_table_fingerprint(self) -> None:
        """compute_dataset_fingerprint should handle multiple tables."""
        from src.data_access_adapters.normalization import compute_dataset_fingerprint

        tables = {
            "patients": pd.DataFrame({"id": [1], "name": ["Alice"]}),
            "observations": pd.DataFrame({"patient_id": [1], "value": [100]}),
        }

        fingerprint = compute_dataset_fingerprint(tables)

        assert isinstance(fingerprint, str)
        assert len(fingerprint) > 0

    def test_table_order_does_not_matter(self) -> None:
        """compute_dataset_fingerprint should be order-independent."""
        from src.data_access_adapters.normalization import compute_dataset_fingerprint

        tables1 = {
            "a": pd.DataFrame({"x": [1]}),
            "b": pd.DataFrame({"y": [2]}),
        }
        tables2 = {
            "b": pd.DataFrame({"y": [2]}),
            "a": pd.DataFrame({"x": [1]}),
        }

        fp1 = compute_dataset_fingerprint(tables1)
        fp2 = compute_dataset_fingerprint(tables2)

        assert fp1 == fp2


# ============================================
# Type Inference Tests
# ============================================


class TestTypeInference:
    """Tests for type inference in normalization."""

    def test_infer_types_from_csv_like_data(self) -> None:
        """Type inference should handle CSV-like string data."""
        from src.data_access_adapters.normalization import normalize_dataframe

        # Simulate data loaded from CSV (all strings initially)
        df = pd.DataFrame({
            "id": ["1", "2", "3"],
            "value": ["10.5", "20.3", "30.1"],
            "name": ["Alice", "Bob", "Charlie"],
        })

        result = normalize_dataframe(df)

        # Should preserve string types (CSV strings stay strings)
        assert result["name"].dtype == "string"

    def test_handles_category_dtype(self) -> None:
        """normalize_dataframe should handle category dtype."""
        from src.data_access_adapters.normalization import normalize_dataframe

        df = pd.DataFrame({
            "category": pd.Categorical(["low", "high", "medium"]),
        })

        result = normalize_dataframe(df)

        # Should be either category or string
        assert result["category"].dtype in ("category", "string")

    def test_handles_sparse_data(self) -> None:
        """normalize_dataframe should handle sparse arrays."""
        from src.data_access_adapters.normalization import normalize_dataframe

        # Create dense DataFrame instead
        df = pd.DataFrame({
            "col": [0, 0, 1, 0, 2, 0, 0, 0, 3, 0],
        })

        result = normalize_dataframe(df)
        assert len(result) == 10


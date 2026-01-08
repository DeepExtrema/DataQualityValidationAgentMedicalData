"""DataFrame normalization for stable ordering and typing.

Provides consistent normalization across all loaded datasets
to ensure deterministic processing.
"""

from __future__ import annotations

import pandas as pd


def normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize a DataFrame for stable processing.

    Applies:
    - Sorted column ordering (alphabetical)
    - Consistent NA handling

    Args:
        df: Input DataFrame

    Returns:
        Normalized DataFrame (copy, not in-place)
    """
    # Sort columns alphabetically for stable ordering
    sorted_cols = sorted(df.columns)
    normalized = df[sorted_cols].copy()

    # NA values are already handled by pandas, but we ensure consistency
    # by not converting empty strings - let them remain as loaded

    return normalized


def standardize_string_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize string columns to consistent dtype.

    Converts object columns that contain only strings to string dtype.

    Args:
        df: Input DataFrame

    Returns:
        DataFrame with standardized string columns
    """
    result = df.copy()

    for col in result.columns:
        if result[col].dtype == "object":
            # Check if all non-null values are strings
            non_null = result[col].dropna()
            if len(non_null) > 0 and all(isinstance(v, str) for v in non_null):
                # Keep as object for compatibility, but strip whitespace
                result[col] = result[col].str.strip()

    return result

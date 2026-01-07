"""DataFrame normalization for TFDV compatibility.

Ensures consistent types and handling for validation.
"""

from __future__ import annotations

import pandas as pd


def normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize a DataFrame for TFDV/validation.

    Ensures:
    - Consistent column ordering (sorted alphabetically)
    - String columns have consistent NA handling
    - Numeric columns are properly typed

    Args:
        df: Input DataFrame

    Returns:
        Normalized DataFrame
    """
    # Sort columns alphabetically for determinism
    df = df.reindex(sorted(df.columns), axis=1)

    # Normalize column types
    for col in df.columns:
        dtype = df[col].dtype

        # Handle object columns (usually strings)
        if dtype == "object":
            # Convert to string, handling None/NaN
            df[col] = df[col].astype("string")

        # Handle numeric columns
        elif pd.api.types.is_integer_dtype(dtype):
            # Keep as integer if possible, otherwise float
            if df[col].isna().any():
                df[col] = df[col].astype("Int64")  # Nullable integer

        elif pd.api.types.is_float_dtype(dtype):
            # Keep as float
            pass

        # Handle datetime columns
        elif pd.api.types.is_datetime64_any_dtype(dtype):
            # Keep as datetime
            pass

    return df


def compute_content_hash(df: pd.DataFrame) -> str:
    """Compute a deterministic hash of DataFrame content.

    Used for idempotency key computation.

    Args:
        df: DataFrame to hash

    Returns:
        SHA256 hash as hex string
    """
    import hashlib

    # Normalize first for determinism
    df_normalized = normalize_dataframe(df.copy())

    # Convert to bytes deterministically
    csv_bytes = df_normalized.to_csv(index=False).encode("utf-8")

    return hashlib.sha256(csv_bytes).hexdigest()


def compute_dataset_fingerprint(
    tables: dict[str, pd.DataFrame],
) -> str:
    """Compute a fingerprint for a multi-table dataset.

    Args:
        tables: Dict mapping table name to DataFrame

    Returns:
        Combined hash as hex string
    """
    import hashlib

    hasher = hashlib.sha256()

    # Process tables in sorted order for determinism
    for table_name in sorted(tables.keys()):
        df = tables[table_name]
        table_hash = compute_content_hash(df)
        hasher.update(f"{table_name}:{table_hash}".encode("utf-8"))

    return hasher.hexdigest()


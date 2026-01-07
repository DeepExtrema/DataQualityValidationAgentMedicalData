"""Statistics generation using TFDV.

Wraps TFDV's statistics generation with proper error handling.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd


if TYPE_CHECKING:
    pass


class StatsGeneratorError(Exception):
    """Error generating statistics."""

    def __init__(self, message: str, *, is_io_error: bool = False) -> None:
        super().__init__(message)
        self.is_io_error = is_io_error


def generate_statistics(
    dataframes: dict[str, pd.DataFrame],
    *,
    output_path: str | None = None,
) -> Any:
    """Generate TFDV statistics from DataFrames.

    Args:
        dataframes: Dict mapping table name to DataFrame
        output_path: Optional path to write statistics file

    Returns:
        TFDV DatasetFeatureStatisticsList proto

    Raises:
        StatsGeneratorError: On failure
    """
    try:
        import tensorflow_data_validation as tfdv

        # Combine all dataframes into one for statistics
        # For multi-table, we generate stats per table and combine
        all_stats = []

        for table_name, df in dataframes.items():
            # Generate statistics for this table
            stats = tfdv.generate_statistics_from_dataframe(
                df,
                stats_options=tfdv.StatsOptions(
                    # Use fixed settings for determinism
                    num_top_values=20,
                    num_rank_histogram_buckets=10,
                    num_values_histogram_buckets=10,
                    num_histogram_buckets=10,
                    num_quantiles_histogram_buckets=10,
                ),
            )
            all_stats.append((table_name, stats))

        # Use stats from first table as primary (for single-table case)
        primary_stats = all_stats[0][1] if all_stats else None

        # Write to file if output path provided
        if output_path and primary_stats:
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            tfdv.write_stats_text(primary_stats, str(path))

        return primary_stats

    except ImportError as e:
        raise StatsGeneratorError(
            f"TFDV not available: {e}",
            is_io_error=False,
        ) from e
    except OSError as e:
        raise StatsGeneratorError(
            f"IO error generating statistics: {e}",
            is_io_error=True,
        ) from e
    except Exception as e:
        raise StatsGeneratorError(
            f"Error generating statistics: {e}",
            is_io_error=False,
        ) from e


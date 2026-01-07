"""Schema loading and inference using TFDV.

Wraps TFDV's schema operations with proper error handling.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any


if TYPE_CHECKING:
    pass


class SchemaError(Exception):
    """Error with schema operations."""

    def __init__(self, message: str, *, is_io_error: bool = False) -> None:
        super().__init__(message)
        self.is_io_error = is_io_error


def load_schema(schema_uri: str) -> Any:
    """Load a TFDV schema from file.

    Args:
        schema_uri: URI to schema file (pbtxt format)

    Returns:
        TFDV Schema proto

    Raises:
        SchemaError: On failure
    """
    try:
        import tensorflow_data_validation as tfdv

        # Handle file:// URIs
        path = schema_uri
        if path.startswith("file://"):
            path = path[7:]
            # Handle Windows paths
            if path.startswith("/") and len(path) > 2 and path[2] == ":":
                path = path[1:]

        return tfdv.load_schema_text(path)

    except FileNotFoundError as e:
        raise SchemaError(
            f"Schema file not found: {schema_uri}",
            is_io_error=True,
        ) from e
    except ImportError as e:
        raise SchemaError(
            f"TFDV not available: {e}",
            is_io_error=False,
        ) from e
    except Exception as e:
        raise SchemaError(
            f"Error loading schema: {e}",
            is_io_error=False,
        ) from e


def infer_schema(
    statistics: Any,
    *,
    output_path: str | None = None,
) -> Any:
    """Infer a schema from statistics.

    Args:
        statistics: TFDV DatasetFeatureStatisticsList
        output_path: Optional path to write schema file

    Returns:
        TFDV Schema proto

    Raises:
        SchemaError: On failure
    """
    try:
        import tensorflow_data_validation as tfdv

        schema = tfdv.infer_schema(statistics)

        # Write to file if output path provided
        if output_path:
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            tfdv.write_schema_text(schema, str(path))

        return schema

    except ImportError as e:
        raise SchemaError(
            f"TFDV not available: {e}",
            is_io_error=False,
        ) from e
    except OSError as e:
        raise SchemaError(
            f"IO error writing schema: {e}",
            is_io_error=True,
        ) from e
    except Exception as e:
        raise SchemaError(
            f"Error inferring schema: {e}",
            is_io_error=False,
        ) from e


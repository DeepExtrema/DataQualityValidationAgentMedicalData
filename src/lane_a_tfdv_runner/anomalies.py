"""Anomaly validation using TFDV.

Wraps TFDV's validation with proper error handling and result normalization.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from src.contracts.tfdv_models import TFDVAnomalyInfo


if TYPE_CHECKING:
    pass


class AnomalyValidatorError(Exception):
    """Error validating anomalies."""

    def __init__(self, message: str, *, is_io_error: bool = False) -> None:
        super().__init__(message)
        self.is_io_error = is_io_error


def validate_anomalies(
    statistics: Any,
    schema: Any,
    *,
    output_path: str | None = None,
) -> tuple[Any, list[TFDVAnomalyInfo]]:
    """Validate statistics against schema and detect anomalies.

    Args:
        statistics: TFDV DatasetFeatureStatisticsList
        schema: TFDV Schema proto
        output_path: Optional path to write anomalies file

    Returns:
        Tuple of (TFDV Anomalies proto, normalized list of TFDVAnomalyInfo)

    Raises:
        AnomalyValidatorError: On failure
    """
    try:
        import tensorflow_data_validation as tfdv

        anomalies = tfdv.validate_statistics(statistics, schema)

        # Normalize anomalies to our model
        anomaly_list = _normalize_anomalies(anomalies)

        # Write to file if output path provided
        if output_path:
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            tfdv.write_anomalies_text(anomalies, str(path))

        return anomalies, anomaly_list

    except ImportError as e:
        raise AnomalyValidatorError(
            f"TFDV not available: {e}",
            is_io_error=False,
        ) from e
    except OSError as e:
        raise AnomalyValidatorError(
            f"IO error writing anomalies: {e}",
            is_io_error=True,
        ) from e
    except Exception as e:
        raise AnomalyValidatorError(
            f"Error validating anomalies: {e}",
            is_io_error=False,
        ) from e


def _normalize_anomalies(anomalies: Any) -> list[TFDVAnomalyInfo]:
    """Normalize TFDV anomalies to our model.

    Args:
        anomalies: TFDV Anomalies proto

    Returns:
        List of TFDVAnomalyInfo
    """
    result: list[TFDVAnomalyInfo] = []

    # Access the anomaly_info map
    anomaly_info = getattr(anomalies, "anomaly_info", {})

    for feature_name, info in anomaly_info.items():
        # Get severity from anomaly type
        severity = _get_severity(info)

        # Get description
        description = getattr(info, "description", "")
        short_description = getattr(info, "short_description", None)

        # Get anomaly type
        anomaly_type = _get_anomaly_type(info)

        result.append(
            TFDVAnomalyInfo(
                feature_name=feature_name,
                anomaly_type=anomaly_type,
                severity=severity,
                description=description,
                short_description=short_description,
            )
        )

    # Sort by severity for determinism
    severity_order = {"ERROR": 0, "WARNING": 1, "INFO": 2}
    result.sort(key=lambda x: (severity_order.get(x.severity, 3), x.feature_name))

    return result


def _get_severity(anomaly_info: Any) -> str:
    """Get severity from anomaly info."""
    # Check for severity attribute
    severity = getattr(anomaly_info, "severity", None)
    if severity is not None:
        severity_name = str(severity).upper()
        if "ERROR" in severity_name:
            return "ERROR"
        if "WARNING" in severity_name:
            return "WARNING"

    # Default based on anomaly type
    reason = getattr(anomaly_info, "reason", [])
    if reason:
        return "WARNING"

    return "INFO"


def _get_anomaly_type(anomaly_info: Any) -> str:
    """Get anomaly type from anomaly info."""
    # Try to get the type from reason
    reason = getattr(anomaly_info, "reason", None)
    if reason:
        # Get first reason type
        if hasattr(reason, "__iter__"):
            for r in reason:
                r_type = getattr(r, "type", None)
                if r_type:
                    return str(r_type)

    # Fall back to short description
    short_desc = getattr(anomaly_info, "short_description", "")
    if short_desc:
        return short_desc[:50]

    return "UNKNOWN"


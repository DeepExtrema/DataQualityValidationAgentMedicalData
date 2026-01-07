"""Unit tests for DQV request validators.

Tests request validation and error handling.
"""

from __future__ import annotations

import pytest


# ============================================
# Validator Tests
# ============================================


class TestValidators:
    """Tests for DQV request validation."""

    def test_validators_module_imports(self) -> None:
        """Validators module should be importable."""
        from src.dqv_api_interface_layer import validators

        assert validators is not None

    def test_request_validator_valid(self) -> None:
        """RequestValidator should accept valid requests."""
        from src.contracts.dqv_models import (
            DatasetFormat,
            DatasetRef,
            DQVRequest,
            TableRef,
        )
        from src.dqv_api_interface_layer.validators import RequestValidator

        request = DQVRequest(
            trace_id="trace-123",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(
                        name="test",
                        uri="file:///path/to/data.csv",
                        format=DatasetFormat.CSV,
                    ),
                ]
            ),
        )

        validator = RequestValidator()
        result = validator.validate(request)

        assert result.valid is True
        assert result.error is None
        assert result.normalized_request is not None

    def test_validate_from_dict_valid(self) -> None:
        """validate_from_dict should accept valid data."""
        from src.dqv_api_interface_layer.validators import RequestValidator

        data = {
            "trace_id": "trace-123",
            "dataset_ref": {
                "tables": [
                    {
                        "name": "test",
                        "uri": "file:///path/to/data.csv",
                        "format": "csv",
                    }
                ]
            },
        }

        validator = RequestValidator()
        result = validator.validate_from_dict(data)

        assert result.valid is True

    def test_validate_from_dict_invalid_structure(self) -> None:
        """validate_from_dict should reject invalid structure."""
        from src.dqv_api_interface_layer.validators import RequestValidator

        data = {
            "invalid": "structure",
        }

        validator = RequestValidator()
        result = validator.validate_from_dict(data)

        assert result.valid is False
        assert result.error is not None

    def test_validate_from_dict_empty_trace_id(self) -> None:
        """validate_from_dict should reject empty trace_id."""
        from src.dqv_api_interface_layer.validators import RequestValidator

        data = {
            "trace_id": "",  # Empty - will fail Pydantic validation
            "dataset_ref": {
                "tables": [
                    {
                        "name": "test",
                        "uri": "file:///path/to/data.csv",
                        "format": "csv",
                    }
                ]
            },
        }

        validator = RequestValidator()
        result = validator.validate_from_dict(data)

        assert result.valid is False
        assert result.error is not None

    def test_validate_from_dict_empty_tables(self) -> None:
        """validate_from_dict should reject empty tables."""
        from src.dqv_api_interface_layer.validators import RequestValidator

        data = {
            "trace_id": "trace-123",
            "dataset_ref": {
                "tables": [],  # Empty - will fail Pydantic validation
            },
        }

        validator = RequestValidator()
        result = validator.validate_from_dict(data)

        assert result.valid is False
        assert result.error is not None


class TestValidationResult:
    """Tests for ValidationResult."""

    def test_validation_result_valid(self) -> None:
        """ValidationResult should store valid state."""
        from src.dqv_api_interface_layer.validators import ValidationResult

        result = ValidationResult(valid=True, normalized_request=None)

        assert result.valid is True
        assert result.error is None

    def test_validation_result_invalid(self) -> None:
        """ValidationResult should store invalid state."""
        from src.contracts.common_models import ErrorPayload, ErrorType
        from src.dqv_api_interface_layer.validators import ValidationResult

        error = ErrorPayload(
            error_type=ErrorType.INVALID_REQUEST,
            message="Test error",
            retryable=False,
        )
        result = ValidationResult(valid=False, error=error)

        assert result.valid is False
        assert result.error is not None
        assert result.error.message == "Test error"

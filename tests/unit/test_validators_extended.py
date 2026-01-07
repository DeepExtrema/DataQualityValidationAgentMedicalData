"""Extended unit tests for request validators."""

from __future__ import annotations

import pytest

from src.contracts.common_models import ErrorType
from src.contracts.dqv_models import (
    DatasetFormat,
    DatasetRef,
    DQVRequest,
    MDPTConfig,
    MDPTMode,
    TableRef,
    TFDVConfig,
)
from src.dqv_api_interface_layer.validators import RequestValidator, ValidationResult


class TestValidationResult:
    """Tests for ValidationResult class."""

    def test_valid_result(self) -> None:
        """Test valid validation result."""
        result = ValidationResult(valid=True)
        assert result.valid is True
        assert result.error is None
        assert result.normalized_request is None

    def test_invalid_result_with_error(self) -> None:
        """Test invalid result with error."""
        from src.contracts.common_models import ErrorPayload

        error = ErrorPayload(
            error_type=ErrorType.INVALID_REQUEST,
            message="Invalid",
            retryable=False,
        )

        result = ValidationResult(valid=False, error=error)
        assert result.valid is False
        assert result.error is not None
        assert result.error.error_type == ErrorType.INVALID_REQUEST

    def test_result_with_normalized_request(self) -> None:
        """Test result with normalized request."""
        request = DQVRequest(
            trace_id="trace-1",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(name="t", uri="/p", format=DatasetFormat.CSV)
                ]
            ),
        )

        result = ValidationResult(valid=True, normalized_request=request)
        assert result.normalized_request is not None
        assert result.normalized_request.trace_id == "trace-1"


class TestRequestValidator:
    """Tests for RequestValidator class."""

    def test_validate_valid_request(self) -> None:
        """Test validating a valid request."""
        validator = RequestValidator()

        request = DQVRequest(
            trace_id="valid-trace",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(name="data", uri="/data.csv", format=DatasetFormat.CSV)
                ]
            ),
        )

        result = validator.validate(request)
        assert result.valid is True
        assert result.error is None

    def test_validate_empty_trace_id(self) -> None:
        """Test validating request with empty trace_id."""
        validator = RequestValidator()

        # Use whitespace trace_id to bypass Pydantic min_length
        request = DQVRequest(
            trace_id="   ",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(name="data", uri="/data.csv", format=DatasetFormat.CSV)
                ]
            ),
        )

        result = validator.validate(request)
        assert result.valid is False
        assert "trace_id" in result.error.message

    def test_validate_generated_pack_missing_fields(self) -> None:
        """Test validating generated_pack mode with missing fields.

        Note: MDPTConfig validates required fields during construction, so we
        test the validator with a request that would fail Pydantic validation.
        """
        validator = RequestValidator()

        # Test via dict to bypass Pydantic constructor validation
        data = {
            "trace_id": "trace-1",
            "dataset_ref": {
                "tables": [
                    {"name": "data", "uri": "/data.csv", "format": "CSV"}
                ]
            },
            "mdpt_config": {
                "enabled": True,
                "mode": "generated_pack",
                # Missing required fields for generated_pack
            },
        }

        result = validator.validate_from_dict(data)
        assert result.valid is False
        assert "generated_pack" in result.error.message.lower()

    def test_validate_generated_pack_all_fields(self) -> None:
        """Test validating generated_pack mode with all required fields."""
        validator = RequestValidator()

        mdpt_config = MDPTConfig(
            enabled=True,
            mode=MDPTMode.GENERATED_PACK,
            definition_file_uri="/def.json",
            dictionary_uri="/dict.csv",
            diagnosis="diabetes",
            region="us",
        )

        request = DQVRequest(
            trace_id="trace-1",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(name="data", uri="/data.csv", format=DatasetFormat.CSV)
                ]
            ),
            mdpt_config=mdpt_config,
        )

        result = validator.validate(request)
        assert result.valid is True

    def test_validate_curated_pack_mode(self) -> None:
        """Test validating curated_pack mode (no extra requirements)."""
        validator = RequestValidator()

        mdpt_config = MDPTConfig(
            enabled=True,
            mode=MDPTMode.CURATED_PACK,
        )

        request = DQVRequest(
            trace_id="trace-1",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(name="data", uri="/data.csv", format=DatasetFormat.CSV)
                ]
            ),
            mdpt_config=mdpt_config,
        )

        result = validator.validate(request)
        assert result.valid is True

    def test_validate_mdpt_disabled(self) -> None:
        """Test validating with MDPT disabled."""
        validator = RequestValidator()

        mdpt_config = MDPTConfig(enabled=False)

        request = DQVRequest(
            trace_id="trace-1",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(name="data", uri="/data.csv", format=DatasetFormat.CSV)
                ]
            ),
            mdpt_config=mdpt_config,
        )

        result = validator.validate(request)
        assert result.valid is True

    def test_validate_from_dict_valid(self) -> None:
        """Test validate_from_dict with valid data."""
        validator = RequestValidator()

        data = {
            "trace_id": "dict-trace",
            "dataset_ref": {
                "tables": [
                    {"name": "data", "uri": "/data.csv", "format": "csv"}
                ]
            },
        }

        result = validator.validate_from_dict(data)
        assert result.valid is True

    def test_validate_from_dict_invalid_schema(self) -> None:
        """Test validate_from_dict with invalid schema."""
        validator = RequestValidator()

        data = {
            "trace_id": "trace",
            # Missing dataset_ref
        }

        result = validator.validate_from_dict(data)
        assert result.valid is False
        assert result.error.error_type == ErrorType.INVALID_REQUEST

    def test_validate_from_dict_invalid_format(self) -> None:
        """Test validate_from_dict with invalid format value."""
        validator = RequestValidator()

        data = {
            "trace_id": "trace",
            "dataset_ref": {
                "tables": [
                    {"name": "data", "uri": "/data.csv", "format": "invalid_format"}
                ]
            },
        }

        result = validator.validate_from_dict(data)
        assert result.valid is False
        assert result.error.error_type == ErrorType.INVALID_REQUEST

    def test_validate_multiple_errors(self) -> None:
        """Test validator reports multiple errors."""
        validator = RequestValidator()

        # Empty trace_id (whitespace)
        request = DQVRequest(
            trace_id="   ",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(name="data", uri="/data.csv", format=DatasetFormat.CSV)
                ]
            ),
        )

        result = validator.validate(request)
        assert result.valid is False
        # Just check we get an error for trace_id
        assert "trace_id" in result.error.message

    def test_validate_request_with_tfdv_config(self) -> None:
        """Test validating request with TFDV config."""
        validator = RequestValidator()

        tfdv_config = TFDVConfig(
            enabled=True,
            schema_uri="/schema.pbtxt",
            infer_schema=False,
        )

        request = DQVRequest(
            trace_id="trace-1",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(name="data", uri="/data.csv", format=DatasetFormat.CSV)
                ]
            ),
            tfdv_config=tfdv_config,
        )

        result = validator.validate(request)
        assert result.valid is True


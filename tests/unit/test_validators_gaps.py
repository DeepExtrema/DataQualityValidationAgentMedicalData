"""Tests for validator edge cases - specifically targeting lines 54 and 73.

ACM-API-01: Empty tables validation (line 54)
ACM-API-02: generated_pack missing required fields (line 73)

These tests ensure the validator's business logic is exercised, separate from
Pydantic's schema validation.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.contracts.common_models import ErrorType
from src.contracts.dqv_models import (
    DatasetFormat,
    DatasetRef,
    DQVRequest,
    MDPTConfig,
    MDPTMode,
    TableRef,
)
from src.dqv_api_interface_layer.validators import RequestValidator


class TestACMAPI01EmptyTablesValidation:
    """ACM-API-01: Empty tables validation tests.
    
    Tests that the validator properly rejects requests where dataset_ref.tables
    is empty, and emits appropriate error types.
    """

    def test_empty_tables_rejected_with_invalid_request_error(self) -> None:
        """Empty tables list should return INVALID_REQUEST error.
        
        This tests line 54: errors.append("dataset_ref.tables cannot be empty")
        """
        validator = RequestValidator()

        # Create a request and manually set tables to empty
        # This bypasses Pydantic min_length validation if it exists
        request = MagicMock(spec=DQVRequest)
        request.trace_id = "trace-123"
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = []  # Empty list
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = False

        result = validator.validate(request)

        assert result.valid is False
        assert result.error is not None
        assert result.error.error_type == ErrorType.INVALID_REQUEST
        assert "tables cannot be empty" in result.error.message
        assert result.error.retryable is False

    def test_empty_tables_error_message_is_descriptive(self) -> None:
        """Error message should clearly indicate the issue."""
        validator = RequestValidator()

        request = MagicMock(spec=DQVRequest)
        request.trace_id = "trace-456"
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = []
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = False

        result = validator.validate(request)

        assert "dataset_ref.tables cannot be empty" in result.error.message

    def test_empty_tables_via_dict_fails_validation(self) -> None:
        """Empty tables via dict should fail (likely at Pydantic level)."""
        validator = RequestValidator()

        data = {
            "trace_id": "trace-789",
            "dataset_ref": {
                "tables": [],  # Empty - rejected by Pydantic min_length
            },
        }

        result = validator.validate_from_dict(data)

        # Should fail (either at Pydantic or validator level)
        assert result.valid is False
        assert result.error is not None
        assert result.error.error_type == ErrorType.INVALID_REQUEST


class TestACMAPI02GeneratedPackMissingFields:
    """ACM-API-02: generated_pack missing required fields tests.
    
    Tests that the validator properly rejects generated_pack requests missing
    definition_file_uri, dictionary_uri, diagnosis, or region.
    """

    def test_generated_pack_missing_all_required_fields(self) -> None:
        """generated_pack mode without any required fields should fail.
        
        This tests line 73: errors.append(f"generated_pack mode requires: ...")
        """
        validator = RequestValidator()

        # Mock a request with generated_pack mode but missing fields
        request = MagicMock(spec=DQVRequest)
        request.trace_id = "trace-gen-1"
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = [MagicMock()]  # Non-empty
        
        # Mock MDPT config for generated_pack mode with None fields
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = True
        request.mdpt_config.mode = MDPTMode.GENERATED_PACK
        request.mdpt_config.definition_file_uri = None
        request.mdpt_config.dictionary_uri = None
        request.mdpt_config.diagnosis = None
        request.mdpt_config.region = None

        result = validator.validate(request)

        assert result.valid is False
        assert result.error is not None
        assert result.error.error_type == ErrorType.INVALID_REQUEST
        assert "generated_pack mode requires" in result.error.message
        # Check all missing fields are mentioned
        assert "definition_file_uri" in result.error.message
        assert "dictionary_uri" in result.error.message
        assert "diagnosis" in result.error.message
        assert "region" in result.error.message

    def test_generated_pack_missing_some_required_fields(self) -> None:
        """generated_pack mode with only some fields should list missing ones."""
        validator = RequestValidator()

        request = MagicMock(spec=DQVRequest)
        request.trace_id = "trace-gen-2"
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = [MagicMock()]
        
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = True
        request.mdpt_config.mode = MDPTMode.GENERATED_PACK
        # Provide definition_file_uri and dictionary_uri
        request.mdpt_config.definition_file_uri = "/path/to/def.json"
        request.mdpt_config.dictionary_uri = "/path/to/dict.csv"
        # But missing diagnosis and region
        request.mdpt_config.diagnosis = None
        request.mdpt_config.region = None

        result = validator.validate(request)

        assert result.valid is False
        assert "diagnosis" in result.error.message
        assert "region" in result.error.message
        # Should NOT mention the fields we provided
        assert "definition_file_uri" not in result.error.message
        assert "dictionary_uri" not in result.error.message

    def test_generated_pack_missing_single_field(self) -> None:
        """generated_pack mode missing just one field should list that field."""
        validator = RequestValidator()

        request = MagicMock(spec=DQVRequest)
        request.trace_id = "trace-gen-3"
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = [MagicMock()]
        
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = True
        request.mdpt_config.mode = MDPTMode.GENERATED_PACK
        request.mdpt_config.definition_file_uri = "/def.json"
        request.mdpt_config.dictionary_uri = "/dict.csv"
        request.mdpt_config.diagnosis = "diabetes"
        request.mdpt_config.region = None  # Only this is missing

        result = validator.validate(request)

        assert result.valid is False
        assert "region" in result.error.message
        # Other fields should not be mentioned
        assert "definition_file_uri" not in result.error.message

    def test_generated_pack_all_fields_provided_passes(self) -> None:
        """generated_pack mode with all required fields should pass."""
        validator = RequestValidator()

        request = MagicMock(spec=DQVRequest)
        request.trace_id = "trace-gen-4"
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = [MagicMock()]
        
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = True
        request.mdpt_config.mode = MDPTMode.GENERATED_PACK
        request.mdpt_config.definition_file_uri = "/def.json"
        request.mdpt_config.dictionary_uri = "/dict.csv"
        request.mdpt_config.diagnosis = "diabetes"
        request.mdpt_config.region = "us-east"

        result = validator.validate(request)

        assert result.valid is True
        assert result.error is None

    def test_curated_pack_mode_no_extra_fields_required(self) -> None:
        """curated_pack mode should not require definition_file_uri etc."""
        validator = RequestValidator()

        request = MagicMock(spec=DQVRequest)
        request.trace_id = "trace-cur-1"
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = [MagicMock()]
        
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = True
        request.mdpt_config.mode = MDPTMode.CURATED_PACK
        # These can be None for curated_pack
        request.mdpt_config.definition_file_uri = None
        request.mdpt_config.dictionary_uri = None
        request.mdpt_config.diagnosis = None
        request.mdpt_config.region = None

        result = validator.validate(request)

        # curated_pack should pass even without these fields
        assert result.valid is True


class TestMultipleValidationErrors:
    """Test that multiple validation errors are combined."""

    def test_empty_trace_id_and_empty_tables(self) -> None:
        """Both empty trace_id and empty tables should be reported."""
        validator = RequestValidator()

        request = MagicMock(spec=DQVRequest)
        request.trace_id = "   "  # Whitespace only
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = []  # Empty
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = False

        result = validator.validate(request)

        assert result.valid is False
        assert "trace_id" in result.error.message
        assert "tables" in result.error.message

    def test_empty_trace_id_and_generated_pack_missing_fields(self) -> None:
        """Both trace_id and generated_pack issues should be reported."""
        validator = RequestValidator()

        request = MagicMock(spec=DQVRequest)
        request.trace_id = ""  # Empty
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = [MagicMock()]
        
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = True
        request.mdpt_config.mode = MDPTMode.GENERATED_PACK
        request.mdpt_config.definition_file_uri = None
        request.mdpt_config.dictionary_uri = None
        request.mdpt_config.diagnosis = None
        request.mdpt_config.region = None

        result = validator.validate(request)

        assert result.valid is False
        assert "trace_id" in result.error.message
        assert "generated_pack" in result.error.message

    def test_all_three_error_conditions(self) -> None:
        """Empty trace_id, empty tables, and generated_pack issues combined."""
        validator = RequestValidator()

        request = MagicMock(spec=DQVRequest)
        request.trace_id = None  # None will fail the check
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = []  # Empty
        
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = True
        request.mdpt_config.mode = MDPTMode.GENERATED_PACK
        request.mdpt_config.definition_file_uri = None
        request.mdpt_config.dictionary_uri = None
        request.mdpt_config.diagnosis = None
        request.mdpt_config.region = None

        result = validator.validate(request)

        assert result.valid is False
        # All three error types should be present (separated by semicolons)
        assert "trace_id" in result.error.message
        assert "tables" in result.error.message
        assert "generated_pack" in result.error.message


class TestErrorPayloadProperties:
    """Test error payload has correct properties."""

    def test_error_is_not_retryable(self) -> None:
        """Validation errors should not be retryable."""
        validator = RequestValidator()

        request = MagicMock(spec=DQVRequest)
        request.trace_id = "trace"
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = []
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = False

        result = validator.validate(request)

        assert result.error.retryable is False

    def test_error_type_is_invalid_request(self) -> None:
        """All validation errors should be INVALID_REQUEST type."""
        validator = RequestValidator()

        request = MagicMock(spec=DQVRequest)
        request.trace_id = "   "
        request.dataset_ref = MagicMock()
        request.dataset_ref.tables = [MagicMock()]
        request.mdpt_config = MagicMock()
        request.mdpt_config.enabled = False

        result = validator.validate(request)

        assert result.error.error_type == ErrorType.INVALID_REQUEST


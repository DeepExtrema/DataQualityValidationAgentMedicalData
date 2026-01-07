"""Contract tests for DQV boundary models.

Tests enforce:
- Pydantic validation rejects malformed payloads
- Invalid enums are rejected
- Missing nested config required by enabled modes
- Unknown/extra fields are rejected (strict models)
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.contracts.common_models import (
    ComponentName,
    ErrorPayload,
    ErrorType,
    GateDecision,
    LaneStatus,
    TelemetryEvent,
    TelemetryStatus,
)
from src.contracts.dqv_models import (
    DatasetFormat,
    DatasetRef,
    DQVRequest,
    DQVSuccessResponse,
    LaneResult,
    MDPTConfig,
    MDPTMode,
    PolicyConfig,
    TableRef,
    TFDVConfig,
)


class TestEnumValidation:
    """Test that invalid enum values are rejected."""

    def test_invalid_gate_decision_rejected(self) -> None:
        """Invalid GateDecision value should raise ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            LaneResult(
                lane_name="lane_a",
                status="INVALID_STATUS",  # type: ignore[arg-type]
            )
        assert "status" in str(exc_info.value)

    def test_invalid_dataset_format_rejected(self) -> None:
        """Invalid DatasetFormat value should raise ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            TableRef(
                name="patients",
                uri="file://./patients.csv",
                format="unknown_format",  # type: ignore[arg-type]
            )
        assert "format" in str(exc_info.value)

    def test_invalid_component_name_rejected(self) -> None:
        """Invalid ComponentName value should raise ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            TelemetryEvent(
                event_name="test.event",
                trace_id="trace-123",
                run_id="run-456",
                component="invalid_component",  # type: ignore[arg-type]
                status=TelemetryStatus.OK,
            )
        assert "component" in str(exc_info.value)

    def test_invalid_telemetry_status_rejected(self) -> None:
        """Invalid TelemetryStatus value should raise ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            TelemetryEvent(
                event_name="test.event",
                trace_id="trace-123",
                run_id="run-456",
                component=ComponentName.DQV_CORE_ENGINE,
                status="UNKNOWN",  # type: ignore[arg-type]
            )
        assert "status" in str(exc_info.value)

    def test_invalid_mdpt_mode_rejected(self) -> None:
        """Invalid MDPTMode value should raise ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            MDPTConfig(mode="invalid_mode")  # type: ignore[arg-type]
        assert "mode" in str(exc_info.value)


class TestRequiredFieldValidation:
    """Test that required fields are enforced."""

    def test_dqv_request_requires_trace_id(self) -> None:
        """DQVRequest must have trace_id."""
        table = TableRef(name="patients", uri="file://./p.csv", format=DatasetFormat.CSV)
        with pytest.raises(ValidationError) as exc_info:
            DQVRequest(
                dataset_ref=DatasetRef(tables=[table]),
                # trace_id missing
            )  # type: ignore[call-arg]
        assert "trace_id" in str(exc_info.value)

    def test_dqv_request_requires_dataset_ref(self) -> None:
        """DQVRequest must have dataset_ref."""
        with pytest.raises(ValidationError) as exc_info:
            DQVRequest(
                trace_id="trace-123",
                # dataset_ref missing
            )  # type: ignore[call-arg]
        assert "dataset_ref" in str(exc_info.value)

    def test_dataset_ref_requires_tables(self) -> None:
        """DatasetRef must have at least one table."""
        with pytest.raises(ValidationError) as exc_info:
            DatasetRef(tables=[])
        assert "tables" in str(exc_info.value) or "min_length" in str(exc_info.value)

    def test_table_ref_requires_all_fields(self) -> None:
        """TableRef requires name, uri, and format."""
        with pytest.raises(ValidationError):
            TableRef(name="patients")  # type: ignore[call-arg]


class TestMDPTModeConditionalValidation:
    """Test that generated_pack mode requires additional fields."""

    def test_generated_pack_requires_definition_file(self) -> None:
        """generated_pack mode without definition_file_uri should fail."""
        with pytest.raises(ValidationError) as exc_info:
            MDPTConfig(
                enabled=True,
                mode=MDPTMode.GENERATED_PACK,
                dictionary_uri="file://./dict.csv",
                diagnosis="Type 2 diabetes",
                region="US",
                # definition_file_uri missing
            )
        assert "definition_file_uri" in str(exc_info.value)

    def test_generated_pack_requires_dictionary(self) -> None:
        """generated_pack mode without dictionary_uri should fail."""
        with pytest.raises(ValidationError) as exc_info:
            MDPTConfig(
                enabled=True,
                mode=MDPTMode.GENERATED_PACK,
                definition_file_uri="file://./def.json",
                diagnosis="Type 2 diabetes",
                region="US",
                # dictionary_uri missing
            )
        assert "dictionary_uri" in str(exc_info.value)

    def test_generated_pack_requires_diagnosis(self) -> None:
        """generated_pack mode without diagnosis should fail."""
        with pytest.raises(ValidationError) as exc_info:
            MDPTConfig(
                enabled=True,
                mode=MDPTMode.GENERATED_PACK,
                definition_file_uri="file://./def.json",
                dictionary_uri="file://./dict.csv",
                region="US",
                # diagnosis missing
            )
        assert "diagnosis" in str(exc_info.value)

    def test_generated_pack_with_all_fields_valid(self) -> None:
        """generated_pack mode with all required fields should succeed."""
        config = MDPTConfig(
            enabled=True,
            mode=MDPTMode.GENERATED_PACK,
            definition_file_uri="file://./def.json",
            dictionary_uri="file://./dict.csv",
            diagnosis="Type 2 diabetes",
            region="US",
        )
        assert config.mode == MDPTMode.GENERATED_PACK

    def test_curated_pack_does_not_require_extra_fields(self) -> None:
        """curated_pack mode works without generated_pack fields."""
        config = MDPTConfig(
            enabled=True,
            mode=MDPTMode.CURATED_PACK,
            pack_id="diabetes_v1",
        )
        assert config.mode == MDPTMode.CURATED_PACK

    def test_disabled_generated_pack_does_not_require_fields(self) -> None:
        """Disabled generated_pack doesn't require the extra fields."""
        config = MDPTConfig(
            enabled=False,
            mode=MDPTMode.GENERATED_PACK,
        )
        assert not config.enabled


class TestExtraFieldsRejected:
    """Test that extra/unknown fields are rejected (strict models)."""

    def test_dqv_request_rejects_extra_fields(self) -> None:
        """DQVRequest should reject unknown fields."""
        table = TableRef(name="patients", uri="file://./p.csv", format=DatasetFormat.CSV)
        with pytest.raises(ValidationError) as exc_info:
            DQVRequest(
                trace_id="trace-123",
                dataset_ref=DatasetRef(tables=[table]),
                unknown_field="value",  # type: ignore[call-arg]
            )
        assert "extra" in str(exc_info.value).lower() or "unknown_field" in str(exc_info.value)

    def test_policy_config_rejects_extra_fields(self) -> None:
        """PolicyConfig should reject unknown fields."""
        with pytest.raises(ValidationError) as exc_info:
            PolicyConfig(
                version="1.0",
                unknown_threshold=0.5,  # type: ignore[call-arg]
            )
        assert "extra" in str(exc_info.value).lower() or "unknown" in str(exc_info.value).lower()


class TestUniqueTableNames:
    """Test that duplicate table names are rejected."""

    def test_duplicate_table_names_rejected(self) -> None:
        """DatasetRef should reject duplicate table names."""
        table1 = TableRef(name="patients", uri="file://./p1.csv", format=DatasetFormat.CSV)
        table2 = TableRef(name="patients", uri="file://./p2.csv", format=DatasetFormat.CSV)

        with pytest.raises(ValidationError) as exc_info:
            DatasetRef(tables=[table1, table2])
        assert "unique" in str(exc_info.value).lower()


class TestErrorPayloadRetryability:
    """Test that ErrorPayload correctly determines retryability."""

    def test_invalid_request_not_retryable(self) -> None:
        """INVALID_REQUEST should not be retryable."""
        error = ErrorPayload.from_error_type(ErrorType.INVALID_REQUEST, "Bad request")
        assert not error.retryable

    def test_dataset_unreadable_is_retryable(self) -> None:
        """DATASET_UNREADABLE should be retryable."""
        error = ErrorPayload.from_error_type(ErrorType.DATASET_UNREADABLE, "IO error")
        assert error.retryable

    def test_corrupt_input_not_retryable(self) -> None:
        """CORRUPT_INPUT should not be retryable."""
        error = ErrorPayload.from_error_type(ErrorType.CORRUPT_INPUT, "Corrupt file")
        assert not error.retryable

    def test_tfdv_failure_retryable_on_io(self) -> None:
        """TFDV_FAILURE should be retryable only when IO-related."""
        error_io = ErrorPayload.from_error_type(
            ErrorType.TFDV_FAILURE, "IO error", is_io_error=True
        )
        assert error_io.retryable

        error_non_io = ErrorPayload.from_error_type(
            ErrorType.TFDV_FAILURE, "Schema error", is_io_error=False
        )
        assert not error_non_io.retryable

    def test_mdpt_failure_retryable_on_subprocess(self) -> None:
        """MDPT_FAILURE should be retryable only when subprocess-related."""
        error_subprocess = ErrorPayload.from_error_type(
            ErrorType.MDPT_FAILURE, "Process crashed", is_subprocess_error=True
        )
        assert error_subprocess.retryable

        error_other = ErrorPayload.from_error_type(
            ErrorType.MDPT_FAILURE, "Logic error", is_subprocess_error=False
        )
        assert not error_other.retryable


class TestValidModels:
    """Test that valid models are constructed correctly."""

    def test_valid_dqv_request(self) -> None:
        """Valid DQVRequest should be constructed without errors."""
        table = TableRef(name="patients", uri="file://./patients.csv", format=DatasetFormat.CSV)
        request = DQVRequest(
            trace_id="trace-123",
            dataset_ref=DatasetRef(tables=[table], content_hash="abc123"),
        )
        assert request.trace_id == "trace-123"
        assert len(request.dataset_ref.tables) == 1
        assert request.tfdv_config.enabled is True  # default
        assert request.mdpt_config.mode == MDPTMode.CURATED_PACK  # default

    def test_valid_success_response(self) -> None:
        """Valid DQVSuccessResponse should be constructed."""
        response = DQVSuccessResponse(
            trace_id="trace-123",
            run_id="run-456",
            idempotency_key="key-789",
            gate=GateDecision.PASS,
        )
        assert response.gate == GateDecision.PASS
        assert not response.cached

    def test_valid_lane_result(self) -> None:
        """Valid LaneResult should be constructed."""
        result = LaneResult(
            lane_name="lane_a",
            status=LaneStatus.PASS,
            score=0.95,
        )
        assert result.status == LaneStatus.PASS
        assert result.score == 0.95

    def test_lane_result_skipped_status(self) -> None:
        """LaneResult can have SKIPPED status."""
        result = LaneResult(
            lane_name="lane_b",
            status=LaneStatus.SKIPPED,
            message="MDPT pack not available",
        )
        assert result.status == LaneStatus.SKIPPED


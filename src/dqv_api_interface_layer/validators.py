"""Request validation for DQV API."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import ValidationError

from src.contracts.common_models import ErrorPayload, ErrorType


if TYPE_CHECKING:
    from src.contracts.dqv_models import DQVRequest


class ValidationResult:
    """Result of request validation."""

    def __init__(
        self,
        *,
        valid: bool,
        error: ErrorPayload | None = None,
        normalized_request: "DQVRequest | None" = None,
    ) -> None:
        self.valid = valid
        self.error = error
        self.normalized_request = normalized_request


class RequestValidator:
    """Validates and normalizes DQV requests."""

    def validate(self, request: "DQVRequest") -> ValidationResult:
        """Validate and normalize a DQV request.

        Args:
            request: The request to validate

        Returns:
            ValidationResult with either error or normalized request
        """
        # Basic validation already done by Pydantic
        # Additional business logic validation here

        errors: list[str] = []

        # Validate trace_id format (should be non-empty)
        if not request.trace_id or not request.trace_id.strip():
            errors.append("trace_id cannot be empty")

        # Validate dataset_ref has at least one table
        if not request.dataset_ref.tables:
            errors.append("dataset_ref.tables cannot be empty")

        # Validate MDPT config for generated_pack mode
        if request.mdpt_config.enabled:
            from src.contracts.dqv_models import MDPTMode

            if request.mdpt_config.mode == MDPTMode.GENERATED_PACK:
                required = [
                    "definition_file_uri",
                    "dictionary_uri",
                    "diagnosis",
                    "region",
                ]
                missing = [
                    f
                    for f in required
                    if getattr(request.mdpt_config, f) is None
                ]
                if missing:
                    errors.append(
                        f"generated_pack mode requires: {', '.join(missing)}"
                    )

        if errors:
            return ValidationResult(
                valid=False,
                error=ErrorPayload(
                    error_type=ErrorType.INVALID_REQUEST,
                    message="; ".join(errors),
                    retryable=False,
                ),
            )

        return ValidationResult(valid=True, normalized_request=request)

    def validate_from_dict(self, data: dict) -> ValidationResult:  # type: ignore[type-arg]
        """Validate request from raw dictionary.

        Args:
            data: Raw request data

        Returns:
            ValidationResult
        """
        from src.contracts.dqv_models import DQVRequest

        try:
            request = DQVRequest.model_validate(data)
            return self.validate(request)
        except ValidationError as e:
            return ValidationResult(
                valid=False,
                error=ErrorPayload(
                    error_type=ErrorType.INVALID_REQUEST,
                    message=str(e),
                    retryable=False,
                ),
            )


"""Protocol for DQV API/Interface Layer."""

from __future__ import annotations

from typing import Protocol

from src.contracts.dqv_models import DQVErrorResponse, DQVRequest, DQVSuccessResponse


class DQVService(Protocol):
    """Protocol for the DQV validation service.

    Primary interface: dqv.validate(request) -> response
    This is a sync, in-process callable service.
    """

    def validate(
        self, request: DQVRequest
    ) -> DQVSuccessResponse | DQVErrorResponse:
        """Validate a dataset and return gate decision with artifacts.

        Args:
            request: The validation request containing dataset reference and configs.

        Returns:
            DQVSuccessResponse on successful validation (even if gate is FAIL).
            DQVErrorResponse on errors (invalid request, unreadable dataset, etc.).
        """
        ...  # pragma: no cover


"""Protocol for Cache/Result Registry."""

from __future__ import annotations

from enum import Enum
from typing import Protocol

from src.contracts.dqv_models import DQVSuccessResponse


class CacheStatus(str, Enum):
    """Status of a cache entry."""

    PENDING = "PENDING"  # Not yet computed
    IN_PROGRESS = "IN_PROGRESS"  # Currently being computed
    COMPLETED = "COMPLETED"  # Computation finished, result available
    FAILED = "FAILED"  # Computation failed


class CacheRegistry(Protocol):
    """Protocol for idempotency cache/result registry.

    Provides atomic operations for idempotency:
    - set_in_progress: atomic "IN_PROGRESS" lock to prevent duplicate writes
    - get: retrieve cached result
    - set: store result
    """

    def get(self, idempotency_key: str) -> DQVSuccessResponse | None:
        """Retrieve a cached result by idempotency key.

        Args:
            idempotency_key: The stable key computed from request inputs

        Returns:
            Cached DQVSuccessResponse if exists and COMPLETED, None otherwise
        """
        ...  # pragma: no cover

    def get_status(self, idempotency_key: str) -> CacheStatus | None:
        """Get the status of a cache entry.

        Args:
            idempotency_key: The idempotency key

        Returns:
            CacheStatus if entry exists, None if not found
        """
        ...  # pragma: no cover

    def set_in_progress(self, idempotency_key: str, run_id: str) -> bool:
        """Atomically set entry to IN_PROGRESS if not already set.

        This provides the lock semantics for concurrent request handling.

        Args:
            idempotency_key: The idempotency key
            run_id: The run_id of the process claiming the lock

        Returns:
            True if successfully set to IN_PROGRESS (we own the lock),
            False if already IN_PROGRESS or COMPLETED by another process
        """
        ...  # pragma: no cover

    def set(
        self,
        idempotency_key: str,
        response: DQVSuccessResponse,
        *,
        ttl_seconds: int | None = None,
    ) -> None:
        """Store a result in the cache.

        Args:
            idempotency_key: The idempotency key
            response: The response to cache
            ttl_seconds: Optional TTL (None = no expiry)

        Raises:
            CacheError: On storage failure
        """
        ...  # pragma: no cover

    def set_failed(self, idempotency_key: str, error_message: str) -> None:
        """Mark an entry as FAILED.

        Args:
            idempotency_key: The idempotency key
            error_message: Error description
        """
        ...  # pragma: no cover

    def delete(self, idempotency_key: str) -> bool:
        """Delete a cache entry.

        Args:
            idempotency_key: The idempotency key

        Returns:
            True if deleted, False if didn't exist
        """
        ...  # pragma: no cover

    def clear(self) -> None:
        """Clear all cache entries. Primarily for testing."""
        ...  # pragma: no cover


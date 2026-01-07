"""Unit tests for Cache/Result Registry."""

from __future__ import annotations

import pytest

from src.cache_result_registry.registry import (
    CacheStatus,
    InMemoryCacheRegistry,
    SqliteCacheRegistry,
)
from src.contracts.common_models import GateDecision
from src.contracts.dqv_models import DQVSuccessResponse


def create_test_response(idempotency_key: str = "test-key") -> DQVSuccessResponse:
    """Create a test response for caching."""
    return DQVSuccessResponse(
        trace_id="test-trace",
        run_id="test-run",
        idempotency_key=idempotency_key,
        gate=GateDecision.PASS,
    )


class TestInMemoryCacheRegistry:
    """Test InMemoryCacheRegistry."""

    def test_get_returns_none_for_missing(self) -> None:
        """get() should return None for non-existent keys."""
        cache = InMemoryCacheRegistry()
        result = cache.get("nonexistent")
        assert result is None

    def test_set_and_get(self) -> None:
        """set() then get() should return the cached response."""
        cache = InMemoryCacheRegistry()
        response = create_test_response("key-1")

        cache.set_in_progress("key-1", "run-1")
        cache.set("key-1", response)

        cached = cache.get("key-1")
        assert cached is not None
        assert cached.idempotency_key == "key-1"
        assert cached.gate == GateDecision.PASS

    def test_set_in_progress_returns_true_first_time(self) -> None:
        """set_in_progress() should return True on first call."""
        cache = InMemoryCacheRegistry()
        result = cache.set_in_progress("key-1", "run-1")
        assert result is True

    def test_set_in_progress_returns_false_if_in_progress(self) -> None:
        """set_in_progress() should return False if already in progress."""
        cache = InMemoryCacheRegistry()
        cache.set_in_progress("key-1", "run-1")

        result = cache.set_in_progress("key-1", "run-2")
        assert result is False

    def test_set_in_progress_returns_false_if_completed(self) -> None:
        """set_in_progress() should return False if already completed."""
        cache = InMemoryCacheRegistry()
        response = create_test_response("key-1")

        cache.set_in_progress("key-1", "run-1")
        cache.set("key-1", response)

        result = cache.set_in_progress("key-1", "run-2")
        assert result is False

    def test_set_in_progress_allows_retry_after_failure(self) -> None:
        """set_in_progress() should allow retry of failed entries."""
        cache = InMemoryCacheRegistry()
        cache.set_in_progress("key-1", "run-1")
        cache.set_failed("key-1", "error message")

        # Should allow retry
        result = cache.set_in_progress("key-1", "run-2")
        assert result is True

    def test_get_status(self) -> None:
        """get_status() should return correct status."""
        cache = InMemoryCacheRegistry()

        assert cache.get_status("key-1") is None

        cache.set_in_progress("key-1", "run-1")
        assert cache.get_status("key-1") == CacheStatus.IN_PROGRESS

        response = create_test_response("key-1")
        cache.set("key-1", response)
        assert cache.get_status("key-1") == CacheStatus.COMPLETED

    def test_delete(self) -> None:
        """delete() should remove cache entry."""
        cache = InMemoryCacheRegistry()
        cache.set_in_progress("key-1", "run-1")

        result = cache.delete("key-1")
        assert result is True
        assert cache.get_status("key-1") is None

        result = cache.delete("nonexistent")
        assert result is False

    def test_clear(self) -> None:
        """clear() should remove all entries."""
        cache = InMemoryCacheRegistry()
        cache.set_in_progress("key-1", "run-1")
        cache.set_in_progress("key-2", "run-2")

        cache.clear()

        assert cache.get_status("key-1") is None
        assert cache.get_status("key-2") is None


class TestSqliteCacheRegistry:
    """Test SqliteCacheRegistry (in-memory mode)."""

    def test_set_and_get(self) -> None:
        """set() then get() should work with SQLite backend."""
        cache = SqliteCacheRegistry(":memory:")
        response = create_test_response("key-1")

        cache.set_in_progress("key-1", "run-1")
        cache.set("key-1", response)

        cached = cache.get("key-1")
        assert cached is not None
        assert cached.idempotency_key == "key-1"

    def test_set_in_progress_atomic(self) -> None:
        """set_in_progress() should be atomic with SQLite."""
        cache = SqliteCacheRegistry(":memory:")

        result1 = cache.set_in_progress("key-1", "run-1")
        result2 = cache.set_in_progress("key-1", "run-2")

        assert result1 is True
        assert result2 is False


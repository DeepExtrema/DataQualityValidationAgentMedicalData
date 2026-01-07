"""Extended tests for cache registry to increase coverage."""

from __future__ import annotations

import pytest


class TestInMemoryCacheRegistryExtended:
    """Extended tests for InMemoryCacheRegistry."""

    def test_get_status_completed(self) -> None:
        """get_status should return COMPLETED after set."""
        from src.cache_result_registry.registry import CacheStatus, InMemoryCacheRegistry
        from src.contracts.common_models import GateDecision
        from src.contracts.dqv_models import DQVArtifacts, DQVSuccessResponse

        cache = InMemoryCacheRegistry()

        # Set in progress first
        cache.set_in_progress("key-1", "run-1")

        # Then set result
        response = DQVSuccessResponse(
            trace_id="trace-1",
            run_id="run-1",
            idempotency_key="key-1",
            gate=GateDecision.PASS,
            cached=False,
            artifacts=DQVArtifacts(),
        )
        cache.set("key-1", response)

        status = cache.get_status("key-1")
        assert status == CacheStatus.COMPLETED

    def test_get_status_in_progress(self) -> None:
        """get_status should return IN_PROGRESS."""
        from src.cache_result_registry.registry import CacheStatus, InMemoryCacheRegistry

        cache = InMemoryCacheRegistry()
        cache.set_in_progress("key-1", "run-1")

        status = cache.get_status("key-1")
        assert status == CacheStatus.IN_PROGRESS

    def test_get_status_none(self) -> None:
        """get_status should return None for unknown key."""
        from src.cache_result_registry.registry import InMemoryCacheRegistry

        cache = InMemoryCacheRegistry()

        status = cache.get_status("unknown-key")
        assert status is None

    def test_set_in_progress_returns_false_if_completed(self) -> None:
        """set_in_progress should return False if already COMPLETED."""
        from src.cache_result_registry.registry import InMemoryCacheRegistry
        from src.contracts.common_models import GateDecision
        from src.contracts.dqv_models import DQVArtifacts, DQVSuccessResponse

        cache = InMemoryCacheRegistry()
        cache.set_in_progress("key-1", "run-1")

        # Complete it
        response = DQVSuccessResponse(
            trace_id="trace-1",
            run_id="run-1",
            idempotency_key="key-1",
            gate=GateDecision.PASS,
            cached=False,
            artifacts=DQVArtifacts(),
        )
        cache.set("key-1", response)

        # Try to set in progress again
        result = cache.set_in_progress("key-1", "run-2")
        assert result is False

    def test_set_failed(self) -> None:
        """set_failed should mark entry as FAILED."""
        from src.cache_result_registry.registry import CacheStatus, InMemoryCacheRegistry

        cache = InMemoryCacheRegistry()
        cache.set_in_progress("key-1", "run-1")
        cache.set_failed("key-1", "Something went wrong")

        status = cache.get_status("key-1")
        assert status == CacheStatus.FAILED

    def test_set_in_progress_allows_retry_after_failed(self) -> None:
        """set_in_progress should allow retry after FAILED."""
        from src.cache_result_registry.registry import InMemoryCacheRegistry

        cache = InMemoryCacheRegistry()
        cache.set_in_progress("key-1", "run-1")
        cache.set_failed("key-1", "Error")

        # Should allow retry
        result = cache.set_in_progress("key-1", "run-2")
        assert result is True

    def test_clear(self) -> None:
        """clear should remove all entries."""
        from src.cache_result_registry.registry import InMemoryCacheRegistry

        cache = InMemoryCacheRegistry()
        cache.set_in_progress("key-1", "run-1")
        cache.set_in_progress("key-2", "run-2")

        cache.clear()

        assert cache.get_status("key-1") is None
        assert cache.get_status("key-2") is None

    def test_delete(self) -> None:
        """delete should remove a specific entry."""
        from src.cache_result_registry.registry import InMemoryCacheRegistry

        cache = InMemoryCacheRegistry()
        cache.set_in_progress("key-1", "run-1")

        result = cache.delete("key-1")
        assert result is True
        assert cache.get_status("key-1") is None

        # Delete non-existent
        result = cache.delete("key-1")
        assert result is False


class TestCacheEntry:
    """Tests for CacheEntry dataclass."""

    def test_get_response_none(self) -> None:
        """get_response should return None if no response_json."""
        from src.cache_result_registry.registry import CacheEntry, CacheStatus

        entry = CacheEntry(
            idempotency_key="key-1",
            status=CacheStatus.IN_PROGRESS,
            response_json=None,
        )

        assert entry.get_response() is None

    def test_get_response_valid(self) -> None:
        """get_response should deserialize valid JSON."""
        import json

        from src.cache_result_registry.registry import CacheEntry, CacheStatus
        from src.contracts.common_models import GateDecision
        from src.contracts.dqv_models import DQVArtifacts, DQVSuccessResponse

        response = DQVSuccessResponse(
            trace_id="trace-1",
            run_id="run-1",
            idempotency_key="key-1",
            gate=GateDecision.PASS,
            cached=False,
            artifacts=DQVArtifacts(),
        )

        entry = CacheEntry(
            idempotency_key="key-1",
            status=CacheStatus.COMPLETED,
            response_json=response.model_dump_json(),
        )

        result = entry.get_response()
        assert result is not None
        assert result.trace_id == "trace-1"


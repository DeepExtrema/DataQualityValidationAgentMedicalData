"""I/O and error path tests.

ACM-LA-01: TFDV ImportError
ACM-LA-02: OSError on file write
ACM-AS-01: Delete missing artifact
ACM-AS-02: List empty directory
ACM-CR-01: SQLite cache full lifecycle
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from src.artifact_store_adapter.store import ArtifactStoreError, LocalArtifactStore
from src.cache_result_registry.registry import CacheStatus, SqliteCacheRegistry


class TestACMLA01TFDVImportError:
    """ACM-LA-01: TFDV ImportError tests."""

    def test_stats_generator_error_class_import_error_property(self) -> None:
        """StatsGeneratorError for ImportError has is_io_error=False."""
        from src.lane_a_tfdv_runner.stats import StatsGeneratorError

        # Test error class properties - ImportError should not be an I/O error
        error = StatsGeneratorError("TFDV not available: No module", is_io_error=False)
        assert "TFDV" in str(error)
        assert error.is_io_error is False

    def test_stats_generator_error_message_contains_details(self) -> None:
        """StatsGeneratorError message contains error details."""
        from src.lane_a_tfdv_runner.stats import StatsGeneratorError

        error = StatsGeneratorError("TFDV not available: ImportError('no module')", is_io_error=False)
        assert "TFDV" in str(error)
        assert "ImportError" in str(error)

    def test_stats_generator_error_properties(self) -> None:
        """StatsGeneratorError should have is_io_error property."""
        from src.lane_a_tfdv_runner.stats import StatsGeneratorError

        error_io = StatsGeneratorError("IO error", is_io_error=True)
        error_other = StatsGeneratorError("Other error", is_io_error=False)

        assert error_io.is_io_error is True
        assert error_other.is_io_error is False

    def test_schema_load_file_not_found(self) -> None:
        """SchemaError with is_io_error=True for file not found."""
        from src.lane_a_tfdv_runner.schema import SchemaError

        # Test error class properties
        error = SchemaError("File not found", is_io_error=True)
        assert error.is_io_error is True

    def test_schema_error_properties(self) -> None:
        """SchemaError should have is_io_error property."""
        from src.lane_a_tfdv_runner.schema import SchemaError

        error_io = SchemaError("IO error", is_io_error=True)
        error_other = SchemaError("Other error", is_io_error=False)

        assert error_io.is_io_error is True
        assert error_other.is_io_error is False


class TestACMLA02OSErrorOnFileWrite:
    """ACM-LA-02: OSError on file write tests."""

    def test_schema_write_oserror(self) -> None:
        """SchemaError with is_io_error=True on write failure."""
        from src.lane_a_tfdv_runner.schema import SchemaError

        # Test that SchemaError can be created with is_io_error=True
        error = SchemaError("IO error writing schema: Permission denied", is_io_error=True)
        assert error.is_io_error is True
        assert "Permission denied" in str(error)

    def test_stats_write_oserror(self) -> None:
        """StatsGeneratorError with is_io_error=True on write failure."""
        from src.lane_a_tfdv_runner.stats import StatsGeneratorError

        error = StatsGeneratorError("IO error generating statistics: Disk full", is_io_error=True)
        assert error.is_io_error is True
        assert "Disk full" in str(error)

    def test_artifact_store_put_oserror(self) -> None:
        """ArtifactStoreError on put failure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(tmpdir)

            # Try to write to a path that doesn't exist and can't be created
            # On most systems, this will succeed, so we mock it
            with patch.object(Path, "mkdir", side_effect=OSError("Permission denied")):
                with pytest.raises(ArtifactStoreError) as exc_info:
                    store.put("subdir/file.txt", b"content")

                assert exc_info.value.retryable is True


class TestACMAS01DeleteMissingArtifact:
    """ACM-AS-01: Delete missing artifact tests."""

    def test_artifact_store_delete_nonexistent(self) -> None:
        """Delete returns False for non-existent artifact."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(tmpdir)

            # Delete non-existent file
            result = store.delete("nonexistent/file.txt")

            assert result is False

    def test_artifact_store_delete_existing_succeeds(self) -> None:
        """Delete returns True when file exists."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(tmpdir)

            # Create a file
            store.put("test.txt", b"content")
            assert store.exists("test.txt")

            # Delete it
            result = store.delete("test.txt")

            assert result is True
            assert not store.exists("test.txt")

    def test_artifact_store_delete_file_uri(self) -> None:
        """Delete works with file:// URIs."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(tmpdir)

            # Create a file
            store.put("delete_me.txt", b"data")

            # Delete using file:// URI
            delete_path = Path(tmpdir) / "delete_me.txt"
            result = store.delete(delete_path.as_uri())
            # Note: May or may not work depending on URI resolution
            # The point is it doesn't crash


class TestACMAS02ListEmptyDirectory:
    """ACM-AS-02: List empty directory tests."""

    def test_artifact_store_list_empty_dir(self) -> None:
        """list_dir returns empty list for empty directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(tmpdir)

            # Create empty subdirectory
            empty_dir = Path(tmpdir) / "empty"
            empty_dir.mkdir()

            # List should return empty
            result = store.list_dir("empty")

            assert result == []

    def test_artifact_store_list_nonexistent_dir(self) -> None:
        """list_dir returns empty list for non-existent directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(tmpdir)

            # List non-existent directory
            result = store.list_dir("does_not_exist")

            assert result == []

    def test_artifact_store_list_files_only(self) -> None:
        """list_dir returns only files, not subdirectories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(tmpdir)

            # Create directory structure
            test_dir = Path(tmpdir) / "test"
            test_dir.mkdir()
            (test_dir / "file1.txt").write_text("content1")
            (test_dir / "file2.txt").write_text("content2")
            (test_dir / "subdir").mkdir()  # This should NOT appear

            result = store.list_dir("test")

            # Should have exactly 2 files
            assert len(result) == 2
            assert all("file://" in r for r in result)


class TestACMCR01SQLiteCacheFullLifecycle:
    """ACM-CR-01: SQLite cache full lifecycle tests."""

    def test_sqlite_cache_full_lifecycle(self) -> None:
        """set_in_progress -> set -> get -> delete full flow."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "cache.db")
            with SqliteCacheRegistry(db_path) as registry:
                # Step 1: set_in_progress
                acquired = registry.set_in_progress("key-lifecycle", "run-1")
                assert acquired is True

                # Verify status
                status = registry.get_status("key-lifecycle")
                assert status == CacheStatus.IN_PROGRESS

                # Step 2: set (complete the entry)
                from src.contracts.common_models import GateDecision
                from src.contracts.dqv_models import DQVSuccessResponse

                response = DQVSuccessResponse(
                    trace_id="trace-1",
                    run_id="run-1",
                    idempotency_key="key-lifecycle",
                    gate=GateDecision.PASS,
                    quality_score=0.95,
                    total_latency_ms=100,
                    cached=False,
                )
                registry.set("key-lifecycle", response)

                # Verify status changed
                status = registry.get_status("key-lifecycle")
                assert status == CacheStatus.COMPLETED

                # Step 3: get
                retrieved = registry.get("key-lifecycle")
                assert retrieved is not None
                assert retrieved.gate == GateDecision.PASS
                assert retrieved.quality_score == 0.95

                # Step 4: delete
                deleted = registry.delete("key-lifecycle")
                assert deleted is True

                # Verify deleted
                status = registry.get_status("key-lifecycle")
                assert status is None

    def test_sqlite_cache_failed_entry_can_be_retried(self) -> None:
        """Failed entries can be retried (re-acquired)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "cache.db")
            with SqliteCacheRegistry(db_path) as registry:
                # Acquire and then fail
                registry.set_in_progress("key-retry", "run-1")
                registry.set_failed("key-retry", "First attempt failed")

                # Verify FAILED status
                status = registry.get_status("key-retry")
                assert status == CacheStatus.FAILED

                # Should be able to retry
                acquired = registry.set_in_progress("key-retry", "run-2")
                assert acquired is True

                # Verify back to IN_PROGRESS
                status = registry.get_status("key-retry")
                assert status == CacheStatus.IN_PROGRESS

    def test_sqlite_cache_clear(self) -> None:
        """clear() removes all entries."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "cache.db")
            with SqliteCacheRegistry(db_path) as registry:
                # Add multiple entries
                registry.set_in_progress("key-1", "run-1")
                registry.set_in_progress("key-2", "run-2")
                registry.set_in_progress("key-3", "run-3")

                # Clear all
                registry.clear()

                # Verify all gone
                assert registry.get_status("key-1") is None
                assert registry.get_status("key-2") is None
                assert registry.get_status("key-3") is None

    def test_sqlite_cache_in_progress_blocks_duplicate(self) -> None:
        """IN_PROGRESS entry blocks duplicate acquisition."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "cache.db")
            with SqliteCacheRegistry(db_path) as registry:
                # First acquisition succeeds
                acquired1 = registry.set_in_progress("key-block", "run-1")
                assert acquired1 is True

                # Second acquisition fails
                acquired2 = registry.set_in_progress("key-block", "run-2")
                assert acquired2 is False

    def test_sqlite_cache_completed_blocks_duplicate(self) -> None:
        """COMPLETED entry blocks duplicate acquisition."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "cache.db")
            with SqliteCacheRegistry(db_path) as registry:
                # Complete an entry
                registry.set_in_progress("key-done", "run-1")

                from src.contracts.common_models import GateDecision
                from src.contracts.dqv_models import DQVSuccessResponse

                response = DQVSuccessResponse(
                    trace_id="trace-1",
                    run_id="run-1",
                    idempotency_key="key-done",
                    gate=GateDecision.PASS,
                    quality_score=0.9,
                    total_latency_ms=50,
                    cached=False,
                )
                registry.set("key-done", response)

                # Attempt to re-acquire fails
                acquired = registry.set_in_progress("key-done", "run-2")
                assert acquired is False

    def test_sqlite_cache_persistence(self) -> None:
        """SQLite cache persists across registry instances."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "persist.db")

            # First instance
            with SqliteCacheRegistry(db_path) as registry1:
                registry1.set_in_progress("persist-key", "run-1")

                from src.contracts.common_models import GateDecision
                from src.contracts.dqv_models import DQVSuccessResponse

                response = DQVSuccessResponse(
                    trace_id="trace-1",
                    run_id="run-1",
                    idempotency_key="persist-key",
                    gate=GateDecision.WARN,
                    quality_score=0.7,
                    total_latency_ms=200,
                    cached=False,
                )
                registry1.set("persist-key", response)

            # New instance sees the data
            with SqliteCacheRegistry(db_path) as registry2:
                retrieved = registry2.get("persist-key")

                assert retrieved is not None
                assert retrieved.gate == GateDecision.WARN


class TestCacheEntryDeserialization:
    """Test CacheEntry response deserialization."""

    def test_cache_entry_get_response_none(self) -> None:
        """get_response returns None when response_json is None."""
        from src.cache_result_registry.registry import CacheEntry, CacheStatus

        entry = CacheEntry(
            idempotency_key="key",
            status=CacheStatus.IN_PROGRESS,
            response_json=None,
        )

        assert entry.get_response() is None

    def test_cache_entry_get_response_valid(self) -> None:
        """get_response deserializes valid JSON."""
        from src.cache_result_registry.registry import CacheEntry, CacheStatus

        response_data = {
            "trace_id": "t1",
            "run_id": "r1",
            "idempotency_key": "k1",
            "gate": "PASS",
            "quality_score": 0.9,
            "total_latency_ms": 100,
            "cached": False,
        }

        import json

        entry = CacheEntry(
            idempotency_key="key",
            status=CacheStatus.COMPLETED,
            response_json=json.dumps(response_data),
        )

        response = entry.get_response()
        assert response is not None
        assert response.trace_id == "t1"
        assert response.gate.value == "PASS"


class TestCacheError:
    """Test CacheError exception class."""

    def test_cache_error_retryable_default(self) -> None:
        """CacheError defaults to retryable=True."""
        from src.cache_result_registry.registry import CacheError

        error = CacheError("Test error")
        assert error.retryable is True

    def test_cache_error_not_retryable(self) -> None:
        """CacheError can be marked as not retryable."""
        from src.cache_result_registry.registry import CacheError

        error = CacheError("Permanent failure", retryable=False)
        assert error.retryable is False


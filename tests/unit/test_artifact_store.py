"""Unit tests for artifact store implementation."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest


class TestLocalArtifactStore:
    """Tests for LocalArtifactStore."""

    def test_put_and_get(self) -> None:
        """put and get should round-trip content."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(base_path=tmpdir)

            uri = "test/file.txt"
            content = b"hello world"

            store.put(uri, content)
            result = store.get(uri)

            assert result == content

    def test_put_text_and_get_text(self) -> None:
        """put_text and get_text should round-trip text."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(base_path=tmpdir)

            uri = "test/text.txt"
            content = "hello world"

            store.put_text(uri, content)
            result = store.get_text(uri)

            assert result == content

    def test_put_json_and_get_json(self) -> None:
        """put_json and get_json should round-trip JSON."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(base_path=tmpdir)

            uri = "test/data.json"
            data = {"key": "value", "nested": {"a": 1}}

            store.put_json(uri, data)
            result = store.get_json(uri)

            assert result == data

    def test_exists(self) -> None:
        """exists should return True for existing files."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(base_path=tmpdir)

            assert store.exists("nonexistent.txt") is False

            store.put("test.txt", b"data")
            assert store.exists("test.txt") is True

    def test_delete(self) -> None:
        """delete should remove files."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(base_path=tmpdir)

            store.put("test.txt", b"data")
            assert store.exists("test.txt") is True

            result = store.delete("test.txt")
            assert result is True
            assert store.exists("test.txt") is False

            # Delete non-existent file
            result = store.delete("nonexistent.txt")
            assert result is False

    def test_list_dir(self) -> None:
        """list_dir should list files in directory."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(base_path=tmpdir)

            # Create some files
            store.put("subdir/file1.txt", b"data1")
            store.put("subdir/file2.txt", b"data2")

            files = store.list_dir("subdir")

            assert len(files) == 2

    def test_list_dir_nonexistent(self) -> None:
        """list_dir should return empty for non-existent dir."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(base_path=tmpdir)

            files = store.list_dir("nonexistent")

            assert files == []

    def test_get_nonexistent(self) -> None:
        """get should raise ArtifactStoreError for non-existent files."""
        from src.artifact_store_adapter.store import (
            ArtifactStoreError,
            LocalArtifactStore,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(base_path=tmpdir)

            with pytest.raises(ArtifactStoreError):
                store.get("nonexistent.txt")

    def test_resolve_file_uri(self) -> None:
        """Store should handle file:// URIs."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        with tempfile.TemporaryDirectory() as tmpdir:
            store = LocalArtifactStore(base_path=tmpdir)

            # Create file with plain path
            store.put("test.txt", b"data")

            # Read with file:// URI
            full_path = Path(tmpdir) / "test.txt"
            result = store.get(f"file://{full_path}")

            assert result == b"data"

"""Artifact Store implementation using local filesystem.

Provides a pluggable interface that can be extended to S3/GCS via fsspec.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


class ArtifactStoreError(Exception):
    """Error in artifact store operations."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


class LocalArtifactStore:
    """Local filesystem artifact store implementation.

    Implements the ArtifactStore protocol using local filesystem.
    URIs should be file:// URIs or plain paths.
    """

    def __init__(self, base_path: str | Path | None = None) -> None:
        """Initialize the store.

        Args:
            base_path: Optional base path for relative URIs.
                       If None, uses current working directory.
        """
        self._base_path = Path(base_path) if base_path else Path.cwd()

    def _resolve_path(self, uri: str) -> Path:
        """Resolve a URI to a local path.

        Args:
            uri: URI (file:// or plain path)

        Returns:
            Resolved Path object
        """
        if uri.startswith("file://"):
            parsed = urlparse(uri)
            path_str = parsed.path
            # Handle Windows paths like file:///C:/...
            if path_str.startswith("/") and len(path_str) > 2 and path_str[2] == ":":
                path_str = path_str[1:]
            path = Path(path_str)
        else:
            path = Path(uri)

        if not path.is_absolute():
            path = self._base_path / path

        return path

    def put(
        self,
        uri: str,
        content: bytes,
        *,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Write artifact content to the given URI.

        Args:
            uri: Destination URI
            content: Raw bytes to write
            content_type: MIME type (unused for local FS)

        Raises:
            ArtifactStoreError: On write failure
        """
        path = self._resolve_path(uri)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        except OSError as e:
            raise ArtifactStoreError(
                f"Failed to write artifact to {uri}: {e}",
                retryable=True,
            ) from e

    def put_text(
        self,
        uri: str,
        content: str,
        *,
        content_type: str = "text/plain",
        encoding: str = "utf-8",
    ) -> None:
        """Write text content to the given URI.

        Args:
            uri: Destination URI
            content: Text content to write
            content_type: MIME type (unused)
            encoding: Text encoding
        """
        self.put(uri, content.encode(encoding), content_type=content_type)

    def put_json(self, uri: str, data: dict[str, Any] | list[Any]) -> None:
        """Write JSON content to the given URI.

        Args:
            uri: Destination URI
            data: JSON-serializable data
        """
        content = json.dumps(data, indent=2, default=str)
        self.put_text(uri, content, content_type="application/json")

    def get(self, uri: str) -> bytes:
        """Read artifact content from the given URI.

        Args:
            uri: Source URI

        Returns:
            Raw bytes content

        Raises:
            ArtifactStoreError: On read failure
        """
        path = self._resolve_path(uri)
        try:
            return path.read_bytes()
        except FileNotFoundError as e:
            raise ArtifactStoreError(
                f"Artifact not found: {uri}",
                retryable=False,
            ) from e
        except OSError as e:
            raise ArtifactStoreError(
                f"Failed to read artifact from {uri}: {e}",
                retryable=True,
            ) from e

    def get_text(self, uri: str, *, encoding: str = "utf-8") -> str:
        """Read text content from the given URI.

        Args:
            uri: Source URI
            encoding: Text encoding

        Returns:
            Text content
        """
        return self.get(uri).decode(encoding)

    def get_json(self, uri: str) -> dict[str, Any] | list[Any]:
        """Read JSON content from the given URI.

        Args:
            uri: Source URI

        Returns:
            Parsed JSON data
        """
        content = self.get_text(uri)
        result = json.loads(content)
        if not isinstance(result, (dict, list)):
            msg = f"Expected dict or list, got {type(result)}"
            raise ArtifactStoreError(msg, retryable=False)
        return result

    def exists(self, uri: str) -> bool:
        """Check if an artifact exists at the given URI.

        Args:
            uri: URI to check

        Returns:
            True if artifact exists
        """
        path = self._resolve_path(uri)
        return path.exists()

    def delete(self, uri: str) -> bool:
        """Delete an artifact at the given URI.

        Args:
            uri: URI to delete

        Returns:
            True if deleted, False if didn't exist
        """
        path = self._resolve_path(uri)
        if path.exists():
            try:
                path.unlink()
                return True
            except OSError:
                return False
        return False

    def list_dir(self, uri_prefix: str) -> list[str]:
        """List artifacts under a URI prefix.

        Args:
            uri_prefix: URI prefix (directory-like)

        Returns:
            List of URIs under the prefix
        """
        path = self._resolve_path(uri_prefix)
        if not path.is_dir():
            return []

        result: list[str] = []
        for child in path.iterdir():
            if child.is_file():
                result.append(f"file://{child}")
        return result


"""Protocol for Artifact Store Adapter."""

from __future__ import annotations

from typing import Protocol


class ArtifactStore(Protocol):
    """Protocol for artifact persistence.

    Supports local filesystem (dev/tests) and cloud storage (S3/GCS).
    """

    def put(
        self,
        uri: str,
        content: bytes,
        *,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Write artifact content to the given URI.

        Args:
            uri: Destination URI (e.g., file://./artifacts/..., s3://bucket/...)
            content: Raw bytes to write
            content_type: MIME type of the content

        Raises:
            ArtifactStoreError: On write failure
        """
        ...  # pragma: no cover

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
            content_type: MIME type
            encoding: Text encoding

        Raises:
            ArtifactStoreError: On write failure
        """
        ...  # pragma: no cover

    def get(self, uri: str) -> bytes:
        """Read artifact content from the given URI.

        Args:
            uri: Source URI

        Returns:
            Raw bytes content

        Raises:
            ArtifactStoreError: On read failure or if artifact doesn't exist
        """
        ...  # pragma: no cover

    def get_text(self, uri: str, *, encoding: str = "utf-8") -> str:
        """Read text content from the given URI.

        Args:
            uri: Source URI
            encoding: Text encoding

        Returns:
            Text content

        Raises:
            ArtifactStoreError: On read failure
        """
        ...  # pragma: no cover

    def exists(self, uri: str) -> bool:
        """Check if an artifact exists at the given URI.

        Args:
            uri: URI to check

        Returns:
            True if artifact exists, False otherwise
        """
        ...  # pragma: no cover

    def delete(self, uri: str) -> bool:
        """Delete an artifact at the given URI.

        Args:
            uri: URI to delete

        Returns:
            True if deleted, False if didn't exist
        """
        ...  # pragma: no cover

    def list_dir(self, uri_prefix: str) -> list[str]:
        """List artifacts under a URI prefix.

        Args:
            uri_prefix: URI prefix (directory-like)

        Returns:
            List of URIs under the prefix
        """
        ...  # pragma: no cover


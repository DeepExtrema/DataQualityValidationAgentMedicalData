"""Artifact Store Adapter - persistence via fsspec (local/S3/GCS)."""

from src.artifact_store_adapter.paths import ArtifactPathBuilder
from src.artifact_store_adapter.store import LocalArtifactStore


__all__ = [
    "ArtifactPathBuilder",
    "LocalArtifactStore",
]


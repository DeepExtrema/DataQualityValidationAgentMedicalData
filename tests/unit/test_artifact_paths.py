"""Unit tests for artifact path utilities.

Tests path building, URI resolution, and artifact naming.
"""

from __future__ import annotations

import pytest


# ============================================
# ArtifactPathBuilder Tests
# ============================================


class TestArtifactPathBuilder:
    """Tests for ArtifactPathBuilder class."""

    def test_creates_with_default_base(self) -> None:
        """ArtifactPathBuilder should use default base path."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        builder = ArtifactPathBuilder()
        # Default base is "artifacts"
        assert builder is not None

    def test_creates_with_custom_base(self) -> None:
        """ArtifactPathBuilder should accept custom base path."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        builder = ArtifactPathBuilder(base_path="/data/artifacts")
        assert builder is not None

    def test_get_run_dir(self) -> None:
        """get_run_dir should return directory path."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        builder = ArtifactPathBuilder(base_path="/data", use_file_uri=False)
        path = builder.get_run_dir("trace-123", "key-456")

        assert "trace-123" in path
        assert "key-456" in path

    def test_get_run_dir_with_file_uri(self) -> None:
        """get_run_dir should prefix with file:// when enabled."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        builder = ArtifactPathBuilder(base_path="/data", use_file_uri=True)
        path = builder.get_run_dir("trace-123", "key-456")

        assert path.startswith("file://")
        assert "trace-123" in path
        assert "key-456" in path

    def test_get_artifact_path(self) -> None:
        """get_artifact_path should return full artifact path."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        builder = ArtifactPathBuilder(base_path="/data", use_file_uri=False)
        path = builder.get_artifact_path("trace-123", "key-456", "schema.pbtxt")

        assert "trace-123" in path
        assert "key-456" in path
        assert "schema.pbtxt" in path

    def test_get_artifact_path_with_file_uri(self) -> None:
        """get_artifact_path should prefix with file:// when enabled."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        builder = ArtifactPathBuilder(base_path="/data", use_file_uri=True)
        path = builder.get_artifact_path("trace-123", "key-456", "stats.pbtxt")

        assert path.startswith("file://")
        assert "trace-123" in path
        assert "key-456" in path
        assert "stats.pbtxt" in path


# ============================================
# Standard Artifact Names Tests
# ============================================


class TestStandardArtifactNames:
    """Tests for standard artifact name constants."""

    def test_dqv_gate_name(self) -> None:
        """DQV_GATE should be defined."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        assert ArtifactPathBuilder.DQV_GATE == "dqv_gate.json"

    def test_dqv_report_names(self) -> None:
        """DQV report names should be defined."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        assert ArtifactPathBuilder.DQV_REPORT_JSON == "dqv_report.json"
        assert ArtifactPathBuilder.DQV_REPORT_MD == "dqv_report.md"

    def test_tfdv_artifact_names(self) -> None:
        """TFDV artifact names should be defined."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        assert ArtifactPathBuilder.TFDV_SCHEMA == "tfdv_schema.pbtxt"
        assert ArtifactPathBuilder.TFDV_STATS == "tfdv_stats.pbtxt"
        assert ArtifactPathBuilder.TFDV_ANOMALIES == "tfdv_anomalies.pbtxt"


# ============================================
# MDPT Filename Generator Tests
# ============================================


class TestMDPTFilenameGenerators:
    """Tests for MDPT filename generator methods."""

    def test_mdpt_diagnoses_results_filename(self) -> None:
        """mdpt_diagnoses_results should generate correct filename."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        filename = ArtifactPathBuilder.mdpt_diagnoses_results("Type 2 Diabetes", "US")

        assert "diagnoses" in filename
        assert "Type_2_Diabetes" in filename
        assert "US" in filename
        assert filename.endswith(".json")

    def test_mdpt_measurements_results_filename(self) -> None:
        """mdpt_measurements_results should generate correct filename."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        filename = ArtifactPathBuilder.mdpt_measurements_results("Hypertension", "UK")

        assert "measurements" in filename
        assert "Hypertension" in filename
        assert "UK" in filename
        assert filename.endswith(".json")

    def test_mdpt_drugs_results_filename(self) -> None:
        """mdpt_drugs_results should generate correct filename."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        filename = ArtifactPathBuilder.mdpt_drugs_results("Heart Failure", "CA")

        assert "drugs" in filename
        assert "Heart_Failure" in filename
        assert "CA" in filename
        assert filename.endswith(".json")

    def test_mdpt_filename_sanitizes_spaces(self) -> None:
        """MDPT filename generators should replace spaces with underscores."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        filename = ArtifactPathBuilder.mdpt_diagnoses_results(
            "Multiple Word Diagnosis", "Some Region"
        )

        assert " " not in filename
        assert "Multiple_Word_Diagnosis" in filename
        assert "Some_Region" in filename


# ============================================
# Integration Tests
# ============================================


class TestArtifactPathBuilderIntegration:
    """Integration tests for path building workflow."""

    def test_complete_artifact_path_workflow(self) -> None:
        """Complete workflow should produce valid paths."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        builder = ArtifactPathBuilder(
            base_path="/app/artifacts",
            use_file_uri=True,
        )

        trace_id = "trace-abc123"
        idempotency_key = "key-xyz789"

        # Build various paths
        run_dir = builder.get_run_dir(trace_id, idempotency_key)
        schema_path = builder.get_artifact_path(
            trace_id, idempotency_key, ArtifactPathBuilder.TFDV_SCHEMA
        )
        stats_path = builder.get_artifact_path(
            trace_id, idempotency_key, ArtifactPathBuilder.TFDV_STATS
        )

        # All paths should have consistent prefix
        assert run_dir.startswith("file://")
        assert schema_path.startswith("file://")
        assert stats_path.startswith("file://")

        # Schema and stats should be under run dir
        assert trace_id in schema_path
        assert trace_id in stats_path
        assert idempotency_key in schema_path
        assert idempotency_key in stats_path

    def test_paths_are_deterministic(self) -> None:
        """Same inputs should produce same paths."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        builder1 = ArtifactPathBuilder(base_path="/data", use_file_uri=False)
        builder2 = ArtifactPathBuilder(base_path="/data", use_file_uri=False)

        path1 = builder1.get_artifact_path("trace", "key", "file.txt")
        path2 = builder2.get_artifact_path("trace", "key", "file.txt")

        assert path1 == path2

    def test_different_keys_produce_different_paths(self) -> None:
        """Different idempotency keys should produce different paths."""
        from src.artifact_store_adapter.paths import ArtifactPathBuilder

        builder = ArtifactPathBuilder(base_path="/data", use_file_uri=False)

        path1 = builder.get_artifact_path("trace", "key-1", "file.txt")
        path2 = builder.get_artifact_path("trace", "key-2", "file.txt")

        assert path1 != path2

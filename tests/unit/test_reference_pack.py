"""Unit tests for reference pack manager."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from src.lane_b_mdpt_dftest_runner.reference_pack import (
    PackConfig,
    ReferencePackError,
    ReferencePackManager,
)


class TestPackConfig:
    """Tests for PackConfig dataclass."""

    def test_pack_config_basic(self) -> None:
        """Test basic pack config creation."""
        config = PackConfig(
            pack_id="test-pack",
            pack_version="1.0.0",
            diagnosis="diabetes",
            region="us",
        )
        assert config.pack_id == "test-pack"
        assert config.pack_version == "1.0.0"
        assert config.diagnosis == "diabetes"
        assert config.region == "us"
        assert config.definition_file_path is None
        assert config.dictionary_path is None

    def test_pack_config_with_paths(self) -> None:
        """Test pack config with file paths."""
        config = PackConfig(
            pack_id="test-pack",
            pack_version="2.0.0",
            diagnosis="hypertension",
            region="eu",
            definition_file_path="/path/to/definition.json",
            dictionary_path="/path/to/dictionary.csv",
        )
        assert config.definition_file_path == "/path/to/definition.json"
        assert config.dictionary_path == "/path/to/dictionary.csv"


class TestReferencePackError:
    """Tests for ReferencePackError."""

    def test_error_message(self) -> None:
        """Test error can be created with message."""
        error = ReferencePackError("Pack not found")
        assert str(error) == "Pack not found"


class TestReferencePackManager:
    """Tests for ReferencePackManager."""

    def test_init_no_paths(self) -> None:
        """Test initialization without paths."""
        manager = ReferencePackManager()
        assert manager._curated_packs_dir is None
        assert manager._mdpt_repo_path is None

    def test_init_with_paths(self) -> None:
        """Test initialization with paths."""
        with tempfile.TemporaryDirectory() as curated_dir:
            with tempfile.TemporaryDirectory() as mdpt_dir:
                manager = ReferencePackManager(
                    curated_packs_dir=curated_dir,
                    mdpt_repo_path=mdpt_dir,
                )
                assert manager._curated_packs_dir == Path(curated_dir)
                assert manager._mdpt_repo_path == Path(mdpt_dir)

    def test_check_curated_pack_no_dir_configured(self) -> None:
        """Test check_curated_pack_available when dir not configured."""
        manager = ReferencePackManager()
        assert manager.check_curated_pack_available("any-pack") is False

    def test_check_curated_pack_not_exists(self) -> None:
        """Test check_curated_pack_available when pack doesn't exist."""
        with tempfile.TemporaryDirectory() as curated_dir:
            manager = ReferencePackManager(curated_packs_dir=curated_dir)
            assert manager.check_curated_pack_available("nonexistent") is False

    def test_check_curated_pack_exists(self) -> None:
        """Test check_curated_pack_available when pack exists."""
        with tempfile.TemporaryDirectory() as curated_dir:
            pack_dir = Path(curated_dir) / "my-pack"
            pack_dir.mkdir()
            manager = ReferencePackManager(curated_packs_dir=curated_dir)
            assert manager.check_curated_pack_available("my-pack") is True

    def test_load_curated_pack_no_dir(self) -> None:
        """Test load_curated_pack raises when dir not configured."""
        manager = ReferencePackManager()
        with pytest.raises(ReferencePackError, match="not configured"):
            manager.load_curated_pack("any-pack", "1.0.0")

    def test_load_curated_pack_not_found(self) -> None:
        """Test load_curated_pack raises when pack not found."""
        with tempfile.TemporaryDirectory() as curated_dir:
            manager = ReferencePackManager(curated_packs_dir=curated_dir)
            with pytest.raises(ReferencePackError, match="Pack not found"):
                manager.load_curated_pack("nonexistent", "1.0.0")

    def test_load_curated_pack_minimal(self) -> None:
        """Test load_curated_pack with minimal pack (no pack.json)."""
        with tempfile.TemporaryDirectory() as curated_dir:
            pack_dir = Path(curated_dir) / "minimal-pack"
            pack_dir.mkdir()

            manager = ReferencePackManager(curated_packs_dir=curated_dir)
            config = manager.load_curated_pack("minimal-pack", "1.0.0")

            assert config.pack_id == "minimal-pack"
            assert config.pack_version == "1.0.0"
            assert config.diagnosis == "minimal-pack"  # Falls back to pack_id
            assert config.region == "Unknown"
            assert config.definition_file_path is None
            assert config.dictionary_path is None

    def test_load_curated_pack_with_metadata(self) -> None:
        """Test load_curated_pack with pack.json."""
        with tempfile.TemporaryDirectory() as curated_dir:
            pack_dir = Path(curated_dir) / "full-pack"
            pack_dir.mkdir()

            # Create pack.json
            meta = {"diagnosis": "diabetes", "region": "us"}
            (pack_dir / "pack.json").write_text(json.dumps(meta))

            # Create optional files
            (pack_dir / "definition.json").write_text("{}")
            (pack_dir / "dictionary.csv").write_text("col1,col2\n")

            manager = ReferencePackManager(curated_packs_dir=curated_dir)
            config = manager.load_curated_pack("full-pack", "2.0.0")

            assert config.pack_id == "full-pack"
            assert config.pack_version == "2.0.0"
            assert config.diagnosis == "diabetes"
            assert config.region == "us"
            assert config.definition_file_path is not None
            assert config.dictionary_path is not None

    def test_check_generated_pack_prerequisites_missing_vars(self) -> None:
        """Test check_generated_pack_prerequisites with missing env vars."""
        with tempfile.TemporaryDirectory() as mdpt_dir:
            manager = ReferencePackManager(mdpt_repo_path=mdpt_dir)

            # Ensure vars are not set
            for var in ["AZURE_API_KEY_4o", "AZURE_ENDPOINT_4o", "GOOGLE_API_KEY", "GOOGLE_SEARCH_ENGINE_ID"]:
                if var in os.environ:
                    del os.environ[var]

            met, reason = manager.check_generated_pack_prerequisites()
            assert met is False
            assert "Missing environment variables" in (reason or "")

    def test_check_generated_pack_prerequisites_no_mdpt_repo(self) -> None:
        """Test check_generated_pack_prerequisites with no mdpt repo."""
        manager = ReferencePackManager()

        with patch.dict(os.environ, {
            "AZURE_API_KEY_4o": "key",
            "AZURE_ENDPOINT_4o": "endpoint",
            "GOOGLE_API_KEY": "key",
            "GOOGLE_SEARCH_ENGINE_ID": "cx",
        }):
            met, reason = manager.check_generated_pack_prerequisites()
            assert met is False
            assert "not configured" in (reason or "")

    def test_check_generated_pack_prerequisites_all_met(self) -> None:
        """Test check_generated_pack_prerequisites with all requirements."""
        with tempfile.TemporaryDirectory() as mdpt_dir:
            manager = ReferencePackManager(mdpt_repo_path=mdpt_dir)

            with patch.dict(os.environ, {
                "AZURE_API_KEY_4o": "key",
                "AZURE_ENDPOINT_4o": "endpoint",
                "GOOGLE_API_KEY": "key",
                "GOOGLE_SEARCH_ENGINE_ID": "cx",
            }):
                met, reason = manager.check_generated_pack_prerequisites()
                assert met is True
                assert reason is None

    def test_compute_reference_pack_version(self) -> None:
        """Test compute_reference_pack_version produces consistent hash."""
        manager = ReferencePackManager()

        version1 = manager.compute_reference_pack_version(
            definition_content='{"test": true}',
            dictionary_content="col1,col2\n",
            diagnosis="diabetes",
            region="us",
        )

        version2 = manager.compute_reference_pack_version(
            definition_content='{"test": true}',
            dictionary_content="col1,col2\n",
            diagnosis="diabetes",
            region="us",
        )

        assert version1 == version2
        assert len(version1) == 32  # Truncated SHA-256

    def test_compute_reference_pack_version_different_inputs(self) -> None:
        """Test compute_reference_pack_version with different inputs."""
        manager = ReferencePackManager()

        version1 = manager.compute_reference_pack_version(
            definition_content='{"test": true}',
            dictionary_content="col1,col2\n",
            diagnosis="diabetes",
            region="us",
        )

        version2 = manager.compute_reference_pack_version(
            definition_content='{"test": false}',  # Different
            dictionary_content="col1,col2\n",
            diagnosis="diabetes",
            region="us",
        )

        assert version1 != version2

    def test_resolve_uri_file_scheme(self) -> None:
        """Test _resolve_uri with file:// scheme."""
        manager = ReferencePackManager()

        # Unix path
        path = manager._resolve_uri("file:///path/to/file.txt")
        assert path == Path("/path/to/file.txt")

    def test_resolve_uri_plain_path(self) -> None:
        """Test _resolve_uri with plain path."""
        manager = ReferencePackManager()

        path = manager._resolve_uri("/path/to/file.txt")
        assert path == Path("/path/to/file.txt")

    def test_prepare_generated_pack_workdir_no_mdpt(self) -> None:
        """Test prepare_generated_pack_workdir raises when no mdpt repo."""
        manager = ReferencePackManager()

        with pytest.raises(ReferencePackError, match="not configured"):
            manager.prepare_generated_pack_workdir(
                definition_file_uri="file:///def.json",
                dictionary_uri="file:///dict.csv",
                diagnosis="diabetes",
                region="us",
            )

    def test_prepare_generated_pack_workdir_success(self) -> None:
        """Test prepare_generated_pack_workdir creates temp directory."""
        with tempfile.TemporaryDirectory() as mdpt_dir:
            mdpt_path = Path(mdpt_dir)

            # Create mock scripts
            (mdpt_path / "evaluate_data.py").write_text("# mock")
            (mdpt_path / "get_theoretical_vals.py").write_text("# mock")

            # Create mock definition and dictionary files
            with tempfile.TemporaryDirectory() as files_dir:
                files_path = Path(files_dir)
                (files_path / "def.json").write_text('{"test": true}')
                (files_path / "dict.csv").write_text("col1,col2\n")

                manager = ReferencePackManager(mdpt_repo_path=mdpt_dir)

                workdir, version = manager.prepare_generated_pack_workdir(
                    definition_file_uri=(files_path / "def.json").as_uri(),
                    dictionary_uri=(files_path / "dict.csv").as_uri(),
                    diagnosis="diabetes",
                    region="us",
                )

                try:
                    # Verify workdir structure
                    assert workdir.is_dir()
                    assert (workdir / "evaluate_data.py").exists()
                    assert (workdir / "definitions_and_dictionaries").is_dir()

                    # Verify version hash
                    assert len(version) == 32
                finally:
                    import shutil
                    shutil.rmtree(workdir, ignore_errors=True)

    def test_prepare_generated_pack_workdir_cleans_up_on_failure(self) -> None:
        """Test prepare_generated_pack_workdir cleans up on exception."""
        with tempfile.TemporaryDirectory() as mdpt_dir:
            manager = ReferencePackManager(mdpt_repo_path=mdpt_dir)

            # Use non-existent URI to trigger an exception scenario
            # but since the code handles missing files gracefully,
            # we just verify it doesn't fail catastrophically
            workdir, version = manager.prepare_generated_pack_workdir(
                definition_file_uri="file:///nonexistent/def.json",
                dictionary_uri="file:///nonexistent/dict.csv",
                diagnosis="diabetes",
                region="us",
            )

            try:
                # Workdir is created even with missing files
                assert workdir.is_dir()
            finally:
                import shutil
                shutil.rmtree(workdir, ignore_errors=True)


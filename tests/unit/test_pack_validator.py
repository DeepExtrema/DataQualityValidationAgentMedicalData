"""Tests for PackValidator - curated pack validation.

Tests FIRST approach: all tests written before implementation is finalized.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.lane_b_mdpt_dftest_runner.pack_validator import (
    PackManifest,
    PackValidationError,
    PackValidator,
)


@pytest.fixture
def packs_root(tmp_path: Path) -> Path:
    """Create a temporary packs root directory."""
    packs_dir = tmp_path / "packs"
    packs_dir.mkdir()
    return packs_dir


@pytest.fixture
def valid_manifest_data() -> dict:
    """Valid manifest data."""
    return {
        "pack_id": "test_pack",
        "diagnosis": "Hypertension",
        "region": "Massachusetts",
        "coding": "SNOMED-CT",
        "pack_version": "sha256:placeholder",  # Will be computed
        "entrypoint": "data_eval_test.py",
        "expected_outputs": ["test_results_*.json"],
    }


@pytest.fixture
def valid_entrypoint_code() -> str:
    """Valid entrypoint Python code with data_eval function."""
    return '''
"""Test data evaluation script."""

def data_eval(data_df, measurement_df, drug_df):
    """Evaluate data quality."""
    # Simple test implementation
    results = []
    results.append({"test": "demographics", "passed": len(data_df) > 0})
    return results
'''


@pytest.fixture
def valid_pack(
    packs_root: Path, valid_manifest_data: dict, valid_entrypoint_code: str
) -> Path:
    """Create a valid pack directory."""
    pack_path = packs_root / "test_pack"
    pack_path.mkdir()

    # Write entrypoint
    entrypoint_path = pack_path / "data_eval_test.py"
    entrypoint_path.write_text(valid_entrypoint_code)

    # Compute real version
    validator = PackValidator()
    # Need to create manifest first with placeholder, then compute
    manifest_data = valid_manifest_data.copy()
    manifest_data["pack_version"] = "sha256:placeholder"

    # Write manifest temporarily to compute version
    manifest_path = pack_path / "pack_manifest.json"
    manifest_path.write_text(json.dumps(manifest_data))

    # Load manifest and compute version
    manifest = PackManifest.model_validate(manifest_data)
    computed_version = validator.compute_pack_version(pack_path, manifest)

    # Update manifest with correct version
    manifest_data["pack_version"] = computed_version
    manifest_path.write_text(json.dumps(manifest_data, indent=2))

    return pack_path


class TestPackValidatorValidPack:
    """Tests for valid pack validation."""

    def test_valid_pack_passes(self, valid_pack: Path, packs_root: Path) -> None:
        """A valid pack should pass validation."""
        validator = PackValidator()
        manifest = validator.validate(valid_pack, packs_root)

        assert manifest.pack_id == "test_pack"
        assert manifest.diagnosis == "Hypertension"
        assert manifest.region == "Massachusetts"
        assert manifest.coding == "SNOMED-CT"
        assert manifest.entrypoint == "data_eval_test.py"
        assert manifest.expected_outputs == ["test_results_*.json"]
        assert manifest.pack_version.startswith("sha256:")

    def test_default_pack_validates(self, packs_root: Path) -> None:
        """Default pack (if exists) must validate.

        This test ensures we don't ship invalid packs.
        """
        # Create a minimal valid default pack
        default_path = packs_root / "default"
        default_path.mkdir()

        # Write minimal entrypoint
        entrypoint = default_path / "data_eval_default.py"
        entrypoint.write_text('''
def data_eval(data_df, measurement_df, drug_df):
    """Default evaluation."""
    return []
''')

        # Compute version
        validator = PackValidator()
        manifest_data = {
            "pack_id": "default",
            "diagnosis": "General",
            "region": "US",
            "coding": "SNOMED-CT",
            "pack_version": "sha256:placeholder",
            "entrypoint": "data_eval_default.py",
            "expected_outputs": ["test_results_*.json"],
        }

        # Write temp manifest to compute version
        (default_path / "pack_manifest.json").write_text(json.dumps(manifest_data))
        manifest = PackManifest.model_validate(manifest_data)
        computed = validator.compute_pack_version(default_path, manifest)
        manifest_data["pack_version"] = computed
        (default_path / "pack_manifest.json").write_text(json.dumps(manifest_data))

        # Now validate
        result = validator.validate(default_path, packs_root)
        assert result.pack_id == "default"


class TestPackValidatorMissingManifest:
    """Tests for missing manifest."""

    def test_missing_manifest_fails(self, packs_root: Path) -> None:
        """Pack without pack_manifest.json must fail."""
        pack_path = packs_root / "no_manifest"
        pack_path.mkdir()

        # Only entrypoint, no manifest
        (pack_path / "data_eval_test.py").write_text(
            "def data_eval(data_df, measurement_df, drug_df): pass"
        )

        validator = PackValidator()
        with pytest.raises(PackValidationError, match="pack_manifest.json not found"):
            validator.validate(pack_path, packs_root)


class TestPackValidatorMissingEntrypoint:
    """Tests for missing entrypoint."""

    def test_missing_entrypoint_fails(
        self, packs_root: Path, valid_manifest_data: dict
    ) -> None:
        """Pack without entrypoint file must fail."""
        pack_path = packs_root / "no_entrypoint"
        pack_path.mkdir()

        # Manifest references non-existent entrypoint
        manifest_data = valid_manifest_data.copy()
        (pack_path / "pack_manifest.json").write_text(json.dumps(manifest_data))

        validator = PackValidator()
        with pytest.raises(PackValidationError, match="Entrypoint file not found"):
            validator.validate(pack_path, packs_root)


class TestPackValidatorEntrypointAST:
    """Tests for entrypoint AST validation."""

    def test_entrypoint_missing_data_eval_fails(
        self, packs_root: Path, valid_manifest_data: dict
    ) -> None:
        """Entrypoint without data_eval function must fail."""
        pack_path = packs_root / "bad_entrypoint"
        pack_path.mkdir()

        # Write entrypoint without data_eval
        (pack_path / "data_eval_test.py").write_text('''
def some_other_function():
    pass
''')

        manifest_data = valid_manifest_data.copy()
        (pack_path / "pack_manifest.json").write_text(json.dumps(manifest_data))

        validator = PackValidator()
        with pytest.raises(
            PackValidationError, match="must define data_eval.*function"
        ):
            validator.validate(pack_path, packs_root)

    def test_entrypoint_wrong_parameter_count_fails(
        self, packs_root: Path, valid_manifest_data: dict
    ) -> None:
        """data_eval with wrong number of parameters must fail."""
        pack_path = packs_root / "wrong_params"
        pack_path.mkdir()

        # Write entrypoint with wrong parameter count
        (pack_path / "data_eval_test.py").write_text('''
def data_eval(data_df, measurement_df):
    # Missing drug_df parameter
    pass
''')

        manifest_data = valid_manifest_data.copy()
        (pack_path / "pack_manifest.json").write_text(json.dumps(manifest_data))

        validator = PackValidator()
        with pytest.raises(PackValidationError, match="must have 3 parameters"):
            validator.validate(pack_path, packs_root)

    def test_entrypoint_syntax_error_fails(
        self, packs_root: Path, valid_manifest_data: dict
    ) -> None:
        """Entrypoint with syntax error must fail."""
        pack_path = packs_root / "syntax_error"
        pack_path.mkdir()

        # Write entrypoint with syntax error
        (pack_path / "data_eval_test.py").write_text('''
def data_eval(data_df, measurement_df, drug_df
    # Missing closing paren
    pass
''')

        manifest_data = valid_manifest_data.copy()
        (pack_path / "pack_manifest.json").write_text(json.dumps(manifest_data))

        validator = PackValidator()
        with pytest.raises(PackValidationError, match="[Ss]yntax error"):
            validator.validate(pack_path, packs_root)


class TestPackValidatorManifestSchema:
    """Tests for manifest schema validation."""

    def test_manifest_extra_keys_rejected(self, packs_root: Path) -> None:
        """Manifest with extra keys must fail (strict schema)."""
        pack_path = packs_root / "extra_keys"
        pack_path.mkdir()

        # Write valid entrypoint
        (pack_path / "data_eval_test.py").write_text(
            "def data_eval(data_df, measurement_df, drug_df): pass"
        )

        manifest_data = {
            "pack_id": "test",
            "diagnosis": "Test",
            "region": "US",
            "coding": "SNOMED-CT",
            "pack_version": "sha256:abc",
            "entrypoint": "data_eval_test.py",
            "expected_outputs": ["*.json"],
            "extra_field": "not allowed",  # Extra field
        }
        (pack_path / "pack_manifest.json").write_text(json.dumps(manifest_data))

        validator = PackValidator()
        with pytest.raises(PackValidationError, match="Invalid manifest schema"):
            validator.validate(pack_path, packs_root)

    def test_manifest_missing_required_keys_fails(self, packs_root: Path) -> None:
        """Manifest missing required keys must fail."""
        pack_path = packs_root / "missing_keys"
        pack_path.mkdir()

        # Write valid entrypoint
        (pack_path / "data_eval_test.py").write_text(
            "def data_eval(data_df, measurement_df, drug_df): pass"
        )

        # Missing 'diagnosis' and 'region'
        manifest_data = {
            "pack_id": "test",
            "coding": "SNOMED-CT",
            "pack_version": "sha256:abc",
            "entrypoint": "data_eval_test.py",
            "expected_outputs": ["*.json"],
        }
        (pack_path / "pack_manifest.json").write_text(json.dumps(manifest_data))

        validator = PackValidator()
        with pytest.raises(PackValidationError, match="Invalid manifest schema"):
            validator.validate(pack_path, packs_root)


class TestPackValidatorVersionHash:
    """Tests for pack version hash computation."""

    def test_pack_version_changes_when_entrypoint_changes(
        self, valid_pack: Path, packs_root: Path
    ) -> None:
        """Changing entrypoint content must change pack_version."""
        validator = PackValidator()

        # Get original version
        original_manifest = validator.validate(valid_pack, packs_root)
        original_version = original_manifest.pack_version

        # Modify entrypoint
        entrypoint = valid_pack / "data_eval_test.py"
        entrypoint.write_text('''
def data_eval(data_df, measurement_df, drug_df):
    """Modified evaluation."""
    return [{"modified": True}]
''')

        # Compute new version
        new_version = validator.compute_pack_version(valid_pack, original_manifest)

        assert new_version != original_version

    def test_pack_version_unchanged_when_manifest_metadata_changes(
        self, valid_pack: Path, packs_root: Path
    ) -> None:
        """Changing manifest metadata (not pack files) must NOT change version.

        pack_version is computed from payload files only, excluding manifest.
        """
        validator = PackValidator()

        # Validate to get current manifest
        manifest = validator.validate(valid_pack, packs_root)
        original_version = manifest.pack_version

        # Modify manifest metadata (diagnosis)
        manifest_path = valid_pack / "pack_manifest.json"
        data = json.loads(manifest_path.read_text())
        data["diagnosis"] = "Changed Diagnosis"
        data["region"] = "Changed Region"
        manifest_path.write_text(json.dumps(data, indent=2))

        # Compute version again (should be same)
        new_manifest = PackManifest.model_validate(data)
        new_version = validator.compute_pack_version(valid_pack, new_manifest)

        assert new_version == original_version


class TestPackValidatorPathTraversal:
    """Tests for path traversal prevention."""

    def test_path_traversal_rejected(self, packs_root: Path) -> None:
        """Attempting to access path outside packs_root must fail."""
        validator = PackValidator()

        # Try to traverse outside packs_root
        evil_path = packs_root / ".." / "outside"

        with pytest.raises(PackValidationError, match="[Tt]raversal"):
            validator.validate(evil_path, packs_root)

    def test_absolute_path_outside_root_rejected(
        self, packs_root: Path, tmp_path: Path
    ) -> None:
        """Absolute path outside packs_root must fail."""
        validator = PackValidator()

        # Create a directory outside packs_root
        outside = tmp_path / "outside_packs"
        outside.mkdir()

        with pytest.raises(PackValidationError, match="[Tt]raversal"):
            validator.validate(outside, packs_root)


class TestPackValidatorEdgeCases:
    """Edge case tests."""

    def test_pack_directory_not_found_fails(self, packs_root: Path) -> None:
        """Non-existent pack directory must fail."""
        validator = PackValidator()

        with pytest.raises(PackValidationError, match="not found"):
            validator.validate(packs_root / "nonexistent", packs_root)

    def test_invalid_json_manifest_fails(self, packs_root: Path) -> None:
        """Manifest with invalid JSON must fail."""
        pack_path = packs_root / "invalid_json"
        pack_path.mkdir()

        (pack_path / "data_eval_test.py").write_text(
            "def data_eval(data_df, measurement_df, drug_df): pass"
        )
        (pack_path / "pack_manifest.json").write_text("{invalid json")

        validator = PackValidator()
        with pytest.raises(PackValidationError, match="Invalid JSON"):
            validator.validate(pack_path, packs_root)

    def test_empty_pack_no_py_files_fails(
        self, packs_root: Path, valid_manifest_data: dict
    ) -> None:
        """Pack with no .py payload files must fail version computation."""
        pack_path = packs_root / "empty_pack"
        pack_path.mkdir()

        # Only manifest, no .py files
        (pack_path / "pack_manifest.json").write_text(json.dumps(valid_manifest_data))

        validator = PackValidator()
        with pytest.raises(PackValidationError):
            validator.validate(pack_path, packs_root)


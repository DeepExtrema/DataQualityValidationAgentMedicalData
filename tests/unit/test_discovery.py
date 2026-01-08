"""Unit tests for dataset discovery and registry.

Tests deterministic ordering, invalid manifest handling, and typed error records.
"""

from __future__ import annotations

from pathlib import Path

import pytest


class TestDiscoverDatasets:
    """Test discover_datasets function."""

    def test_discovers_valid_datasets(self, tmp_path: Path) -> None:
        """Should discover valid datasets with dataset.yaml."""
        from src.datasets.discovery import discover_datasets

        # Create valid dataset folders
        (tmp_path / "dataset_a").mkdir()
        (tmp_path / "dataset_a" / "dataset.yaml").write_text("""
dataset_id: dataset_a
display_name: Dataset A
owner: Test
domain: test
format: csv
tables:
  - name: data
    path: data.csv
    primary_key: null
    required_columns: []
dqv_profile:
  expect_medical_shape: false
  lane_b_expected_tables: []
  max_rows_for_fast_tests: 200
  enable_large_run: true
tags: []
notes: null
""")
        (tmp_path / "dataset_b").mkdir()
        (tmp_path / "dataset_b" / "dataset.yaml").write_text("""
dataset_id: dataset_b
display_name: Dataset B
owner: Test
domain: test
format: csv
tables: []
dqv_profile:
  expect_medical_shape: false
  lane_b_expected_tables: []
  max_rows_for_fast_tests: 200
  enable_large_run: true
tags: []
notes: null
""")

        valid, invalid = discover_datasets(tmp_path)

        assert len(valid) == 2
        assert len(invalid) == 0
        assert valid[0].dataset_id == "dataset_a"
        assert valid[1].dataset_id == "dataset_b"

    def test_deterministic_ordering(self, tmp_path: Path) -> None:
        """Should return datasets sorted by dataset_id."""
        from src.datasets.discovery import discover_datasets

        # Create datasets in reverse order
        for name in ["zebra", "alpha", "middle"]:
            folder = tmp_path / name
            folder.mkdir()
            (folder / "dataset.yaml").write_text(f"""
dataset_id: {name}
display_name: {name.title()}
owner: Test
domain: test
format: csv
tables: []
dqv_profile:
  expect_medical_shape: false
  lane_b_expected_tables: []
  max_rows_for_fast_tests: 200
  enable_large_run: true
tags: []
notes: null
""")

        valid, _ = discover_datasets(tmp_path)

        # Should be sorted alphabetically
        ids = [m.dataset_id for m in valid]
        assert ids == ["alpha", "middle", "zebra"]

    def test_invalid_manifest_produces_typed_failure(self, tmp_path: Path) -> None:
        """Invalid manifest should produce DatasetLoadFailure, not crash."""
        from src.datasets.discovery import discover_datasets
        from src.datasets.errors import DatasetLoadFailure

        # Create valid dataset
        (tmp_path / "valid").mkdir()
        (tmp_path / "valid" / "dataset.yaml").write_text("""
dataset_id: valid
display_name: Valid
owner: Test
domain: test
format: csv
tables: []
dqv_profile:
  expect_medical_shape: false
  lane_b_expected_tables: []
  max_rows_for_fast_tests: 200
  enable_large_run: true
tags: []
notes: null
""")

        # Create invalid dataset (extra field)
        (tmp_path / "invalid").mkdir()
        (tmp_path / "invalid" / "dataset.yaml").write_text("""
dataset_id: invalid
display_name: Invalid
owner: Test
domain: test
format: csv
tables: []
dqv_profile:
  expect_medical_shape: false
secret_field: bad
tags: []
""")

        valid, invalid = discover_datasets(tmp_path)

        assert len(valid) == 1
        assert valid[0].dataset_id == "valid"
        assert len(invalid) == 1
        assert isinstance(invalid[0], DatasetLoadFailure)
        assert invalid[0].dataset_id == "invalid"
        assert "error" in invalid[0].error_message.lower() or "extra" in invalid[0].error_message.lower()

    def test_missing_yaml_produces_typed_failure(self, tmp_path: Path) -> None:
        """Folder without dataset.yaml should produce DatasetLoadFailure."""
        from src.datasets.discovery import discover_datasets

        # Create folder without manifest
        (tmp_path / "no_manifest").mkdir()

        valid, invalid = discover_datasets(tmp_path)

        assert len(valid) == 0
        assert len(invalid) == 1
        assert invalid[0].dataset_id == "no_manifest"
        assert "dataset.yaml" in invalid[0].error_message.lower() or "manifest" in invalid[0].error_message.lower()

    def test_dataset_id_mismatch_detected(self, tmp_path: Path) -> None:
        """dataset_id must match folder name."""
        from src.datasets.discovery import discover_datasets

        (tmp_path / "folder_name").mkdir()
        (tmp_path / "folder_name" / "dataset.yaml").write_text("""
dataset_id: different_name
display_name: Test
owner: Test
domain: test
format: csv
tables: []
dqv_profile:
  expect_medical_shape: false
  lane_b_expected_tables: []
  max_rows_for_fast_tests: 200
  enable_large_run: true
tags: []
notes: null
""")

        valid, invalid = discover_datasets(tmp_path)

        assert len(valid) == 0
        assert len(invalid) == 1
        assert "mismatch" in invalid[0].error_message.lower() or "folder" in invalid[0].error_message.lower()

    def test_ignores_files_in_data_root(self, tmp_path: Path) -> None:
        """Should only scan directories, not files in data root."""
        from src.datasets.discovery import discover_datasets

        # Create a file (not directory) in root
        (tmp_path / "README.md").write_text("# Datasets")
        (tmp_path / "valid").mkdir()
        (tmp_path / "valid" / "dataset.yaml").write_text("""
dataset_id: valid
display_name: Valid
owner: Test
domain: test
format: csv
tables: []
dqv_profile:
  expect_medical_shape: false
  lane_b_expected_tables: []
  max_rows_for_fast_tests: 200
  enable_large_run: true
tags: []
notes: null
""")

        valid, invalid = discover_datasets(tmp_path)

        assert len(valid) == 1
        assert valid[0].dataset_id == "valid"


class TestDatasetRegistry:
    """Test DatasetRegistry class."""

    def test_from_data_dir_factory(self, tmp_path: Path) -> None:
        """DatasetRegistry.from_data_dir should build registry."""
        from src.datasets.registry import DatasetRegistry

        (tmp_path / "test").mkdir()
        (tmp_path / "test" / "dataset.yaml").write_text("""
dataset_id: test
display_name: Test
owner: Test
domain: test
format: csv
tables: []
dqv_profile:
  expect_medical_shape: false
  lane_b_expected_tables: []
  max_rows_for_fast_tests: 200
  enable_large_run: true
tags: []
notes: null
""")

        registry = DatasetRegistry.from_data_dir(tmp_path)

        assert "test" in registry.datasets
        assert len(registry.invalid_datasets) == 0

    def test_registry_lookup_by_id(self, tmp_path: Path) -> None:
        """Should be able to look up dataset by ID."""
        from src.datasets.registry import DatasetRegistry

        (tmp_path / "mydata").mkdir()
        (tmp_path / "mydata" / "dataset.yaml").write_text("""
dataset_id: mydata
display_name: My Data
owner: Me
domain: test
format: json
tables: []
dqv_profile:
  expect_medical_shape: false
  lane_b_expected_tables: []
  max_rows_for_fast_tests: 100
  enable_large_run: false
tags: [custom]
notes: A note
""")

        registry = DatasetRegistry.from_data_dir(tmp_path)
        manifest = registry.datasets.get("mydata")

        assert manifest is not None
        assert manifest.display_name == "My Data"
        assert manifest.tags == ["custom"]

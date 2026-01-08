"""Unit tests for CLI commands.

Tests list-datasets and eval commands with temp directories.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch


class TestListDatasetsCommand:
    """Test list-datasets CLI command."""

    def test_lists_valid_datasets(self, tmp_path: Path) -> None:
        """Should list valid datasets from data directory."""
        from src.evaluation.cli import list_datasets_command

        # Create valid dataset
        (tmp_path / "test_data").mkdir()
        (tmp_path / "test_data" / "dataset.yaml").write_text("""
dataset_id: test_data
display_name: Test Data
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

        result = list_datasets_command(data_root=tmp_path)

        assert "test_data" in result["valid"]
        assert len(result["invalid"]) == 0

    def test_lists_invalid_datasets(self, tmp_path: Path) -> None:
        """Should list invalid datasets with error info."""
        from src.evaluation.cli import list_datasets_command

        # Create invalid dataset (no manifest)
        (tmp_path / "invalid_data").mkdir()

        result = list_datasets_command(data_root=tmp_path)

        assert len(result["valid"]) == 0
        assert "invalid_data" in [d["dataset_id"] for d in result["invalid"]]

    def test_deterministic_ordering(self, tmp_path: Path) -> None:
        """Should return datasets in deterministic order."""
        from src.evaluation.cli import list_datasets_command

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

        result = list_datasets_command(data_root=tmp_path)

        assert result["valid"] == ["alpha", "middle", "zebra"]


class TestEvalCommand:
    """Test eval CLI command."""

    def test_eval_single_dataset(self, tmp_path: Path) -> None:
        """Should evaluate a single dataset."""
        from src.evaluation.cli import eval_command

        # Create dataset
        data_root = tmp_path / "data"
        reports_root = tmp_path / "reports"
        data_root.mkdir()
        reports_root.mkdir()

        (data_root / "test").mkdir()
        (data_root / "test" / "dataset.yaml").write_text("""
dataset_id: test
display_name: Test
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
        (data_root / "test" / "data.csv").write_text("id,value\n1,100\n")

        result = eval_command(
            dataset_id="test",
            data_root=data_root,
            reports_root=reports_root,
        )

        assert result["success"] is True
        assert result["dataset_id"] == "test"
        assert "report_dir" in result

    def test_eval_missing_dataset(self, tmp_path: Path) -> None:
        """Should handle missing dataset gracefully."""
        from src.evaluation.cli import eval_command

        data_root = tmp_path / "data"
        reports_root = tmp_path / "reports"
        data_root.mkdir()
        reports_root.mkdir()

        result = eval_command(
            dataset_id="nonexistent",
            data_root=data_root,
            reports_root=reports_root,
        )

        assert result["success"] is False
        assert "error" in result


class TestTestCommand:
    """Test the 'test' CLI command."""

    def test_runs_checks(self, tmp_path: Path) -> None:
        """Should run ruff, mypy, and pytest checks."""
        from src.evaluation.cli import test_command

        # Mock subprocess to avoid actually running checks
        with patch("subprocess.run") as mock_run:
            mock_run.return_value.returncode = 0
            mock_run.return_value.stdout = ""
            mock_run.return_value.stderr = ""

            result = test_command()

            # Should have called subprocess for checks
            assert mock_run.called

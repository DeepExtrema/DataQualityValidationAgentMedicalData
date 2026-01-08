"""E2E tests for evaluation runner on real datasets.

Tests full evaluation workflow on actual data in data/<dataset_id>/.
"""

from __future__ import annotations

from pathlib import Path


class TestEvalRunnerRealDataset:
    """E2E tests using real dataset under data/."""

    def test_eval_synthea_example_dataset(self, tmp_path: Path) -> None:
        """Run full evaluation on synthea_example dataset and verify outputs."""
        from src.contracts.evaluation_models import EvaluationConfig
        from src.datasets.fingerprint import compute_dataset_fingerprint
        from src.datasets.registry import DatasetRegistry
        from src.evaluation.report_writer import ReportWriter
        from src.evaluation.runner import EvaluationRunner

        # Use the real data directory
        data_root = Path("data")
        reports_root = tmp_path / "reports"
        reports_root.mkdir()

        # Check if synthea_example exists
        if not (data_root / "synthea_example").exists():
            # Skip if dataset doesn't exist
            import pytest
            pytest.skip("synthea_example dataset not present")

        # Run evaluation
        runner = EvaluationRunner(data_root=data_root, reports_root=reports_root)
        registry = runner.get_registry()

        manifest = registry.get("synthea_example")
        assert manifest is not None, "synthea_example should be discoverable"

        config = EvaluationConfig(dataset_id="synthea_example")
        report = runner.run_evaluation("synthea_example", config=config)

        # Verify report structure
        assert report.metadata is not None
        assert report.metadata.timestamp is not None
        assert report.config.dataset_id == "synthea_example"
        assert len(report.dataset_fingerprint) > 0

        # Verify lane outcomes
        assert len(report.lane_outcomes) >= 1
        for outcome in report.lane_outcomes:
            assert outcome.lane_name in ["lane_a", "lane_b", "error"]

        # Verify metrics
        assert report.metrics.quality is not None
        assert report.metrics.quality.gate_decision in ["PASS", "WARN", "FAIL"]

        # Write report and verify files
        table_paths = {
            t.name: data_root / "synthea_example" / t.path
            for t in manifest.tables
        }
        fingerprint = compute_dataset_fingerprint("synthea_example", table_paths)

        writer = ReportWriter(reports_root)
        report_dir = writer.write_report(report, manifest, fingerprint, config)

        # Verify report files exist
        assert (report_dir / "report.json").exists()
        assert (report_dir / "report.md").exists()
        assert (report_dir / "run_config.json").exists()
        assert (report_dir / "dataset_manifest.json").exists()
        assert (report_dir / "dataset_fingerprint.json").exists()
        assert (report_dir / "pointers.json").exists()

    def test_eval_kaggle_dataset(self, tmp_path: Path) -> None:
        """Run evaluation on kaggle dataset."""
        from src.datasets.registry import DatasetRegistry
        from src.evaluation.runner import EvaluationRunner

        data_root = Path("data")
        reports_root = tmp_path / "reports"
        reports_root.mkdir()

        if not (data_root / "kaggle").exists():
            import pytest
            pytest.skip("kaggle dataset not present")

        runner = EvaluationRunner(data_root=data_root, reports_root=reports_root)

        report = runner.run_evaluation("kaggle")

        # Verify basic report structure
        assert report.config.dataset_id == "kaggle"
        assert report.metrics.quality.gate_decision in ["PASS", "WARN", "FAIL"]


class TestEvalRunnerDeterminism:
    """Test that evaluation is deterministic."""

    def test_same_dataset_produces_same_fingerprint(self, tmp_path: Path) -> None:
        """Same dataset should produce identical fingerprint across runs."""
        from src.datasets.fingerprint import compute_dataset_fingerprint

        data_root = Path("data")

        if not (data_root / "synthea_example").exists():
            import pytest
            pytest.skip("synthea_example dataset not present")

        table_paths = {
            "patients": data_root / "synthea_example" / "patients.csv",
            "observations": data_root / "synthea_example" / "observations.csv",
            "medications": data_root / "synthea_example" / "medications.csv",
        }

        fp1 = compute_dataset_fingerprint("synthea_example", table_paths)
        fp2 = compute_dataset_fingerprint("synthea_example", table_paths)

        assert fp1.combined_hash == fp2.combined_hash
        assert fp1.table_hashes == fp2.table_hashes

"""Unit tests for dataset fingerprinting.

Tests stable fingerprinting across runs.
"""

from __future__ import annotations

from pathlib import Path


class TestDatasetFingerprint:
    """Test DatasetFingerprint model and computation."""

    def test_fingerprint_model_fields(self) -> None:
        """DatasetFingerprint should have required fields."""
        from src.datasets.fingerprint import DatasetFingerprint

        fp = DatasetFingerprint(
            dataset_id="test",
            table_hashes={"patients": "abc123"},
            combined_hash="combined456",
        )

        assert fp.dataset_id == "test"
        assert fp.table_hashes["patients"] == "abc123"
        assert fp.combined_hash == "combined456"

    def test_compute_table_hash_stable(self, tmp_path: Path) -> None:
        """Same file should produce same hash."""
        from src.datasets.fingerprint import compute_table_hash

        csv_path = tmp_path / "data.csv"
        csv_path.write_text("id,name\n1,Alice\n2,Bob\n")

        hash1 = compute_table_hash("test_table", csv_path)
        hash2 = compute_table_hash("test_table", csv_path)

        assert hash1 == hash2

    def test_different_files_different_hash(self, tmp_path: Path) -> None:
        """Different files should produce different hashes."""
        from src.datasets.fingerprint import compute_table_hash

        path_a = tmp_path / "a.csv"
        path_a.write_text("id,name\n1,Alice\n")

        path_b = tmp_path / "b.csv"
        path_b.write_text("id,name\n1,Bob\n")

        hash_a = compute_table_hash("table", path_a)
        hash_b = compute_table_hash("table", path_b)

        assert hash_a != hash_b

    def test_table_name_affects_hash(self, tmp_path: Path) -> None:
        """Table name should be part of the hash."""
        from src.datasets.fingerprint import compute_table_hash

        csv_path = tmp_path / "data.csv"
        csv_path.write_text("id,name\n1,Alice\n")

        hash_patients = compute_table_hash("patients", csv_path)
        hash_medications = compute_table_hash("medications", csv_path)

        assert hash_patients != hash_medications

    def test_compute_dataset_fingerprint(self, tmp_path: Path) -> None:
        """Should compute fingerprint for entire dataset."""
        from src.datasets.fingerprint import compute_dataset_fingerprint

        # Create mock dataset
        (tmp_path / "patients.csv").write_text("id,name\n1,Alice\n")
        (tmp_path / "observations.csv").write_text("id,value\n1,100\n")

        table_paths = {
            "patients": tmp_path / "patients.csv",
            "observations": tmp_path / "observations.csv",
        }

        fp = compute_dataset_fingerprint("test_dataset", table_paths)

        assert fp.dataset_id == "test_dataset"
        assert "patients" in fp.table_hashes
        assert "observations" in fp.table_hashes
        assert len(fp.combined_hash) > 0

    def test_fingerprint_deterministic(self, tmp_path: Path) -> None:
        """Same dataset should produce same fingerprint."""
        from src.datasets.fingerprint import compute_dataset_fingerprint

        (tmp_path / "data.csv").write_text("id,name\n1,Alice\n")
        table_paths = {"data": tmp_path / "data.csv"}

        fp1 = compute_dataset_fingerprint("test", table_paths)
        fp2 = compute_dataset_fingerprint("test", table_paths)

        assert fp1.combined_hash == fp2.combined_hash
        assert fp1.table_hashes == fp2.table_hashes

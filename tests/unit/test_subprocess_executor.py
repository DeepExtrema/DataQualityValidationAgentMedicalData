"""Tests for SubprocessExecutor - isolated DFtest execution.

Tests FIRST approach: all tests written before implementation is finalized.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from src.lane_b_mdpt_dftest_runner.pack_validator import PackManifest


# We'll import the executor once it's created
# from src.lane_b_mdpt_dftest_runner.subprocess_executor import (
#     ExecutionResult,
#     SubprocessExecutor,
# )


@pytest.fixture
def packs_root(tmp_path: Path) -> Path:
    """Create a temporary packs root directory."""
    packs_dir = tmp_path / "packs"
    packs_dir.mkdir()
    return packs_dir


@pytest.fixture
def artifact_root(tmp_path: Path) -> Path:
    """Create a temporary artifact root directory."""
    art_dir = tmp_path / "artifacts"
    art_dir.mkdir()
    return art_dir


@pytest.fixture
def sample_dataframes() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Sample dataframes for testing."""
    data_df = pd.DataFrame({
        "person_id": ["p1", "p2", "p3"],
        "gender_source_value": ["M", "F", "M"],
        "birth_datetime": ["1980-01-01", "1990-02-02", "1970-03-03"],
    })
    measurement_df = pd.DataFrame({
        "person_id": ["p1", "p2"],
        "measurement_concept_id": ["1001", "1002"],
        "value_as_number": [120.5, 80.0],
    })
    drug_df = pd.DataFrame({
        "person_id": ["p1"],
        "drug_concept_id": ["2001"],
        "drug_source_value": ["Aspirin"],
    })
    return data_df, measurement_df, drug_df


@pytest.fixture
def valid_manifest() -> PackManifest:
    """Valid pack manifest."""
    return PackManifest(
        pack_id="test_pack",
        diagnosis="Test",
        region="US",
        coding="SNOMED-CT",
        pack_version="sha256:abc123",
        entrypoint="data_eval_test.py",
        expected_outputs=["test_results_*.json"],
    )


@pytest.fixture
def success_pack(packs_root: Path) -> Path:
    """Create a pack that succeeds and produces outputs."""
    pack_path = packs_root / "success_pack"
    pack_path.mkdir()

    # Entrypoint that produces expected JSON outputs
    entrypoint_code = '''
import json
import os

def data_eval(data_df, measurement_df, drug_df):
    """Successful evaluation that produces outputs."""
    # Write expected output files
    results = [{"test": "demo", "passed": True}]
    
    with open("test_results_diagnoses.json", "w") as f:
        json.dump(results, f)
    with open("test_results_measurements.json", "w") as f:
        json.dump(results, f)
    with open("test_results_drugs.json", "w") as f:
        json.dump(results, f)
    
    print("Execution successful")
    return results

if __name__ == "__main__":
    import pandas as pd
    data_df = pd.read_csv("data.csv")
    measurement_df = pd.read_csv("measurements.csv")
    drug_df = pd.read_csv("drugs.csv")
    data_eval(data_df, measurement_df, drug_df)
'''
    (pack_path / "data_eval_test.py").write_text(entrypoint_code)

    # Write manifest
    manifest = {
        "pack_id": "success_pack",
        "diagnosis": "Test",
        "region": "US",
        "coding": "SNOMED-CT",
        "pack_version": "sha256:abc",
        "entrypoint": "data_eval_test.py",
        "expected_outputs": ["test_results_*.json"],
    }
    (pack_path / "pack_manifest.json").write_text(json.dumps(manifest))

    return pack_path


@pytest.fixture
def pack_no_output(packs_root: Path) -> Path:
    """Create a pack that runs but produces no output files."""
    pack_path = packs_root / "no_output"
    pack_path.mkdir()

    entrypoint_code = '''
def data_eval(data_df, measurement_df, drug_df):
    """Runs but writes nothing."""
    print("Did nothing")
    return []

if __name__ == "__main__":
    import pandas as pd
    data_df = pd.read_csv("data.csv")
    measurement_df = pd.read_csv("measurements.csv")
    drug_df = pd.read_csv("drugs.csv")
    data_eval(data_df, measurement_df, drug_df)
'''
    (pack_path / "data_eval_test.py").write_text(entrypoint_code)

    manifest = {
        "pack_id": "no_output",
        "diagnosis": "Test",
        "region": "US",
        "coding": "SNOMED-CT",
        "pack_version": "sha256:abc",
        "entrypoint": "data_eval_test.py",
        "expected_outputs": ["test_results_*.json"],
    }
    (pack_path / "pack_manifest.json").write_text(json.dumps(manifest))

    return pack_path


@pytest.fixture
def pack_raises(packs_root: Path) -> Path:
    """Create a pack that raises an exception."""
    pack_path = packs_root / "raises"
    pack_path.mkdir()

    entrypoint_code = '''
import sys

def data_eval(data_df, measurement_df, drug_df):
    """Raises an exception."""
    raise ValueError("Intentional failure")

if __name__ == "__main__":
    import pandas as pd
    data_df = pd.read_csv("data.csv")
    measurement_df = pd.read_csv("measurements.csv")
    drug_df = pd.read_csv("drugs.csv")
    try:
        data_eval(data_df, measurement_df, drug_df)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
'''
    (pack_path / "data_eval_test.py").write_text(entrypoint_code)

    manifest = {
        "pack_id": "raises",
        "diagnosis": "Test",
        "region": "US",
        "coding": "SNOMED-CT",
        "pack_version": "sha256:abc",
        "entrypoint": "data_eval_test.py",
        "expected_outputs": ["test_results_*.json"],
    }
    (pack_path / "pack_manifest.json").write_text(json.dumps(manifest))

    return pack_path


@pytest.fixture
def pack_timeout(packs_root: Path) -> Path:
    """Create a pack that times out (infinite loop)."""
    pack_path = packs_root / "timeout"
    pack_path.mkdir()

    entrypoint_code = '''
import time

def data_eval(data_df, measurement_df, drug_df):
    """Infinite loop to trigger timeout."""
    while True:
        time.sleep(1)

if __name__ == "__main__":
    import pandas as pd
    data_df = pd.read_csv("data.csv")
    measurement_df = pd.read_csv("measurements.csv")
    drug_df = pd.read_csv("drugs.csv")
    data_eval(data_df, measurement_df, drug_df)
'''
    (pack_path / "data_eval_test.py").write_text(entrypoint_code)

    manifest = {
        "pack_id": "timeout",
        "diagnosis": "Test",
        "region": "US",
        "coding": "SNOMED-CT",
        "pack_version": "sha256:abc",
        "entrypoint": "data_eval_test.py",
        "expected_outputs": ["test_results_*.json"],
    }
    (pack_path / "pack_manifest.json").write_text(json.dumps(manifest))

    return pack_path


@pytest.fixture
def pack_prints_env(packs_root: Path) -> Path:
    """Create a pack that prints environment variables to stdout."""
    pack_path = packs_root / "prints_env"
    pack_path.mkdir()

    entrypoint_code = '''
import os
import json

def data_eval(data_df, measurement_df, drug_df):
    """Print env vars to check sanitization."""
    env_info = {
        "GOOGLE_API_KEY": os.getenv("GOOGLE_API_KEY"),
        "AZURE_API_KEY_4o": os.getenv("AZURE_API_KEY_4o"),
        "PATH": os.getenv("PATH"),
    }
    print(f"ENV_CHECK:{json.dumps(env_info)}")
    
    # Still produce outputs so it doesn't fail
    with open("test_results_diagnoses.json", "w") as f:
        json.dump([{"passed": True}], f)
    return []

if __name__ == "__main__":
    import pandas as pd
    data_df = pd.read_csv("data.csv")
    measurement_df = pd.read_csv("measurements.csv")
    drug_df = pd.read_csv("drugs.csv")
    data_eval(data_df, measurement_df, drug_df)
'''
    (pack_path / "data_eval_test.py").write_text(entrypoint_code)

    manifest = {
        "pack_id": "prints_env",
        "diagnosis": "Test",
        "region": "US",
        "coding": "SNOMED-CT",
        "pack_version": "sha256:abc",
        "entrypoint": "data_eval_test.py",
        "expected_outputs": ["test_results_*.json"],
    }
    (pack_path / "pack_manifest.json").write_text(json.dumps(manifest))

    return pack_path


class TestSubprocessExecutorSuccess:
    """Tests for successful execution."""

    def test_success_path_produces_json_outputs(
        self,
        success_pack: Path,
        packs_root: Path,
        artifact_root: Path,
        sample_dataframes: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame],
    ) -> None:
        """Successful execution produces expected JSON outputs."""
        from src.artifact_store_adapter.store import LocalArtifactStore
        from src.lane_b_mdpt_dftest_runner.subprocess_executor import SubprocessExecutor

        store = LocalArtifactStore(base_path=artifact_root)
        executor = SubprocessExecutor(artifact_store=store, timeout_seconds=30)

        manifest = PackManifest(
            pack_id="success_pack",
            diagnosis="Test",
            region="US",
            coding="SNOMED-CT",
            pack_version="sha256:abc",
            entrypoint="data_eval_test.py",
            expected_outputs=["test_results_*.json"],
        )

        data_df, measurement_df, drug_df = sample_dataframes

        result = executor.execute(
            pack_path=success_pack,
            packs_root=packs_root,
            manifest=manifest,
            data_df=data_df,
            measurement_df=measurement_df,
            drug_df=drug_df,
            artifact_root=str(artifact_root),
        )

        assert result.status == "SUCCESS"
        assert len(result.output_paths) >= 1  # At least one JSON output

    def test_stdout_stderr_always_persisted(
        self,
        success_pack: Path,
        packs_root: Path,
        artifact_root: Path,
        sample_dataframes: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame],
    ) -> None:
        """stdout and stderr are always persisted as artifacts."""
        from src.artifact_store_adapter.store import LocalArtifactStore
        from src.lane_b_mdpt_dftest_runner.subprocess_executor import SubprocessExecutor

        store = LocalArtifactStore(base_path=artifact_root)
        executor = SubprocessExecutor(artifact_store=store, timeout_seconds=30)

        manifest = PackManifest(
            pack_id="success_pack",
            diagnosis="Test",
            region="US",
            coding="SNOMED-CT",
            pack_version="sha256:abc",
            entrypoint="data_eval_test.py",
            expected_outputs=["test_results_*.json"],
        )

        data_df, measurement_df, drug_df = sample_dataframes

        result = executor.execute(
            pack_path=success_pack,
            packs_root=packs_root,
            manifest=manifest,
            data_df=data_df,
            measurement_df=measurement_df,
            drug_df=drug_df,
            artifact_root=str(artifact_root),
        )

        assert result.stdout_artifact is not None
        assert result.stderr_artifact is not None
        # Verify files exist
        assert Path(result.stdout_artifact.replace("file://", "")).exists() or \
               (artifact_root / "mdpt_stdout.log").exists()


class TestSubprocessExecutorErrors:
    """Tests for error conditions."""

    def test_missing_output_files_returns_error(
        self,
        pack_no_output: Path,
        packs_root: Path,
        artifact_root: Path,
        sample_dataframes: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame],
    ) -> None:
        """Pack that runs but produces no outputs returns ERROR."""
        from src.artifact_store_adapter.store import LocalArtifactStore
        from src.lane_b_mdpt_dftest_runner.subprocess_executor import SubprocessExecutor

        store = LocalArtifactStore(base_path=artifact_root)
        executor = SubprocessExecutor(artifact_store=store, timeout_seconds=30)

        manifest = PackManifest(
            pack_id="no_output",
            diagnosis="Test",
            region="US",
            coding="SNOMED-CT",
            pack_version="sha256:abc",
            entrypoint="data_eval_test.py",
            expected_outputs=["test_results_*.json"],
        )

        data_df, measurement_df, drug_df = sample_dataframes

        result = executor.execute(
            pack_path=pack_no_output,
            packs_root=packs_root,
            manifest=manifest,
            data_df=data_df,
            measurement_df=measurement_df,
            drug_df=drug_df,
            artifact_root=str(artifact_root),
        )

        assert result.status == "ERROR"
        assert "missing" in result.error_message.lower() or "output" in result.error_message.lower()

    def test_subprocess_nonzero_exit_returns_error(
        self,
        pack_raises: Path,
        packs_root: Path,
        artifact_root: Path,
        sample_dataframes: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame],
    ) -> None:
        """Subprocess with non-zero exit code returns ERROR with stderr."""
        from src.artifact_store_adapter.store import LocalArtifactStore
        from src.lane_b_mdpt_dftest_runner.subprocess_executor import SubprocessExecutor

        store = LocalArtifactStore(base_path=artifact_root)
        executor = SubprocessExecutor(artifact_store=store, timeout_seconds=30)

        manifest = PackManifest(
            pack_id="raises",
            diagnosis="Test",
            region="US",
            coding="SNOMED-CT",
            pack_version="sha256:abc",
            entrypoint="data_eval_test.py",
            expected_outputs=["test_results_*.json"],
        )

        data_df, measurement_df, drug_df = sample_dataframes

        result = executor.execute(
            pack_path=pack_raises,
            packs_root=packs_root,
            manifest=manifest,
            data_df=data_df,
            measurement_df=measurement_df,
            drug_df=drug_df,
            artifact_root=str(artifact_root),
        )

        assert result.status == "ERROR"
        assert result.stderr_artifact is not None  # stderr persisted

    def test_subprocess_timeout_returns_error(
        self,
        pack_timeout: Path,
        packs_root: Path,
        artifact_root: Path,
        sample_dataframes: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame],
    ) -> None:
        """Subprocess that times out returns TIMEOUT status."""
        from src.artifact_store_adapter.store import LocalArtifactStore
        from src.lane_b_mdpt_dftest_runner.subprocess_executor import SubprocessExecutor

        store = LocalArtifactStore(base_path=artifact_root)
        # Very short timeout
        executor = SubprocessExecutor(artifact_store=store, timeout_seconds=2)

        manifest = PackManifest(
            pack_id="timeout",
            diagnosis="Test",
            region="US",
            coding="SNOMED-CT",
            pack_version="sha256:abc",
            entrypoint="data_eval_test.py",
            expected_outputs=["test_results_*.json"],
        )

        data_df, measurement_df, drug_df = sample_dataframes

        result = executor.execute(
            pack_path=pack_timeout,
            packs_root=packs_root,
            manifest=manifest,
            data_df=data_df,
            measurement_df=measurement_df,
            drug_df=drug_df,
            artifact_root=str(artifact_root),
        )

        assert result.status == "TIMEOUT"


class TestSubprocessExecutorIsolation:
    """Tests for workdir isolation."""

    def test_workdir_isolation_pack_source_unchanged(
        self,
        success_pack: Path,
        packs_root: Path,
        artifact_root: Path,
        sample_dataframes: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame],
    ) -> None:
        """Pack source files are not modified during execution."""
        from src.artifact_store_adapter.store import LocalArtifactStore
        from src.lane_b_mdpt_dftest_runner.subprocess_executor import SubprocessExecutor

        store = LocalArtifactStore(base_path=artifact_root)
        executor = SubprocessExecutor(artifact_store=store, timeout_seconds=30)

        manifest = PackManifest(
            pack_id="success_pack",
            diagnosis="Test",
            region="US",
            coding="SNOMED-CT",
            pack_version="sha256:abc",
            entrypoint="data_eval_test.py",
            expected_outputs=["test_results_*.json"],
        )

        # Record original file states
        original_files = {}
        for f in success_pack.iterdir():
            if f.is_file():
                original_files[f.name] = f.read_bytes()

        data_df, measurement_df, drug_df = sample_dataframes

        executor.execute(
            pack_path=success_pack,
            packs_root=packs_root,
            manifest=manifest,
            data_df=data_df,
            measurement_df=measurement_df,
            drug_df=drug_df,
            artifact_root=str(artifact_root),
        )

        # Verify files unchanged
        for f in success_pack.iterdir():
            if f.is_file() and f.name in original_files:
                assert f.read_bytes() == original_files[f.name], f"File {f.name} was modified"

        # Verify no new files created in pack source
        current_files = {f.name for f in success_pack.iterdir() if f.is_file()}
        original_file_names = set(original_files.keys())
        assert current_files == original_file_names, "New files created in pack source"

    def test_path_traversal_rejected(
        self,
        packs_root: Path,
        artifact_root: Path,
        sample_dataframes: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame],
    ) -> None:
        """Path traversal attempt is rejected."""
        from src.artifact_store_adapter.store import LocalArtifactStore
        from src.lane_b_mdpt_dftest_runner.subprocess_executor import SubprocessExecutor

        store = LocalArtifactStore(base_path=artifact_root)
        executor = SubprocessExecutor(artifact_store=store, timeout_seconds=30)

        manifest = PackManifest(
            pack_id="evil",
            diagnosis="Test",
            region="US",
            coding="SNOMED-CT",
            pack_version="sha256:abc",
            entrypoint="data_eval_test.py",
            expected_outputs=["test_results_*.json"],
        )

        evil_path = packs_root / ".." / "outside"

        data_df, measurement_df, drug_df = sample_dataframes

        with pytest.raises(ValueError, match="[Tt]raversal"):
            executor.execute(
                pack_path=evil_path,
                packs_root=packs_root,
                manifest=manifest,
                data_df=data_df,
                measurement_df=measurement_df,
                drug_df=drug_df,
                artifact_root=str(artifact_root),
            )


class TestSubprocessExecutorEnvSanitization:
    """Tests for environment sanitization."""

    def test_env_sanitization_secrets_not_leaked(
        self,
        pack_prints_env: Path,
        packs_root: Path,
        artifact_root: Path,
        sample_dataframes: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame],
    ) -> None:
        """Subprocess environment does not leak secrets from parent."""
        from src.artifact_store_adapter.store import LocalArtifactStore
        from src.lane_b_mdpt_dftest_runner.subprocess_executor import SubprocessExecutor

        store = LocalArtifactStore(base_path=artifact_root)
        executor = SubprocessExecutor(artifact_store=store, timeout_seconds=30)

        manifest = PackManifest(
            pack_id="prints_env",
            diagnosis="Test",
            region="US",
            coding="SNOMED-CT",
            pack_version="sha256:abc",
            entrypoint="data_eval_test.py",
            expected_outputs=["test_results_*.json"],
        )

        data_df, measurement_df, drug_df = sample_dataframes

        # Set sentinel values in parent environment
        with patch.dict(os.environ, {
            "GOOGLE_API_KEY": "sentinel_google_key",
            "AZURE_API_KEY_4o": "sentinel_azure_key",
        }):
            result = executor.execute(
                pack_path=pack_prints_env,
                packs_root=packs_root,
                manifest=manifest,
                data_df=data_df,
                measurement_df=measurement_df,
                drug_df=drug_df,
                artifact_root=str(artifact_root),
            )

        # Check stdout for ENV_CHECK output
        if result.stdout_artifact:
            stdout_path = result.stdout_artifact.replace("file://", "")
            if Path(stdout_path).exists():
                stdout_content = Path(stdout_path).read_text()
            else:
                stdout_path = artifact_root / "mdpt_stdout.log"
                stdout_content = stdout_path.read_text() if stdout_path.exists() else ""

            # Parse ENV_CHECK line
            for line in stdout_content.splitlines():
                if line.startswith("ENV_CHECK:"):
                    env_info = json.loads(line.replace("ENV_CHECK:", ""))
                    # Secrets should be None (not leaked)
                    assert env_info.get("GOOGLE_API_KEY") is None, "GOOGLE_API_KEY leaked"
                    assert env_info.get("AZURE_API_KEY_4o") is None, "AZURE_API_KEY_4o leaked"


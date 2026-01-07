"""Subprocess executor for isolated DFtest execution.

Runs MDPT pack scripts in isolated temp workdir via subprocess.
"""

from __future__ import annotations

import glob
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import pandas as pd

if TYPE_CHECKING:
    from src.artifact_store_adapter.store import LocalArtifactStore
    from src.lane_b_mdpt_dftest_runner.pack_validator import PackManifest


@dataclass(frozen=True)
class ExecutionResult:
    """Result from subprocess execution."""

    status: Literal["SUCCESS", "ERROR", "TIMEOUT"]
    output_paths: list[str] = field(default_factory=list)
    error_message: str | None = None
    stdout_artifact: str | None = None
    stderr_artifact: str | None = None


class SubprocessExecutor:
    """Executes MDPT packs in isolated subprocess with temp workdir.

    Key guarantees:
    - Pack source files are never modified
    - Environment is minimal (secrets not leaked)
    - stdout/stderr always persisted as artifacts
    - Timeout enforced
    """

    # Minimal environment whitelist
    ALLOWED_ENV_KEYS = frozenset([
        "PATH",
        "PYTHONPATH",
        "HOME",
        "USER",
        "LANG",
        "LC_ALL",
        "TMPDIR",
        "TMP",
        "TEMP",
    ])

    def __init__(
        self,
        artifact_store: "LocalArtifactStore",
        timeout_seconds: int = 300,
    ) -> None:
        """Initialize the executor.

        Args:
            artifact_store: Store for persisting stdout/stderr/outputs
            timeout_seconds: Maximum execution time (default 5 minutes)
        """
        self._store = artifact_store
        self._timeout = timeout_seconds

    def execute(
        self,
        pack_path: Path,
        packs_root: Path,
        manifest: "PackManifest",
        data_df: pd.DataFrame,
        measurement_df: pd.DataFrame,
        drug_df: pd.DataFrame,
        artifact_root: str,
    ) -> ExecutionResult:
        """Execute a pack in isolated subprocess.

        Args:
            pack_path: Path to pack directory
            packs_root: Root directory for all packs (for traversal check)
            manifest: Validated pack manifest
            data_df: Patient/demographics data
            measurement_df: Measurements/observations data
            drug_df: Medications data
            artifact_root: Root path for output artifacts

        Returns:
            ExecutionResult with status and artifact paths

        Raises:
            ValueError: If path traversal detected
        """
        # 1. Check path traversal
        self._check_path_traversal(pack_path, packs_root)

        # 2. Create temp workdir
        workdir = tempfile.mkdtemp(prefix="mdpt_exec_")
        workdir_path = Path(workdir)

        stdout_artifact: str | None = None
        stderr_artifact: str | None = None

        try:
            # 3. Copy pack files to workdir
            self._copy_pack_files(pack_path, workdir_path)

            # 4. Write dataframes as CSVs with deterministic column order
            self._write_dataframes(workdir_path, data_df, measurement_df, drug_df)

            # 5. Generate runner script
            runner_script = self._generate_runner_script(manifest.entrypoint)

            # 6. Build minimal environment
            env = self._build_minimal_env()

            # 7. Execute subprocess
            try:
                result = subprocess.run(
                    [sys.executable, "-c", runner_script],
                    cwd=workdir_path,
                    capture_output=True,
                    timeout=self._timeout,
                    env=env,
                )
                timed_out = False
            except subprocess.TimeoutExpired:
                timed_out = True
                result = None

            # 8. Always persist stdout/stderr
            stdout_artifact, stderr_artifact = self._persist_logs(
                workdir_path, artifact_root, result, timed_out
            )

            # 9. Check for timeout
            if timed_out:
                return ExecutionResult(
                    status="TIMEOUT",
                    error_message="Pack execution timed out",
                    stdout_artifact=stdout_artifact,
                    stderr_artifact=stderr_artifact,
                )

            # 10. Check exit code
            if result is not None and result.returncode != 0:
                return ExecutionResult(
                    status="ERROR",
                    error_message=f"Subprocess exited with code {result.returncode}",
                    stdout_artifact=stdout_artifact,
                    stderr_artifact=stderr_artifact,
                )

            # 11. Verify expected outputs exist
            output_paths = self._verify_and_collect_outputs(
                workdir_path, manifest.expected_outputs, artifact_root
            )

            if not output_paths:
                return ExecutionResult(
                    status="ERROR",
                    error_message="Missing expected output files",
                    stdout_artifact=stdout_artifact,
                    stderr_artifact=stderr_artifact,
                )

            return ExecutionResult(
                status="SUCCESS",
                output_paths=output_paths,
                stdout_artifact=stdout_artifact,
                stderr_artifact=stderr_artifact,
            )

        finally:
            # 12. Clean up workdir
            shutil.rmtree(workdir, ignore_errors=True)

    def _check_path_traversal(self, pack_path: Path, packs_root: Path) -> None:
        """Ensure pack_path is under packs_root."""
        try:
            resolved_pack = pack_path.resolve()
            resolved_root = packs_root.resolve()
            resolved_pack.relative_to(resolved_root)
        except ValueError as e:
            raise ValueError(
                f"Path traversal detected: {pack_path} is not under {packs_root}"
            ) from e

    def _copy_pack_files(self, pack_path: Path, workdir: Path) -> None:
        """Copy pack files to workdir (only .py files, no manifest)."""
        for f in pack_path.iterdir():
            if f.is_file() and f.suffix == ".py":
                shutil.copy(f, workdir / f.name)

    def _write_dataframes(
        self,
        workdir: Path,
        data_df: pd.DataFrame,
        measurement_df: pd.DataFrame,
        drug_df: pd.DataFrame,
    ) -> None:
        """Write dataframes as CSVs with deterministic column order."""
        # Sort columns for determinism
        data_df = data_df.reindex(sorted(data_df.columns), axis=1)
        measurement_df = measurement_df.reindex(sorted(measurement_df.columns), axis=1)
        drug_df = drug_df.reindex(sorted(drug_df.columns), axis=1)

        data_df.to_csv(workdir / "data.csv", index=False)
        measurement_df.to_csv(workdir / "measurements.csv", index=False)
        drug_df.to_csv(workdir / "drugs.csv", index=False)

    def _generate_runner_script(self, entrypoint: str) -> str:
        """Generate a minimal runner script that imports and calls data_eval."""
        # Extract module name from entrypoint filename
        module_name = entrypoint.replace(".py", "")

        return f'''
import sys
import pandas as pd

# Load data
data_df = pd.read_csv("data.csv")
measurement_df = pd.read_csv("measurements.csv")
drug_df = pd.read_csv("drugs.csv")

# Import and run data_eval
from {module_name} import data_eval
data_eval(data_df, measurement_df, drug_df)
'''

    def _build_minimal_env(self) -> dict[str, str]:
        """Build minimal environment for subprocess."""
        import os

        env = {}
        for key in self.ALLOWED_ENV_KEYS:
            value = os.environ.get(key)
            if value:
                env[key] = value
        return env

    def _persist_logs(
        self,
        workdir: Path,
        artifact_root: str,
        result: subprocess.CompletedProcess | None,  # type: ignore[type-arg]
        timed_out: bool,
    ) -> tuple[str | None, str | None]:
        """Persist stdout/stderr to artifact store."""
        stdout_uri: str | None = None
        stderr_uri: str | None = None

        # Get stdout/stderr content
        if result is not None:
            stdout_content = result.stdout.decode("utf-8", errors="replace")
            stderr_content = result.stderr.decode("utf-8", errors="replace")
        elif timed_out:
            stdout_content = "[Process timed out]"
            stderr_content = "[Process timed out]"
        else:
            stdout_content = ""
            stderr_content = ""

        # Write to artifact store
        try:
            stdout_path = f"{artifact_root}/mdpt_stdout.log"
            self._store.put_text(stdout_path, stdout_content)
            stdout_uri = f"file://{stdout_path}"
        except Exception:
            pass

        try:
            stderr_path = f"{artifact_root}/mdpt_stderr.log"
            self._store.put_text(stderr_path, stderr_content)
            stderr_uri = f"file://{stderr_path}"
        except Exception:
            pass

        return stdout_uri, stderr_uri

    def _verify_and_collect_outputs(
        self,
        workdir: Path,
        expected_patterns: list[str],
        artifact_root: str,
    ) -> list[str]:
        """Verify expected outputs exist and copy to artifact root."""
        output_uris: list[str] = []

        for pattern in expected_patterns:
            matches = glob.glob(str(workdir / pattern))
            if not matches:
                return []  # Missing expected outputs

            for match_path in matches:
                match_file = Path(match_path)
                if match_file.is_file():
                    # Copy to artifact root
                    dest_path = f"{artifact_root}/{match_file.name}"
                    content = match_file.read_text()
                    self._store.put_text(dest_path, content)
                    output_uris.append(f"file://{dest_path}")

        return output_uris


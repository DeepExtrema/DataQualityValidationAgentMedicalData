"""Generated pack executor with workdir staging and patching.

This module handles execution of MDPT in generated_pack mode with proper isolation.
"""

from __future__ import annotations

import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.artifact_store_adapter.store import LocalArtifactStore


@dataclass(frozen=True)
class GeneratedPackResult:
    """Result from generated pack execution."""

    status: str  # "SUCCESS", "ERROR", "PREFLIGHT_FAILED"
    error_message: str | None = None
    preflight_stdout: str | None = None
    preflight_stderr: str | None = None
    preflight_error: dict[str, str] | None = None
    mdpt_stdout: str | None = None
    mdpt_stderr: str | None = None
    workdir: Path | None = None


class GeneratedPackExecutor:
    """Executes MDPT in generated_pack mode with staging and patching.

    Key responsibilities:
    - Create isolated workdir
    - Stage minimal MDPT scripts
    - Apply patches to remove dead imports
    - Run preflight import check
    - Execute MDPT script if preflight passes
    - Persist all logs and artifacts
    """

    # Environment variables that should be passed through to MDPT subprocess
    # Note: Additional vars matching allowed prefixes are also passed (see _build_env)
    MDPT_ENV_VARS = frozenset([
        # OpenAI / Azure OpenAI
        "OPENAI_API_KEY",
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_DEPLOYMENT",
        "AZURE_API_KEY_4o",
        "AZURE_ENDPOINT_4o",
        # Google Search
        "GOOGLE_API_KEY",
        "GOOGLE_SEARCH_ENGINE_ID",
        # System vars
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

    # Prefixes for environment variables that should be passed through
    ENV_PREFIXES = frozenset([
        "OPENAI_",
        "AZURE_",
        "AZURE_OPENAI_",
        "GOOGLE_",
        "BING_",
        "SERP_",
        "ANTHROPIC_",
    ])

    # Proxy environment variables (case-insensitive matching)
    PROXY_ENV_VARS = frozenset([
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "NO_PROXY",
        "http_proxy",
        "https_proxy",
        "no_proxy",
    ])

    def __init__(
        self,
        mdpt_repo_path: Path,
        artifact_store: "LocalArtifactStore",
        timeout_seconds: int = 600,
    ) -> None:
        """Initialize the executor.

        Args:
            mdpt_repo_path: Path to mdpt-main repository
            artifact_store: Store for persisting artifacts
            timeout_seconds: Maximum execution time
        """
        self._mdpt_repo = mdpt_repo_path
        self._store = artifact_store
        self._timeout = timeout_seconds

    def execute(
        self,
        data_df: "pd.DataFrame",  # type: ignore[name-defined]
        measurement_df: "pd.DataFrame",  # type: ignore[name-defined]
        drug_df: "pd.DataFrame",  # type: ignore[name-defined]
        artifact_root: str,
    ) -> GeneratedPackResult:
        """Execute generated pack workflow.

        Args:
            data_df: Patient demographics DataFrame
            measurement_df: Measurements DataFrame
            drug_df: Drugs DataFrame
            artifact_root: Root directory for artifacts

        Returns:
            GeneratedPackResult with status and artifacts
        """
        import pandas as pd

        # DEBUG: Create marker to verify execute() is being called
        self._store.put_text(f"{artifact_root}/DEBUG_execute_called.txt", "execute() was called")

        # Create temp workdir
        workdir = Path(tempfile.mkdtemp(prefix="mdpt_workdir_"))

        try:
            # Stage files
            self._stage_mdpt_scripts(workdir)

            # Create MDPT directory structure
            self._create_mdpt_directories(workdir)

            # Write dataframes as CSVs
            self._write_dataframes(workdir, data_df, measurement_df, drug_df)

            # Create disease definition files
            self._create_disease_definition(workdir)

            # Apply patches (may raise RuntimeError if compile check fails)
            try:
                self._apply_patches(workdir)
            except RuntimeError as e:
                # Compile error detected - persist artifacts and return error
                compile_error_path = workdir / "evaluate_data_compile_error.txt"
                if compile_error_path.exists():
                    error_content = compile_error_path.read_text()
                    self._store.put_text(f"{artifact_root}/evaluate_data_compile_error.txt", error_content)
                return GeneratedPackResult(
                    status="ERROR",
                    error_message=f"Patching failed: {e}",
                    workdir=workdir,
                )

            # Run preflight import check
            preflight_result = self._run_preflight_check(workdir, artifact_root)

            if preflight_result.status != "SUCCESS":
                return preflight_result

            # Preflight passed, now run MDPT
            mdpt_result = self._run_mdpt_script(workdir, artifact_root)

            return mdpt_result

        finally:
            # Keep workdir for debugging if there was an error
            # In production, you might want to clean this up conditionally
            pass

    def _stage_mdpt_scripts(self, workdir: Path) -> None:
        """Copy necessary MDPT scripts to workdir.

        Args:
            workdir: Temporary work directory
        """
        scripts_to_copy = [
            "evaluate_data.py",
            "get_theoretical_vals.py",
            "ask_gpt.py",
            "query_google.py",
            "connect_openAI.py",
            "create_latex.py",
            "write_validated_tests.py",
            "extraction_functions.py",
            "vector_query.py",
            "validate_test_suggestions.py",
            "free_range_testing.py",
            "create_additional_insights.py",
            "create_test_running_script.py",
        ]

        for script in scripts_to_copy:
            src = self._mdpt_repo / script
            if src.exists():
                shutil.copy(src, workdir / script)

    def _create_mdpt_directories(self, workdir: Path) -> None:
        """Create directory structure expected by MDPT.

        Args:
            workdir: Temporary work directory
        """
        # Create definitions_and_dictionaries folder
        defs_dir = workdir / "definitions_and_dictionaries"
        defs_dir.mkdir(exist_ok=True)

        # Copy dictionary CSV from mdpt-main if it exists
        dict_source = self._mdpt_repo / "definitions_and_dictionaries" / "synthea_columns minimized.csv"
        if dict_source.exists():
            shutil.copy(dict_source, defs_dir / "synthea_columns minimized.csv")

        # Create results folder (will be created later by evaluate_data, but create it now)
        results_dir = workdir / "results_for_paper2"
        results_dir.mkdir(exist_ok=True)

    def _write_dataframes(
        self,
        workdir: Path,
        data_df: "pd.DataFrame",  # type: ignore[name-defined]
        measurement_df: "pd.DataFrame",  # type: ignore[name-defined]
        drug_df: "pd.DataFrame",  # type: ignore[name-defined]
    ) -> None:
        """Write dataframes as CSVs in the workdir.

        Args:
            workdir: Temporary work directory
            data_df: Patient demographics DataFrame
            measurement_df: Measurements DataFrame
            drug_df: Drugs DataFrame
        """
        import pandas as pd

        # Write dataframes as CSVs
        data_df.to_csv(workdir / "data.csv", index=False)
        measurement_df.to_csv(workdir / "measurements.csv", index=False)
        drug_df.to_csv(workdir / "drugs.csv", index=False)

    def _create_disease_definition(self, workdir: Path) -> None:
        """Create disease definition JSON file.

        Args:
            workdir: Temporary work directory
        """
        defs_dir = workdir / "definitions_and_dictionaries"

        # Create a generic disease definition for the dataset
        disease_def = {
            "population": {
                "diagnosis": "General",
                "region": "Synthetic"
            },
            "data": {
                "coding": "SNOMED-CT",
                "drug": "RxNorm",
                "procedure": "SNOMED-CT",
                "lab": "LOINC",
                "data_structure": "synthea_columns minimized.csv"
            }
        }

        # Write definition file
        def_path = defs_dir / "disease_definition_generated.json"
        with open(def_path, "w") as f:
            json.dump(disease_def, f, indent=4)

    def _apply_patches(self, workdir: Path) -> None:
        """Apply patches to staged files to remove dead imports and use generated config.

        Uses line-anchored regex to match only complete import lines, preventing
        corruption of valid imports that contain these strings as substrings.

        Patch C: Remove dead imports from evaluate_data.py:
        - from write_tests import write_tests
        - import write_tests (standalone only)
        - from validate_tests import validate_tests
        - import validate_tests (standalone only)

        Patch D: Change definition file to use generated one

        Args:
            workdir: Temporary work directory

        Raises:
            RuntimeError: If patched file has syntax errors (compile check fails)
        """
        evaluate_data_path = workdir / "evaluate_data.py"

        if not evaluate_data_path.exists():
            return

        content = evaluate_data_path.read_text()

        # Remove dead imports using line-anchored regex (not substring replacement)
        # This prevents corrupting valid imports like:
        #   from write_validated_tests import write_tests as write_validated_tests
        patches_applied = 0

        # Match: from write_tests import write_tests
        pattern1 = r'^(\s*)from\s+write_tests\s+import\s+write_tests\s*(?:#.*)?$'
        replacement1 = r'\1# from write_tests import write_tests  # REMOVED: module missing, unused'
        if re.search(pattern1, content, re.MULTILINE):
            content = re.sub(pattern1, replacement1, content, flags=re.MULTILINE)
            patches_applied += 1

        # Match: import write_tests (standalone, not part of "from X import Y")
        pattern2 = r'^(\s*)import\s+write_tests\s*(?:#.*)?$'
        replacement2 = r'\1# import write_tests  # REMOVED: module missing, unused'
        if re.search(pattern2, content, re.MULTILINE):
            content = re.sub(pattern2, replacement2, content, flags=re.MULTILINE)
            patches_applied += 1

        # Match: from validate_tests import validate_tests
        pattern3 = r'^(\s*)from\s+validate_tests\s+import\s+validate_tests\s*(?:#.*)?$'
        replacement3 = r'\1# from validate_tests import validate_tests  # REMOVED: module missing, unused'
        if re.search(pattern3, content, re.MULTILINE):
            content = re.sub(pattern3, replacement3, content, flags=re.MULTILINE)
            patches_applied += 1

        # Match: import validate_tests (standalone, not part of "from X import Y")
        pattern4 = r'^(\s*)import\s+validate_tests\s*(?:#.*)?$'
        replacement4 = r'\1# import validate_tests  # REMOVED: module missing, unused'
        if re.search(pattern4, content, re.MULTILINE):
            content = re.sub(pattern4, replacement4, content, flags=re.MULTILINE)
            patches_applied += 1

        # Defensive cleanup: Fix corrupted pattern if it somehow appears
        # Pattern: from write_validated_tests  # import write_tests ...
        bad_pattern = r'^(\s*)from\s+write_validated_tests\s+#\s*import\s+write_tests.*$'
        content = re.sub(
            bad_pattern,
            r'\1from write_validated_tests import write_tests as write_validated_tests  # PATCHED: repaired corrupted import',
            content,
            flags=re.MULTILINE,
        )

        # Patch the definition file path to use our generated one
        # Note: evaluate_data.py changes to definitions_and_dictionaries directory first,
        # so the path should be relative to that directory
        content = content.replace(
            'definition_file = json.load(open("disease_definition_path_mimic.json"))',
            'definition_file = json.load(open("disease_definition_generated.json"))'
        )

        # Write patched version
        patched_path = workdir / "evaluate_data_patched.py"
        patched_path.write_text(content)

        # Compile check: Verify the patched file is syntactically valid
        try:
            py_compile.compile(str(patched_path), doraise=True)
        except py_compile.PyCompileError as e:
            error_msg = f"SyntaxError in evaluate_data_patched.py:\n{str(e)}\n\n"
            error_msg += f"File path: {patched_path}\n"
            # Write error to a file for debugging (will be persisted as artifact)
            compile_error_path = workdir / "evaluate_data_compile_error.txt"
            compile_error_path.write_text(error_msg)
            raise RuntimeError(f"Patched file has syntax error: {e}") from e

    def _run_preflight_check(
        self,
        workdir: Path,
        artifact_root: str,
    ) -> GeneratedPackResult:
        """Run preflight import check to verify dependencies.

        Args:
            workdir: Temporary work directory
            artifact_root: Root directory for artifacts

        Returns:
            GeneratedPackResult indicating success or failure
        """
        # Construct PYTHONPATH: /app/mdpt-main:/tmp/workdir:/app/src
        pythonpath = f"{self._mdpt_repo}:{workdir}:/app/src"

        # Build environment
        env = self._build_env(pythonpath, workdir)

        # Preflight script: try to import create_latex
        preflight_script = """
import sys
import json
import traceback

try:
    from create_latex import create_latex
    print("Preflight import check PASSED")
    sys.exit(0)
except Exception as e:
    error_info = {
        "error_type": type(e).__name__,
        "error_message": str(e),
        "traceback": traceback.format_exc(),
        "pythonpath": sys.path,
    }
    print(json.dumps(error_info), file=sys.stderr)
    sys.exit(1)
"""

        try:
            result = subprocess.run(
                [sys.executable, "-c", preflight_script],
                cwd=workdir,
                capture_output=True,
                timeout=30,
                env=env,
            )

            stdout = result.stdout.decode("utf-8", errors="replace")
            stderr = result.stderr.decode("utf-8", errors="replace")

            # Persist preflight logs
            self._store.put_text(f"{artifact_root}/preflight_import_check_stdout.log", stdout)
            self._store.put_text(f"{artifact_root}/preflight_import_check_stderr.log", stderr)

            if result.returncode != 0:
                # Parse error info from stderr
                error_info = None
                try:
                    error_info = json.loads(stderr)
                    self._store.put_text(
                        f"{artifact_root}/preflight_import_error.json",
                        json.dumps(error_info, indent=2),
                    )
                except json.JSONDecodeError:
                    pass

                return GeneratedPackResult(
                    status="PREFLIGHT_FAILED",
                    error_message="Preflight import check failed - see preflight_import_error.json",
                    preflight_stdout=stdout,
                    preflight_stderr=stderr,
                    preflight_error=error_info,
                    workdir=workdir,
                )

            return GeneratedPackResult(
                status="SUCCESS",
                preflight_stdout=stdout,
                preflight_stderr=stderr,
                workdir=workdir,
            )

        except subprocess.TimeoutExpired:
            return GeneratedPackResult(
                status="PREFLIGHT_FAILED",
                error_message="Preflight import check timed out",
                workdir=workdir,
            )

    def _run_mdpt_script(
        self,
        workdir: Path,
        artifact_root: str,
    ) -> GeneratedPackResult:
        """Run the patched MDPT script.

        Args:
            workdir: Temporary work directory
            artifact_root: Root directory for artifacts

        Returns:
            GeneratedPackResult with execution status
        """
        pythonpath = f"{self._mdpt_repo}:{workdir}:/app/src"
        env = self._build_env(pythonpath, workdir)

        # Run evaluate_data_patched.py
        script_path = workdir / "evaluate_data_patched.py"

        if not script_path.exists():
            return GeneratedPackResult(
                status="ERROR",
                error_message="evaluate_data_patched.py not found",
                workdir=workdir,
            )

        try:
            result = subprocess.run(
                [sys.executable, str(script_path)],
                cwd=workdir,
                capture_output=True,
                timeout=self._timeout,
                env=env,
            )

            stdout = result.stdout.decode("utf-8", errors="replace")
            stderr = result.stderr.decode("utf-8", errors="replace")

            # Persist MDPT logs
            self._store.put_text(f"{artifact_root}/mdpt_stdout.log", stdout)
            self._store.put_text(f"{artifact_root}/mdpt_stderr.log", stderr)

            if result.returncode != 0:
                return GeneratedPackResult(
                    status="ERROR",
                    error_message=f"MDPT script exited with code {result.returncode}",
                    mdpt_stdout=stdout,
                    mdpt_stderr=stderr,
                    workdir=workdir,
                )

            return GeneratedPackResult(
                status="SUCCESS",
                mdpt_stdout=stdout,
                mdpt_stderr=stderr,
                workdir=workdir,
            )

        except subprocess.TimeoutExpired:
            return GeneratedPackResult(
                status="ERROR",
                error_message="MDPT script timed out",
                workdir=workdir,
            )

    def _build_env(self, pythonpath: str, workdir: Path) -> dict[str, str]:
        """Build environment for subprocess.

        Passes through explicit env vars, prefix-matched vars (OpenAI_, AZURE_, etc.),
        and proxy vars. Logs which keys are present (without values).

        Args:
            pythonpath: PYTHONPATH value
            workdir: Working directory

        Returns:
            Environment dict
        """
        env = {}

        # Copy explicit environment variables
        for key in self.MDPT_ENV_VARS:
            value = os.environ.get(key)
            if value:
                env[key] = value

        # Copy prefix-matched environment variables
        prefix_matched_keys = []
        for key, value in os.environ.items():
            if value and key not in env:  # Don't duplicate explicit vars
                # Check if key matches any allowed prefix
                for prefix in self.ENV_PREFIXES:
                    if key.startswith(prefix):
                        env[key] = value
                        prefix_matched_keys.append(key)
                        break

        # Copy proxy environment variables
        proxy_keys = []
        for key in self.PROXY_ENV_VARS:
            value = os.environ.get(key)
            if value and key not in env:
                env[key] = value
                proxy_keys.append(key)

        # Log which env vars are being passed (keys only, no values)
        all_keys = sorted(env.keys())
        if all_keys:
            print(f"MDPT subprocess env vars: {len(all_keys)} total")
            if prefix_matched_keys:
                print(f"  Prefix-matched ({len(prefix_matched_keys)}): {sorted(prefix_matched_keys)}")
            if proxy_keys:
                print(f"  Proxy vars ({len(proxy_keys)}): {sorted(proxy_keys)}")

        # Set PYTHONPATH (override any existing)
        env["PYTHONPATH"] = pythonpath

        # Set working directory vars
        env["PWD"] = str(workdir)

        return env

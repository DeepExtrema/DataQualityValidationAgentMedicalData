"""Generated pack executor with workdir staging and patching.

This module handles execution of MDPT in generated_pack mode with proper isolation.
"""

from __future__ import annotations

import json
import os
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
    MDPT_ENV_VARS = frozenset([
        # OpenAI / Azure OpenAI
        "OPENAI_API_KEY",
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_DEPLOYMENT",
        "AZURE_API_KEY_4o",
        "AZURE_ENDPOINT_4o",
        "AZURE_DEPLOYMENT_NAME_4o",
        "AZURE_ENDPOINT_EMBEDDING",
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

            # Apply patches
            self._apply_patches(workdir)

            # Validate patched file has valid Python syntax
            patched_path = workdir / "evaluate_data_patched.py"
            if patched_path.exists():
                compile_result = subprocess.run(
                    [sys.executable, "-m", "py_compile", str(patched_path)],
                    cwd=workdir,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )

                if compile_result.returncode != 0:
                    # Save compilation errors
                    self._store.put_text(
                        f"{artifact_root}/evaluate_data_compile_stderr.log",
                        compile_result.stderr
                    )
                    self._store.put_text(
                        f"{artifact_root}/evaluate_data_compile_stdout.log",
                        compile_result.stdout
                    )

                    return GeneratedPackResult(
                        status="ERROR",
                        error_message="Patched MDPT script failed to compile (SyntaxError). See evaluate_data_compile_stderr.log",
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

        Patch C: Remove dead imports from evaluate_data.py:
        - from write_tests import write_tests
        - import write_tests
        - from validate_tests import validate_tests
        - import validate_tests

        Patch D: Change definition file to use generated one

        Args:
            workdir: Temporary work directory
        """
        evaluate_data_path = workdir / "evaluate_data.py"

        if not evaluate_data_path.exists():
            return

        content = evaluate_data_path.read_text()
        original_content = content

        # Remove dead imports using regex (matches full lines only to avoid partial replacements)
        # These modules don't exist: write_tests, validate_tests
        # We must NOT touch: write_validated_tests, validate_test_suggestions
        patches = [
            # Match: "from write_tests import write_tests" at start of line (NOT write_validated_tests)
            (r'^\s*from\s+write_tests\s+import\s+write_tests\s*$',
             '# from write_tests import write_tests  # REMOVED: module does not exist'),

            # Match: "import write_tests" at start of line
            (r'^\s*import\s+write_tests\s*$',
             '# import write_tests  # REMOVED: module does not exist'),

            # Match: "from validate_tests import validate_tests" at start of line (NOT validate_test_suggestions)
            (r'^\s*from\s+validate_tests\s+import\s+validate_tests\s*$',
             '# from validate_tests import validate_tests  # REMOVED: module does not exist'),

            # Match: "import validate_tests" at start of line
            (r'^\s*import\s+validate_tests\s*$',
             '# import validate_tests  # REMOVED: module does not exist'),
        ]

        patches_applied = 0
        for pattern, replacement in patches:
            new_content, count = re.subn(pattern, replacement, content, flags=re.MULTILINE)
            if count > 0:
                content = new_content
                patches_applied += count

        # Note: We expect 2 patches (write_tests and validate_tests imports)
        # If this changes, mdpt-main was updated
        if patches_applied != 2:
            # Log warning but continue - don't fail hard
            print(f"WARNING: Expected 2 patches but applied {patches_applied}")

        # Patch the definition file path to use our generated one
        content = content.replace(
            'definition_file = json.load(open("disease_definition_path_mimic.json"))',
            'definition_file = json.load(open("disease_definition_generated.json"))'
        )

        # Patch model names to use environment variables with fallback defaults
        # This allows users to specify their Azure deployment name
        # Replace: model = "gpt-4o-3" with model = os.environ.get("AZURE_DEPLOYMENT_NAME_4o", "gpt-4o")
        model_patches = [
            (r'model\s*=\s*["\']gpt-4o-3["\']',
             'model = os.environ.get("AZURE_DEPLOYMENT_NAME_4o", "gpt-4o")'),
            (r'model\s*=\s*["\']gpt-4o-2["\']',
             'model = os.environ.get("AZURE_DEPLOYMENT_NAME_4o", "gpt-4o")'),
            (r'model\s*=\s*["\']gpt-4o["\'](?!\s*#)',
             'model = os.environ.get("AZURE_DEPLOYMENT_NAME_4o", "gpt-4o")'),
        ]

        for pattern, replacement in model_patches:
            content = re.sub(pattern, replacement, content)

        # Write patched version
        patched_path = workdir / "evaluate_data_patched.py"
        patched_path.write_text(content)

        # Patch create_test_running_script.py for pandas compatibility
        create_test_script_path = workdir / "create_test_running_script.py"
        if create_test_script_path.exists():
            script_content = create_test_script_path.read_text()

            # Patch: wrap pd.set_option("future.no_silent_downcasting", True) in try/except
            # This option doesn't exist in pandas <2.3, so we need to handle OptionError
            # Match with flexible whitespace, quotes, and optional comments
            pattern = r'^(\s*)pd\.set_option\(\s*["\']future\.no_silent_downcasting["\']\s*,\s*True\s*\)\s*(?:#.*)?$'

            def replacement_func(match):
                indent = match.group(1)
                return (
                    f'{indent}try:\n'
                    f'{indent}    pd.set_option("future.no_silent_downcasting", True)\n'
                    f'{indent}except Exception as e:\n'
                    f'{indent}    # pandas versions without this option raise OptionError\n'
                    f'{indent}    if e.__class__.__name__ == "OptionError":\n'
                    f'{indent}        pass\n'
                    f'{indent}    else:\n'
                    f'{indent}        raise'
                )

            script_content, pandas_patch_count = re.subn(
                pattern, replacement_func, script_content, flags=re.MULTILINE
            )

            if pandas_patch_count > 0:
                create_test_script_path.write_text(script_content)
                print(f"INFO: Patched pandas compatibility in create_test_running_script.py ({pandas_patch_count} replacements)")

                # Compile check to ensure patch didn't break syntax
                try:
                    import py_compile
                    py_compile.compile(str(create_test_script_path), doraise=True)
                except SyntaxError as e:
                    print(f"ERROR: Patched create_test_running_script.py has SyntaxError: {e}")
                    raise
            else:
                print(f"WARNING: pandas compatibility patch not applied to create_test_running_script.py (pattern didn't match)")

        # Patch write_validated_tests.py for pandas compatibility
        write_validated_tests_path = workdir / "write_validated_tests.py"
        if write_validated_tests_path.exists():
            script_content = write_validated_tests_path.read_text()

            # Patch: wrap pd.set_option("future.no_silent_downcasting", True) in try/except
            # This option doesn't exist in pandas <2.3, so we need to handle OptionError
            # Match with flexible whitespace, quotes, and optional comments
            pattern = r'^(\s*)pd\.set_option\(\s*["\']future\.no_silent_downcasting["\']\s*,\s*True\s*\)\s*(?:#.*)?$'

            def replacement_func(match):
                indent = match.group(1)
                return (
                    f'{indent}try:\n'
                    f'{indent}    pd.set_option("future.no_silent_downcasting", True)\n'
                    f'{indent}except Exception as e:\n'
                    f'{indent}    # pandas versions without this option raise OptionError\n'
                    f'{indent}    if e.__class__.__name__ == "OptionError":\n'
                    f'{indent}        pass\n'
                    f'{indent}    else:\n'
                    f'{indent}        raise'
                )

            script_content, pandas_patch_count = re.subn(
                pattern, replacement_func, script_content, flags=re.MULTILINE
            )

            if pandas_patch_count > 0:
                write_validated_tests_path.write_text(script_content)
                print(f"INFO: Patched pandas compatibility in write_validated_tests.py ({pandas_patch_count} replacements)")

                # Compile check to ensure patch didn't break syntax
                try:
                    import py_compile
                    py_compile.compile(str(write_validated_tests_path), doraise=True)
                except SyntaxError as e:
                    print(f"ERROR: Patched write_validated_tests.py has SyntaxError: {e}")
                    raise
            else:
                print(f"WARNING: pandas compatibility patch not applied to write_validated_tests.py (pattern didn't match)")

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

        # Preflight script: try to import critical MDPT modules
        # This catches import-time errors before we run the full script
        preflight_script = """
import sys
import json
import traceback

try:
    # Test imports that will be used by evaluate_data_patched.py
    from create_latex import create_latex
    import create_test_running_script
    from write_validated_tests import write_tests as write_validated_tests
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

        Args:
            pythonpath: PYTHONPATH value
            workdir: Working directory

        Returns:
            Environment dict
        """
        env = {}

        # Copy allowed environment variables
        for key in self.MDPT_ENV_VARS:
            value = os.environ.get(key)
            if value:
                env[key] = value

        # Set PYTHONPATH
        env["PYTHONPATH"] = pythonpath

        # Set working directory vars
        env["PWD"] = str(workdir)

        return env

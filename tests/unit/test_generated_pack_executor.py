"""Tests for GeneratedPackExecutor patching logic.

Regression tests to ensure patching logic correctly handles dead imports
without corrupting valid imports.
"""

from __future__ import annotations

import py_compile
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.lane_b_mdpt_dftest_runner.generated_pack_executor import GeneratedPackExecutor


@pytest.fixture
def mock_artifact_store() -> MagicMock:
    """Create a mock artifact store."""
    store = MagicMock()
    store.put_text = MagicMock()
    return store


@pytest.fixture
def tmp_mdpt_repo(tmp_path: Path) -> Path:
    """Create a temporary mdpt-main repository structure."""
    mdpt_repo = tmp_path / "mdpt-main"
    mdpt_repo.mkdir()
    return mdpt_repo


@pytest.fixture
def executor(tmp_mdpt_repo: Path, mock_artifact_store: MagicMock) -> GeneratedPackExecutor:
    """Create a GeneratedPackExecutor instance."""
    return GeneratedPackExecutor(
        mdpt_repo_path=tmp_mdpt_repo,
        artifact_store=mock_artifact_store,
        timeout_seconds=30,
    )


class TestPatchDeadImports:
    """Tests for patching dead imports."""

    def test_patch_removes_dead_import_write_tests(
        self, executor: GeneratedPackExecutor, tmp_path: Path
    ) -> None:
        """Verify 'from write_tests import write_tests' gets commented out."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()

        # Create evaluate_data.py with dead import
        evaluate_data = workdir / "evaluate_data.py"
        evaluate_data.write_text("from write_tests import write_tests\n")

        executor._apply_patches(workdir)

        # Check patched file
        patched = workdir / "evaluate_data_patched.py"
        assert patched.exists()
        content = patched.read_text()

        # Should be commented out
        assert "# from write_tests import write_tests" in content
        assert "REMOVED: module missing, unused" in content
        assert "from write_tests import write_tests\n" not in content

    def test_patch_removes_dead_import_validate_tests(
        self, executor: GeneratedPackExecutor, tmp_path: Path
    ) -> None:
        """Verify 'from validate_tests import validate_tests' gets commented out."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()

        # Create evaluate_data.py with dead import
        evaluate_data = workdir / "evaluate_data.py"
        evaluate_data.write_text("from validate_tests import validate_tests\n")

        executor._apply_patches(workdir)

        # Check patched file
        patched = workdir / "evaluate_data_patched.py"
        assert patched.exists()
        content = patched.read_text()

        # Should be commented out
        assert "# from validate_tests import validate_tests" in content
        assert "REMOVED: module missing, unused" in content

    def test_patch_preserves_valid_import_write_validated_tests(
        self, executor: GeneratedPackExecutor, tmp_path: Path
    ) -> None:
        """Verify 'from write_validated_tests import write_tests as write_validated_tests' remains unchanged."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()

        # Create evaluate_data.py with valid import (the one that was being corrupted)
        evaluate_data = workdir / "evaluate_data.py"
        original_line = "from write_validated_tests  import write_tests as write_validated_tests\n"
        evaluate_data.write_text(original_line)

        executor._apply_patches(workdir)

        # Check patched file
        patched = workdir / "evaluate_data_patched.py"
        assert patched.exists()
        content = patched.read_text()

        # Should remain unchanged (not commented out, not corrupted)
        assert original_line.strip() in content or "from write_validated_tests  import write_tests as write_validated_tests" in content
        assert "# import write_tests" not in content or "from write_validated_tests  # import write_tests" not in content

    def test_patch_handles_standalone_import_write_tests(
        self, executor: GeneratedPackExecutor, tmp_path: Path
    ) -> None:
        """Verify standalone 'import write_tests' gets commented out."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()

        # Create evaluate_data.py with standalone import
        evaluate_data = workdir / "evaluate_data.py"
        evaluate_data.write_text("import write_tests\n")

        executor._apply_patches(workdir)

        # Check patched file
        patched = workdir / "evaluate_data_patched.py"
        assert patched.exists()
        content = patched.read_text()

        # Should be commented out
        assert "# import write_tests" in content
        assert "REMOVED: module missing, unused" in content
        assert "\nimport write_tests\n" not in content

    def test_patch_handles_standalone_import_validate_tests(
        self, executor: GeneratedPackExecutor, tmp_path: Path
    ) -> None:
        """Verify standalone 'import validate_tests' gets commented out."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()

        # Create evaluate_data.py with standalone import
        evaluate_data = workdir / "evaluate_data.py"
        evaluate_data.write_text("import validate_tests\n")

        executor._apply_patches(workdir)

        # Check patched file
        patched = workdir / "evaluate_data_patched.py"
        assert patched.exists()
        content = patched.read_text()

        # Should be commented out
        assert "# import validate_tests" in content
        assert "REMOVED: module missing, unused" in content

    def test_patch_preserves_whitespace(
        self, executor: GeneratedPackExecutor, tmp_path: Path
    ) -> None:
        """Verify leading/trailing whitespace is preserved."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()

        # Create evaluate_data.py with indented import
        evaluate_data = workdir / "evaluate_data.py"
        evaluate_data.write_text("    from write_tests import write_tests\n")

        executor._apply_patches(workdir)

        # Check patched file
        patched = workdir / "evaluate_data_patched.py"
        assert patched.exists()
        content = patched.read_text()

        # Should preserve leading whitespace
        assert "    # from write_tests import write_tests" in content

    def test_patch_handles_multiple_imports(
        self, executor: GeneratedPackExecutor, tmp_path: Path
    ) -> None:
        """Verify patching handles file with multiple imports correctly."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()

        # Create evaluate_data.py with mix of dead and valid imports
        content_lines = [
            "import os\n",
            "from write_tests import write_tests\n",  # Dead - should be commented
            "from validate_tests import validate_tests\n",  # Dead - should be commented
            "from write_validated_tests  import write_tests as write_validated_tests\n",  # Valid - should remain
            "import pandas as pd\n",
        ]
        evaluate_data = workdir / "evaluate_data.py"
        evaluate_data.write_text("".join(content_lines))

        executor._apply_patches(workdir)

        # Check patched file
        patched = workdir / "evaluate_data_patched.py"
        assert patched.exists()
        content = patched.read_text()

        # Dead imports should be commented
        assert "# from write_tests import write_tests" in content
        assert "# from validate_tests import validate_tests" in content

        # Valid import should remain unchanged
        assert "from write_validated_tests  import write_tests as write_validated_tests" in content
        assert "# import write_tests" not in content or "from write_validated_tests  # import write_tests" not in content

        # Other imports should remain
        assert "import os\n" in content
        assert "import pandas as pd\n" in content


class TestPatchCompileCheck:
    """Tests for compile check after patching."""

    def test_patched_file_compiles(
        self, executor: GeneratedPackExecutor, tmp_path: Path
    ) -> None:
        """Verify patched output compiles with py_compile."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()

        # Create evaluate_data.py with valid Python (but dead imports)
        evaluate_data = workdir / "evaluate_data.py"
        evaluate_data.write_text(
            "import os\n"
            "from write_tests import write_tests\n"
            "from validate_tests import validate_tests\n"
            "x = 1\n"
        )

        executor._apply_patches(workdir)

        # Check patched file compiles
        patched = workdir / "evaluate_data_patched.py"
        assert patched.exists()

        # Should compile without error
        py_compile.compile(str(patched), doraise=True)

    def test_patched_file_with_valid_import_compiles(
        self, executor: GeneratedPackExecutor, tmp_path: Path
    ) -> None:
        """Verify patched file with valid import compiles."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()

        # Create evaluate_data.py with the problematic valid import
        evaluate_data = workdir / "evaluate_data.py"
        evaluate_data.write_text(
            "from write_validated_tests  import write_tests as write_validated_tests\n"
            "x = 1\n"
        )

        executor._apply_patches(workdir)

        # Check patched file compiles
        patched = workdir / "evaluate_data_patched.py"
        assert patched.exists()

        # Should compile without error (no syntax error from corrupted import)
        py_compile.compile(str(patched), doraise=True)


class TestDefensiveCleanup:
    """Tests for defensive cleanup of corrupted patterns."""

    def test_defensive_cleanup_fixes_corrupted_line(
        self, executor: GeneratedPackExecutor, tmp_path: Path
    ) -> None:
        """Verify defensive cleanup regex repairs corrupted pattern."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()

        # Create evaluate_data.py with the corrupted pattern (simulating old buggy output)
        evaluate_data = workdir / "evaluate_data.py"
        corrupted_line = "from write_validated_tests  # import write_tests  # PATCHED: dead import as write_validated_tests\n"
        evaluate_data.write_text(corrupted_line)

        executor._apply_patches(workdir)

        # Check patched file
        patched = workdir / "evaluate_data_patched.py"
        assert patched.exists()
        content = patched.read_text()

        # Defensive cleanup should repair it
        assert "from write_validated_tests import write_tests as write_validated_tests" in content
        assert "from write_validated_tests  # import write_tests" not in content

        # Should compile
        py_compile.compile(str(patched), doraise=True)


class TestPatchDefinitionFile:
    """Tests for definition file path patching."""

    def test_patch_updates_definition_file_path(
        self, executor: GeneratedPackExecutor, tmp_path: Path
    ) -> None:
        """Verify definition file path gets updated."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()

        # Create evaluate_data.py with old definition file path
        evaluate_data = workdir / "evaluate_data.py"
        evaluate_data.write_text(
            'definition_file = json.load(open("disease_definition_path_mimic.json"))\n'
        )

        executor._apply_patches(workdir)

        # Check patched file
        patched = workdir / "evaluate_data_patched.py"
        assert patched.exists()
        content = patched.read_text()

        # Should use new path (relative to definitions_and_dictionaries directory after os.chdir)
        assert 'disease_definition_generated.json' in content
        assert "disease_definition_path_mimic.json" not in content

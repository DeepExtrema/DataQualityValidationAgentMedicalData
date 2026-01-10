#!/usr/bin/env python3
"""Simple test script for generated_pack mode.

This script tests the generated_pack implementation without requiring
full dataset or API keys - it just verifies the preflight check runs.
"""

import os
import sys
import tempfile
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.artifact_store_adapter.store import LocalArtifactStore
from src.lane_b_mdpt_dftest_runner.generated_pack_executor import GeneratedPackExecutor


def test_generated_pack_preflight():
    """Test that preflight import check runs and fails correctly without tiktoken."""

    print("=" * 60)
    print("Testing Generated Pack Executor - Preflight Check")
    print("=" * 60)

    # Get mdpt-main path (parent of scripts folder)
    mdpt_repo = Path(__file__).parent.parent / "mdpt-main"
    if not mdpt_repo.exists():
        print(f"ERROR: mdpt-main not found at {mdpt_repo}")
        return False

    print(f"✓ MDPT repo found at: {mdpt_repo}")

    # Create executor
    artifact_store = LocalArtifactStore()

    with tempfile.TemporaryDirectory() as tmpdir:
        artifact_root = tmpdir

        executor = GeneratedPackExecutor(
            mdpt_repo_path=mdpt_repo,
            artifact_store=artifact_store,
            timeout_seconds=30,
        )

        print(f"✓ Executor created")
        print(f"✓ Artifact root: {artifact_root}")

        # Run execution (should pass preflight if tiktoken is installed)
        print("\nRunning generated pack execution...")
        result = executor.execute(artifact_root=artifact_root)

        print(f"\nResult status: {result.status}")

        # Check for preflight artifacts
        preflight_stdout = Path(artifact_root) / "preflight_import_check_stdout.log"
        preflight_stderr = Path(artifact_root) / "preflight_import_check_stderr.log"

        if preflight_stdout.exists():
            print(f"✓ Preflight stdout log created")
            print(f"  Content: {preflight_stdout.read_text()[:200]}")
        else:
            print(f"✗ Preflight stdout log NOT created")

        if preflight_stderr.exists():
            print(f"✓ Preflight stderr log created")
            stderr_content = preflight_stderr.read_text()
            if stderr_content:
                print(f"  Content: {stderr_content[:500]}")
        else:
            print(f"✗ Preflight stderr log NOT created")

        # Check for error artifacts
        preflight_error = Path(artifact_root) / "preflight_import_error.json"
        if preflight_error.exists():
            print(f"✓ Preflight error JSON created (indicates import failure)")
            print(f"  Content: {preflight_error.read_text()[:500]}")

        print("\n" + "=" * 60)

        if result.status == "SUCCESS":
            print("✓ SUCCESS: Preflight passed - tiktoken is installed!")
            print("  (MDPT execution may still fail without proper inputs)")
            return True
        elif result.status == "PREFLIGHT_FAILED":
            print("✓ PREFLIGHT_FAILED: Import check failed as expected")
            print(f"  Error: {result.error_message}")
            # This is actually good - it means our error handling works
            return True
        elif result.status == "ERROR":
            print(f"✗ ERROR: {result.error_message}")
            return False
        else:
            print(f"✗ Unknown status: {result.status}")
            return False


if __name__ == "__main__":
    success = test_generated_pack_preflight()
    sys.exit(0 if success else 1)

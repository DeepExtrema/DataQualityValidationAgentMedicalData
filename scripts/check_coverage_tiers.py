#!/usr/bin/env python3
"""Enforce per-module coverage targets beyond global gate.

This script reads coverage.json (produced by pytest --cov-report=json)
and verifies that each module meets its tier-specific coverage target.

Tiers:
- Critical (Logic/Glue): 97-98% - engine.py, service.py, fingerprint.py
- Core (Lane Runners): 75-95% - lane_a_tfdv_runner/*.py, lane_b_mdpt_dftest_runner/*.py
- I/O Adapters: 84-90% - store.py, registry.py, readers.py
- Support: 80-95% - observability/*.py, evaluation_harness/*.py
- Protocols: Excluded (type-only, pragma: no cover)

Usage:
    pytest --cov=src --cov-report=json
    python scripts/check_coverage_tiers.py

Exit codes:
    0 - All tiers passed
    1 - One or more tiers failed
    2 - Error (coverage.json not found, etc.)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


# Tier definitions: module path -> minimum coverage percentage
TIER_TARGETS: dict[str, int] = {
    # Critical tier: >=97-98%
    "src/dqv_core_engine/engine.py": 97,
    "src/dqv_api_interface_layer/service.py": 98,
    "src/dqv_core_engine/policy.py": 90,
    "src/dqv_core_engine/fingerprint.py": 98,
    # Core tier: Lane A TFDV modules (error paths in library, harder to mock)
    "src/lane_a_tfdv_runner/runner.py": 85,
    "src/lane_a_tfdv_runner/stats.py": 80,
    "src/lane_a_tfdv_runner/schema.py": 75,
    "src/lane_a_tfdv_runner/anomalies.py": 90,
    # Core tier: Lane B modules (>=90-95%)
    "src/lane_b_mdpt_dftest_runner/runner.py": 95,
    "src/lane_b_mdpt_dftest_runner/mapper.py": 90,
    "src/lane_b_mdpt_dftest_runner/results.py": 95,
    "src/lane_b_mdpt_dftest_runner/reference_pack.py": 95,
    # I/O tier: >=84-90%
    "src/artifact_store_adapter/store.py": 90,
    "src/artifact_store_adapter/paths.py": 90,
    "src/cache_result_registry/registry.py": 90,
    "src/data_access_adapters/readers.py": 84,
    "src/data_access_adapters/normalization.py": 90,
    # Support tier: >=80-95%
    "src/observability/telemetry.py": 80,
    "src/observability/logging.py": 95,
    "src/evaluation_harness/test_suites.py": 95,
    "src/evaluation_harness/scenarios.py": 90,
    "src/evaluation_harness/checks.py": 95,
    "src/evaluation_harness/contract_specs.py": 95,
}

# Modules to exclude from tier checking (protocol stubs)
EXCLUDED_MODULES: set[str] = {
    "src/protocols/artifact_store.py",
    "src/protocols/cache_registry.py",
    "src/protocols/telemetry.py",
    "src/protocols/mdpt_runner.py",
    "src/protocols/tfdv_runner.py",
    "src/protocols/dqv_api.py",
    "src/protocols/__init__.py",
}


def load_coverage_data(coverage_file: Path) -> dict[str, Any]:
    """Load coverage data from JSON file.
    
    Args:
        coverage_file: Path to coverage.json
        
    Returns:
        Parsed coverage data
        
    Raises:
        FileNotFoundError: If file doesn't exist
        json.JSONDecodeError: If file is invalid JSON
    """
    with open(coverage_file) as f:
        return json.load(f)


def get_module_coverage(data: dict[str, Any], module_path: str) -> float | None:
    """Get coverage percentage for a module.
    
    Args:
        data: Coverage data
        module_path: Path to module (e.g., "src/dqv_core_engine/engine.py")
        
    Returns:
        Coverage percentage (0-100) or None if not found
    """
    files = data.get("files", {})
    
    # Try exact match first
    if module_path in files:
        return files[module_path]["summary"]["percent_covered"]
    
    # Try with leading ./
    alt_path = f"./{module_path}"
    if alt_path in files:
        return files[alt_path]["summary"]["percent_covered"]
    
    return None


def check_tier_coverage(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Check coverage for all modules in tier targets.
    
    Args:
        data: Coverage data
        
    Returns:
        Tuple of (failures, passes) where each is list of messages
    """
    failures: list[str] = []
    passes: list[str] = []
    
    for module_path, target in sorted(TIER_TARGETS.items()):
        if module_path in EXCLUDED_MODULES:
            continue
            
        actual = get_module_coverage(data, module_path)
        
        if actual is None:
            failures.append(f"{module_path}: NOT FOUND in coverage data")
            continue
            
        if actual < target:
            failures.append(f"{module_path}: {actual:.1f}% < {target}% target")
        else:
            passes.append(f"{module_path}: {actual:.1f}% >= {target}% ✓")
    
    return failures, passes


def print_summary(
    failures: list[str],
    passes: list[str],
    global_coverage: float | None,
) -> None:
    """Print coverage summary.
    
    Args:
        failures: List of failure messages
        passes: List of pass messages
        global_coverage: Overall coverage percentage
    """
    print("=" * 60)
    print("COVERAGE TIER CHECK RESULTS")
    print("=" * 60)
    
    if global_coverage is not None:
        print(f"\nGlobal Coverage: {global_coverage:.1f}%")
    
    print(f"\nTier Results: {len(passes)} passed, {len(failures)} failed")
    
    if passes:
        print("\n✓ PASSED:")
        for msg in passes:
            print(f"  {msg}")
    
    if failures:
        print("\n✗ FAILED:")
        for msg in failures:
            print(f"  {msg}")
    
    print("\n" + "=" * 60)


def main() -> int:
    """Main entry point.
    
    Returns:
        Exit code (0=success, 1=failures, 2=error)
    """
    coverage_file = Path("coverage.json")
    
    if not coverage_file.exists():
        print("ERROR: coverage.json not found")
        print("Run: pytest --cov=src --cov-report=json")
        return 2
    
    try:
        data = load_coverage_data(coverage_file)
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON in coverage.json: {e}")
        return 2
    
    # Get global coverage
    global_coverage: float | None = None
    totals = data.get("totals", {})
    if "percent_covered" in totals:
        global_coverage = totals["percent_covered"]
    
    # Check tier coverage
    failures, passes = check_tier_coverage(data)
    
    # Print summary
    print_summary(failures, passes, global_coverage)
    
    if failures:
        print("\n❌ Coverage tier check FAILED")
        return 1
    
    print("\n✅ All coverage tiers PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""CLI entrypoint for testing and evaluation commands.

Provides:
- python -m src.evaluation.cli test
- python -m src.evaluation.cli list-datasets
- python -m src.evaluation.cli eval --dataset <dataset_id>
- python -m src.evaluation.cli eval --all
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Any

from src.contracts.evaluation_models import EvaluationConfig
from src.datasets.fingerprint import compute_dataset_fingerprint
from src.datasets.registry import DatasetRegistry
from src.evaluation.report_writer import ReportWriter
from src.evaluation.runner import EvaluationRunner


def list_datasets_command(
    data_root: Path | str = Path("data"),
) -> dict[str, Any]:
    """List all datasets (valid and invalid).

    Args:
        data_root: Root directory for datasets

    Returns:
        Dict with 'valid' and 'invalid' dataset lists
    """
    registry = DatasetRegistry.from_data_dir(Path(data_root))

    valid_ids = registry.list_valid_ids()
    invalid_list = [
        {
            "dataset_id": f.dataset_id,
            "error_type": f.error_type,
            "error_message": f.error_message,
        }
        for f in registry.invalid_datasets
    ]

    return {
        "valid": valid_ids,
        "invalid": invalid_list,
    }


def eval_command(
    dataset_id: str,
    *,
    data_root: Path | str = Path("data"),
    reports_root: Path | str = Path("reports"),
) -> dict[str, Any]:
    """Run evaluation on a single dataset.

    Args:
        dataset_id: ID of the dataset to evaluate
        data_root: Root directory for datasets
        reports_root: Root directory for reports

    Returns:
        Dict with evaluation result
    """
    data_root = Path(data_root)
    reports_root = Path(reports_root)

    runner = EvaluationRunner(data_root=data_root, reports_root=reports_root)
    registry = runner.get_registry()

    manifest = registry.get(dataset_id)
    if manifest is None:
        return {
            "success": False,
            "dataset_id": dataset_id,
            "error": f"Dataset '{dataset_id}' not found",
        }

    config = EvaluationConfig(dataset_id=dataset_id)
    report = runner.run_evaluation(dataset_id, config=config)

    # Write report
    table_paths = {
        t.name: data_root / dataset_id / t.path
        for t in manifest.tables
    }
    fingerprint = compute_dataset_fingerprint(dataset_id, table_paths)

    writer = ReportWriter(reports_root)
    report_dir = writer.write_report(report, manifest, fingerprint, config)

    return {
        "success": True,
        "dataset_id": dataset_id,
        "gate_decision": report.metrics.quality.gate_decision,
        "report_dir": str(report_dir),
    }


def eval_all_command(
    *,
    data_root: Path | str = Path("data"),
    reports_root: Path | str = Path("reports"),
) -> list[dict[str, Any]]:
    """Run evaluation on all valid datasets.

    Args:
        data_root: Root directory for datasets
        reports_root: Root directory for reports

    Returns:
        List of evaluation results
    """
    registry = DatasetRegistry.from_data_dir(Path(data_root))
    results = []

    for dataset_id in registry.list_valid_ids():
        result = eval_command(
            dataset_id,
            data_root=data_root,
            reports_root=reports_root,
        )
        results.append(result)

    return results


def test_command() -> dict[str, Any]:
    """Run ruff, mypy, and pytest.

    Returns:
        Dict with test results
    """
    results: dict[str, Any] = {
        "ruff": None,
        "mypy": None,
        "pytest": None,
        "all_passed": False,
    }

    # Run ruff
    try:
        ruff_result = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "."],
            capture_output=True,
            text=True,
        )
        results["ruff"] = {
            "returncode": ruff_result.returncode,
            "passed": ruff_result.returncode == 0,
        }
    except Exception as e:
        results["ruff"] = {"error": str(e), "passed": False}

    # Run mypy
    try:
        mypy_result = subprocess.run(
            [sys.executable, "-m", "mypy", "--strict", "src"],
            capture_output=True,
            text=True,
        )
        results["mypy"] = {
            "returncode": mypy_result.returncode,
            "passed": mypy_result.returncode == 0,
        }
    except Exception as e:
        results["mypy"] = {"error": str(e), "passed": False}

    # Run pytest
    try:
        pytest_result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q"],
            capture_output=True,
            text=True,
        )
        results["pytest"] = {
            "returncode": pytest_result.returncode,
            "passed": pytest_result.returncode == 0,
        }
    except Exception as e:
        results["pytest"] = {"error": str(e), "passed": False}

    # Check if all passed
    results["all_passed"] = all(
        r.get("passed", False)
        for r in [results["ruff"], results["mypy"], results["pytest"]]
        if r is not None
    )

    return results


def main() -> int:
    """Main CLI entrypoint."""
    parser = argparse.ArgumentParser(
        description="Dataset Evaluation CLI",
        prog="python -m src.evaluation.cli",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # test command
    subparsers.add_parser("test", help="Run ruff, mypy, and pytest")

    # list-datasets command
    list_parser = subparsers.add_parser("list-datasets", help="List all datasets")
    list_parser.add_argument(
        "--data-root",
        type=Path,
        default=Path("data"),
        help="Root directory for datasets",
    )

    # eval command
    eval_parser = subparsers.add_parser("eval", help="Run evaluation")
    eval_parser.add_argument(
        "--dataset",
        type=str,
        help="Dataset ID to evaluate",
    )
    eval_parser.add_argument(
        "--all",
        action="store_true",
        help="Evaluate all valid datasets",
    )
    eval_parser.add_argument(
        "--data-root",
        type=Path,
        default=Path("data"),
        help="Root directory for datasets",
    )
    eval_parser.add_argument(
        "--reports-root",
        type=Path,
        default=Path("reports"),
        help="Root directory for reports",
    )

    args = parser.parse_args()

    if args.command == "test":
        results = test_command()
        print("Test Results:")
        for check, result in results.items():
            if check == "all_passed":
                continue
            status = "PASS" if result and result.get("passed") else "FAIL"
            print(f"  {check}: {status}")
        print(f"\nAll Passed: {results['all_passed']}")
        return 0 if results["all_passed"] else 1

    elif args.command == "list-datasets":
        result = list_datasets_command(data_root=args.data_root)
        print("Valid Datasets:")
        for ds_id in result["valid"]:
            print(f"  - {ds_id}")
        if result["invalid"]:
            print("\nInvalid Datasets:")
            for invalid in result["invalid"]:
                print(f"  - {invalid['dataset_id']}: {invalid['error_type']}")
        return 0

    elif args.command == "eval":
        if args.all:
            results = eval_all_command(
                data_root=args.data_root,
                reports_root=args.reports_root,
            )
            print("Evaluation Results:")
            for r in results:
                status = "OK" if r["success"] else "FAIL"
                print(f"  {r['dataset_id']}: {status}")
                if r["success"]:
                    print(f"    Gate: {r['gate_decision']}")
                    print(f"    Report: {r['report_dir']}")
            all_success = all(r["success"] for r in results)
            return 0 if all_success else 1
        elif args.dataset:
            result = eval_command(
                args.dataset,
                data_root=args.data_root,
                reports_root=args.reports_root,
            )
            if result["success"]:
                print(f"Evaluation: {result['dataset_id']}")
                print(f"  Gate: {result['gate_decision']}")
                print(f"  Report: {result['report_dir']}")
                return 0
            else:
                print(f"Error: {result['error']}")
                return 1
        else:
            print("Error: Must specify --dataset or --all")
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Results collector for MDPT outputs.

Normalizes MDPT JSON outputs into our model format.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.contracts.common_models import LaneStatus
from src.contracts.mdpt_models import MDPTResultsSummary, MDPTTestResult


class ResultsCollectorError(Exception):
    """Error collecting results."""

    pass


class MDPTResultsCollector:
    """Collects and normalizes MDPT test results."""

    def collect_from_json_file(self, json_path: str | Path) -> list[MDPTTestResult]:
        """Collect results from a single JSON file.

        Args:
            json_path: Path to results JSON file

        Returns:
            List of MDPTTestResult
        """
        path = Path(json_path)
        if not path.exists():
            return []

        try:
            with open(path) as f:
                data = json.load(f)

            return self._parse_results(data, path.stem)

        except json.JSONDecodeError as e:
            raise ResultsCollectorError(f"Invalid JSON in {path}: {e}") from e
        except Exception as e:
            raise ResultsCollectorError(f"Error reading {path}: {e}") from e

    def collect_from_directory(self, results_dir: str | Path) -> list[MDPTTestResult]:
        """Collect all results from a directory.

        Looks for test_results_*.json files.

        Args:
            results_dir: Directory containing result files

        Returns:
            Combined list of MDPTTestResult
        """
        dir_path = Path(results_dir)
        if not dir_path.is_dir():
            return []

        all_results: list[MDPTTestResult] = []

        for json_file in dir_path.glob("test_results_*.json"):
            results = self.collect_from_json_file(json_file)
            all_results.extend(results)

        return all_results

    def _parse_results(self, data: Any, test_type: str) -> list[MDPTTestResult]:
        """Parse results from MDPT JSON data.

        Args:
            data: Parsed JSON data
            test_type: Type of tests (from filename)

        Returns:
            List of MDPTTestResult
        """
        results: list[MDPTTestResult] = []

        # Handle different MDPT output formats
        if isinstance(data, list):
            for item in data:
                result = self._parse_single_result(item, test_type)
                if result:
                    results.append(result)

        elif isinstance(data, dict):
            # Could be a single result or a container
            if "tests" in data:
                for item in data["tests"]:
                    result = self._parse_single_result(item, test_type)
                    if result:
                        results.append(result)
            elif "results" in data:
                for item in data["results"]:
                    result = self._parse_single_result(item, test_type)
                    if result:
                        results.append(result)
            else:
                # Single result
                result = self._parse_single_result(data, test_type)
                if result:
                    results.append(result)

        return results

    def _parse_single_result(
        self, item: dict[str, Any], test_type: str
    ) -> MDPTTestResult | None:
        """Parse a single test result item."""
        if not isinstance(item, dict):
            return None

        # Extract test name
        test_name = item.get("name") or item.get("test_name") or item.get("id", "unknown")

        # Extract passed status
        passed = item.get("passed", False)
        if not isinstance(passed, bool):
            passed = str(passed).lower() in ("true", "pass", "passed", "1")

        # Extract values
        expected = item.get("expected") or item.get("expected_value")
        actual = item.get("actual") or item.get("actual_value")

        # Extract message
        message = item.get("message") or item.get("description") or item.get("reason")

        # Extract severity
        severity = item.get("severity", "INFO")
        if not passed and severity == "INFO":
            severity = "WARNING"

        return MDPTTestResult(
            test_name=str(test_name),
            test_type=test_type,
            passed=passed,
            expected_value=str(expected) if expected is not None else None,
            actual_value=str(actual) if actual is not None else None,
            message=str(message) if message else None,
            severity=severity,
        )

    def compute_summary(self, results: list[MDPTTestResult]) -> MDPTResultsSummary:
        """Compute summary statistics from results.

        Args:
            results: List of test results

        Returns:
            MDPTResultsSummary
        """
        total = len(results)
        passed = sum(1 for r in results if r.passed)
        failed = sum(1 for r in results if not r.passed)
        skipped = 0  # MDPT doesn't typically have skipped

        # By category
        diagnoses_results = [r for r in results if "diagnos" in r.test_type.lower()]
        measurements_results = [r for r in results if "measurement" in r.test_type.lower()]
        drugs_results = [r for r in results if "drug" in r.test_type.lower()]

        pass_rate = passed / total if total > 0 else 0.0

        return MDPTResultsSummary(
            total_tests=total,
            passed=passed,
            failed=failed,
            skipped=skipped,
            pass_rate=pass_rate,
            diagnoses_passed=sum(1 for r in diagnoses_results if r.passed),
            diagnoses_failed=sum(1 for r in diagnoses_results if not r.passed),
            measurements_passed=sum(1 for r in measurements_results if r.passed),
            measurements_failed=sum(1 for r in measurements_results if not r.passed),
            drugs_passed=sum(1 for r in drugs_results if r.passed),
            drugs_failed=sum(1 for r in drugs_results if not r.passed),
        )

    def determine_status(self, summary: MDPTResultsSummary) -> LaneStatus:
        """Determine lane status from summary.

        Args:
            summary: Results summary

        Returns:
            LaneStatus
        """
        if summary.total_tests == 0:
            return LaneStatus.WARN  # No tests ran

        if summary.failed == 0:
            return LaneStatus.PASS

        # Check failure rate
        fail_rate = summary.failed / summary.total_tests
        if fail_rate > 0.5:
            return LaneStatus.FAIL

        return LaneStatus.WARN


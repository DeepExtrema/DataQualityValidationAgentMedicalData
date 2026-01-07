"""Unit tests for MDPT results processing.

Tests results collection, parsing, and summary computation.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import pytest

from src.contracts.common_models import LaneStatus
from src.contracts.mdpt_models import MDPTTestResult


# ============================================
# Results Collector Tests
# ============================================


class TestMDPTResultsCollector:
    """Tests for MDPTResultsCollector."""

    def test_collect_from_json_file_not_exists(self) -> None:
        """collect_from_json_file should return empty list for missing files."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        results = collector.collect_from_json_file("/nonexistent/path.json")

        assert results == []

    def test_collect_from_json_file_valid_list(self) -> None:
        """collect_from_json_file should parse list of results."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump([
                {"name": "test1", "passed": True},
                {"name": "test2", "passed": False, "message": "Failed"},
            ], f)
            f.flush()

            collector = MDPTResultsCollector()
            results = collector.collect_from_json_file(f.name)

            assert len(results) == 2
            assert results[0].test_name == "test1"
            assert results[0].passed is True
            assert results[1].test_name == "test2"
            assert results[1].passed is False

        Path(f.name).unlink()

    def test_collect_from_json_file_dict_with_tests(self) -> None:
        """collect_from_json_file should parse dict with tests key."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({
                "tests": [
                    {"name": "test1", "passed": True},
                ]
            }, f)
            f.flush()

            collector = MDPTResultsCollector()
            results = collector.collect_from_json_file(f.name)

            assert len(results) == 1
            assert results[0].test_name == "test1"

        Path(f.name).unlink()

    def test_collect_from_json_file_dict_with_results(self) -> None:
        """collect_from_json_file should parse dict with results key."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({
                "results": [
                    {"name": "test1", "passed": True},
                ]
            }, f)
            f.flush()

            collector = MDPTResultsCollector()
            results = collector.collect_from_json_file(f.name)

            assert len(results) == 1

        Path(f.name).unlink()

    def test_collect_from_json_file_single_dict(self) -> None:
        """collect_from_json_file should parse single result dict."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"name": "single_test", "passed": True}, f)
            f.flush()

            collector = MDPTResultsCollector()
            results = collector.collect_from_json_file(f.name)

            assert len(results) == 1
            assert results[0].test_name == "single_test"

        Path(f.name).unlink()

    def test_collect_from_json_file_invalid_json(self) -> None:
        """collect_from_json_file should raise error for invalid JSON."""
        from src.lane_b_mdpt_dftest_runner.results import (
            MDPTResultsCollector,
            ResultsCollectorError,
        )

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write("not valid json {{{")
            f.flush()

            collector = MDPTResultsCollector()
            with pytest.raises(ResultsCollectorError):
                collector.collect_from_json_file(f.name)

        Path(f.name).unlink()

    def test_collect_from_directory_empty(self) -> None:
        """collect_from_directory should return empty list for no results."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        with tempfile.TemporaryDirectory() as tmpdir:
            collector = MDPTResultsCollector()
            results = collector.collect_from_directory(tmpdir)

            assert results == []

    def test_collect_from_directory_with_files(self) -> None:
        """collect_from_directory should collect all test_results_*.json files."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        with tempfile.TemporaryDirectory() as tmpdir:
            # Create test result files
            file1 = Path(tmpdir) / "test_results_diagnoses.json"
            file1.write_text(json.dumps([{"name": "d1", "passed": True}]))

            file2 = Path(tmpdir) / "test_results_measurements.json"
            file2.write_text(json.dumps([{"name": "m1", "passed": False}]))

            # Non-matching file should be ignored
            other = Path(tmpdir) / "other.json"
            other.write_text(json.dumps([{"name": "x1", "passed": True}]))

            collector = MDPTResultsCollector()
            results = collector.collect_from_directory(tmpdir)

            # Should have 2 results (from 2 test_results_*.json files)
            assert len(results) == 2

    def test_collect_from_directory_not_exists(self) -> None:
        """collect_from_directory should return empty for non-existent dir."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        results = collector.collect_from_directory("/nonexistent/directory")

        assert results == []


class TestResultsParsing:
    """Tests for result parsing logic."""

    def test_parse_result_with_test_name(self) -> None:
        """Parser should handle test_name field."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        data = [{"test_name": "my_test", "passed": True}]
        results = collector._parse_results(data, "test_type")

        assert results[0].test_name == "my_test"

    def test_parse_result_with_id(self) -> None:
        """Parser should handle id field as fallback."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        data = [{"id": "test_id", "passed": True}]
        results = collector._parse_results(data, "test_type")

        assert results[0].test_name == "test_id"

    def test_parse_result_passed_string(self) -> None:
        """Parser should handle passed as string."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        data = [
            {"name": "t1", "passed": "true"},
            {"name": "t2", "passed": "pass"},
            {"name": "t3", "passed": "1"},
            {"name": "t4", "passed": "false"},
        ]
        results = collector._parse_results(data, "test")

        assert results[0].passed is True
        assert results[1].passed is True
        assert results[2].passed is True
        assert results[3].passed is False

    def test_parse_result_expected_actual(self) -> None:
        """Parser should extract expected and actual values."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        data = [{"name": "t1", "passed": False, "expected": 100, "actual": 50}]
        results = collector._parse_results(data, "test")

        assert results[0].expected_value == "100"
        assert results[0].actual_value == "50"

    def test_parse_result_expected_value_actual_value(self) -> None:
        """Parser should handle expected_value and actual_value fields."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        data = [{"name": "t1", "passed": True, "expected_value": "A", "actual_value": "A"}]
        results = collector._parse_results(data, "test")

        assert results[0].expected_value == "A"
        assert results[0].actual_value == "A"

    def test_parse_result_message_variants(self) -> None:
        """Parser should handle various message fields."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()

        # message field
        data = [{"name": "t1", "passed": True, "message": "msg1"}]
        results = collector._parse_results(data, "test")
        assert results[0].message == "msg1"

        # description field
        data = [{"name": "t2", "passed": True, "description": "desc1"}]
        results = collector._parse_results(data, "test")
        assert results[0].message == "desc1"

        # reason field
        data = [{"name": "t3", "passed": False, "reason": "reason1"}]
        results = collector._parse_results(data, "test")
        assert results[0].message == "reason1"

    def test_parse_result_severity_upgrade(self) -> None:
        """Parser should upgrade severity to WARNING for failed tests."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        data = [{"name": "t1", "passed": False}]  # No severity, but failed
        results = collector._parse_results(data, "test")

        assert results[0].severity == "WARNING"

    def test_parse_non_dict_item(self) -> None:
        """Parser should skip non-dict items."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        data = ["string_item", {"name": "valid", "passed": True}]
        results = collector._parse_results(data, "test")

        assert len(results) == 1
        assert results[0].test_name == "valid"


class TestResultsSummary:
    """Tests for summary computation."""

    def test_compute_summary_empty(self) -> None:
        """compute_summary should handle empty results."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        summary = collector.compute_summary([])

        assert summary.total_tests == 0
        assert summary.passed == 0
        assert summary.failed == 0
        assert summary.pass_rate == 0.0

    def test_compute_summary_all_passed(self) -> None:
        """compute_summary should compute all passed."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        results = [
            MDPTTestResult(test_name="t1", test_type="test", passed=True),
            MDPTTestResult(test_name="t2", test_type="test", passed=True),
        ]

        summary = collector.compute_summary(results)

        assert summary.total_tests == 2
        assert summary.passed == 2
        assert summary.failed == 0
        assert summary.pass_rate == 1.0

    def test_compute_summary_mixed(self) -> None:
        """compute_summary should compute mixed results."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        results = [
            MDPTTestResult(test_name="d1", test_type="diagnoses", passed=True),
            MDPTTestResult(test_name="d2", test_type="diagnoses", passed=False),
            MDPTTestResult(test_name="m1", test_type="measurements", passed=True),
        ]

        summary = collector.compute_summary(results)

        assert summary.total_tests == 3
        assert summary.passed == 2
        assert summary.failed == 1
        assert summary.diagnoses_passed == 1
        assert summary.diagnoses_failed == 1
        assert summary.measurements_passed == 1

    def test_determine_status_no_tests(self) -> None:
        """determine_status should return WARN for no tests."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        summary = collector.compute_summary([])

        status = collector.determine_status(summary)

        assert status == LaneStatus.WARN

    def test_determine_status_all_passed(self) -> None:
        """determine_status should return PASS for no failures."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        results = [
            MDPTTestResult(test_name="t1", test_type="test", passed=True),
        ]
        summary = collector.compute_summary(results)

        status = collector.determine_status(summary)

        assert status == LaneStatus.PASS

    def test_determine_status_low_failure(self) -> None:
        """determine_status should return WARN for low failure rate."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        results = [
            MDPTTestResult(test_name="t1", test_type="test", passed=True),
            MDPTTestResult(test_name="t2", test_type="test", passed=True),
            MDPTTestResult(test_name="t3", test_type="test", passed=False),  # 33% failure
        ]
        summary = collector.compute_summary(results)

        status = collector.determine_status(summary)

        assert status == LaneStatus.WARN

    def test_determine_status_high_failure(self) -> None:
        """determine_status should return FAIL for high failure rate."""
        from src.lane_b_mdpt_dftest_runner.results import MDPTResultsCollector

        collector = MDPTResultsCollector()
        results = [
            MDPTTestResult(test_name="t1", test_type="test", passed=False),
            MDPTTestResult(test_name="t2", test_type="test", passed=False),
            MDPTTestResult(test_name="t3", test_type="test", passed=True),  # 67% failure
        ]
        summary = collector.compute_summary(results)

        status = collector.determine_status(summary)

        assert status == LaneStatus.FAIL


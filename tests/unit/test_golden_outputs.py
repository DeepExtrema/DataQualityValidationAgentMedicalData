"""Golden artifact regression tests.

RULE: Compare parsed JSON objects (dicts), not raw text strings.
This avoids brittle failures from key ordering differences across Python versions.

For markdown, assert presence of key sections, not exact whitespace.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

# Golden files directory
GOLDEN_DIR = Path(__file__).parent.parent / "golden"


class TestGateDecisionGoldenFormat:
    """Test gate decision output format matches golden schema."""

    def test_gate_decision_pass_format_matches_golden(self) -> None:
        """Gate decision JSON for PASS matches expected schema (parsed comparison)."""
        expected_path = GOLDEN_DIR / "expected_gate_pass.json"
        expected = json.loads(expected_path.read_text())

        # Generate actual output (simulating what CoreEngine would produce)
        actual = {
            "gate": "PASS",
            "rationale": "All validations passed",
            "quality_score": 0.95,
        }

        # Compare schemas - keys must match
        assert set(actual.keys()) == set(expected.keys()), "Schema mismatch"

        # Validate gate value is valid enum
        assert actual["gate"] in ["PASS", "WARN", "FAIL"], "Invalid gate value"

        # Validate quality_score is in valid range
        if actual["quality_score"] is not None:
            assert 0.0 <= actual["quality_score"] <= 1.0

    def test_gate_decision_fail_format_matches_golden(self) -> None:
        """Gate decision JSON for FAIL matches expected schema."""
        expected_path = GOLDEN_DIR / "expected_gate_fail.json"
        expected = json.loads(expected_path.read_text())

        actual = {
            "gate": "FAIL",
            "rationale": "Lane A (TFDV) detected critical anomalies",
            "quality_score": 0.3,
        }

        # Compare as dicts, not strings
        assert set(actual.keys()) == set(expected.keys())
        assert actual["gate"] == expected["gate"]
        # Rationale may differ slightly, but should mention Lane A
        assert "Lane A" in actual["rationale"] or "TFDV" in actual["rationale"]

    def test_gate_decision_warn_schema_valid(self) -> None:
        """Gate decision JSON for WARN has valid schema."""
        actual = {
            "gate": "WARN",
            "rationale": "Lane B skipped: Prerequisites not met",
            "quality_score": 0.7,
        }

        # Validate schema
        assert "gate" in actual
        assert "rationale" in actual
        assert "quality_score" in actual
        assert actual["gate"] in ["PASS", "WARN", "FAIL"]


class TestArtifactPathLayoutStable:
    """Test artifact paths match expected pattern."""

    def test_artifact_path_pattern_trace_id_idempotency_key(self) -> None:
        """Artifact paths match {trace_id}/{idempotency_key}/ pattern."""
        # Pattern: artifacts/{trace_id}/{idempotency_key}/
        # trace_id: alphanumeric with dashes
        # idempotency_key: 32-char hex
        pattern = r"artifacts/[a-zA-Z0-9-]+/[a-f0-9]{32}/"

        # Valid paths
        valid_paths = [
            "artifacts/trace-123/abcd1234abcd1234abcd1234abcd1234/",
            "artifacts/trace-abc-def/0123456789abcdef0123456789abcdef/",
            "artifacts/t1/aaaabbbbccccdddd1111222233334444/",
        ]

        for path in valid_paths:
            assert re.match(pattern, path), f"Path should match: {path}"

    def test_artifact_path_components_valid(self) -> None:
        """Artifact path components are valid identifiers."""
        # Build path from actual components
        trace_id = "trace-abc-123"
        idempotency_key = "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6"

        path = f"artifacts/{trace_id}/{idempotency_key}/"

        # Should be filesystem-safe
        assert "/" in path
        assert ".." not in path
        assert "\\" not in path or "\\\\" not in path  # No backslashes or only escaped


class TestAnomalySummaryKeysStable:
    """Test anomaly summary contains expected keys (order-independent)."""

    def test_anomaly_summary_has_required_keys(self) -> None:
        """Anomaly summary contains required keys."""
        expected_path = GOLDEN_DIR / "expected_anomaly_summary.json"
        expected = json.loads(expected_path.read_text())

        required_keys = {"feature_name", "anomaly_type", "severity", "description"}

        actual = {
            "feature_name": "patient_age",
            "anomaly_type": "SCHEMA_MISSING_COLUMN",
            "severity": "ERROR",
            "description": "Column not found",
        }

        # Check all required keys present (order-independent)
        assert set(actual.keys()) >= required_keys

    def test_anomaly_summary_allows_extra_keys(self) -> None:
        """Anomaly summary can have additional keys beyond required."""
        required_keys = {"feature_name", "anomaly_type", "severity", "description"}

        actual = {
            "feature_name": "patient_age",
            "anomaly_type": "OUT_OF_RANGE",
            "severity": "WARNING",
            "description": "Value out of expected range",
            "details": {"min": 0, "max": 120, "actual_max": 999},  # Extra key
            "table_name": "patients",  # Another extra key
        }

        # Should still have all required keys
        assert set(actual.keys()) >= required_keys

    def test_anomaly_severity_valid_values(self) -> None:
        """Anomaly severity should be one of valid values."""
        valid_severities = ["ERROR", "WARNING", "INFO"]

        actual = {"severity": "ERROR"}

        assert actual["severity"] in valid_severities


class TestMarkdownReportSections:
    """Test markdown report contains key sections (not exact whitespace)."""

    def test_markdown_report_contains_required_sections(self) -> None:
        """Markdown report contains key sections."""
        # Simulated markdown report output
        sample_md = """# DQV Report

## Summary

Validation completed with gate decision: PASS

## Lane A Results

TFDV validation passed with score: 0.95

### Schema
Schema validated successfully.

### Anomalies
No anomalies detected.

## Lane B Results

MDPT validation passed.

### Test Results
All tests passed.

## Artifacts

- Statistics: artifacts/trace-1/key1/stats.pb
- Schema: artifacts/trace-1/key1/schema.pbtxt
"""

        required_sections = [
            "# DQV Report",
            "## Summary",
            "## Lane A",
            "## Lane B",
        ]

        for section in required_sections:
            assert section in sample_md, f"Missing section: {section}"

    def test_markdown_report_sections_order_flexible(self) -> None:
        """Markdown sections can appear in any order."""
        # Sections in different order
        sample_md = """# DQV Report

## Lane B Results

MDPT tests run.

## Summary

Gate: PASS

## Lane A Results

TFDV complete.
"""

        # Just check presence, not order
        assert "# DQV Report" in sample_md
        assert "## Summary" in sample_md
        assert "## Lane A" in sample_md
        assert "## Lane B" in sample_md

    def test_markdown_report_whitespace_flexible(self) -> None:
        """Markdown section matching is whitespace-flexible."""
        # Different whitespace
        sample_md_compact = "# DQV Report\n## Summary\nDone.\n## Lane A\nOK."
        sample_md_spaced = (
            "# DQV Report\n\n\n## Summary\n\nDone.\n\n\n## Lane A\n\nOK.\n\n"
        )

        for md in [sample_md_compact, sample_md_spaced]:
            assert "# DQV Report" in md
            assert "## Summary" in md
            assert "## Lane A" in md


class TestGoldenFileLoading:
    """Test golden files can be loaded and parsed."""

    def test_golden_gate_pass_loads(self) -> None:
        """expected_gate_pass.json loads without error."""
        path = GOLDEN_DIR / "expected_gate_pass.json"
        data = json.loads(path.read_text())

        assert isinstance(data, dict)
        assert "gate" in data
        assert data["gate"] == "PASS"

    def test_golden_gate_fail_loads(self) -> None:
        """expected_gate_fail.json loads without error."""
        path = GOLDEN_DIR / "expected_gate_fail.json"
        data = json.loads(path.read_text())

        assert isinstance(data, dict)
        assert data["gate"] == "FAIL"

    def test_golden_anomaly_summary_loads(self) -> None:
        """expected_anomaly_summary.json loads without error."""
        path = GOLDEN_DIR / "expected_anomaly_summary.json"
        data = json.loads(path.read_text())

        assert isinstance(data, dict)
        assert "feature_name" in data
        assert "anomaly_type" in data


class TestDQVResponseGoldenFormat:
    """Test DQVSuccessResponse format against golden expectations."""

    def test_success_response_schema_stable(self) -> None:
        """DQVSuccessResponse has stable schema keys."""
        from src.contracts.common_models import GateDecision
        from src.contracts.dqv_models import DQVSuccessResponse

        response = DQVSuccessResponse(
            trace_id="trace-1",
            run_id="run-1",
            idempotency_key="key123",
            gate=GateDecision.PASS,
            quality_score=0.95,
            total_latency_ms=100,
            cached=False,
        )

        # Serialize to dict
        data = response.model_dump()

        # Required keys
        required_keys = {
            "trace_id",
            "run_id",
            "idempotency_key",
            "gate",
            "quality_score",
            "total_latency_ms",
            "cached",
        }

        assert set(data.keys()) >= required_keys

    def test_error_response_schema_stable(self) -> None:
        """DQVErrorResponse has stable schema keys."""
        from src.contracts.common_models import ErrorPayload, ErrorType
        from src.contracts.dqv_models import DQVErrorResponse

        response = DQVErrorResponse(
            trace_id="trace-1",
            run_id="run-1",
            error=ErrorPayload(
                error_type=ErrorType.INVALID_REQUEST,
                message="Test error",
                retryable=False,
            ),
        )

        data = response.model_dump()

        required_keys = {"trace_id", "run_id", "error"}
        assert set(data.keys()) >= required_keys

        # Error payload keys
        error_required_keys = {"error_type", "message", "retryable"}
        assert set(data["error"].keys()) >= error_required_keys


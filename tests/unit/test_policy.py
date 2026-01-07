"""Unit tests for gating policy."""

from __future__ import annotations

import pytest

from src.contracts.common_models import GateDecision, LaneStatus
from src.contracts.dqv_models import LaneResult, PolicyConfig
from src.dqv_core_engine.policy import GatingPolicy, PolicyEngine


class TestGatingPolicy:
    """Test GatingPolicy dataclass."""

    def test_default_values(self) -> None:
        """GatingPolicy should have sensible defaults."""
        policy = GatingPolicy()
        assert policy.warn_threshold == 0.4
        assert policy.fail_threshold == 0.7
        assert not policy.elevate_lane_b_to_fail
        assert policy.lane_b_skip_is_warn


class TestPolicyEngine:
    """Test PolicyEngine gating logic."""

    def test_lane_a_fail_overall_fail(self) -> None:
        """Lane A FAIL should result in overall FAIL."""
        engine = PolicyEngine()
        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.FAIL)
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.PASS)

        gate, reason = engine.compute_gate(lane_a, lane_b)

        assert gate == GateDecision.FAIL
        assert "Lane A" in reason

    def test_lane_a_error_overall_fail(self) -> None:
        """Lane A ERROR should result in overall FAIL."""
        engine = PolicyEngine()
        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.ERROR)
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.PASS)

        gate, reason = engine.compute_gate(lane_a, lane_b)

        assert gate == GateDecision.FAIL

    def test_lane_b_fail_overall_warn(self) -> None:
        """Lane B FAIL should result in overall WARN (not elevated)."""
        engine = PolicyEngine()
        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.PASS)
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.FAIL)

        gate, reason = engine.compute_gate(lane_a, lane_b)

        assert gate == GateDecision.WARN
        assert "Lane B" in reason

    def test_lane_b_fail_elevated_to_fail(self) -> None:
        """Lane B FAIL should be FAIL when elevate_lane_b_to_fail=True."""
        policy = GatingPolicy(elevate_lane_b_to_fail=True)
        engine = PolicyEngine(policy)

        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.PASS)
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.FAIL)

        gate, reason = engine.compute_gate(lane_a, lane_b)

        assert gate == GateDecision.FAIL
        assert "elevated" in reason.lower()

    def test_lane_b_skipped_is_warn(self) -> None:
        """Lane B SKIPPED should result in WARN."""
        engine = PolicyEngine()
        lane_a = LaneResult(
            lane_name="lane_a", status=LaneStatus.PASS
        )
        lane_b = LaneResult(
            lane_name="lane_b",
            status=LaneStatus.SKIPPED,
            message="Pack not available",
        )

        gate, reason = engine.compute_gate(lane_a, lane_b)

        assert gate == GateDecision.WARN
        assert "skipped" in reason.lower()

    def test_both_pass_overall_pass(self) -> None:
        """Both lanes PASS should result in overall PASS."""
        engine = PolicyEngine()
        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.PASS)
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.PASS)

        gate, reason = engine.compute_gate(lane_a, lane_b)

        assert gate == GateDecision.PASS

    def test_lane_a_warn_overall_warn(self) -> None:
        """Lane A WARN should result in overall WARN."""
        engine = PolicyEngine()
        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.WARN)
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.PASS)

        gate, reason = engine.compute_gate(lane_a, lane_b)

        assert gate == GateDecision.WARN

    def test_from_config(self) -> None:
        """PolicyEngine.from_config should use config values."""
        config = PolicyConfig(
            version="1.0",
            elevate_lane_b_to_fail=True,
        )
        engine = PolicyEngine.from_config(config)

        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.PASS)
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.FAIL)

        gate, _ = engine.compute_gate(lane_a, lane_b)

        # Should be elevated to FAIL
        assert gate == GateDecision.FAIL


class TestPolicyEngineQualityScore:
    """Test quality score computation."""

    def test_quality_score_from_lane_scores(self) -> None:
        """Quality score should be average of lane scores."""
        engine = PolicyEngine()
        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.PASS, score=0.9)
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.PASS, score=0.8)

        score = engine.compute_quality_score(lane_a, lane_b)

        assert score == pytest.approx(0.85)

    def test_quality_score_skipped_lane_excluded(self) -> None:
        """Skipped lane scores should be excluded."""
        engine = PolicyEngine()
        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.PASS, score=0.9)
        lane_b = LaneResult(
            lane_name="lane_b", status=LaneStatus.SKIPPED, score=0.5
        )

        score = engine.compute_quality_score(lane_a, lane_b)

        # Only lane_a score should be used
        assert score == 0.9

    def test_quality_score_none_if_no_scores(self) -> None:
        """Quality score should be None if no lane scores."""
        engine = PolicyEngine()
        lane_a = LaneResult(lane_name="lane_a", status=LaneStatus.PASS)
        lane_b = LaneResult(lane_name="lane_b", status=LaneStatus.PASS)

        score = engine.compute_quality_score(lane_a, lane_b)

        assert score is None


"""Policy and threshold strategy for gating decisions.

Gating policy (explicit):
- FAIL on Lane A critical anomalies
- WARN on Lane B failures (unless elevated by policy)
- PASS only when Lane A passes AND Lane B passes or is skipped
- Lane B skip never upgrades beyond WARN
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.contracts.common_models import GateDecision, LaneStatus


if TYPE_CHECKING:
    from src.contracts.dqv_models import LaneResult, PolicyConfig


@dataclass(frozen=True)
class GatingPolicy:
    """Encapsulates the gating policy rules."""

    # Threshold for warning (not currently used but available for scoring)
    warn_threshold: float = 0.4

    # Threshold for failure (not currently used but available for scoring)
    fail_threshold: float = 0.7

    # Whether to elevate Lane B failures to FAIL (default: WARN)
    elevate_lane_b_to_fail: bool = False

    # Whether Lane B skip should result in WARN (vs PASS if Lane A passes)
    lane_b_skip_is_warn: bool = True


class PolicyEngine:
    """Engine for applying gating policy to lane results.

    Implements the gating policy:
    - FAIL on Lane A critical anomalies
    - WARN on Lane B failures (unless elevated)
    - PASS only when Lane A passes AND Lane B passes or is skipped
    - Lane B skip never upgrades beyond WARN
    """

    def __init__(self, policy: GatingPolicy | None = None) -> None:
        """Initialize the policy engine.

        Args:
            policy: Gating policy configuration
        """
        self._policy = policy or GatingPolicy()

    @classmethod
    def from_config(cls, config: "PolicyConfig") -> "PolicyEngine":
        """Create a PolicyEngine from PolicyConfig.

        Args:
            config: Policy configuration

        Returns:
            Configured PolicyEngine
        """
        policy = GatingPolicy(
            warn_threshold=config.warn_threshold,
            fail_threshold=config.fail_threshold,
            elevate_lane_b_to_fail=config.elevate_lane_b_to_fail,
        )
        return cls(policy)

    def compute_gate(
        self,
        lane_a_result: "LaneResult | None",
        lane_b_result: "LaneResult | None",
    ) -> tuple[GateDecision, str]:
        """Compute the overall gate decision.

        Args:
            lane_a_result: Result from Lane A (TFDV)
            lane_b_result: Result from Lane B (MDPT)

        Returns:
            Tuple of (gate_decision, rationale)
        """
        # Get lane statuses
        lane_a_status = lane_a_result.status if lane_a_result else LaneStatus.SKIPPED
        lane_b_status = lane_b_result.status if lane_b_result else LaneStatus.SKIPPED

        # Rule 1: Lane A FAIL → overall FAIL
        if lane_a_status == LaneStatus.FAIL:
            return GateDecision.FAIL, "Lane A (TFDV) detected critical anomalies"

        # Rule 2: Lane A ERROR → overall FAIL
        if lane_a_status == LaneStatus.ERROR:
            return GateDecision.FAIL, "Lane A (TFDV) encountered an error"

        # Rule 3: Lane B FAIL
        if lane_b_status == LaneStatus.FAIL:
            if self._policy.elevate_lane_b_to_fail:
                return GateDecision.FAIL, "Lane B (MDPT) failed (elevated to FAIL by policy)"
            return GateDecision.WARN, "Lane B (MDPT) detected test failures"

        # Rule 4: Lane B ERROR
        if lane_b_status == LaneStatus.ERROR:
            if self._policy.elevate_lane_b_to_fail:
                return GateDecision.FAIL, "Lane B (MDPT) error (elevated to FAIL by policy)"
            return GateDecision.WARN, "Lane B (MDPT) encountered an error"

        # Rule 5: Lane B SKIPPED → WARN (never upgrades beyond WARN)
        if lane_b_status == LaneStatus.SKIPPED:
            if self._policy.lane_b_skip_is_warn:
                msg = lane_b_result.message if lane_b_result else "Lane B skipped"
                return GateDecision.WARN, f"Lane B skipped: {msg}"

        # Rule 6: Lane A WARN → overall WARN
        if lane_a_status == LaneStatus.WARN:
            return GateDecision.WARN, "Lane A (TFDV) detected warnings"

        # Rule 7: Lane B WARN → overall WARN
        if lane_b_status == LaneStatus.WARN:
            return GateDecision.WARN, "Lane B (MDPT) detected warnings"

        # All passed
        if lane_a_status == LaneStatus.PASS:
            if lane_b_status == LaneStatus.PASS:
                return GateDecision.PASS, "All validations passed"
            # Lane B might be disabled
            return GateDecision.PASS, "Lane A passed; Lane B not applicable"

        # Default: shouldn't reach here
        return GateDecision.WARN, "Unable to determine gate status"

    def compute_quality_score(
        self,
        lane_a_result: "LaneResult | None",
        lane_b_result: "LaneResult | None",
    ) -> float | None:
        """Compute aggregate quality score from lane results.

        Args:
            lane_a_result: Result from Lane A
            lane_b_result: Result from Lane B

        Returns:
            Quality score (0.0 to 1.0) or None if not computable
        """
        scores: list[float] = []

        if lane_a_result and lane_a_result.score is not None:
            scores.append(lane_a_result.score)

        if lane_b_result and lane_b_result.score is not None:
            # Don't include skipped lanes in score
            if lane_b_result.status != LaneStatus.SKIPPED:
                scores.append(lane_b_result.score)

        if not scores:
            return None

        # Average of available scores
        return sum(scores) / len(scores)


"""Reusable Checks/Invariants for DQV evaluation harness.

Checks are predicates that can be applied to responses, events, or artifacts
to verify invariants like idempotency, trace propagation, and artifact stability.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any


if TYPE_CHECKING:
    from src.contracts.common_models import TelemetryEvent
    from src.contracts.dqv_models import DQVSuccessResponse


class Check(ABC):
    """Base class for evaluation checks/invariants."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable name of the check."""
        ...

    @abstractmethod
    def check(self, context: dict[str, Any]) -> tuple[bool, str]:
        """Run the check against the given context.

        Args:
            context: Dictionary containing data to check (responses, events, etc.)

        Returns:
            Tuple of (passed, message) where message explains failure if not passed
        """
        ...


class IdempotencyCheck(Check):
    """Check that same idempotency_key yields same response on retry."""

    @property
    def name(self) -> str:
        return "idempotency"

    def check(self, context: dict[str, Any]) -> tuple[bool, str]:
        """Check idempotency: two responses with same key should match.

        Expected context keys:
        - response1: DQVSuccessResponse from first call
        - response2: DQVSuccessResponse from retry
        """
        response1: DQVSuccessResponse | None = context.get("response1")
        response2: DQVSuccessResponse | None = context.get("response2")

        if response1 is None or response2 is None:
            return False, "Missing response1 or response2 in context"

        # Same idempotency key
        if response1.idempotency_key != response2.idempotency_key:
            return False, (
                f"Idempotency keys differ: {response1.idempotency_key} vs "
                f"{response2.idempotency_key}"
            )

        # Same gate decision
        if response1.gate != response2.gate:
            return False, f"Gate decisions differ: {response1.gate} vs {response2.gate}"

        # Second should be cached
        if not response2.cached:
            return False, "Second response should be from cache"

        # Same artifact URIs
        if response1.artifacts != response2.artifacts:
            return False, "Artifact URIs differ between responses"

        return True, "Idempotency check passed"


class TracePropagationCheck(Check):
    """Check that trace_id propagates through all events and artifacts."""

    @property
    def name(self) -> str:
        return "trace_propagation"

    def check(self, context: dict[str, Any]) -> tuple[bool, str]:
        """Check trace propagation through events.

        Expected context keys:
        - expected_trace_id: str
        - events: list[TelemetryEvent]
        """
        expected_trace_id: str | None = context.get("expected_trace_id")
        events: list[TelemetryEvent] = context.get("events", [])

        if expected_trace_id is None:
            return False, "Missing expected_trace_id in context"

        if not events:
            return False, "No events to check"

        for i, event in enumerate(events):
            if event.trace_id != expected_trace_id:
                return False, (
                    f"Event {i} ({event.event_name}) has trace_id={event.trace_id}, "
                    f"expected {expected_trace_id}"
                )

        return True, f"All {len(events)} events have correct trace_id"


class ArtifactStabilityCheck(Check):
    """Check that artifact URIs are stable for same idempotency_key."""

    @property
    def name(self) -> str:
        return "artifact_stability"

    def check(self, context: dict[str, Any]) -> tuple[bool, str]:
        """Check artifact URI stability.

        Expected context keys:
        - idempotency_key: str
        - artifact_uris_run1: dict[str, str]
        - artifact_uris_run2: dict[str, str]
        """
        key: str | None = context.get("idempotency_key")
        uris1: dict[str, str] = context.get("artifact_uris_run1", {})
        uris2: dict[str, str] = context.get("artifact_uris_run2", {})

        if key is None:
            return False, "Missing idempotency_key in context"

        # Check same keys present
        if set(uris1.keys()) != set(uris2.keys()):
            return False, (
                f"Artifact keys differ: {set(uris1.keys())} vs {set(uris2.keys())}"
            )

        # Check URIs match
        for artifact_name, uri1 in uris1.items():
            uri2 = uris2.get(artifact_name)
            if uri1 != uri2:
                return False, (
                    f"Artifact {artifact_name} URI differs: {uri1} vs {uri2}"
                )

        return True, f"All {len(uris1)} artifact URIs are stable"


class LaneBSkippedVisibilityCheck(Check):
    """Check that Lane B SKIPPED is always visible in outputs (never silent)."""

    @property
    def name(self) -> str:
        return "lane_b_skipped_visibility"

    def check(self, context: dict[str, Any]) -> tuple[bool, str]:
        """Check Lane B skip visibility.

        Expected context keys:
        - response: DQVSuccessResponse
        - lane_b_should_be_skipped: bool
        """
        from src.contracts.common_models import LaneStatus

        response: DQVSuccessResponse | None = context.get("response")
        should_skip: bool = context.get("lane_b_should_be_skipped", False)

        if response is None:
            return False, "Missing response in context"

        lane_b = response.lane_b_result

        if should_skip:
            if lane_b is None:
                return False, "Lane B skipped but no lane_b_result present (silent skip)"
            if lane_b.status != LaneStatus.SKIPPED:
                return False, f"Expected SKIPPED, got {lane_b.status}"
            if not lane_b.message:
                return False, "Lane B SKIPPED but no message explaining why"
            return True, "Lane B skip is visible with explanation"
        else:
            if lane_b is not None and lane_b.status == LaneStatus.SKIPPED:
                return False, "Lane B is SKIPPED but should_skip was False"
            return True, "Lane B not skipped as expected"


class GatingPolicyCheck(Check):
    """Check that gating policy is applied correctly."""

    @property
    def name(self) -> str:
        return "gating_policy"

    def check(self, context: dict[str, Any]) -> tuple[bool, str]:
        """Check gating policy.

        Expected context keys:
        - response: DQVSuccessResponse
        - expected_gate: GateDecision
        """
        from src.contracts.common_models import GateDecision

        response: DQVSuccessResponse | None = context.get("response")
        expected_gate: GateDecision | None = context.get("expected_gate")

        if response is None:
            return False, "Missing response in context"
        if expected_gate is None:
            return False, "Missing expected_gate in context"

        if response.gate != expected_gate:
            return False, f"Expected gate={expected_gate}, got {response.gate}"

        return True, f"Gate is {expected_gate} as expected"


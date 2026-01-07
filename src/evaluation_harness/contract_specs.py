"""ContractSpec objects defining component promises/invariants.

Each ContractSpec defines what a component promises:
- Required inputs
- Expected outputs
- Invariants that must hold
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.evaluation_harness.checks import Check


@dataclass(frozen=True)
class ContractSpec:
    """Specification of a component's contract.

    Defines what a component promises in terms of inputs, outputs, and invariants.
    """

    component_name: str
    description: str

    # Required input types/fields
    required_inputs: list[str] = field(default_factory=list)

    # Expected output types/fields
    expected_outputs: list[str] = field(default_factory=list)

    # Invariants (checks) that must hold
    invariants: list[Check] = field(default_factory=list)

    # Error types this component can produce
    allowed_error_types: list[str] = field(default_factory=list)

    def validate(self, context: dict[str, Any]) -> list[tuple[str, bool, str]]:
        """Validate all invariants against the context.

        Args:
            context: Dictionary with data for checks

        Returns:
            List of (check_name, passed, message) tuples
        """
        results: list[tuple[str, bool, str]] = []
        for check in self.invariants:
            passed, message = check.check(context)
            results.append((check.name, passed, message))
        return results

    def all_invariants_pass(self, context: dict[str, Any]) -> bool:
        """Check if all invariants pass.

        Args:
            context: Dictionary with data for checks

        Returns:
            True if all invariants pass
        """
        return all(passed for _, passed, _ in self.validate(context))


# ============================================
# Pre-defined contract specs for DQV components
# ============================================

from src.evaluation_harness.checks import (
    ArtifactStabilityCheck,
    GatingPolicyCheck,
    IdempotencyCheck,
    LaneBSkippedVisibilityCheck,
    TracePropagationCheck,
)


DQV_API_CONTRACT = ContractSpec(
    component_name="dqv_api_interface_layer",
    description="API/Interface Layer - boundary validation, idempotency, telemetry",
    required_inputs=["trace_id", "dataset_ref"],
    expected_outputs=["DQVSuccessResponse or DQVErrorResponse"],
    invariants=[
        IdempotencyCheck(),
        TracePropagationCheck(),
    ],
    allowed_error_types=[
        "INVALID_REQUEST",
        "CACHE_FAILURE",
    ],
)

DQV_CORE_ENGINE_CONTRACT = ContractSpec(
    component_name="dqv_core_engine",
    description="Core Engine - orchestration, policy, gating",
    required_inputs=["dataset_ref", "tfdv_config", "mdpt_config", "policy_config"],
    expected_outputs=["gate", "lane_a_result", "lane_b_result", "artifacts"],
    invariants=[
        GatingPolicyCheck(),
        ArtifactStabilityCheck(),
    ],
    allowed_error_types=[
        "POLICY_FAILURE",
    ],
)

LANE_A_CONTRACT = ContractSpec(
    component_name="lane_a_tfdv_runner",
    description="Lane A - TFDV statistics, schema, anomalies",
    required_inputs=["dataset_ref", "tfdv_config"],
    expected_outputs=["TFDVOutcome"],
    invariants=[
        TracePropagationCheck(),
    ],
    allowed_error_types=[
        "TFDV_FAILURE",
        "DATASET_UNREADABLE",
    ],
)

LANE_B_CONTRACT = ContractSpec(
    component_name="lane_b_mdpt_dftest_runner",
    description="Lane B - MDPT/DFtest reference tests",
    required_inputs=["dataset_ref", "mdpt_config"],
    expected_outputs=["MDPTOutcome"],
    invariants=[
        TracePropagationCheck(),
        LaneBSkippedVisibilityCheck(),
    ],
    allowed_error_types=[
        "MDPT_FAILURE",
    ],
)

ARTIFACT_STORE_CONTRACT = ContractSpec(
    component_name="artifact_store_adapter",
    description="Artifact Store - persistence via fsspec",
    required_inputs=["uri", "content"],
    expected_outputs=["written artifact"],
    invariants=[
        ArtifactStabilityCheck(),
    ],
    allowed_error_types=[
        "ARTIFACT_STORE_FAILURE",
    ],
)

CACHE_REGISTRY_CONTRACT = ContractSpec(
    component_name="cache_result_registry",
    description="Cache/Result Registry - idempotency via cache",
    required_inputs=["idempotency_key"],
    expected_outputs=["cached response or None"],
    invariants=[
        IdempotencyCheck(),
    ],
    allowed_error_types=[
        "CACHE_FAILURE",
    ],
)


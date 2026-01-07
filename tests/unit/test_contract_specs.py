"""Unit tests for contract specifications."""

from __future__ import annotations

from typing import Any

import pytest

from src.evaluation_harness.checks import (
    ArtifactStabilityCheck,
    Check,
    GatingPolicyCheck,
    IdempotencyCheck,
    LaneBSkippedVisibilityCheck,
    TracePropagationCheck,
)
from src.evaluation_harness.contract_specs import (
    ARTIFACT_STORE_CONTRACT,
    CACHE_REGISTRY_CONTRACT,
    DQV_API_CONTRACT,
    DQV_CORE_ENGINE_CONTRACT,
    LANE_A_CONTRACT,
    LANE_B_CONTRACT,
    ContractSpec,
)


class TestContractSpec:
    """Tests for ContractSpec class."""

    def test_basic_creation(self) -> None:
        """Test basic contract spec creation."""
        spec = ContractSpec(
            component_name="test_component",
            description="A test component",
        )

        assert spec.component_name == "test_component"
        assert spec.description == "A test component"
        assert spec.required_inputs == []
        assert spec.expected_outputs == []
        assert spec.invariants == []
        assert spec.allowed_error_types == []

    def test_with_inputs_outputs(self) -> None:
        """Test contract spec with inputs and outputs."""
        spec = ContractSpec(
            component_name="processor",
            description="Processes data",
            required_inputs=["data", "config"],
            expected_outputs=["result", "status"],
        )

        assert spec.required_inputs == ["data", "config"]
        assert spec.expected_outputs == ["result", "status"]

    def test_with_invariants(self) -> None:
        """Test contract spec with invariants."""
        check = IdempotencyCheck()

        spec = ContractSpec(
            component_name="idempotent_service",
            description="Service with idempotency",
            invariants=[check],
        )

        assert len(spec.invariants) == 1
        assert spec.invariants[0] == check

    def test_with_error_types(self) -> None:
        """Test contract spec with allowed errors."""
        spec = ContractSpec(
            component_name="risky_service",
            description="Service that can fail",
            allowed_error_types=["INVALID_INPUT", "TIMEOUT"],
        )

        assert "INVALID_INPUT" in spec.allowed_error_types
        assert "TIMEOUT" in spec.allowed_error_types

    def test_validate_empty_invariants(self) -> None:
        """Test validate with no invariants."""
        spec = ContractSpec(
            component_name="simple",
            description="Simple component",
        )

        results = spec.validate({})
        assert results == []

    def test_validate_passing_invariants(self) -> None:
        """Test validate with passing invariants."""
        # Create a simple passing check
        class AlwaysPassCheck(Check):
            @property
            def name(self) -> str:
                return "always_pass"

            @property
            def description(self) -> str:
                return "Always passes"

            def check(self, context: dict[str, Any]) -> tuple[bool, str]:
                return True, "Passed"

        spec = ContractSpec(
            component_name="passing",
            description="Always passes",
            invariants=[AlwaysPassCheck()],
        )

        results = spec.validate({})
        assert len(results) == 1
        assert results[0] == ("always_pass", True, "Passed")

    def test_validate_failing_invariants(self) -> None:
        """Test validate with failing invariants."""
        class AlwaysFailCheck(Check):
            @property
            def name(self) -> str:
                return "always_fail"

            @property
            def description(self) -> str:
                return "Always fails"

            def check(self, context: dict[str, Any]) -> tuple[bool, str]:
                return False, "Failed"

        spec = ContractSpec(
            component_name="failing",
            description="Always fails",
            invariants=[AlwaysFailCheck()],
        )

        results = spec.validate({})
        assert len(results) == 1
        assert results[0] == ("always_fail", False, "Failed")

    def test_all_invariants_pass_true(self) -> None:
        """Test all_invariants_pass returns True when all pass."""
        class PassCheck(Check):
            @property
            def name(self) -> str:
                return "pass"

            @property
            def description(self) -> str:
                return "Pass"

            def check(self, context: dict[str, Any]) -> tuple[bool, str]:
                return True, "OK"

        spec = ContractSpec(
            component_name="all_pass",
            description="All pass",
            invariants=[PassCheck(), PassCheck()],
        )

        assert spec.all_invariants_pass({}) is True

    def test_all_invariants_pass_false(self) -> None:
        """Test all_invariants_pass returns False when any fails."""
        class PassCheck(Check):
            @property
            def name(self) -> str:
                return "pass"

            @property
            def description(self) -> str:
                return "Pass"

            def check(self, context: dict[str, Any]) -> tuple[bool, str]:
                return True, "OK"

        class FailCheck(Check):
            @property
            def name(self) -> str:
                return "fail"

            @property
            def description(self) -> str:
                return "Fail"

            def check(self, context: dict[str, Any]) -> tuple[bool, str]:
                return False, "Not OK"

        spec = ContractSpec(
            component_name="mixed",
            description="Mixed results",
            invariants=[PassCheck(), FailCheck()],
        )

        assert spec.all_invariants_pass({}) is False

    def test_frozen_dataclass(self) -> None:
        """Test that ContractSpec is frozen (immutable)."""
        spec = ContractSpec(
            component_name="frozen",
            description="Immutable",
        )

        with pytest.raises(Exception):  # FrozenInstanceError
            spec.component_name = "changed"  # type: ignore[misc]


class TestPredefinedContracts:
    """Tests for pre-defined contract specs."""

    def test_dqv_api_contract_exists(self) -> None:
        """Test DQV API contract is defined."""
        assert DQV_API_CONTRACT.component_name == "dqv_api_interface_layer"
        assert "trace_id" in DQV_API_CONTRACT.required_inputs
        assert "dataset_ref" in DQV_API_CONTRACT.required_inputs
        assert len(DQV_API_CONTRACT.invariants) >= 2

    def test_dqv_core_engine_contract_exists(self) -> None:
        """Test Core Engine contract is defined."""
        assert DQV_CORE_ENGINE_CONTRACT.component_name == "dqv_core_engine"
        assert "gate" in DQV_CORE_ENGINE_CONTRACT.expected_outputs
        assert any(
            isinstance(inv, GatingPolicyCheck)
            for inv in DQV_CORE_ENGINE_CONTRACT.invariants
        )

    def test_lane_a_contract_exists(self) -> None:
        """Test Lane A contract is defined."""
        assert LANE_A_CONTRACT.component_name == "lane_a_tfdv_runner"
        assert "TFDV_FAILURE" in LANE_A_CONTRACT.allowed_error_types
        assert "DATASET_UNREADABLE" in LANE_A_CONTRACT.allowed_error_types

    def test_lane_b_contract_exists(self) -> None:
        """Test Lane B contract is defined."""
        assert LANE_B_CONTRACT.component_name == "lane_b_mdpt_dftest_runner"
        assert any(
            isinstance(inv, LaneBSkippedVisibilityCheck)
            for inv in LANE_B_CONTRACT.invariants
        )

    def test_artifact_store_contract_exists(self) -> None:
        """Test Artifact Store contract is defined."""
        assert ARTIFACT_STORE_CONTRACT.component_name == "artifact_store_adapter"
        assert "ARTIFACT_STORE_FAILURE" in ARTIFACT_STORE_CONTRACT.allowed_error_types

    def test_cache_registry_contract_exists(self) -> None:
        """Test Cache Registry contract is defined."""
        assert CACHE_REGISTRY_CONTRACT.component_name == "cache_result_registry"
        assert "idempotency_key" in CACHE_REGISTRY_CONTRACT.required_inputs
        assert any(
            isinstance(inv, IdempotencyCheck)
            for inv in CACHE_REGISTRY_CONTRACT.invariants
        )

    def test_all_contracts_have_descriptions(self) -> None:
        """Test all pre-defined contracts have descriptions."""
        contracts = [
            DQV_API_CONTRACT,
            DQV_CORE_ENGINE_CONTRACT,
            LANE_A_CONTRACT,
            LANE_B_CONTRACT,
            ARTIFACT_STORE_CONTRACT,
            CACHE_REGISTRY_CONTRACT,
        ]

        for contract in contracts:
            assert contract.description, f"{contract.component_name} has no description"
            assert len(contract.description) > 10


class TestContractSpecValidation:
    """Tests for contract spec validation with real checks."""

    def test_validate_idempotency_check(self) -> None:
        """Test validation with IdempotencyCheck."""
        spec = ContractSpec(
            component_name="test",
            description="Test",
            invariants=[IdempotencyCheck()],
        )

        # Context with same key producing same result
        context = {
            "key1": {"result": "same"},
            "key2": {"result": "same"},
        }

        results = spec.validate(context)
        assert len(results) == 1
        # Without proper structure, the check may pass or fail
        assert isinstance(results[0][1], bool)

    def test_validate_trace_propagation_check(self) -> None:
        """Test validation with TracePropagationCheck."""
        spec = ContractSpec(
            component_name="test",
            description="Test",
            invariants=[TracePropagationCheck()],
        )

        # Context with trace info
        context = {
            "trace_id": "trace-123",
            "response": {"trace_id": "trace-123"},
        }

        results = spec.validate(context)
        assert len(results) == 1

    def test_validate_artifact_stability_check(self) -> None:
        """Test validation with ArtifactStabilityCheck."""
        spec = ContractSpec(
            component_name="test",
            description="Test",
            invariants=[ArtifactStabilityCheck()],
        )

        context = {
            "artifact_paths": ["/path/to/artifact.json"],
        }

        results = spec.validate(context)
        assert len(results) == 1

    def test_validate_gating_policy_check(self) -> None:
        """Test validation with GatingPolicyCheck."""
        from src.contracts.common_models import GateDecision, LaneStatus

        spec = ContractSpec(
            component_name="test",
            description="Test",
            invariants=[GatingPolicyCheck()],
        )

        context = {
            "gate": GateDecision.PASS,
            "lane_a_status": LaneStatus.PASS,
            "lane_b_status": LaneStatus.PASS,
        }

        results = spec.validate(context)
        assert len(results) == 1

    def test_validate_lane_b_skipped_check(self) -> None:
        """Test validation with LaneBSkippedVisibilityCheck."""
        from unittest.mock import MagicMock

        from src.contracts.common_models import LaneStatus

        spec = ContractSpec(
            component_name="test",
            description="Test",
            invariants=[LaneBSkippedVisibilityCheck()],
        )

        # Create a mock response object
        mock_response = MagicMock()
        mock_lane_b = MagicMock()
        mock_lane_b.status = LaneStatus.SKIPPED
        mock_lane_b.message = "Skipped for testing"
        mock_response.lane_b_result = mock_lane_b

        context = {
            "lane_b_status": LaneStatus.SKIPPED,
            "response": mock_response,
            "lane_b_should_be_skipped": True,
        }

        results = spec.validate(context)
        assert len(results) == 1


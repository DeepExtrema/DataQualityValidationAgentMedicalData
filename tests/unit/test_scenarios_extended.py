"""Extended tests for evaluation scenarios to boost coverage."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from src.evaluation_harness.scenarios import (
    E2EScenario,
    ScenarioStep,
    create_clean_fixture_scenario,
    create_failure_injection_scenario,
)


class TestCreateCleanFixtureScenario:
    """Tests for create_clean_fixture_scenario factory."""

    def test_creates_scenario_with_correct_name(self) -> None:
        """Test scenario has correct name."""
        mock_service = MagicMock()
        scenario = create_clean_fixture_scenario(
            service_factory=lambda: mock_service,
            fixture_path="/fixtures/clean",
        )

        assert scenario.name == "E2E_CleanFixtures_ExpectPass"

    def test_creates_scenario_with_correct_description(self) -> None:
        """Test scenario has correct description."""
        mock_service = MagicMock()
        scenario = create_clean_fixture_scenario(
            service_factory=lambda: mock_service,
            fixture_path="/fixtures/clean",
        )

        assert "clean" in scenario.description.lower()
        assert "PASS" in scenario.description

    def test_scenario_setup_returns_context(self) -> None:
        """Test scenario setup returns correct context."""
        mock_service = MagicMock()
        scenario = create_clean_fixture_scenario(
            service_factory=lambda: mock_service,
            fixture_path="/fixtures/clean",
        )

        context = scenario.setup()
        assert "service" in context
        assert "fixture_path" in context
        assert context["fixture_path"] == "/fixtures/clean"

    def test_scenario_has_invoke_validation_step(self) -> None:
        """Test scenario has validation step."""
        mock_service = MagicMock()
        scenario = create_clean_fixture_scenario(
            service_factory=lambda: mock_service,
            fixture_path="/fixtures/clean",
        )

        steps = scenario.get_steps()
        assert len(steps) == 1
        assert steps[0].name == "invoke_validation"

    def test_scenario_step_has_assertions(self) -> None:
        """Test validation step has assertions."""
        mock_service = MagicMock()
        scenario = create_clean_fixture_scenario(
            service_factory=lambda: mock_service,
            fixture_path="/fixtures/clean",
        )

        steps = scenario.get_steps()
        assert len(steps[0].assertions) == 2


class TestCreateFailureInjectionScenario:
    """Tests for create_failure_injection_scenario factory."""

    def test_creates_scenario_with_correct_name(self) -> None:
        """Test scenario has correct name."""
        mock_service = MagicMock()
        scenario = create_failure_injection_scenario(
            service_factory=lambda: mock_service,
            corrupt_fixture_path="/fixtures/corrupt",
            expected_error_retryable=False,
        )

        assert scenario.name == "E2E_CorruptFixtures_ExpectError"

    def test_creates_scenario_with_correct_description(self) -> None:
        """Test scenario has correct description."""
        mock_service = MagicMock()
        scenario = create_failure_injection_scenario(
            service_factory=lambda: mock_service,
            corrupt_fixture_path="/fixtures/corrupt",
            expected_error_retryable=True,
        )

        assert "corrupt" in scenario.description.lower() or "error" in scenario.description.lower()

    def test_scenario_setup_returns_context(self) -> None:
        """Test scenario setup returns correct context."""
        mock_service = MagicMock()
        scenario = create_failure_injection_scenario(
            service_factory=lambda: mock_service,
            corrupt_fixture_path="/fixtures/corrupt",
            expected_error_retryable=False,
        )

        context = scenario.setup()
        assert "service" in context
        assert "fixture_path" in context
        assert context["fixture_path"] == "/fixtures/corrupt"

    def test_scenario_has_invoke_step(self) -> None:
        """Test scenario has invocation step."""
        mock_service = MagicMock()
        scenario = create_failure_injection_scenario(
            service_factory=lambda: mock_service,
            corrupt_fixture_path="/fixtures/corrupt",
            expected_error_retryable=False,
        )

        steps = scenario.get_steps()
        assert len(steps) == 1
        assert steps[0].name == "invoke_with_corrupt_data"

    def test_scenario_step_has_error_assertions(self) -> None:
        """Test step has error and retryability assertions."""
        mock_service = MagicMock()
        scenario = create_failure_injection_scenario(
            service_factory=lambda: mock_service,
            corrupt_fixture_path="/fixtures/corrupt",
            expected_error_retryable=True,
        )

        steps = scenario.get_steps()
        assert len(steps[0].assertions) == 2


class TestScenarioAssertions:
    """Tests for scenario assertion functions."""

    def test_clean_fixture_success_assertion_pass(self) -> None:
        """Test success assertion passes for correct response."""
        from src.contracts.common_models import GateDecision
        from src.contracts.dqv_models import DQVArtifacts, DQVSuccessResponse

        mock_service = MagicMock()
        scenario = create_clean_fixture_scenario(
            service_factory=lambda: mock_service,
            fixture_path="/fixtures",
        )

        steps = scenario.get_steps()
        success_check = steps[0].assertions[0]

        response = DQVSuccessResponse(
            trace_id="t1",
            run_id="r1",
            idempotency_key="k1",
            gate=GateDecision.PASS,
            quality_score=1.0,
            lane_a_result=None,
            lane_b_result=None,
            artifacts=DQVArtifacts(),
            total_latency_ms=100,
            cached=False,
        )

        passed, msg = success_check(response)
        assert passed is True

    def test_clean_fixture_gate_assertion_pass(self) -> None:
        """Test gate assertion passes for PASS gate."""
        from src.contracts.common_models import GateDecision
        from src.contracts.dqv_models import DQVArtifacts, DQVSuccessResponse

        mock_service = MagicMock()
        scenario = create_clean_fixture_scenario(
            service_factory=lambda: mock_service,
            fixture_path="/fixtures",
        )

        steps = scenario.get_steps()
        gate_check = steps[0].assertions[1]

        response = DQVSuccessResponse(
            trace_id="t1",
            run_id="r1",
            idempotency_key="k1",
            gate=GateDecision.PASS,
            quality_score=1.0,
            lane_a_result=None,
            lane_b_result=None,
            artifacts=DQVArtifacts(),
            total_latency_ms=100,
            cached=False,
        )

        passed, msg = gate_check(response)
        assert passed is True

    def test_failure_injection_error_assertion_pass(self) -> None:
        """Test error assertion passes for error response."""
        from src.contracts.common_models import ErrorPayload, ErrorType
        from src.contracts.dqv_models import DQVErrorResponse

        mock_service = MagicMock()
        scenario = create_failure_injection_scenario(
            service_factory=lambda: mock_service,
            corrupt_fixture_path="/fixtures/corrupt",
            expected_error_retryable=False,
        )

        steps = scenario.get_steps()
        error_check = steps[0].assertions[0]

        response = DQVErrorResponse(
            trace_id="t1",
            run_id="r1",
            error=ErrorPayload(
                error_type=ErrorType.CORRUPT_INPUT,
                message="Corrupt",
                retryable=False,
            ),
        )

        passed, msg = error_check(response)
        assert passed is True

    def test_failure_injection_retryability_assertion_pass(self) -> None:
        """Test retryability assertion passes for correct retryable flag."""
        from src.contracts.common_models import ErrorPayload, ErrorType
        from src.contracts.dqv_models import DQVErrorResponse

        mock_service = MagicMock()
        scenario = create_failure_injection_scenario(
            service_factory=lambda: mock_service,
            corrupt_fixture_path="/fixtures/corrupt",
            expected_error_retryable=False,
        )

        steps = scenario.get_steps()
        retry_check = steps[0].assertions[1]

        response = DQVErrorResponse(
            trace_id="t1",
            run_id="r1",
            error=ErrorPayload(
                error_type=ErrorType.CORRUPT_INPUT,
                message="Corrupt",
                retryable=False,
            ),
        )

        passed, msg = retry_check(response)
        assert passed is True

    def test_failure_injection_retryability_assertion_fail(self) -> None:
        """Test retryability assertion fails for wrong retryable flag."""
        from src.contracts.common_models import ErrorPayload, ErrorType
        from src.contracts.dqv_models import DQVErrorResponse

        mock_service = MagicMock()
        scenario = create_failure_injection_scenario(
            service_factory=lambda: mock_service,
            corrupt_fixture_path="/fixtures/corrupt",
            expected_error_retryable=True,  # Expecting retryable
        )

        steps = scenario.get_steps()
        retry_check = steps[0].assertions[1]

        response = DQVErrorResponse(
            trace_id="t1",
            run_id="r1",
            error=ErrorPayload(
                error_type=ErrorType.CORRUPT_INPUT,
                message="Corrupt",
                retryable=False,  # But got non-retryable
            ),
        )

        passed, msg = retry_check(response)
        assert passed is False


class TestScenarioInvocations:
    """Test scenario invocations with mocked services."""

    def test_clean_fixture_invoke_creates_request(self) -> None:
        """Test clean fixture invocation creates proper request."""
        mock_service = MagicMock()
        scenario = create_clean_fixture_scenario(
            service_factory=lambda: mock_service,
            fixture_path="/tmp/fixtures",
        )

        context = scenario.setup()
        steps = scenario.get_steps()
        step = steps[0]

        # Invoke the action
        step.action(**context)

        # Verify service was called
        mock_service.validate.assert_called_once()

    def test_failure_injection_invoke_creates_request(self) -> None:
        """Test failure injection invocation creates proper request."""
        mock_service = MagicMock()
        scenario = create_failure_injection_scenario(
            service_factory=lambda: mock_service,
            corrupt_fixture_path="/tmp/corrupt",
            expected_error_retryable=False,
        )

        context = scenario.setup()
        steps = scenario.get_steps()
        step = steps[0]

        # Invoke the action
        step.action(**context)

        # Verify service was called
        mock_service.validate.assert_called_once()

"""Unit tests for evaluation scenarios."""

from __future__ import annotations

from typing import Any

import pytest

from src.evaluation_harness.scenarios import (
    E2EScenario,
    Scenario,
    ScenarioStep,
    create_clean_fixture_scenario,
    create_failure_injection_scenario,
)


class TestScenarioStep:
    """Tests for ScenarioStep dataclass."""

    def test_step_basic(self) -> None:
        """Test basic step creation."""
        def action() -> str:
            return "done"

        step = ScenarioStep(
            name="test-step",
            description="A test step",
            action=action,
        )

        assert step.name == "test-step"
        assert step.description == "A test step"
        assert step.action() == "done"
        assert step.assertions == []

    def test_step_with_assertions(self) -> None:
        """Test step with assertions."""
        def action() -> int:
            return 42

        def check_value(result: Any) -> tuple[bool, str]:
            return result == 42, "Value check"

        step = ScenarioStep(
            name="test-step",
            description="A test step",
            action=action,
            assertions=[check_value],
        )

        assert len(step.assertions) == 1
        passed, msg = step.assertions[0](42)
        assert passed is True


class TestE2EScenario:
    """Tests for E2EScenario class."""

    def test_scenario_properties(self) -> None:
        """Test scenario name and description."""
        scenario = E2EScenario(
            name="Test Scenario",
            description="A test scenario",
            setup_fn=lambda: {},
            steps=[],
        )

        assert scenario.name == "Test Scenario"
        assert scenario.description == "A test scenario"

    def test_scenario_setup(self) -> None:
        """Test scenario setup function."""
        setup_data = {"key": "value", "count": 42}

        scenario = E2EScenario(
            name="Test",
            description="Test",
            setup_fn=lambda: setup_data,
            steps=[],
        )

        context = scenario.setup()
        assert context == setup_data

    def test_scenario_get_steps(self) -> None:
        """Test scenario get_steps."""
        step = ScenarioStep(
            name="step1",
            description="First step",
            action=lambda: "done",
        )

        scenario = E2EScenario(
            name="Test",
            description="Test",
            setup_fn=lambda: {},
            steps=[step],
        )

        steps = scenario.get_steps()
        assert len(steps) == 1
        assert steps[0].name == "step1"

    def test_scenario_teardown_default(self) -> None:
        """Test default teardown does nothing."""
        scenario = E2EScenario(
            name="Test",
            description="Test",
            setup_fn=lambda: {},
            steps=[],
        )

        # Should not raise
        scenario.teardown({"any": "context"})

    def test_scenario_teardown_custom(self) -> None:
        """Test custom teardown function."""
        cleanup_called = []

        def cleanup(ctx: dict[str, Any]) -> None:
            cleanup_called.append(ctx.get("key"))

        scenario = E2EScenario(
            name="Test",
            description="Test",
            setup_fn=lambda: {"key": "cleaned"},
            steps=[],
            teardown_fn=cleanup,
        )

        scenario.teardown({"key": "cleaned"})
        assert cleanup_called == ["cleaned"]

    def test_scenario_run_empty_steps(self) -> None:
        """Test running scenario with no steps."""
        scenario = E2EScenario(
            name="Empty",
            description="Empty scenario",
            setup_fn=lambda: {},
            steps=[],
        )

        passed, results = scenario.run()
        assert passed is True
        assert results == []

    def test_scenario_run_success(self) -> None:
        """Test running scenario with successful steps."""
        def action_add(**ctx: Any) -> int:
            return ctx.get("value", 0) + 10

        def check_result(result: Any) -> tuple[bool, str]:
            return result >= 10, "Result should be >= 10"

        step = ScenarioStep(
            name="add",
            description="Add 10",
            action=action_add,
            assertions=[check_result],
        )

        scenario = E2EScenario(
            name="Success",
            description="Successful scenario",
            setup_fn=lambda: {"value": 5},
            steps=[step],
        )

        passed, results = scenario.run()
        assert passed is True
        assert len(results) == 1
        assert results[0][0] == "add"
        assert results[0][1] is True

    def test_scenario_run_assertion_failure(self) -> None:
        """Test scenario with failing assertion."""
        def action() -> int:
            return 5

        def check_high(result: Any) -> tuple[bool, str]:
            return result > 100, "Value should be > 100"

        step = ScenarioStep(
            name="check",
            description="Check value",
            action=action,
            assertions=[check_high],
        )

        scenario = E2EScenario(
            name="Fail",
            description="Failing scenario",
            setup_fn=lambda: {},
            steps=[step],
        )

        passed, results = scenario.run()
        assert passed is False
        assert len(results) == 1
        assert results[0][0] == "check"
        assert results[0][1] is False
        assert "100" in results[0][2]

    def test_scenario_run_step_exception(self) -> None:
        """Test scenario when step raises exception."""
        def failing_action(**ctx: Any) -> None:
            raise ValueError("Test error")

        step = ScenarioStep(
            name="fail",
            description="Failing step",
            action=failing_action,
        )

        scenario = E2EScenario(
            name="Exception",
            description="Exception scenario",
            setup_fn=lambda: {},
            steps=[step],
        )

        passed, results = scenario.run()
        assert passed is False
        assert len(results) == 1
        assert "exception" in results[0][2].lower()

    def test_scenario_run_multiple_assertions(self) -> None:
        """Test step with multiple assertions."""
        def action() -> dict[str, int]:
            return {"a": 10, "b": 20}

        def check_a(result: Any) -> tuple[bool, str]:
            return result["a"] == 10, "a should be 10"

        def check_b(result: Any) -> tuple[bool, str]:
            return result["b"] == 20, "b should be 20"

        step = ScenarioStep(
            name="multi",
            description="Multiple checks",
            action=action,
            assertions=[check_a, check_b],
        )

        scenario = E2EScenario(
            name="Multi",
            description="Multi-assertion scenario",
            setup_fn=lambda: {},
            steps=[step],
        )

        passed, results = scenario.run()
        assert passed is True

    def test_scenario_run_context_propagation(self) -> None:
        """Test that context and last_result propagate between steps."""
        def step1_action(**ctx: Any) -> int:
            return ctx.get("initial", 0) + 1

        def step2_action(**ctx: Any) -> int:
            last = ctx.get("last_result", 0)
            return last * 2

        step1 = ScenarioStep(
            name="step1",
            description="First",
            action=step1_action,
        )
        step2 = ScenarioStep(
            name="step2",
            description="Second",
            action=step2_action,
        )

        scenario = E2EScenario(
            name="Chain",
            description="Chained steps",
            setup_fn=lambda: {"initial": 5},
            steps=[step1, step2],
        )

        passed, results = scenario.run()
        assert passed is True
        assert len(results) == 2

    def test_scenario_teardown_called_on_success(self) -> None:
        """Test teardown is called after successful run."""
        teardown_ctx = {}

        def teardown(ctx: dict[str, Any]) -> None:
            teardown_ctx["called"] = True
            teardown_ctx["last_result"] = ctx.get("last_result")

        scenario = E2EScenario(
            name="Test",
            description="Test",
            setup_fn=lambda: {},
            steps=[ScenarioStep(name="s", description="s", action=lambda: "result")],
            teardown_fn=teardown,
        )

        scenario.run()
        assert teardown_ctx["called"] is True
        assert teardown_ctx["last_result"] == "result"

    def test_scenario_teardown_called_on_failure(self) -> None:
        """Test teardown is called after failed run."""
        teardown_called = [False]

        def teardown(ctx: dict[str, Any]) -> None:
            teardown_called[0] = True

        def fail(**ctx: Any) -> None:
            raise RuntimeError("fail")

        scenario = E2EScenario(
            name="Test",
            description="Test",
            setup_fn=lambda: {},
            steps=[ScenarioStep(name="s", description="s", action=fail)],
            teardown_fn=teardown,
        )

        scenario.run()
        assert teardown_called[0] is True


class TestConcreteScenarioCreation:
    """Tests for scenario factory functions."""

    def test_create_clean_fixture_scenario(self) -> None:
        """Test creating clean fixture scenario."""
        from unittest.mock import MagicMock

        mock_service = MagicMock()
        mock_response = MagicMock()
        mock_response.gate.value = "PASS"

        from src.contracts.common_models import GateDecision
        mock_response.gate = GateDecision.PASS

        mock_service.validate.return_value = mock_response

        scenario = create_clean_fixture_scenario(
            service_factory=lambda: mock_service,
            fixture_path="/tmp/fixtures",
        )

        assert scenario.name == "E2E_CleanFixtures_ExpectPass"
        assert "clean" in scenario.description.lower()
        assert len(scenario.get_steps()) == 1

    def test_create_failure_injection_scenario(self) -> None:
        """Test creating failure injection scenario."""
        from unittest.mock import MagicMock

        mock_service = MagicMock()

        scenario = create_failure_injection_scenario(
            service_factory=lambda: mock_service,
            corrupt_fixture_path="/tmp/corrupt",
            expected_error_retryable=False,
        )

        assert scenario.name == "E2E_CorruptFixtures_ExpectError"
        assert len(scenario.get_steps()) == 1


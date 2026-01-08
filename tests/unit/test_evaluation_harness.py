"""Unit tests for Evaluation Harness components.

Tests checks, scenarios, test suites, and contract specs.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from src.contracts.common_models import GateDecision, LaneStatus
from src.contracts.dqv_models import DQVArtifacts, DQVSuccessResponse, LaneResult


# ============================================
# Fixture Helpers
# ============================================


def create_mock_response(
    *,
    trace_id: str = "test-trace",
    run_id: str = "test-run",
    idempotency_key: str = "test-key",
    gate: GateDecision = GateDecision.PASS,
    cached: bool = False,
    lane_b_status: LaneStatus | None = None,
    lane_b_message: str | None = None,
) -> DQVSuccessResponse:
    """Create a mock DQVSuccessResponse."""
    lane_b_result = None
    if lane_b_status is not None:
        lane_b_result = LaneResult(
            lane_name="lane_b",
            status=lane_b_status,
            message=lane_b_message,
        )

    return DQVSuccessResponse(
        trace_id=trace_id,
        run_id=run_id,
        idempotency_key=idempotency_key,
        gate=gate,
        cached=cached,
        artifacts=DQVArtifacts(),
        lane_b_result=lane_b_result,
    )


# ============================================
# Checks Tests
# ============================================


class TestIdempotencyCheck:
    """Tests for IdempotencyCheck."""

    def test_name(self) -> None:
        """IdempotencyCheck should have correct name."""
        from src.evaluation_harness.checks import IdempotencyCheck

        check = IdempotencyCheck()
        assert check.name == "idempotency"

    def test_passes_with_matching_responses(self) -> None:
        """IdempotencyCheck should pass when responses match."""
        from src.evaluation_harness.checks import IdempotencyCheck

        response1 = create_mock_response(idempotency_key="key-1", cached=False)
        response2 = create_mock_response(idempotency_key="key-1", cached=True)

        check = IdempotencyCheck()
        passed, message = check.check({
            "response1": response1,
            "response2": response2,
        })

        assert passed is True
        assert "passed" in message.lower()

    def test_fails_with_different_idempotency_keys(self) -> None:
        """IdempotencyCheck should fail when keys differ."""
        from src.evaluation_harness.checks import IdempotencyCheck

        response1 = create_mock_response(idempotency_key="key-1")
        response2 = create_mock_response(idempotency_key="key-2", cached=True)

        check = IdempotencyCheck()
        passed, message = check.check({
            "response1": response1,
            "response2": response2,
        })

        assert passed is False
        assert "keys differ" in message.lower()

    def test_fails_with_different_gates(self) -> None:
        """IdempotencyCheck should fail when gates differ."""
        from src.evaluation_harness.checks import IdempotencyCheck

        response1 = create_mock_response(gate=GateDecision.PASS)
        response2 = create_mock_response(gate=GateDecision.WARN, cached=True)

        check = IdempotencyCheck()
        passed, message = check.check({
            "response1": response1,
            "response2": response2,
        })

        assert passed is False
        assert "gate" in message.lower()

    def test_fails_when_not_cached(self) -> None:
        """IdempotencyCheck should fail when second response is not cached."""
        from src.evaluation_harness.checks import IdempotencyCheck

        response1 = create_mock_response()
        response2 = create_mock_response(cached=False)  # Should be cached

        check = IdempotencyCheck()
        passed, message = check.check({
            "response1": response1,
            "response2": response2,
        })

        assert passed is False
        assert "cache" in message.lower()

    def test_fails_with_missing_context(self) -> None:
        """IdempotencyCheck should fail when context is missing responses."""
        from src.evaluation_harness.checks import IdempotencyCheck

        check = IdempotencyCheck()

        passed, message = check.check({})
        assert passed is False
        assert "missing" in message.lower()

        passed, message = check.check({"response1": create_mock_response()})
        assert passed is False


class TestTracePropagationCheck:
    """Tests for TracePropagationCheck."""

    def test_name(self) -> None:
        """TracePropagationCheck should have correct name."""
        from src.evaluation_harness.checks import TracePropagationCheck

        check = TracePropagationCheck()
        assert check.name == "trace_propagation"

    def test_passes_with_matching_trace_ids(self) -> None:
        """TracePropagationCheck should pass when all events have correct trace_id."""
        from src.contracts.common_models import (
            ComponentName,
            TelemetryEvent,
            TelemetryEventType,
            TelemetryStatus,
        )
        from src.evaluation_harness.checks import TracePropagationCheck

        events = [
            TelemetryEvent(
                event_type=TelemetryEventType.DQV_STARTED,
                trace_id="trace-123",
                run_id="run-1",
                component=ComponentName.DQV_CORE_ENGINE,
                status=TelemetryStatus.STARTED,
                idempotency_key="key-1",
            ),
            TelemetryEvent(
                event_type=TelemetryEventType.DQV_COMPLETED,
                trace_id="trace-123",
                run_id="run-1",
                component=ComponentName.DQV_CORE_ENGINE,
                status=TelemetryStatus.OK,
                idempotency_key="key-1",
            ),
        ]

        check = TracePropagationCheck()
        passed, message = check.check({
            "expected_trace_id": "trace-123",
            "events": events,
        })

        assert passed is True

    def test_fails_with_wrong_trace_id(self) -> None:
        """TracePropagationCheck should fail when event has wrong trace_id."""
        from src.contracts.common_models import (
            ComponentName,
            TelemetryEvent,
            TelemetryEventType,
            TelemetryStatus,
        )
        from src.evaluation_harness.checks import TracePropagationCheck

        events = [
            TelemetryEvent(
                event_type=TelemetryEventType.DQV_STARTED,
                trace_id="trace-123",
                run_id="run-1",
                component=ComponentName.DQV_CORE_ENGINE,
                status=TelemetryStatus.STARTED,
                idempotency_key="k1",
            ),
            TelemetryEvent(
                event_type=TelemetryEventType.DQV_COMPLETED,
                trace_id="trace-WRONG",  # Wrong!
                run_id="run-1",
                component=ComponentName.DQV_CORE_ENGINE,
                status=TelemetryStatus.OK,
                idempotency_key="k1",
            ),
        ]

        check = TracePropagationCheck()
        passed, message = check.check({
            "expected_trace_id": "trace-123",
            "events": events,
        })

        assert passed is False
        assert "trace-WRONG" in message

    def test_fails_with_no_events(self) -> None:
        """TracePropagationCheck should fail when no events."""
        from src.evaluation_harness.checks import TracePropagationCheck

        check = TracePropagationCheck()
        passed, message = check.check({
            "expected_trace_id": "trace-123",
            "events": [],
        })

        assert passed is False
        assert "no events" in message.lower()

    def test_fails_with_missing_trace_id(self) -> None:
        """TracePropagationCheck should fail when expected_trace_id missing."""
        from src.evaluation_harness.checks import TracePropagationCheck

        check = TracePropagationCheck()
        passed, message = check.check({"events": []})

        assert passed is False
        assert "missing" in message.lower()


class TestArtifactStabilityCheck:
    """Tests for ArtifactStabilityCheck."""

    def test_name(self) -> None:
        """ArtifactStabilityCheck should have correct name."""
        from src.evaluation_harness.checks import ArtifactStabilityCheck

        check = ArtifactStabilityCheck()
        assert check.name == "artifact_stability"

    def test_passes_with_stable_uris(self) -> None:
        """ArtifactStabilityCheck should pass when URIs match."""
        from src.evaluation_harness.checks import ArtifactStabilityCheck

        uris = {"schema": "file://schema.pbtxt", "stats": "file://stats.pbtxt"}

        check = ArtifactStabilityCheck()
        passed, message = check.check({
            "idempotency_key": "key-1",
            "artifact_uris_run1": uris,
            "artifact_uris_run2": uris.copy(),
        })

        assert passed is True

    def test_fails_with_different_uris(self) -> None:
        """ArtifactStabilityCheck should fail when URIs differ."""
        from src.evaluation_harness.checks import ArtifactStabilityCheck

        check = ArtifactStabilityCheck()
        passed, message = check.check({
            "idempotency_key": "key-1",
            "artifact_uris_run1": {"schema": "file://schema1.pbtxt"},
            "artifact_uris_run2": {"schema": "file://schema2.pbtxt"},
        })

        assert passed is False
        assert "differs" in message.lower()

    def test_fails_with_different_keys(self) -> None:
        """ArtifactStabilityCheck should fail when artifact keys differ."""
        from src.evaluation_harness.checks import ArtifactStabilityCheck

        check = ArtifactStabilityCheck()
        passed, message = check.check({
            "idempotency_key": "key-1",
            "artifact_uris_run1": {"schema": "file://schema.pbtxt"},
            "artifact_uris_run2": {"stats": "file://stats.pbtxt"},
        })

        assert passed is False
        assert "keys differ" in message.lower()

    def test_fails_with_missing_key(self) -> None:
        """ArtifactStabilityCheck should fail when idempotency_key missing."""
        from src.evaluation_harness.checks import ArtifactStabilityCheck

        check = ArtifactStabilityCheck()
        passed, message = check.check({
            "artifact_uris_run1": {},
            "artifact_uris_run2": {},
        })

        assert passed is False
        assert "missing" in message.lower()


class TestLaneBSkippedVisibilityCheck:
    """Tests for LaneBSkippedVisibilityCheck."""

    def test_name(self) -> None:
        """LaneBSkippedVisibilityCheck should have correct name."""
        from src.evaluation_harness.checks import LaneBSkippedVisibilityCheck

        check = LaneBSkippedVisibilityCheck()
        assert check.name == "lane_b_skipped_visibility"

    def test_passes_when_skipped_is_visible(self) -> None:
        """Check should pass when skip is visible with message."""
        from src.evaluation_harness.checks import LaneBSkippedVisibilityCheck

        response = create_mock_response(
            lane_b_status=LaneStatus.SKIPPED,
            lane_b_message="Pack not available",
        )

        check = LaneBSkippedVisibilityCheck()
        passed, message = check.check({
            "response": response,
            "lane_b_should_be_skipped": True,
        })

        assert passed is True

    def test_fails_when_skip_is_silent(self) -> None:
        """Check should fail when lane_b_result is None (silent skip)."""
        from src.evaluation_harness.checks import LaneBSkippedVisibilityCheck

        response = create_mock_response()  # No lane_b_result

        check = LaneBSkippedVisibilityCheck()
        passed, message = check.check({
            "response": response,
            "lane_b_should_be_skipped": True,
        })

        assert passed is False
        assert "silent" in message.lower()

    def test_fails_when_skipped_no_message(self) -> None:
        """Check should fail when SKIPPED but no message."""
        from src.evaluation_harness.checks import LaneBSkippedVisibilityCheck

        response = create_mock_response(
            lane_b_status=LaneStatus.SKIPPED,
            lane_b_message=None,
        )

        check = LaneBSkippedVisibilityCheck()
        passed, message = check.check({
            "response": response,
            "lane_b_should_be_skipped": True,
        })

        assert passed is False
        assert "message" in message.lower()

    def test_passes_when_not_skipped(self) -> None:
        """Check should pass when lane B runs normally."""
        from src.evaluation_harness.checks import LaneBSkippedVisibilityCheck

        response = create_mock_response(
            lane_b_status=LaneStatus.PASS,
            lane_b_message="All tests passed",
        )

        check = LaneBSkippedVisibilityCheck()
        passed, message = check.check({
            "response": response,
            "lane_b_should_be_skipped": False,
        })

        assert passed is True


class TestGatingPolicyCheck:
    """Tests for GatingPolicyCheck."""

    def test_name(self) -> None:
        """GatingPolicyCheck should have correct name."""
        from src.evaluation_harness.checks import GatingPolicyCheck

        check = GatingPolicyCheck()
        assert check.name == "gating_policy"

    def test_passes_with_expected_gate(self) -> None:
        """Check should pass when gate matches expected."""
        from src.evaluation_harness.checks import GatingPolicyCheck

        response = create_mock_response(gate=GateDecision.PASS)

        check = GatingPolicyCheck()
        passed, message = check.check({
            "response": response,
            "expected_gate": GateDecision.PASS,
        })

        assert passed is True

    def test_fails_with_wrong_gate(self) -> None:
        """Check should fail when gate doesn't match."""
        from src.evaluation_harness.checks import GatingPolicyCheck

        response = create_mock_response(gate=GateDecision.WARN)

        check = GatingPolicyCheck()
        passed, message = check.check({
            "response": response,
            "expected_gate": GateDecision.PASS,
        })

        assert passed is False
        assert "PASS" in message
        assert "WARN" in message

    def test_fails_with_missing_context(self) -> None:
        """Check should fail when context missing."""
        from src.evaluation_harness.checks import GatingPolicyCheck

        check = GatingPolicyCheck()

        passed, message = check.check({})
        assert passed is False

        passed, message = check.check({"response": create_mock_response()})
        assert passed is False


# ============================================
# Scenarios Tests
# ============================================


class TestScenarioStep:
    """Tests for ScenarioStep."""

    def test_scenario_step_creation(self) -> None:
        """ScenarioStep should store properties."""
        from src.evaluation_harness.scenarios import ScenarioStep

        def action() -> str:
            return "result"

        step = ScenarioStep(
            name="test_step",
            description="A test step",
            action=action,
        )

        assert step.name == "test_step"
        assert step.description == "A test step"


class TestE2EScenario:
    """Tests for E2EScenario."""

    def test_scenario_properties(self) -> None:
        """E2EScenario should have name and description."""
        from src.evaluation_harness.scenarios import E2EScenario

        scenario = E2EScenario(
            name="Test Scenario",
            description="A test scenario",
            setup_fn=lambda: {},
            steps=[],
        )

        assert scenario.name == "Test Scenario"
        assert scenario.description == "A test scenario"

    def test_scenario_run_passing(self) -> None:
        """E2EScenario.run() should handle passing steps."""
        from src.evaluation_harness.scenarios import E2EScenario, ScenarioStep

        def passing_action(**kwargs: Any) -> str:
            return "success"

        def passing_assertion(result: Any) -> tuple[bool, str]:
            return True, "Passed"

        scenario = E2EScenario(
            name="Passing Scenario",
            description="All steps pass",
            setup_fn=lambda: {"key": "value"},
            steps=[
                ScenarioStep(
                    name="step1",
                    description="Step 1",
                    action=passing_action,
                    assertions=[passing_assertion],
                ),
            ],
        )

        overall_passed, results = scenario.run()

        assert overall_passed is True
        assert len(results) == 1
        assert results[0][1] is True  # passed

    def test_scenario_run_failing(self) -> None:
        """E2EScenario.run() should handle failing steps."""
        from src.evaluation_harness.scenarios import E2EScenario, ScenarioStep

        def action(**kwargs: Any) -> str:
            return "result"

        def failing_assertion(result: Any) -> tuple[bool, str]:
            return False, "Failed"

        scenario = E2EScenario(
            name="Failing Scenario",
            description="Step fails",
            setup_fn=lambda: {},
            steps=[
                ScenarioStep(
                    name="failing_step",
                    description="This step fails",
                    action=action,
                    assertions=[failing_assertion],
                ),
            ],
        )

        overall_passed, results = scenario.run()

        assert overall_passed is False
        assert len(results) == 1
        assert results[0][1] is False

    def test_scenario_run_exception(self) -> None:
        """E2EScenario.run() should handle exceptions in steps."""
        from src.evaluation_harness.scenarios import E2EScenario, ScenarioStep

        def raising_action(**kwargs: Any) -> None:
            raise ValueError("Test error")

        scenario = E2EScenario(
            name="Exception Scenario",
            description="Step raises",
            setup_fn=lambda: {},
            steps=[
                ScenarioStep(
                    name="raising_step",
                    description="This step raises",
                    action=raising_action,
                ),
            ],
        )

        overall_passed, results = scenario.run()

        assert overall_passed is False
        assert "exception" in results[0][2].lower()

    def test_scenario_teardown_called(self) -> None:
        """E2EScenario should call teardown."""
        from src.evaluation_harness.scenarios import E2EScenario

        teardown_called = []

        def teardown(context: dict[str, Any]) -> None:
            teardown_called.append(True)

        scenario = E2EScenario(
            name="Teardown Test",
            description="Tests teardown",
            setup_fn=lambda: {},
            steps=[],
            teardown_fn=teardown,
        )

        scenario.run()

        assert len(teardown_called) == 1


# ============================================
# Test Suites Tests
# ============================================


class TestTestCase:
    """Tests for TestCase."""

    def test_run_success(self) -> None:
        """TestCase.run() should return success."""
        from src.evaluation_harness.test_suites import SuiteTestCase

        def passing_test() -> tuple[bool, str]:
            return True, "Passed"

        test_case = SuiteTestCase(
            name="test_1",
            description="A passing test",
            test_fn=passing_test,
        )

        passed, message = test_case.run()
        assert passed is True
        assert message == "Passed"

    def test_run_failure(self) -> None:
        """TestCase.run() should return failure."""
        from src.evaluation_harness.test_suites import SuiteTestCase

        def failing_test() -> tuple[bool, str]:
            return False, "Failed"

        test_case = SuiteTestCase(
            name="test_1",
            description="A failing test",
            test_fn=failing_test,
        )

        passed, message = test_case.run()
        assert passed is False
        assert message == "Failed"

    def test_run_exception(self) -> None:
        """TestCase.run() should handle exceptions."""
        from src.evaluation_harness.test_suites import SuiteTestCase

        def raising_test() -> tuple[bool, str]:
            raise ValueError("Test error")

        test_case = SuiteTestCase(
            name="test_1",
            description="A raising test",
            test_fn=raising_test,
        )

        passed, message = test_case.run()
        assert passed is False
        assert "exception" in message.lower()


class TestComponentTestSuite:
    """Tests for ComponentTestSuite."""

    def test_suite_properties(self) -> None:
        """ComponentTestSuite should have name and component."""
        from src.evaluation_harness.test_suites import ComponentTestSuite

        suite = ComponentTestSuite(
            name="Test Suite",
            component="test_component",
        )

        assert suite.name == "Test Suite"
        assert suite.component == "test_component"

    def test_add_test_case(self) -> None:
        """ComponentTestSuite.add_test_case() should add tests."""
        from src.evaluation_harness.test_suites import ComponentTestSuite, SuiteTestCase

        suite = ComponentTestSuite(name="Suite", component="comp")

        test_case = SuiteTestCase(
            name="test_1",
            description="Test 1",
            test_fn=lambda: (True, "OK"),
        )

        suite.add_test_case(test_case)

        assert len(suite.get_test_cases()) == 1

    def test_add_test_convenience(self) -> None:
        """ComponentTestSuite.add_test() should add tests."""
        from src.evaluation_harness.test_suites import ComponentTestSuite

        suite = ComponentTestSuite(name="Suite", component="comp")

        suite.add_test(
            name="test_1",
            description="Test 1",
            test_fn=lambda: (True, "OK"),
            tags=["unit"],
        )

        tests = suite.get_test_cases()
        assert len(tests) == 1
        assert tests[0].name == "test_1"
        assert "unit" in tests[0].tags

    def test_run_all(self) -> None:
        """ComponentTestSuite.run_all() should run all tests."""
        from src.evaluation_harness.test_suites import ComponentTestSuite

        suite = ComponentTestSuite(name="Suite", component="comp")
        suite.add_test("test_1", "T1", lambda: (True, "OK"))
        suite.add_test("test_2", "T2", lambda: (False, "FAIL"))

        results = suite.run_all()

        assert len(results) == 2
        assert results[0][0] == "test_1"
        assert results[0][1] is True
        assert results[1][0] == "test_2"
        assert results[1][1] is False

    def test_run_by_tag(self) -> None:
        """ComponentTestSuite.run_by_tag() should filter by tag."""
        from src.evaluation_harness.test_suites import ComponentTestSuite

        suite = ComponentTestSuite(name="Suite", component="comp")
        suite.add_test("test_1", "T1", lambda: (True, "OK"), tags=["unit"])
        suite.add_test("test_2", "T2", lambda: (True, "OK"), tags=["integration"])

        results = suite.run_by_tag("unit")

        assert len(results) == 1
        assert results[0][0] == "test_1"


class TestCreateDQVAPITestSuite:
    """Tests for create_dqv_api_test_suite factory."""

    def test_factory_creates_suite(self) -> None:
        """create_dqv_api_test_suite() should create a suite."""
        from src.evaluation_harness.test_suites import create_dqv_api_test_suite

        suite = create_dqv_api_test_suite()

        assert suite.name == "DQV API/Interface Layer Tests"
        assert suite.component == "dqv_api_interface_layer"
        assert len(suite.get_test_cases()) > 0


# ============================================
# Contract Specs Tests
# ============================================


class TestContractSpecs:
    """Tests for contract specs module."""

    def test_contract_spec_imports(self) -> None:
        """Contract specs should be importable."""
        from src.evaluation_harness import contract_specs

        # Module should load without errors
        assert contract_specs is not None


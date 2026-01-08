"""Evaluation harness factory function tests.

ACM-EH-01: Factory function execution tests
Tests the factory functions that create component test suites.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from src.evaluation_harness.test_suites import (
    ComponentTestSuite,
    SuiteTestCase,
    create_dqv_api_test_suite,
)


class TestCreateDQVApiTestSuiteFactory:
    """ACM-EH-01: Tests for create_dqv_api_test_suite factory."""

    def test_factory_returns_component_test_suite(self) -> None:
        """Factory creates ComponentTestSuite instance."""
        suite = create_dqv_api_test_suite()

        assert isinstance(suite, ComponentTestSuite)

    def test_factory_suite_has_correct_name(self) -> None:
        """Suite has expected name."""
        suite = create_dqv_api_test_suite()

        assert suite.name == "DQV API/Interface Layer Tests"

    def test_factory_suite_has_correct_component(self) -> None:
        """Suite targets correct component."""
        suite = create_dqv_api_test_suite()

        assert suite.component == "dqv_api_interface_layer"

    def test_factory_suite_has_test_cases(self) -> None:
        """Suite contains test cases."""
        suite = create_dqv_api_test_suite()

        test_cases = suite.get_test_cases()
        assert len(test_cases) >= 2  # At least 2 tests defined

    def test_factory_test_cases_have_names(self) -> None:
        """Test cases have proper names."""
        suite = create_dqv_api_test_suite()

        test_cases = suite.get_test_cases()
        for tc in test_cases:
            assert tc.name is not None
            assert len(tc.name) > 0

    def test_factory_test_cases_have_descriptions(self) -> None:
        """Test cases have descriptions."""
        suite = create_dqv_api_test_suite()

        test_cases = suite.get_test_cases()
        for tc in test_cases:
            assert tc.description is not None
            assert len(tc.description) > 0

    def test_factory_test_cases_have_tags(self) -> None:
        """Test cases have tags for filtering."""
        suite = create_dqv_api_test_suite()

        test_cases = suite.get_test_cases()
        for tc in test_cases:
            assert isinstance(tc.tags, list)
            # Each test should have at least one tag
            assert len(tc.tags) >= 1

    def test_factory_test_api_hp_01_exists(self) -> None:
        """API-HP-01 test case exists."""
        suite = create_dqv_api_test_suite()

        test_cases = suite.get_test_cases()
        names = [tc.name for tc in test_cases]

        assert "API-HP-01" in names

    def test_factory_test_api_fm_01_exists(self) -> None:
        """API-FM-01 test case exists."""
        suite = create_dqv_api_test_suite()

        test_cases = suite.get_test_cases()
        names = [tc.name for tc in test_cases]

        assert "API-FM-01" in names


class TestFactoryTestValidRequestAccepted:
    """Test the test_valid_request_accepted function behavior."""

    def test_valid_request_accepted_with_success_response(self) -> None:
        """test_valid_request_accepted returns True for DQVSuccessResponse."""
        suite = create_dqv_api_test_suite()

        # Find the API-HP-01 test
        test_case = next(tc for tc in suite.get_test_cases() if tc.name == "API-HP-01")

        # Create mocks
        from src.contracts.common_models import GateDecision
        from src.contracts.dqv_models import DQVSuccessResponse

        mock_response = DQVSuccessResponse(
            trace_id="t1",
            run_id="r1",
            idempotency_key="k1",
            gate=GateDecision.PASS,
            quality_score=0.9,
            total_latency_ms=100,
            cached=False,
        )

        mock_service = MagicMock()
        mock_service.validate.return_value = mock_response

        mock_request = MagicMock()

        # Run test
        passed, message = test_case.run(service=mock_service, valid_request=mock_request)

        assert passed is True
        assert "accepted" in message.lower()

    def test_valid_request_accepted_with_error_response_fails(self) -> None:
        """test_valid_request_accepted returns False for DQVErrorResponse."""
        suite = create_dqv_api_test_suite()

        test_case = next(tc for tc in suite.get_test_cases() if tc.name == "API-HP-01")

        from src.contracts.common_models import ErrorPayload, ErrorType
        from src.contracts.dqv_models import DQVErrorResponse

        mock_response = DQVErrorResponse(
            trace_id="t1",
            run_id="r1",
            error=ErrorPayload(
                error_type=ErrorType.INVALID_REQUEST,
                message="Test error",
                retryable=False,
            ),
        )

        mock_service = MagicMock()
        mock_service.validate.return_value = mock_response

        mock_request = MagicMock()

        passed, message = test_case.run(service=mock_service, valid_request=mock_request)

        assert passed is False
        assert "DQVErrorResponse" in message


class TestFactoryTestInvalidRequestRejected:
    """Test the test_invalid_request_rejected function behavior."""

    def test_invalid_request_rejected_with_error_response(self) -> None:
        """test_invalid_request_rejected returns True for proper error."""
        suite = create_dqv_api_test_suite()

        test_case = next(tc for tc in suite.get_test_cases() if tc.name == "API-FM-01")

        from src.contracts.common_models import ErrorPayload, ErrorType
        from src.contracts.dqv_models import DQVErrorResponse

        mock_response = DQVErrorResponse(
            trace_id="t1",
            run_id="r1",
            error=ErrorPayload(
                error_type=ErrorType.INVALID_REQUEST,
                message="Invalid request",
                retryable=False,
            ),
        )

        mock_service = MagicMock()
        mock_service.validate.return_value = mock_response

        mock_request = MagicMock()

        passed, message = test_case.run(service=mock_service, invalid_request=mock_request)

        assert passed is True
        assert "rejected" in message.lower()

    def test_invalid_request_rejected_wrong_error_type(self) -> None:
        """test_invalid_request_rejected fails for wrong error type."""
        suite = create_dqv_api_test_suite()

        test_case = next(tc for tc in suite.get_test_cases() if tc.name == "API-FM-01")

        from src.contracts.common_models import ErrorPayload, ErrorType
        from src.contracts.dqv_models import DQVErrorResponse

        mock_response = DQVErrorResponse(
            trace_id="t1",
            run_id="r1",
            error=ErrorPayload(
                error_type=ErrorType.TFDV_FAILURE,  # Wrong error type
                message="TFDV failed",
                retryable=True,
            ),
        )

        mock_service = MagicMock()
        mock_service.validate.return_value = mock_response

        mock_request = MagicMock()

        passed, message = test_case.run(service=mock_service, invalid_request=mock_request)

        assert passed is False
        assert "Wrong error type" in message

    def test_invalid_request_rejected_success_response_fails(self) -> None:
        """test_invalid_request_rejected fails if success is returned."""
        suite = create_dqv_api_test_suite()

        test_case = next(tc for tc in suite.get_test_cases() if tc.name == "API-FM-01")

        from src.contracts.common_models import GateDecision
        from src.contracts.dqv_models import DQVSuccessResponse

        mock_response = DQVSuccessResponse(
            trace_id="t1",
            run_id="r1",
            idempotency_key="k1",
            gate=GateDecision.PASS,
            quality_score=0.9,
            total_latency_ms=100,
            cached=False,
        )

        mock_service = MagicMock()
        mock_service.validate.return_value = mock_response

        mock_request = MagicMock()

        passed, message = test_case.run(service=mock_service, invalid_request=mock_request)

        assert passed is False
        assert "DQVSuccessResponse" in message


class TestComponentTestSuiteRunAll:
    """Test ComponentTestSuite run_all method."""

    def test_run_all_executes_all_tests(self) -> None:
        """run_all executes all test cases."""
        suite = ComponentTestSuite(
            name="Test Suite",
            component="test_component",
        )

        # Add some test cases
        suite.add_test(
            name="Test-1",
            description="First test",
            test_fn=lambda: (True, "Passed"),
            tags=["unit"],
        )
        suite.add_test(
            name="Test-2",
            description="Second test",
            test_fn=lambda: (False, "Failed"),
            tags=["unit"],
        )

        results = suite.run_all()

        assert len(results) == 2
        assert results[0] == ("Test-1", True, "Passed")
        assert results[1] == ("Test-2", False, "Failed")

    def test_run_all_handles_exceptions(self) -> None:
        """run_all catches exceptions from test functions."""
        suite = ComponentTestSuite(
            name="Test Suite",
            component="test_component",
        )

        def raising_test() -> tuple[bool, str]:
            raise ValueError("Test explosion")

        suite.add_test(
            name="Exploding-Test",
            description="This test throws",
            test_fn=raising_test,
            tags=["unit"],
        )

        results = suite.run_all()

        assert len(results) == 1
        name, passed, message = results[0]
        assert name == "Exploding-Test"
        assert passed is False
        assert "exception" in message.lower()


class TestComponentTestSuiteRunByTag:
    """Test ComponentTestSuite run_by_tag method."""

    def test_run_by_tag_filters_correctly(self) -> None:
        """run_by_tag only runs tests with matching tag."""
        suite = ComponentTestSuite(
            name="Test Suite",
            component="test_component",
        )

        suite.add_test(
            name="Unit-Test-1",
            description="Unit test",
            test_fn=lambda: (True, "Unit passed"),
            tags=["unit"],
        )
        suite.add_test(
            name="Integration-Test-1",
            description="Integration test",
            test_fn=lambda: (True, "Integration passed"),
            tags=["integration"],
        )
        suite.add_test(
            name="Unit-Test-2",
            description="Another unit test",
            test_fn=lambda: (True, "Unit 2 passed"),
            tags=["unit", "fast"],
        )

        # Run only unit tests
        results = suite.run_by_tag("unit")

        assert len(results) == 2
        names = [r[0] for r in results]
        assert "Unit-Test-1" in names
        assert "Unit-Test-2" in names
        assert "Integration-Test-1" not in names

    def test_run_by_tag_returns_empty_for_no_matches(self) -> None:
        """run_by_tag returns empty list if no tests match."""
        suite = ComponentTestSuite(
            name="Test Suite",
            component="test_component",
        )

        suite.add_test(
            name="Test-1",
            description="Test",
            test_fn=lambda: (True, "OK"),
            tags=["unit"],
        )

        results = suite.run_by_tag("nonexistent_tag")

        assert len(results) == 0


class TestTestCaseExceptionHandling:
    """Test TestCase exception handling."""

    def test_test_case_catches_runtime_error(self) -> None:
        """TestCase.run catches RuntimeError."""

        def bad_test() -> tuple[bool, str]:
            raise RuntimeError("Boom")

        tc = SuiteTestCase(
            name="Bad Test",
            description="This throws",
            test_fn=bad_test,
        )

        passed, message = tc.run()

        assert passed is False
        assert "exception" in message.lower()
        assert "Boom" in message

    def test_test_case_catches_type_error(self) -> None:
        """TestCase.run catches TypeError."""

        def type_error_test() -> tuple[bool, str]:
            raise TypeError("Wrong type")

        tc = SuiteTestCase(
            name="Type Error Test",
            description="Type error",
            test_fn=type_error_test,
        )

        passed, message = tc.run()

        assert passed is False
        assert "Wrong type" in message

    def test_test_case_passes_kwargs(self) -> None:
        """TestCase.run passes kwargs to test function."""

        def kwargs_test(x: int, y: str) -> tuple[bool, str]:
            return True, f"Got x={x}, y={y}"

        tc = SuiteTestCase(
            name="Kwargs Test",
            description="Test kwargs",
            test_fn=kwargs_test,
        )

        passed, message = tc.run(x=42, y="hello")

        assert passed is True
        assert "x=42" in message
        assert "y=hello" in message


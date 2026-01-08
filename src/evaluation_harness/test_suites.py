"""TestSuite base classes and per-component suite objects.

TestSuites organize related tests and can be used with the evaluation harness
to run comprehensive validation of components.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class SuiteTestCase:
    """A single test case within a suite."""

    name: str
    description: str
    test_fn: Callable[..., tuple[bool, str]]
    tags: list[str] = field(default_factory=list)

    def run(self, **kwargs: Any) -> tuple[bool, str]:
        """Run the test case.

        Returns:
            Tuple of (passed, message)
        """
        try:
            return self.test_fn(**kwargs)
        except Exception as e:
            return False, f"Test raised exception: {e}"


class TestSuite(ABC):
    """Abstract base class for test suites."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the test suite."""
        ...

    @property
    @abstractmethod
    def component(self) -> str:
        """Component being tested."""
        ...

    @abstractmethod
    def get_test_cases(self) -> list[SuiteTestCase]:
        """Get all test cases in this suite."""
        ...

    def run_all(self, **kwargs: Any) -> list[tuple[str, bool, str]]:
        """Run all test cases.

        Returns:
            List of (test_name, passed, message) tuples
        """
        results: list[tuple[str, bool, str]] = []
        for test_case in self.get_test_cases():
            passed, message = test_case.run(**kwargs)
            results.append((test_case.name, passed, message))
        return results

    def run_by_tag(self, tag: str, **kwargs: Any) -> list[tuple[str, bool, str]]:
        """Run test cases with a specific tag.

        Returns:
            List of (test_name, passed, message) tuples
        """
        results: list[tuple[str, bool, str]] = []
        for test_case in self.get_test_cases():
            if tag in test_case.tags:
                passed, message = test_case.run(**kwargs)
                results.append((test_case.name, passed, message))
        return results


class ComponentTestSuite(TestSuite):
    """Concrete test suite for a specific component."""

    def __init__(
        self,
        name: str,
        component: str,
        test_cases: list[SuiteTestCase] | None = None,
    ) -> None:
        self._name = name
        self._component = component
        self._test_cases = test_cases or []

    @property
    def name(self) -> str:
        return self._name

    @property
    def component(self) -> str:
        return self._component

    def get_test_cases(self) -> list[SuiteTestCase]:
        return self._test_cases

    def add_test_case(self, test_case: SuiteTestCase) -> None:
        """Add a test case to the suite."""
        self._test_cases.append(test_case)

    def add_test(
        self,
        name: str,
        description: str,
        test_fn: Callable[..., tuple[bool, str]],
        tags: list[str] | None = None,
    ) -> None:
        """Convenience method to add a test case."""
        self._test_cases.append(
            SuiteTestCase(
                name=name,
                description=description,
                test_fn=test_fn,
                tags=tags or [],
            )
        )


# ============================================
# Factory functions for component test suites
# ============================================


def create_dqv_api_test_suite() -> ComponentTestSuite:
    """Create test suite for DQV API/Interface Layer."""
    suite = ComponentTestSuite(
        name="DQV API/Interface Layer Tests",
        component="dqv_api_interface_layer",
    )

    def test_valid_request_accepted(
        service: Any, valid_request: Any
    ) -> tuple[bool, str]:
        """Test that valid request is accepted."""
        from src.contracts.dqv_models import DQVSuccessResponse

        response = service.validate(valid_request)
        if isinstance(response, DQVSuccessResponse):
            return True, "Valid request accepted"
        return False, f"Expected DQVSuccessResponse, got {type(response)}"

    def test_invalid_request_rejected(
        service: Any, invalid_request: Any
    ) -> tuple[bool, str]:
        """Test that invalid request is rejected with proper error."""
        from src.contracts.dqv_models import DQVErrorResponse
        from src.contracts.common_models import ErrorType

        response = service.validate(invalid_request)
        if isinstance(response, DQVErrorResponse):
            if response.error.error_type == ErrorType.INVALID_REQUEST:
                return True, "Invalid request properly rejected"
            return False, f"Wrong error type: {response.error.error_type}"
        return False, f"Expected DQVErrorResponse, got {type(response)}"

    suite.add_test(
        name="API-HP-01",
        description="Valid request accepted and normalized",
        test_fn=test_valid_request_accepted,
        tags=["happy_path", "unit"],
    )

    suite.add_test(
        name="API-FM-01",
        description="Invalid request rejected with proper error",
        test_fn=test_invalid_request_rejected,
        tags=["failure_mode", "unit"],
    )

    return suite


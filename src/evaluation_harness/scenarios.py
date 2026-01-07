"""E2E Scenario objects and failure injection patterns.

Scenarios define complete workflows with setup, execution, and verification steps.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class ScenarioStep:
    """A single step in a scenario."""

    name: str
    description: str
    action: Callable[..., Any]
    assertions: list[Callable[[Any], tuple[bool, str]]] = field(default_factory=list)


class Scenario(ABC):
    """Abstract base class for E2E scenarios."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Scenario name."""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Scenario description."""
        ...

    @abstractmethod
    def setup(self) -> dict[str, Any]:
        """Set up scenario prerequisites.

        Returns:
            Context dictionary for steps
        """
        ...

    @abstractmethod
    def get_steps(self) -> list[ScenarioStep]:
        """Get the ordered list of steps."""
        ...

    @abstractmethod
    def teardown(self, context: dict[str, Any]) -> None:
        """Clean up after scenario."""
        ...

    def run(self) -> tuple[bool, list[tuple[str, bool, str]]]:
        """Run the complete scenario.

        Returns:
            Tuple of (overall_passed, list of (step_name, passed, message))
        """
        results: list[tuple[str, bool, str]] = []
        overall_passed = True

        context = self.setup()

        try:
            for step in self.get_steps():
                try:
                    result = step.action(**context)
                    context["last_result"] = result

                    # Run assertions
                    for assertion in step.assertions:
                        passed, message = assertion(result)
                        if not passed:
                            overall_passed = False
                            results.append((step.name, False, message))
                            break
                    else:
                        results.append((step.name, True, f"{step.name} passed"))

                except Exception as e:
                    overall_passed = False
                    results.append((step.name, False, f"Step raised exception: {e}"))

        finally:
            self.teardown(context)

        return overall_passed, results


class E2EScenario(Scenario):
    """Concrete E2E scenario implementation."""

    def __init__(
        self,
        name: str,
        description: str,
        setup_fn: Callable[[], dict[str, Any]],
        steps: list[ScenarioStep],
        teardown_fn: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._name = name
        self._description = description
        self._setup_fn = setup_fn
        self._steps = steps
        self._teardown_fn = teardown_fn or (lambda _: None)

    @property
    def name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return self._description

    def setup(self) -> dict[str, Any]:
        return self._setup_fn()

    def get_steps(self) -> list[ScenarioStep]:
        return self._steps

    def teardown(self, context: dict[str, Any]) -> None:
        self._teardown_fn(context)


# ============================================
# Common scenario patterns
# ============================================


def create_clean_fixture_scenario(
    service_factory: Callable[[], Any],
    fixture_path: str,
) -> E2EScenario:
    """Create a scenario for clean fixtures (expected PASS).

    Args:
        service_factory: Factory function to create DQV service
        fixture_path: Path to clean fixtures
    """
    from src.contracts.common_models import GateDecision
    from src.contracts.dqv_models import (
        DatasetFormat,
        DatasetRef,
        DQVRequest,
        DQVSuccessResponse,
        TableRef,
    )

    def setup() -> dict[str, Any]:
        return {
            "service": service_factory(),
            "fixture_path": fixture_path,
        }

    def invoke_validation(
        service: Any, fixture_path: str, **_: Any
    ) -> DQVSuccessResponse:
        tables = [
            TableRef(
                name="patients",
                uri=f"file://{fixture_path}/patients.csv",
                format=DatasetFormat.CSV,
            ),
            TableRef(
                name="observations",
                uri=f"file://{fixture_path}/observations.csv",
                format=DatasetFormat.CSV,
            ),
            TableRef(
                name="medications",
                uri=f"file://{fixture_path}/medications.csv",
                format=DatasetFormat.CSV,
            ),
        ]
        request = DQVRequest(
            trace_id="test-trace-001",
            dataset_ref=DatasetRef(tables=tables),
        )
        return service.validate(request)

    def assert_success_response(result: Any) -> tuple[bool, str]:
        if isinstance(result, DQVSuccessResponse):
            return True, "Got DQVSuccessResponse"
        return False, f"Expected DQVSuccessResponse, got {type(result)}"

    def assert_gate_pass(result: Any) -> tuple[bool, str]:
        if hasattr(result, "gate") and result.gate == GateDecision.PASS:
            return True, "Gate is PASS"
        return False, f"Expected PASS, got {getattr(result, 'gate', 'N/A')}"

    steps = [
        ScenarioStep(
            name="invoke_validation",
            description="Invoke DQV validation on clean fixtures",
            action=invoke_validation,
            assertions=[assert_success_response, assert_gate_pass],
        ),
    ]

    return E2EScenario(
        name="E2E_CleanFixtures_ExpectPass",
        description="Clean fixtures should result in PASS gate",
        setup_fn=setup,
        steps=steps,
    )


def create_failure_injection_scenario(
    service_factory: Callable[[], Any],
    corrupt_fixture_path: str,
    expected_error_retryable: bool,
) -> E2EScenario:
    """Create a scenario for failure injection.

    Args:
        service_factory: Factory function to create DQV service
        corrupt_fixture_path: Path to corrupted fixtures
        expected_error_retryable: Whether the expected error should be retryable
    """
    from src.contracts.dqv_models import (
        DatasetFormat,
        DatasetRef,
        DQVErrorResponse,
        DQVRequest,
        TableRef,
    )

    def setup() -> dict[str, Any]:
        return {
            "service": service_factory(),
            "fixture_path": corrupt_fixture_path,
        }

    def invoke_validation(
        service: Any, fixture_path: str, **_: Any
    ) -> DQVErrorResponse:
        tables = [
            TableRef(
                name="patients",
                uri=f"file://{fixture_path}/patients.csv",
                format=DatasetFormat.CSV,
            ),
        ]
        request = DQVRequest(
            trace_id="test-trace-corrupt",
            dataset_ref=DatasetRef(tables=tables),
        )
        return service.validate(request)

    def assert_error_response(result: Any) -> tuple[bool, str]:
        if isinstance(result, DQVErrorResponse):
            return True, "Got DQVErrorResponse"
        return False, f"Expected DQVErrorResponse, got {type(result)}"

    def assert_retryability(result: Any) -> tuple[bool, str]:
        if hasattr(result, "error"):
            if result.error.retryable == expected_error_retryable:
                return True, f"Retryable={expected_error_retryable} as expected"
            return False, (
                f"Expected retryable={expected_error_retryable}, "
                f"got {result.error.retryable}"
            )
        return False, "No error attribute on response"

    steps = [
        ScenarioStep(
            name="invoke_with_corrupt_data",
            description="Invoke DQV validation on corrupt data",
            action=invoke_validation,
            assertions=[assert_error_response, assert_retryability],
        ),
    ]

    return E2EScenario(
        name="E2E_CorruptFixtures_ExpectError",
        description="Corrupt fixtures should result in appropriate error",
        setup_fn=setup,
        steps=steps,
    )


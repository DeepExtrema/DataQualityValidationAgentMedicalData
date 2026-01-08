"""Pytest configuration and shared fixtures for DQV Agent tests."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Generator

import pytest


if TYPE_CHECKING:
    from src.observability.telemetry import TelemetrySinkForTests
    from src.protocols.telemetry import Telemetry


# ============================================
# Paths and directories
# ============================================

FIXTURES_DIR = Path(__file__).parent / "fixtures"
SYNTHEA_FIXTURES_DIR = FIXTURES_DIR / "synthea_like"


@pytest.fixture
def fixtures_dir() -> Path:
    """Return the path to the fixtures directory."""
    return FIXTURES_DIR


@pytest.fixture
def synthea_fixtures_dir() -> Path:
    """Return the path to the Synthea-like fixtures directory."""
    return SYNTHEA_FIXTURES_DIR


@pytest.fixture
def temp_artifacts_dir() -> Generator[Path, None, None]:
    """Create a temporary directory for artifacts."""
    with tempfile.TemporaryDirectory(prefix="dqv_artifacts_") as tmpdir:
        yield Path(tmpdir)


# ============================================
# Telemetry fixtures
# ============================================


@pytest.fixture
def test_telemetry_sink() -> "TelemetrySinkForTests":
    """Create a TelemetrySinkForTests for capturing events in tests."""
    from src.observability.telemetry import TelemetrySinkForTests

    return TelemetrySinkForTests()


@pytest.fixture
def telemetry(test_telemetry_sink: "TelemetrySinkForTests") -> "Telemetry":
    """Create a Telemetry instance using the test sink."""
    return test_telemetry_sink


# ============================================
# External test markers
# ============================================


def pytest_configure(config: pytest.Config) -> None:
    """Configure custom markers."""
    config.addinivalue_line("markers", "external: marks tests requiring external APIs")
    config.addinivalue_line("markers", "external_data: marks tests requiring external datasets")
    config.addinivalue_line("markers", "integration: marks integration tests")
    config.addinivalue_line("markers", "e2e: marks end-to-end tests")
    config.addinivalue_line("markers", "slow: marks slow-running tests")


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Skip external tests if required environment variables are missing."""
    required_env_vars = [
        "AZURE_API_KEY_4o",
        "AZURE_ENDPOINT_4o",
        "GOOGLE_API_KEY",
        "GOOGLE_SEARCH_ENGINE_ID",
    ]

    missing_vars = [var for var in required_env_vars if not os.environ.get(var)]

    if missing_vars:
        skip_external = pytest.mark.skip(
            reason=f"External tests skipped: missing env vars: {', '.join(missing_vars)}"
        )
        for item in items:
            if "external" in item.keywords:
                item.add_marker(skip_external)


# ============================================
# Fixture data helpers
# ============================================


@pytest.fixture
def clean_patients_csv(synthea_fixtures_dir: Path) -> Path:
    """Return path to clean patients.csv fixture."""
    return synthea_fixtures_dir / "clean" / "patients.csv"


@pytest.fixture
def clean_observations_csv(synthea_fixtures_dir: Path) -> Path:
    """Return path to clean observations.csv fixture."""
    return synthea_fixtures_dir / "clean" / "observations.csv"


@pytest.fixture
def clean_medications_csv(synthea_fixtures_dir: Path) -> Path:
    """Return path to clean medications.csv fixture."""
    return synthea_fixtures_dir / "clean" / "medications.csv"


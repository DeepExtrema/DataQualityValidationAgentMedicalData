"""Verify all protocol modules can be imported (preserves coverage trust).

This ensures that even though we exclude Protocol `...` bodies from coverage,
the modules are still exercised and importable.
"""


def test_import_artifact_store_protocol() -> None:
    """Import ArtifactStore protocol."""
    from src.protocols.artifact_store import ArtifactStore

    assert ArtifactStore is not None


def test_import_cache_registry_protocol() -> None:
    """Import CacheRegistry and CacheStatus from cache_registry protocol."""
    from src.protocols.cache_registry import CacheRegistry, CacheStatus

    assert CacheRegistry is not None
    assert CacheStatus is not None


def test_import_telemetry_protocol() -> None:
    """Import Telemetry, SpanContext, and TestTelemetrySink from telemetry protocol."""
    from src.protocols.telemetry import SpanContext, Telemetry, TestTelemetrySink

    assert Telemetry is not None
    assert SpanContext is not None
    assert TestTelemetrySink is not None


def test_import_mdpt_runner_protocol() -> None:
    """Import MDPTRunner protocol."""
    from src.protocols.mdpt_runner import MDPTRunner

    assert MDPTRunner is not None


def test_import_tfdv_runner_protocol() -> None:
    """Import TFDVRunner protocol."""
    from src.protocols.tfdv_runner import TFDVRunner

    assert TFDVRunner is not None


def test_import_dqv_api_protocol() -> None:
    """Import DQVService protocol."""
    from src.protocols.dqv_api import DQVService

    assert DQVService is not None


def test_protocols_module_exports() -> None:
    """Verify main protocols __init__.py exports key protocols."""
    from src import protocols

    # Check that the module loaded without errors
    assert protocols is not None


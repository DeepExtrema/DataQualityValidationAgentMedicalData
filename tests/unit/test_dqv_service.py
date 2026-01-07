"""Unit tests for DQV API service layer.

Tests the DQV service orchestration.
"""

from __future__ import annotations

import pytest


# ============================================
# Service Module Tests
# ============================================


class TestDQVServiceModule:
    """Tests for DQV service module."""

    def test_service_module_imports(self) -> None:
        """Service module should be importable."""
        from src.dqv_api_interface_layer import service

        assert service is not None

    def test_dqv_service_impl_exists(self) -> None:
        """DQVServiceImpl should be defined."""
        from src.dqv_api_interface_layer.service import DQVServiceImpl

        assert DQVServiceImpl is not None

    def test_service_protocol_exists(self) -> None:
        """DQVService protocol should be defined."""
        from src.protocols.dqv_api import DQVService

        assert DQVService is not None


# ============================================
# Telemetry Protocol Tests
# ============================================


class TestTelemetryProtocol:
    """Tests for telemetry protocol."""

    def test_telemetry_protocol_imports(self) -> None:
        """Telemetry protocol should be importable."""
        from src.protocols.telemetry import Telemetry, TestTelemetrySink

        assert Telemetry is not None
        assert TestTelemetrySink is not None

    def test_span_context_protocol(self) -> None:
        """SpanContext protocol should be importable."""
        from src.protocols.telemetry import SpanContext

        assert SpanContext is not None


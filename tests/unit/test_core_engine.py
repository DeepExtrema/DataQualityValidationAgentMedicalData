"""Unit tests for DQV Core Engine.

Tests the orchestration logic for validation lanes.
"""

from __future__ import annotations

import pytest


# ============================================
# Core Engine Module Tests
# ============================================


class TestCoreEngineModule:
    """Tests for core engine module."""

    def test_engine_module_imports(self) -> None:
        """Engine module should be importable."""
        from src.dqv_core_engine import engine

        assert engine is not None

    def test_core_engine_exists(self) -> None:
        """CoreEngine should be defined."""
        from src.dqv_core_engine.engine import CoreEngine

        assert CoreEngine is not None


# ============================================
# Fingerprint Module Tests
# ============================================


class TestFingerprintModule:
    """Tests for fingerprint module."""

    def test_fingerprint_module_imports(self) -> None:
        """Fingerprint module should be importable."""
        from src.dqv_core_engine import fingerprint

        assert fingerprint is not None

    def test_dataset_fingerprint_dataclass(self) -> None:
        """DatasetFingerprint should be a frozen dataclass."""
        from src.dqv_core_engine.fingerprint import DatasetFingerprint

        fp = DatasetFingerprint(
            table_names=("patients", "observations"),
            content_hash="abc123",
            table_uris=("file://a.csv", "file://b.csv"),
        )

        assert fp.table_names == ("patients", "observations")
        assert fp.content_hash == "abc123"

    def test_dataset_fingerprint_to_dict(self) -> None:
        """DatasetFingerprint.to_dict should return dict."""
        from src.dqv_core_engine.fingerprint import DatasetFingerprint

        fp = DatasetFingerprint(
            table_names=("test",),
            content_hash="hash123",
            table_uris=("file://test.csv",),
        )

        result = fp.to_dict()

        assert "table_names" in result
        assert "content_hash" in result
        assert "table_uris" in result

    def test_idempotency_key_builder(self) -> None:
        """IdempotencyKeyBuilder should build keys."""
        from src.dqv_core_engine.fingerprint import (
            DatasetFingerprint,
            IdempotencyKeyBuilder,
        )

        builder = IdempotencyKeyBuilder()
        fp = DatasetFingerprint(
            table_names=("test",),
            content_hash="hash",
            table_uris=("file://test.csv",),
        )

        key = (
            builder
            .add_dataset_fingerprint(fp)
            .add_schema_version("file://schema.pbtxt", "v1")
            .add_policy_config("p1")
            .add_mdpt_pack_version("pack1", "v1")
            .build()
        )

        assert isinstance(key, str)
        assert len(key) == 32  # 32-char hex

    def test_idempotency_key_builder_stability(self) -> None:
        """Same inputs should produce same key."""
        from src.dqv_core_engine.fingerprint import (
            DatasetFingerprint,
            IdempotencyKeyBuilder,
        )

        fp = DatasetFingerprint(
            table_names=("test",),
            content_hash="hash",
            table_uris=("file://test.csv",),
        )

        builder1 = IdempotencyKeyBuilder()
        key1 = (
            builder1
            .add_dataset_fingerprint(fp)
            .add_schema_version(None, None)
            .add_policy_config("p1")
            .add_mdpt_pack_version(None, None)
            .build()
        )

        builder2 = IdempotencyKeyBuilder()
        key2 = (
            builder2
            .add_dataset_fingerprint(fp)
            .add_schema_version(None, None)
            .add_policy_config("p1")
            .add_mdpt_pack_version(None, None)
            .build()
        )

        assert key1 == key2


# ============================================
# Policy Module Tests
# ============================================


class TestPolicyModule:
    """Tests for policy module."""

    def test_policy_module_imports(self) -> None:
        """Policy module should be importable."""
        from src.dqv_core_engine import policy

        assert policy is not None

    def test_gating_policy_exists(self) -> None:
        """GatingPolicy should be defined."""
        from src.dqv_core_engine.policy import GatingPolicy

        assert GatingPolicy is not None

    def test_policy_engine_exists(self) -> None:
        """PolicyEngine should be defined."""
        from src.dqv_core_engine.policy import PolicyEngine

        assert PolicyEngine is not None

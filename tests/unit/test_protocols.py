"""Unit tests for protocol definitions.

Tests protocol imports and verifies concrete implementations satisfy protocols.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

import pytest


# ============================================
# Protocol Import Tests
# ============================================


class TestProtocolImports:
    """Tests that all protocols are importable."""

    def test_import_tfdv_runner_protocol(self) -> None:
        """TFDVRunner protocol should be importable."""
        from src.protocols.tfdv_runner import TFDVRunner

        assert TFDVRunner is not None

    def test_import_mdpt_runner_protocol(self) -> None:
        """MDPTRunner protocol should be importable."""
        from src.protocols.mdpt_runner import MDPTRunner

        assert MDPTRunner is not None

    def test_import_artifact_store_protocol(self) -> None:
        """ArtifactStore protocol should be importable."""
        from src.protocols.artifact_store import ArtifactStore

        assert ArtifactStore is not None

    def test_import_cache_registry_protocol(self) -> None:
        """CacheRegistry protocol should be importable."""
        from src.protocols.cache_registry import CacheRegistry

        assert CacheRegistry is not None

    def test_import_all_from_package(self) -> None:
        """All protocols should be importable from package."""
        from src.protocols import (
            ArtifactStore,
            CacheRegistry,
            DQVService,
            MDPTRunner,
            TFDVRunner,
        )

        assert TFDVRunner is not None
        assert MDPTRunner is not None
        assert ArtifactStore is not None
        assert CacheRegistry is not None
        assert DQVService is not None


# ============================================
# Protocol Method Tests
# ============================================


class TestTFDVRunnerProtocol:
    """Tests for TFDVRunner protocol structure."""

    def test_protocol_has_run_method(self) -> None:
        """TFDVRunner should define run method."""
        from src.protocols.tfdv_runner import TFDVRunner

        # Check method exists on protocol
        assert hasattr(TFDVRunner, "run")


class TestMDPTRunnerProtocol:
    """Tests for MDPTRunner protocol structure."""

    def test_protocol_has_run_method(self) -> None:
        """MDPTRunner should define run method."""
        from src.protocols.mdpt_runner import MDPTRunner

        assert hasattr(MDPTRunner, "run")


class TestArtifactStoreProtocol:
    """Tests for ArtifactStore protocol structure."""

    def test_protocol_has_put_method(self) -> None:
        """ArtifactStore should define put method."""
        from src.protocols.artifact_store import ArtifactStore

        assert hasattr(ArtifactStore, "put")

    def test_protocol_has_get_method(self) -> None:
        """ArtifactStore should define get method."""
        from src.protocols.artifact_store import ArtifactStore

        assert hasattr(ArtifactStore, "get")

    def test_protocol_has_exists_method(self) -> None:
        """ArtifactStore should define exists method."""
        from src.protocols.artifact_store import ArtifactStore

        assert hasattr(ArtifactStore, "exists")

    def test_protocol_has_delete_method(self) -> None:
        """ArtifactStore should define delete method."""
        from src.protocols.artifact_store import ArtifactStore

        assert hasattr(ArtifactStore, "delete")


class TestCacheRegistryProtocol:
    """Tests for CacheRegistry protocol structure."""

    def test_protocol_has_get_method(self) -> None:
        """CacheRegistry should define get method."""
        from src.protocols.cache_registry import CacheRegistry

        assert hasattr(CacheRegistry, "get")

    def test_protocol_has_set_method(self) -> None:
        """CacheRegistry should define set method."""
        from src.protocols.cache_registry import CacheRegistry

        assert hasattr(CacheRegistry, "set")

    def test_protocol_has_set_in_progress_method(self) -> None:
        """CacheRegistry should define set_in_progress method."""
        from src.protocols.cache_registry import CacheRegistry

        assert hasattr(CacheRegistry, "set_in_progress")

    def test_protocol_has_get_status_method(self) -> None:
        """CacheRegistry should define get_status method."""
        from src.protocols.cache_registry import CacheRegistry

        assert hasattr(CacheRegistry, "get_status")


# ============================================
# Implementation Verification Tests
# ============================================


class TestTFDVRunnerImplementation:
    """Tests that TFDVRunnerImpl satisfies the protocol."""

    def test_impl_has_run_method(self) -> None:
        """TFDVRunnerImpl should have run method."""
        from src.lane_a_tfdv_runner.runner import TFDVRunnerImpl

        impl = TFDVRunnerImpl()
        assert hasattr(impl, "run")
        assert callable(impl.run)

    def test_impl_is_instantiable(self) -> None:
        """TFDVRunnerImpl should be instantiable."""
        from src.lane_a_tfdv_runner.runner import TFDVRunnerImpl

        impl = TFDVRunnerImpl()
        assert impl is not None


class TestMDPTRunnerImplementation:
    """Tests that MDPTRunnerImpl satisfies the protocol."""

    def test_impl_has_run_method(self) -> None:
        """MDPTRunnerImpl should have run method."""
        from src.lane_b_mdpt_dftest_runner.runner import MDPTRunnerImpl

        impl = MDPTRunnerImpl()
        assert hasattr(impl, "run")
        assert callable(impl.run)

    def test_impl_is_instantiable(self) -> None:
        """MDPTRunnerImpl should be instantiable."""
        from src.lane_b_mdpt_dftest_runner.runner import MDPTRunnerImpl

        impl = MDPTRunnerImpl()
        assert impl is not None


class TestArtifactStoreImplementation:
    """Tests that artifact store implementation satisfies protocol."""

    def test_local_impl_has_required_methods(self) -> None:
        """LocalArtifactStore should have required methods."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        store = LocalArtifactStore(base_path="/tmp/test")

        assert hasattr(store, "put")
        assert callable(store.put)
        assert hasattr(store, "get")
        assert callable(store.get)
        assert hasattr(store, "exists")
        assert callable(store.exists)

    def test_local_impl_is_instantiable(self) -> None:
        """LocalArtifactStore should be instantiable."""
        from src.artifact_store_adapter.store import LocalArtifactStore

        store = LocalArtifactStore()
        assert store is not None


class TestCacheRegistryImplementation:
    """Tests that cache registry implementation satisfies protocol."""

    def test_impl_has_required_methods(self) -> None:
        """InMemoryCacheRegistry should have required methods."""
        from src.cache_result_registry.registry import InMemoryCacheRegistry

        cache = InMemoryCacheRegistry()

        assert hasattr(cache, "get")
        assert callable(cache.get)
        assert hasattr(cache, "set")
        assert callable(cache.set)
        assert hasattr(cache, "set_in_progress")
        assert callable(cache.set_in_progress)

    def test_sqlite_impl_has_required_methods(self) -> None:
        """SqliteCacheRegistry should have required methods."""
        from src.cache_result_registry.registry import SqliteCacheRegistry

        cache = SqliteCacheRegistry()

        assert hasattr(cache, "get")
        assert callable(cache.get)
        assert hasattr(cache, "set")
        assert callable(cache.set)
        assert hasattr(cache, "set_in_progress")
        assert callable(cache.set_in_progress)

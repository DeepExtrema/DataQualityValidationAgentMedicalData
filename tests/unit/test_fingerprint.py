"""Unit tests for fingerprint and idempotency key computation."""

from __future__ import annotations

import pytest

from src.contracts.dqv_models import (
    DatasetFormat,
    DatasetRef,
    DQVRequest,
    TableRef,
)
from src.dqv_core_engine.fingerprint import (
    DatasetFingerprint,
    IdempotencyKeyBuilder,
    compute_idempotency_key,
)


class TestDatasetFingerprint:
    """Test DatasetFingerprint."""

    def test_fingerprint_creation(self) -> None:
        """DatasetFingerprint should store table info."""
        fp = DatasetFingerprint(
            table_names=("patients", "observations"),
            content_hash="abc123",
            table_uris=("file://a", "file://b"),
        )
        assert fp.table_names == ("patients", "observations")
        assert fp.content_hash == "abc123"

    def test_fingerprint_to_dict(self) -> None:
        """DatasetFingerprint.to_dict should return serializable dict."""
        fp = DatasetFingerprint(
            table_names=("patients",),
            content_hash="hash123",
            table_uris=("file://p.csv",),
        )
        d = fp.to_dict()
        assert d["table_names"] == ("patients",)
        assert d["content_hash"] == "hash123"


class TestIdempotencyKeyBuilder:
    """Test IdempotencyKeyBuilder."""

    def test_builder_produces_deterministic_key(self) -> None:
        """Same inputs should produce same key."""
        fp = DatasetFingerprint(
            table_names=("patients",),
            content_hash="hash123",
            table_uris=("file://p.csv",),
        )

        key1 = (
            IdempotencyKeyBuilder()
            .add_dataset_fingerprint(fp)
            .add_schema_version("schema.pbtxt", "1.0")
            .add_policy_config("1.0")
            .add_mdpt_pack_version("pack1", "v1", None)
            .build()
        )

        key2 = (
            IdempotencyKeyBuilder()
            .add_dataset_fingerprint(fp)
            .add_schema_version("schema.pbtxt", "1.0")
            .add_policy_config("1.0")
            .add_mdpt_pack_version("pack1", "v1", None)
            .build()
        )

        assert key1 == key2

    def test_different_inputs_produce_different_keys(self) -> None:
        """Different inputs should produce different keys."""
        fp1 = DatasetFingerprint(
            table_names=("patients",),
            content_hash="hash1",
            table_uris=("file://p1.csv",),
        )
        fp2 = DatasetFingerprint(
            table_names=("patients",),
            content_hash="hash2",  # Different hash
            table_uris=("file://p1.csv",),
        )

        key1 = IdempotencyKeyBuilder().add_dataset_fingerprint(fp1).build()
        key2 = IdempotencyKeyBuilder().add_dataset_fingerprint(fp2).build()

        assert key1 != key2

    def test_key_is_32_chars(self) -> None:
        """Idempotency key should be 32 characters."""
        fp = DatasetFingerprint(
            table_names=("t1",),
            content_hash=None,
            table_uris=("file://t1.csv",),
        )
        key = IdempotencyKeyBuilder().add_dataset_fingerprint(fp).build()
        assert len(key) == 32
        # Should be hexadecimal
        assert all(c in "0123456789abcdef" for c in key)


class TestComputeIdempotencyKey:
    """Test compute_idempotency_key function."""

    def test_key_from_request(self) -> None:
        """compute_idempotency_key should work with DQVRequest."""
        request = DQVRequest(
            trace_id="test-trace",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(
                        name="patients",
                        uri="file://./patients.csv",
                        format=DatasetFormat.CSV,
                    )
                ]
            ),
        )

        key = compute_idempotency_key(request)
        assert len(key) == 32

    def test_trace_id_not_in_key(self) -> None:
        """trace_id should NOT affect idempotency key."""
        request1 = DQVRequest(
            trace_id="trace-1",
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(
                        name="patients",
                        uri="file://./patients.csv",
                        format=DatasetFormat.CSV,
                    )
                ]
            ),
        )
        request2 = DQVRequest(
            trace_id="trace-2",  # Different trace_id
            dataset_ref=DatasetRef(
                tables=[
                    TableRef(
                        name="patients",
                        uri="file://./patients.csv",
                        format=DatasetFormat.CSV,
                    )
                ]
            ),
        )

        key1 = compute_idempotency_key(request1)
        key2 = compute_idempotency_key(request2)

        assert key1 == key2


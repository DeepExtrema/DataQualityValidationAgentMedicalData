"""Cache/Result Registry implementations.

Provides idempotency via cache with atomic locking semantics.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from src.contracts.dqv_models import DQVSuccessResponse


class CacheStatus(str, Enum):
    """Status of a cache entry."""

    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass
class CacheEntry:
    """A cache entry with status and optional result."""

    idempotency_key: str
    status: CacheStatus
    run_id: str | None = None
    response_json: str | None = None
    error_message: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def get_response(self) -> DQVSuccessResponse | None:
        """Deserialize the cached response."""
        if self.response_json is None:
            return None
        data = json.loads(self.response_json)
        return DQVSuccessResponse.model_validate(data)


class CacheError(Exception):
    """Error in cache operations."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


class InMemoryCacheRegistry:
    """In-memory cache registry for unit tests.

    Thread-safe with atomic operations for idempotency.
    """

    def __init__(self) -> None:
        self._cache: dict[str, CacheEntry] = {}
        self._lock = threading.Lock()

    def get(self, idempotency_key: str) -> DQVSuccessResponse | None:
        """Retrieve a cached result by idempotency key.

        Returns:
            Cached DQVSuccessResponse if exists and COMPLETED, None otherwise
        """
        with self._lock:
            entry = self._cache.get(idempotency_key)
            if entry and entry.status == CacheStatus.COMPLETED:
                return entry.get_response()
            return None

    def get_status(self, idempotency_key: str) -> CacheStatus | None:
        """Get the status of a cache entry."""
        with self._lock:
            entry = self._cache.get(idempotency_key)
            return entry.status if entry else None

    def set_in_progress(self, idempotency_key: str, run_id: str) -> bool:
        """Atomically set entry to IN_PROGRESS if not already set.

        Returns:
            True if successfully set (we own the lock), False otherwise
        """
        with self._lock:
            existing = self._cache.get(idempotency_key)
            if existing is not None:
                # Already exists - check if it's completed or in progress
                if existing.status in (CacheStatus.IN_PROGRESS, CacheStatus.COMPLETED):
                    return False
                # Failed entries can be retried
                if existing.status == CacheStatus.FAILED:
                    pass  # Allow overwriting

            self._cache[idempotency_key] = CacheEntry(
                idempotency_key=idempotency_key,
                status=CacheStatus.IN_PROGRESS,
                run_id=run_id,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
            return True

    def set(
        self,
        idempotency_key: str,
        response: DQVSuccessResponse,
        *,
        ttl_seconds: int | None = None,  # noqa: ARG002
    ) -> None:
        """Store a result in the cache."""
        with self._lock:
            response_json = response.model_dump_json()
            self._cache[idempotency_key] = CacheEntry(
                idempotency_key=idempotency_key,
                status=CacheStatus.COMPLETED,
                run_id=response.run_id,
                response_json=response_json,
                updated_at=datetime.utcnow(),
            )

    def set_failed(self, idempotency_key: str, error_message: str) -> None:
        """Mark an entry as FAILED."""
        with self._lock:
            existing = self._cache.get(idempotency_key)
            run_id = existing.run_id if existing else None
            self._cache[idempotency_key] = CacheEntry(
                idempotency_key=idempotency_key,
                status=CacheStatus.FAILED,
                run_id=run_id,
                error_message=error_message,
                updated_at=datetime.utcnow(),
            )

    def delete(self, idempotency_key: str) -> bool:
        """Delete a cache entry."""
        with self._lock:
            if idempotency_key in self._cache:
                del self._cache[idempotency_key]
                return True
            return False

    def clear(self) -> None:
        """Clear all cache entries."""
        with self._lock:
            self._cache.clear()


class SqliteCacheRegistry:
    """SQLite-based cache registry for integration tests.

    Uses SQLite for persistence with proper transaction semantics.
    """

    def __init__(self, db_path: str = ":memory:") -> None:
        """Initialize the SQLite cache.

        Args:
            db_path: Path to SQLite database file, or ":memory:" for in-memory
        """
        self._db_path = db_path
        self._local = threading.local()
        self._init_schema()

    def _get_connection(self) -> sqlite3.Connection:
        """Get thread-local database connection."""
        if not hasattr(self._local, "conn"):
            self._local.conn = sqlite3.connect(
                self._db_path,
                check_same_thread=False,
                isolation_level="IMMEDIATE",
            )
            self._local.conn.row_factory = sqlite3.Row
        return self._local.conn

    def _init_schema(self) -> None:
        """Initialize the database schema."""
        conn = self._get_connection()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS cache_entries (
                idempotency_key TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                run_id TEXT,
                response_json TEXT,
                error_message TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)
        conn.commit()

    def get(self, idempotency_key: str) -> DQVSuccessResponse | None:
        """Retrieve a cached result by idempotency key."""
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT * FROM cache_entries WHERE idempotency_key = ? AND status = ?",
            (idempotency_key, CacheStatus.COMPLETED.value),
        )
        row = cursor.fetchone()
        if row and row["response_json"]:
            data = json.loads(row["response_json"])
            return DQVSuccessResponse.model_validate(data)
        return None

    def get_status(self, idempotency_key: str) -> CacheStatus | None:
        """Get the status of a cache entry."""
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT status FROM cache_entries WHERE idempotency_key = ?",
            (idempotency_key,),
        )
        row = cursor.fetchone()
        return CacheStatus(row["status"]) if row else None

    def set_in_progress(self, idempotency_key: str, run_id: str) -> bool:
        """Atomically set entry to IN_PROGRESS if not already set."""
        conn = self._get_connection()
        now = datetime.utcnow().isoformat()

        try:
            # Try to insert new entry
            conn.execute(
                """
                INSERT INTO cache_entries
                (idempotency_key, status, run_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (idempotency_key, CacheStatus.IN_PROGRESS.value, run_id, now, now),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            # Entry exists - check status
            cursor = conn.execute(
                "SELECT status FROM cache_entries WHERE idempotency_key = ?",
                (idempotency_key,),
            )
            row = cursor.fetchone()
            if row:
                status = CacheStatus(row["status"])
                if status == CacheStatus.FAILED:
                    # Allow retry of failed entries
                    conn.execute(
                        """
                        UPDATE cache_entries
                        SET status = ?, run_id = ?, updated_at = ?
                        WHERE idempotency_key = ?
                        """,
                        (CacheStatus.IN_PROGRESS.value, run_id, now, idempotency_key),
                    )
                    conn.commit()
                    return True
            return False

    def set(
        self,
        idempotency_key: str,
        response: DQVSuccessResponse,
        *,
        ttl_seconds: int | None = None,  # noqa: ARG002
    ) -> None:
        """Store a result in the cache."""
        conn = self._get_connection()
        now = datetime.utcnow().isoformat()
        response_json = response.model_dump_json()

        conn.execute(
            """
            UPDATE cache_entries
            SET status = ?, response_json = ?, updated_at = ?
            WHERE idempotency_key = ?
            """,
            (CacheStatus.COMPLETED.value, response_json, now, idempotency_key),
        )
        conn.commit()

    def set_failed(self, idempotency_key: str, error_message: str) -> None:
        """Mark an entry as FAILED."""
        conn = self._get_connection()
        now = datetime.utcnow().isoformat()

        conn.execute(
            """
            UPDATE cache_entries
            SET status = ?, error_message = ?, updated_at = ?
            WHERE idempotency_key = ?
            """,
            (CacheStatus.FAILED.value, error_message, now, idempotency_key),
        )
        conn.commit()

    def delete(self, idempotency_key: str) -> bool:
        """Delete a cache entry."""
        conn = self._get_connection()
        cursor = conn.execute(
            "DELETE FROM cache_entries WHERE idempotency_key = ?",
            (idempotency_key,),
        )
        conn.commit()
        return cursor.rowcount > 0

    def clear(self) -> None:
        """Clear all cache entries."""
        conn = self._get_connection()
        conn.execute("DELETE FROM cache_entries")
        conn.commit()

    def close(self) -> None:
        """Close all database connections.
        
        This is important on Windows where SQLite file locks prevent
        temp directory cleanup. Call this before deleting the database file.
        """
        if hasattr(self._local, "conn"):
            self._local.conn.close()
            del self._local.conn

    def __enter__(self) -> "SqliteCacheRegistry":
        """Context manager entry."""
        return self

    def __exit__(self, *args: Any) -> None:
        """Context manager exit - close connections."""
        self.close()

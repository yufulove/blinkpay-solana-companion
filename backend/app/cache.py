"""Lightweight SQLite TTL cache with stale-on-error support for keyless rate-limit resilience."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


class SQLiteTTLCache:
    """Thread-safe SQLite key-value JSON cache with TTL and stale fallback retrieval."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        self._initialize()

    def _initialize(self) -> None:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, sqlite3.connect(self._db_path, timeout=5.0) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS http_cache (
                    cache_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    def get(self, key: str, allow_stale: bool = False) -> Optional[Any]:
        """Fetch cached JSON value if unexpired (or even if expired when allow_stale=True)."""
        now = time.time()
        try:
            with self._lock, sqlite3.connect(self._db_path, timeout=5.0) as conn:
                row = conn.execute(
                    "SELECT payload_json, expires_at FROM http_cache WHERE cache_key = ?",
                    (key,),
                ).fetchone()
            if row is None:
                return None
            payload_json, expires_at = row
            if not allow_stale and now > float(expires_at):
                return None
            return json.loads(payload_json)
        except (sqlite3.Error, json.JSONDecodeError) as exc:
            logger.warning("Cache read error for key=%s: %s", key, exc)
            return None

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        """Persist JSON-serializable value with an expiration timestamp."""
        now = time.time()
        expires_at = now + max(1, ttl_seconds)
        try:
            serialized = json.dumps(value, separators=(",", ":"))
            with self._lock, sqlite3.connect(self._db_path, timeout=5.0) as conn:
                conn.execute(
                    """
                    INSERT INTO http_cache (cache_key, payload_json, created_at, expires_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(cache_key) DO UPDATE SET
                        payload_json = excluded.payload_json,
                        created_at = excluded.created_at,
                        expires_at = excluded.expires_at
                    """,
                    (key, serialized, now, expires_at),
                )
                conn.commit()
        except (sqlite3.Error, TypeError, ValueError) as exc:
            logger.warning("Cache write error for key=%s: %s", key, exc)

    def count_entries(self) -> int:
        """Return total cached entries for health diagnostics."""
        try:
            with self._lock, sqlite3.connect(self._db_path, timeout=5.0) as conn:
                row = conn.execute("SELECT COUNT(*) FROM http_cache").fetchone()
                return int(row[0]) if row else 0
        except sqlite3.Error as exc:
            logger.warning("Cache count error: %s", exc)
            return 0

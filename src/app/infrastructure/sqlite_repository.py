"""SQLite implementation of `EmbeddingRepository`. A pgvector adapter replaces this class only."""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from app.domain.errors import IdentityAlreadyExists
from app.domain.models import Identity

_SCHEMA = """
CREATE TABLE IF NOT EXISTS identities (
    identity_id TEXT PRIMARY KEY,
    embedding   BLOB NOT NULL,
    dim         INTEGER NOT NULL,
    shots       INTEGER NOT NULL,
    created_at  TEXT NOT NULL
) STRICT
"""


class SqliteEmbeddingRepository:
    """One connection guarded by a lock; safe to call from worker threads.

    The gallery matrix is cached and reloaded when this instance writes or when another
    connection changes the file (`PRAGMA data_version`).
    """

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._lock = threading.Lock()
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(_SCHEMA)
        self._cache: tuple[list[str], NDArray[np.float32]] | None = None
        self._cache_version = -1

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def get(self, identity_id: str) -> Identity | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT embedding, shots FROM identities WHERE identity_id = ?", (identity_id,)
            ).fetchone()
        if row is None:
            return None
        return Identity(identity_id, np.frombuffer(row[0], dtype=np.float32).copy(), row[1])

    def add(self, identity: Identity) -> None:
        vector = np.ascontiguousarray(identity.embedding, dtype=np.float32)
        try:
            with self._lock:
                self._conn.execute(
                    "INSERT INTO identities (identity_id, embedding, dim, shots, created_at) VALUES (?, ?, ?, ?, ?)",
                    (
                        identity.identity_id,
                        vector.tobytes(),
                        vector.shape[0],
                        identity.shots,
                        datetime.now(UTC).isoformat(),
                    ),
                )
                self._cache = None
        except sqlite3.IntegrityError as err:
            raise IdentityAlreadyExists(identity.identity_id) from err

    def delete(self, identity_id: str) -> bool:
        with self._lock:
            cursor = self._conn.execute("DELETE FROM identities WHERE identity_id = ?", (identity_id,))
            self._cache = None
        return cursor.rowcount > 0

    def snapshot(self) -> tuple[list[str], NDArray[np.float32]]:
        with self._lock:
            version = int(self._conn.execute("PRAGMA data_version").fetchone()[0])
            if self._cache is None or version != self._cache_version:
                # ponytail: full reload on any change; page or index in the DB when the gallery outgrows RAM (pgvector)
                rows = self._conn.execute(
                    "SELECT identity_id, embedding FROM identities ORDER BY identity_id"
                ).fetchall()
                ids = [r[0] for r in rows]
                matrix = (
                    np.stack([np.frombuffer(r[1], dtype=np.float32) for r in rows])
                    if rows
                    else np.empty((0, 0), dtype=np.float32)
                )
                self._cache, self._cache_version = (ids, matrix), version
            return self._cache
